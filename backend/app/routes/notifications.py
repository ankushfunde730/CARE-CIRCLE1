from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Notification, SimulatedSMS, User
from ..security import get_current_user, log_audit

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("")
def list_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(40)
        .all()
    )
    return [
        {
            "id": n.id,
            "category": n.category,
            "level": n.level,
            "title": n.title,
            "title_hi": n.title_hi or n.title,
            "message": n.message,
            "message_hi": n.message_hi or n.message,
            "is_read": n.is_read,
            "related_entity_type": n.related_entity_type,
            "related_entity_id": n.related_entity_id,
            "created_at": n.created_at.isoformat(),
        }
        for n in rows
    ]


@router.post("/{notif_id}/read")
def mark_read(
    notif_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    n = (
        db.query(Notification)
        .filter(Notification.id == notif_id, Notification.user_id == current_user.id)
        .first()
    )
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_read = True
    db.commit()
    return {"id": n.id, "is_read": True}


@router.post("/read-all")
def mark_all_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.query(Notification).filter(
        Notification.user_id == current_user.id, Notification.is_read.is_(False)
    ).update({"is_read": True})
    db.commit()
    return {"message": "All notifications marked read."}


@router.get("/sms-inbox")
def get_simulated_sms_inbox(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    STRICT PRIVACY BOUNDARY:
    Only the elderly recipient account can access the simulated SMS/OTP inbox.
    Neighbours, caregivers, and even family accounts receive 403 Forbidden.
    """
    if current_user.role != "elderly":
        log_audit(
            db,
            actor=current_user,
            action="BLOCKED_SMS_INBOX_ACCESS",
            resource_type="simulated_sms",
            details=f"Role '{current_user.role}' attempted to read elderly SMS/OTP inbox — blocked.",
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="OTP SMS inbox is strictly private and accessible only to the elderly resident account.",
        )

    rows = (
        db.query(SimulatedSMS)
        .filter(SimulatedSMS.recipient_user_id == current_user.id)
        .order_by(SimulatedSMS.created_at.desc())
        .limit(20)
        .all()
    )
    return [
        {
            "id": s.id,
            "task_id": s.task_id,
            "sender_label": s.sender_label,
            "phone_masked": s.phone_masked,
            "body_en": s.body_en,
            "body_hi": s.body_hi,
            "is_read": s.is_read,
            "is_otp": s.is_otp,
            "expires_at": s.expires_at.isoformat() if s.expires_at else None,
            "created_at": s.created_at.isoformat(),
        }
        for s in rows
    ]
