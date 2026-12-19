import asyncio
import re
from datetime import datetime
from typing import Optional
import httpx
from sqlalchemy.orm import Session
from ..config import settings
from ..models import Notification, SimulatedSMS, User
from ..security import mask_phone


class ConnectionManager:
    """In-memory WebSocket connection registry keyed by user_id."""

    def __init__(self):
        self.active: dict[int, list] = {}

    async def connect(self, user_id: int, websocket):
        await websocket.accept()
        self.active.setdefault(user_id, []).append(websocket)

    def disconnect(self, user_id: int, websocket):
        conns = self.active.get(user_id, [])
        if websocket in conns:
            conns.remove(websocket)
        if not conns and user_id in self.active:
            del self.active[user_id]

    async def send_to_user(self, user_id: int, payload: dict):
        conns = list(self.active.get(user_id, []))
        dead = []
        for ws in conns:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(user_id, ws)

    async def broadcast_event(self, payload: dict, user_ids: Optional[list[int]] = None):
        targets = user_ids if user_ids is not None else list(self.active.keys())
        for uid in targets:
            await self.send_to_user(uid, payload)


ws_manager = ConnectionManager()


def emit_ws_safely(payload: dict, user_ids: Optional[list[int]] = None):
    """Best-effort fire-and-forget WebSocket notification from sync endpoints."""
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(ws_manager.broadcast_event(payload, user_ids))
    except RuntimeError:
        pass


def create_notification(
    db: Session,
    user_id: int,
    title: str,
    message: str,
    title_hi: str = "",
    message_hi: str = "",
    category: str = "general",
    level: str = "information",
    related_entity_type: str = "",
    related_entity_id: Optional[int] = None,
) -> Notification:
    notif = Notification(
        user_id=user_id,
        category=category,
        level=level,
        title=title,
        title_hi=title_hi or title,
        message=message,
        message_hi=message_hi or message,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
    )
    db.add(notif)
    db.flush()
    emit_ws_safely(
        {
            "type": "notification",
            "id": notif.id,
            "user_id": user_id,
            "level": level,
            "category": category,
            "title": notif.title,
            "title_hi": notif.title_hi,
            "message": notif.message,
            "message_hi": notif.message_hi,
        },
        user_ids=[user_id],
    )
    return notif


def send_simulated_sms(
    db: Session,
    recipient: User,
    body_en: str,
    body_hi: str,
    task_id: Optional[int] = None,
    is_otp: bool = False,
    expires_at: Optional[datetime] = None,
) -> SimulatedSMS:
    """Stores a simulated SMS strictly scoped to the recipient account (Demo Mode only)."""
    sms = SimulatedSMS(
        recipient_user_id=recipient.id,
        task_id=task_id,
        sender_label="The Care Circle (Demo SMS)",
        phone_masked=mask_phone(recipient.phone),
        body_en=body_en,
        body_hi=body_hi,
        is_otp=is_otp,
        expires_at=expires_at,
    )
    db.add(sms)
    db.flush()
    emit_ws_safely(
        {
            "type": "sms_received",
            "id": sms.id,
            "task_id": task_id,
            "is_otp": is_otp,
        },
        user_ids=[recipient.id],
    )
    return sms


def _normalize_e164_phone(raw_phone: str) -> str:
    digits = re.sub(r"\D", "", raw_phone or "")
    if raw_phone.strip().startswith("+"):
        return f"+{digits}"
    if len(digits) == 10:
        return f"+91{digits}"
    if digits:
        return f"+{digits}"
    return ""


def deliver_otp_sms(
    db: Session,
    recipient: User,
    otp_code: str,
    body_en: str,
    body_hi: str,
    task_id: Optional[int] = None,
    expires_at: Optional[datetime] = None,
) -> tuple[bool, str, bool, str]:
    """
    Sends an OTP SMS via the configured provider.
    Returns: (delivered: bool, channel: str, demo_mode: bool, error_message: str)
    NEVER reports delivered=True unless the SMS provider confirms success!
    """
    provider = (settings.SMS_PROVIDER or "simulated").strip().lower()
    phone = _normalize_e164_phone(recipient.phone)

    if provider == "twilio":
        if not (settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN and settings.TWILIO_FROM_NUMBER):
            return False, "twilio_sms", False, "Twilio SMS credentials are not configured on the server."
        if not phone:
            return False, "twilio_sms", False, "Elderly resident has no valid registered phone number."
        try:
            url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.TWILIO_ACCOUNT_SID}/Messages.json"
            with httpx.Client(timeout=12.0) as client:
                resp = client.post(
                    url,
                    auth=(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN),
                    data={
                        "From": settings.TWILIO_FROM_NUMBER,
                        "To": phone,
                        "Body": body_en,
                    },
                )
            if 200 <= resp.status_code < 300:
                return True, "twilio_sms", False, ""
            return False, "twilio_sms", False, f"Twilio SMS delivery failed (HTTP {resp.status_code})."
        except Exception as exc:
            return False, "twilio_sms", False, f"Twilio SMS request error ({type(exc).__name__})."

    if provider == "msg91":
        if not (settings.MSG91_AUTH_KEY and settings.MSG91_TEMPLATE_ID):
            return False, "msg91_sms", False, "MSG91 SMS credentials are not configured on the server."
        mobile_digits = re.sub(r"\D", "", phone)
        if not mobile_digits:
            return False, "msg91_sms", False, "Elderly resident has no valid registered mobile number."
        try:
            url = "https://control.msg91.com/api/v5/otp"
            with httpx.Client(timeout=12.0) as client:
                resp = client.post(
                    url,
                    headers={"authkey": settings.MSG91_AUTH_KEY, "Content-Type": "application/json"},
                    json={
                        "template_id": settings.MSG91_TEMPLATE_ID,
                        "mobile": mobile_digits,
                        "otp": otp_code,
                        "otp_expiry": settings.OTP_EXPIRY_MINUTES,
                        "sender": settings.MSG91_SENDER_ID or None,
                    },
                )
            if 200 <= resp.status_code < 300:
                data = resp.json() if "application/json" in resp.headers.get("content-type", "") else {}
                if str(data.get("type", "")).lower() == "error":
                    return False, "msg91_sms", False, data.get("message") or "MSG91 rejected the OTP SMS request."
                return True, "msg91_sms", False, ""
            return False, "msg91_sms", False, f"MSG91 SMS delivery failed (HTTP {resp.status_code})."
        except Exception as exc:
            return False, "msg91_sms", False, f"MSG91 SMS request error ({type(exc).__name__})."

    # Simulated Demo Mode — allowed ONLY outside production
    if settings.ENVIRONMENT.lower() == "production":
        return (
            False,
            "simulated_disabled_in_production",
            False,
            "Simulated SMS is disabled in production. Configure SMS_PROVIDER=twilio or SMS_PROVIDER=msg91.",
        )

    send_simulated_sms(
        db,
        recipient=recipient,
        body_en=body_en,
        body_hi=body_hi,
        task_id=task_id,
        is_otp=True,
        expires_at=expires_at,
    )
    return True, "simulated_sms_demo_mode", True, ""
