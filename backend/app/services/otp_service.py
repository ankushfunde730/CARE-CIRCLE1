from datetime import datetime, timedelta, timezone
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Alert, SimulatedSMS, Task, TaskOTP, User
from ..security import generate_otp_code, hash_otp, log_audit, verify_otp_hash
from .notification_service import create_notification, deliver_otp_sms, emit_ws_safely


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _invalidate_previous_otps(db: Session, task_id: int) -> int:
    active_otps = (
        db.query(TaskOTP)
        .filter(
            TaskOTP.task_id == task_id,
            TaskOTP.is_used.is_(False),
            TaskOTP.invalidated.is_(False),
        )
        .all()
    )
    count = 0
    for rec in active_otps:
        rec.invalidated = True
        count += 1
    db.flush()
    return count


def issue_task_otp(
    db: Session,
    task: Task,
    requester: User,
    is_resend: bool = False,
) -> dict:
    """
    Generate a CSPRNG 6-digit OTP, store ONLY HMAC-SHA256 hash,
    invalidate prior OTPs, enforce resend cooldown/limit, and deliver
    to the elderly user's simulated SMS inbox ONLY.
    Never returns the OTP code to the caller.
    """
    now = datetime.now(timezone.utc)

    # Check rate limits on existing latest OTP for this task
    latest_otp = (
        db.query(TaskOTP)
        .filter(TaskOTP.task_id == task.id)
        .order_by(TaskOTP.created_at.desc())
        .first()
    )
    resend_count = 0
    if latest_otp:
        last_sent = _ensure_utc(latest_otp.last_sent_at)
        elapsed = (now - last_sent).total_seconds()
        if is_resend and elapsed < settings.OTP_RESEND_COOLDOWN_SECONDS:
            wait_sec = int(settings.OTP_RESEND_COOLDOWN_SECONDS - elapsed)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Please wait {wait_sec} seconds before requesting another OTP.",
            )
        if latest_otp.resend_count >= settings.OTP_MAX_RESENDS:
            # Notify family that repeated resends occurred
            family_users = db.query(User).filter(User.role == "family").all()
            for fam in family_users:
                create_notification(
                    db,
                    user_id=fam.id,
                    title="OTP resend limit reached",
                    title_hi="ओटीपी दोबारा भेजने की सीमा पूरी हुई",
                    message=f"OTP resend limit reached for task '{task.title}'. Please review manually.",
                    message_hi=f"कार्य '{task.title_hi or task.title}' के लिए ओटीपी सीमा पूरी हो गई है। कृपया जांच करें।",
                    category="verification",
                    level="warning",
                    related_entity_type="task",
                    related_entity_id=task.id,
                )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Maximum OTP resend limit reached for this task. Family has been notified to review.",
            )
        resend_count = latest_otp.resend_count + (1 if is_resend else 0)

    elderly = db.query(User).filter(User.id == task.elderly_id).first()
    if not elderly:
        raise HTTPException(status_code=404, detail="Elderly user not found.")

    # Invalidate previously issued OTPs
    invalidated_count = _invalidate_previous_otps(db, task.id)

    # Mark previous OTP SMS messages for this task as superseded (read note only)
    old_sms = (
        db.query(SimulatedSMS)
        .filter(
            SimulatedSMS.task_id == task.id,
            SimulatedSMS.is_otp.is_(True),
        )
        .all()
    )
    for s in old_sms:
        if "[SUPERSEDED]" not in s.body_en:
            s.body_en = f"[SUPERSEDED] {s.body_en}"
            s.body_hi = f"[पुराना कोड अमान्य] {s.body_hi}"

    # Generate new secure OTP
    otp_code = generate_otp_code(settings.OTP_LENGTH)
    otp_hash, salt = hash_otp(otp_code)
    expires_at = now + timedelta(minutes=settings.OTP_EXPIRY_MINUTES)

    record = TaskOTP(
        task_id=task.id,
        otp_hash=otp_hash,
        salt=salt,
        recipient_user_id=elderly.id,
        requested_by_id=requester.id,
        expires_at=expires_at,
        attempts=0,
        max_attempts=settings.OTP_MAX_ATTEMPTS,
        is_used=False,
        invalidated=False,
        resend_count=resend_count,
        last_sent_at=now,
    )
    db.add(record)

    task.status = "Awaiting Verification"
    task.verification_requested_at = now
    db.flush()

    # Deliver via configured SMS provider (Twilio / MSG91) or Demo Mode simulated inbox.
    # CRITICAL: Do NOT mark the task Awaiting Verification unless delivery succeeds!
    body_en = (
        f"[{'DEMO SMS' if settings.SMS_PROVIDER == 'simulated' else 'CareCircle'}] "
        f"Verification OTP for '{task.title}' (Neighbour: {requester.full_name}): {otp_code}. "
        f"Expires in {settings.OTP_EXPIRY_MINUTES} minutes. Share only if the visit is complete."
    )
    body_hi = (
        f"[{'डेमो एसएमएस' if settings.SMS_PROVIDER == 'simulated' else 'CareCircle'}] "
        f"'{task.title_hi or task.title}' की पुष्टि के लिए आपका ओटीपी कोड: {otp_code} "
        f"(पड़ोसी: {requester.full_name})। यह {settings.OTP_EXPIRY_MINUTES} मिनट में समाप्त होगा। "
        f"काम पूरा होने पर ही यह कोड उपयोग करें।"
    )
    delivered, channel, demo_mode, sms_err = deliver_otp_sms(
        db,
        recipient=elderly,
        otp_code=otp_code,
        body_en=body_en,
        body_hi=body_hi,
        task_id=task.id,
        expires_at=expires_at,
    )
    if not delivered:
        db.rollback()
        log_audit(
            db,
            actor=requester,
            action="OTP_SMS_DELIVERY_FAILED",
            resource_type="task",
            resource_id=task.id,
            details=f"Provider={channel}. Error={sms_err}. Task NOT marked pending verification.",
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Could not deliver verification OTP SMS: {sms_err} Task was NOT marked completed.",
        )

    create_notification(
        db,
        user_id=elderly.id,
        title="Please confirm a completed visit",
        title_hi="कृपया पूरे हुए काम की पुष्टि करें",
        message=f"{requester.full_name} says '{task.title}' is complete. Check your OTP inbox to confirm.",
        message_hi=f"{requester.full_name} ने '{task.title_hi or task.title}' पूरा होने की पुष्टि माँगी है। कृपया अपना ओटीपी इनबॉक्स देखें।",
        category="verification",
        level="reminder",
        related_entity_type="task",
        related_entity_id=task.id,
    )

    family_users = db.query(User).filter(User.role == "family").all()
    for fam in family_users:
        create_notification(
            db,
            user_id=fam.id,
            title="Verification OTP sent to Mr Rajesh",
            title_hi="पुष्टि ओटीपी भेजा गया",
            message=f"{requester.full_name} requested completion verification for '{task.title}'. Awaiting elderly OTP confirmation.",
            message_hi=f"{requester.full_name} ने '{task.title_hi or task.title}' की पुष्टि माँगी है। बुजुर्ग की ओटीपी पुष्टि का इंतजार है।",
            category="verification",
            level="information",
            related_entity_type="task",
            related_entity_id=task.id,
        )

    log_audit(
        db,
        actor=requester,
        action="OTP_ISSUED" if not is_resend else "OTP_RESENT",
        resource_type="task",
        resource_id=task.id,
        details=f"OTP issued to elderly user ID {elderly.id}; invalidated {invalidated_count} prior OTP(s). Expiry: {settings.OTP_EXPIRY_MINUTES}m. Hash stored only.",
    )
    db.commit()

    emit_ws_safely({"type": "task_updated", "task_id": task.id, "status": task.status})

    # CRITICAL: Never expose otp_code in the return value!
    resend_available_at = now + timedelta(seconds=settings.OTP_RESEND_COOLDOWN_SECONDS)
    return {
        "task_id": task.id,
        "status": task.status,
        "status_label": "Pending Patient Verification",
        "expires_at": expires_at.isoformat(),
        "expires_in_minutes": settings.OTP_EXPIRY_MINUTES,
        "max_attempts": settings.OTP_MAX_ATTEMPTS,
        "resend_cooldown_seconds": settings.OTP_RESEND_COOLDOWN_SECONDS,
        "resend_available_at": resend_available_at.isoformat(),
        "delivery_channel": channel,
        "demo_mode": demo_mode,
        "sms_confirmed": not demo_mode,
        "message": (
            "OTP sent successfully. Waiting for resident verification."
            if not demo_mode
            else "OTP sent successfully. Waiting for resident verification. (Demo Mode: delivered to the resident's private Demo SMS Inbox — not sent via real cellular SMS.)"
        ),
    }


def verify_task_otp(
    db: Session,
    task: Task,
    otp_code: str,
    verifier: User,
) -> dict:
    """Validate OTP for the assigned elderly resident OR the assigned Neighbour entering the OTP shared by the resident."""
    now = datetime.now(timezone.utc)

    if task.status == "Verified Completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This task is already verified and completed (duplicate replay blocked).",
        )

    if task.status not in ("Awaiting Verification", "Verification Failed"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Task is currently '{task.status}' and not awaiting OTP verification.",
        )

    otp_rec = (
        db.query(TaskOTP)
        .filter(
            TaskOTP.task_id == task.id,
            TaskOTP.recipient_user_id == task.elderly_id,
            TaskOTP.invalidated.is_(False),
            TaskOTP.is_used.is_(False),
        )
        .order_by(TaskOTP.created_at.desc())
        .first()
    )

    if not otp_rec:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active OTP found for this task. Please request a new OTP.",
        )

    if _ensure_utc(otp_rec.expires_at) < now:
        otp_rec.invalidated = True
        task.status = "Verification Failed"
        alert = Alert(
            elderly_id=task.elderly_id,
            level="warning",
            category="expired_otp",
            title=f"Verification OTP expired: {task.title}",
            title_hi=f"ओटीपी समाप्त हुआ: {task.title_hi or task.title}",
            message=f"The OTP for '{task.title}' expired before confirmation. Please resend or review.",
            message_hi=f"'{task.title_hi or task.title}' के लिए ओटीपी समय सीमा समाप्त हो गई है। कृपया दोबारा भेजें या जांच करें।",
            reason="OTP exceeded configured expiry time without valid entry.",
            related_entity_type="task",
            related_entity_id=task.id,
        )
        db.add(alert)
        log_audit(
            db,
            actor=verifier,
            action="OTP_EXPIRED",
            resource_type="task",
            resource_id=task.id,
            details="OTP verification attempted after expiry.",
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This OTP has expired. Please ask for a new verification code.",
        )

    if otp_rec.attempts >= otp_rec.max_attempts:
        otp_rec.invalidated = True
        task.status = "Verification Failed"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maximum incorrect attempts reached. This OTP is locked; family has been notified.",
        )

    # Constant-time HMAC comparison
    if not verify_otp_hash(otp_code, otp_rec.salt, otp_rec.otp_hash):
        otp_rec.attempts += 1
        remaining = max(0, otp_rec.max_attempts - otp_rec.attempts)
        if remaining == 0:
            otp_rec.invalidated = True
            task.status = "Verification Failed"
            alert = Alert(
                elderly_id=task.elderly_id,
                level="warning",
                category="verification_failed",
                title=f"OTP attempts exceeded: {task.title}",
                title_hi=f"गलत ओटीपी सीमा पार: {task.title_hi or task.title}",
                message=f"Too many incorrect OTP entries for '{task.title}'. Family review required.",
                message_hi=f"'{task.title_hi or task.title}' के लिए कई बार गलत ओटीपी डाला गया। परिवार की समीक्षा आवश्यक है।",
                reason="Maximum incorrect OTP attempts reached.",
                related_entity_type="task",
                related_entity_id=task.id,
            )
            db.add(alert)
            family_users = db.query(User).filter(User.role == "family").all()
            for fam in family_users:
                create_notification(
                    db,
                    user_id=fam.id,
                    title="Task verification failed — review needed",
                    title_hi="कार्य पुष्टि विफल — जांच आवश्यक",
                    message=f"Multiple wrong OTP attempts occurred for '{task.title}'.",
                    message_hi=f"'{task.title_hi or task.title}' के लिए कई बार गलत ओटीपी डाला गया।",
                    category="verification",
                    level="warning",
                    related_entity_type="task",
                    related_entity_id=task.id,
                )
        log_audit(
            db,
            actor=verifier,
            action="OTP_INVALID_ATTEMPT",
            resource_type="task",
            resource_id=task.id,
            details=f"Invalid OTP attempt {otp_rec.attempts}/{otp_rec.max_attempts}.",
        )
        db.commit()
        if remaining == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Incorrect OTP. Maximum attempts reached and the code is now locked. Family has been notified.",
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Incorrect OTP. {remaining} attempt(s) remaining.",
        )

    # Success!
    otp_rec.is_used = True
    otp_rec.verified_at = now
    task.status = "Verified Completed"
    task.completed_at = now
    task.verification_method = "otp_verified"
    task.verified_by_id = verifier.id

    # Mark open alerts related to this task resolved
    open_alerts = (
        db.query(Alert)
        .filter(
            Alert.related_entity_type == "task",
            Alert.related_entity_id == task.id,
            Alert.status.in_(["open", "acknowledged", "in_followup"]),
        )
        .all()
    )
    for al in open_alerts:
        al.status = "resolved"
        al.resolved_at = now
        al.resolution_note = "Resolved by elderly OTP verification."

    elderly = db.query(User).filter(User.id == task.elderly_id).first()
    elderly_name = elderly.full_name if elderly else "Resident"
    assignee = db.query(User).filter(User.id == task.assigned_to_id).first()
    assignee_name = assignee.full_name if assignee else "Neighbour"
    via_note = (
        f"entered by {verifier.full_name} (OTP shared by {elderly_name})"
        if verifier.id != task.elderly_id
        else f"verified by {elderly_name}"
    )

    family_users = db.query(User).filter(User.role == "family").all()
    for fam in family_users:
        create_notification(
            db,
            user_id=fam.id,
            title="Verified completion confirmed",
            title_hi="कार्य की सुरक्षित पुष्टि हो गई",
            message=f"'{task.title}' (by {assignee_name}) was verified via OTP ({via_note}).",
            message_hi=f"'{task.title_hi or task.title}' ({assignee_name}) की पुष्टि ओटीपी द्वारा हो गई।",
            category="verification",
            level="information",
            related_entity_type="task",
            related_entity_id=task.id,
        )

    if assignee:
        create_notification(
            db,
            user_id=assignee.id,
            title="Task verified completed",
            title_hi="कार्य सत्यापित होकर पूरा हुआ",
            message=f"Thank you! '{task.title}' was verified and completed via OTP.",
            message_hi=f"धन्यवाद! '{task.title_hi or task.title}' ओटीपी से सत्यापित होकर पूरा हो गया है।",
            category="verification",
            level="information",
            related_entity_type="task",
            related_entity_id=task.id,
        )

    log_audit(
        db,
        actor=verifier,
        action="TASK_OTP_VERIFIED",
        resource_type="task",
        resource_id=task.id,
        details=f"OTP verified ({via_note}); requested by user ID {otp_rec.requested_by_id}.",
    )
    db.commit()

    emit_ws_safely({"type": "task_updated", "task_id": task.id, "status": task.status})

    return {
        "task_id": task.id,
        "status": task.status,
        "status_label": "Verified & Completed",
        "verification_method": "otp_verified",
        "verified_at": now.isoformat(),
        "neighbour_id": task.assigned_to_id,
        "resident_id": task.elderly_id,
        "message": "Verified & Completed! Thank you for confirming the visit.",
    }
