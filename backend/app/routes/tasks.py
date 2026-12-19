from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import Alert, Task, TaskOTP, User
from ..schemas import (
    AlternativeVerifyRequest,
    OTPVerifyRequest,
    TaskCreate,
    TaskRejectRequest,
)
from ..security import get_current_user, log_audit, require_roles
from ..seed import get_primary_elderly
from ..services.notification_service import create_notification, emit_ws_safely
from ..services.otp_service import issue_task_otp, verify_task_otp

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


def _serialize_task(db: Session, t: Task, viewer: User) -> dict:
    latest_otp = (
        db.query(TaskOTP)
        .filter(TaskOTP.task_id == t.id)
        .order_by(TaskOTP.created_at.desc())
        .first()
    )
    otp_meta = None
    if latest_otp:
        now = datetime.now(timezone.utc)
        exp = latest_otp.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        last_sent = latest_otp.last_sent_at
        if last_sent and last_sent.tzinfo is None:
            last_sent = last_sent.replace(tzinfo=timezone.utc)
        elapsed = (now - last_sent).total_seconds() if last_sent else settings.OTP_RESEND_COOLDOWN_SECONDS
        cooldown_remaining = max(0, int(settings.OTP_RESEND_COOLDOWN_SECONDS - elapsed))
        otp_meta = {
            "expires_at": exp.isoformat(),
            "is_expired": exp < now,
            "is_used": latest_otp.is_used,
            "invalidated": latest_otp.invalidated,
            "attempts": latest_otp.attempts,
            "max_attempts": latest_otp.max_attempts,
            "resend_count": latest_otp.resend_count,
            "resend_cooldown_remaining": cooldown_remaining,
            # NEVER include otp_hash, salt, or raw OTP code!
        }

    return {
        "id": t.id,
        "title": t.title,
        "title_hi": t.title_hi or t.title,
        "description": t.description,
        "description_hi": t.description_hi or t.description,
        "category": t.category,
        "elderly_id": t.elderly_id,
        "elderly_name": t.elderly.full_name if t.elderly else "Resident",
        "created_by_id": t.created_by_id,
        "assigned_to_id": t.assigned_to_id,
        "assigned_to_name": t.assigned_to.full_name if t.assigned_to else "",
        "assigned_to_role": t.assigned_to.role if t.assigned_to else "",
        "scheduled_at": t.scheduled_at.isoformat(),
        "due_at": t.due_at.isoformat(),
        "status": t.status,
        "care_instructions": t.care_instructions,
        "care_instructions_hi": t.care_instructions_hi or t.care_instructions,
        "requires_otp": t.requires_otp,
        "accepted_at": t.accepted_at.isoformat() if t.accepted_at else None,
        "started_at": t.started_at.isoformat() if t.started_at else None,
        "verification_requested_at": (
            t.verification_requested_at.isoformat() if t.verification_requested_at else None
        ),
        "completed_at": t.completed_at.isoformat() if t.completed_at else None,
        "verification_method": t.verification_method,
        "verified_by_name": t.verified_by.full_name if t.verified_by else None,
        "alternative_reason": t.alternative_reason if viewer.role in ("family", "admin", "elderly") else "",
        "rejection_reason": t.rejection_reason,
        "otp_status": otp_meta,
    }


@router.get("")
def list_tasks(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Task)
    if current_user.role in ("neighbour", "caregiver"):
        q = q.filter(Task.assigned_to_id == current_user.id)
    elif current_user.role == "elderly":
        q = q.filter(Task.elderly_id == current_user.id)
    elif current_user.role == "doctor":
        # Doctors only see doctor-prep tasks unless family shares more
        q = q.filter(Task.category.in_(["doctor_prep", "medication"]))
    tasks = q.order_by(Task.scheduled_at.desc()).all()
    return [_serialize_task(db, t, current_user) for t in tasks]


@router.post("", status_code=201)
def create_task(
    payload: TaskCreate,
    current_user: User = Depends(require_roles("family", "admin")),
    db: Session = Depends(get_db),
):
    elderly = get_primary_elderly(db)
    assignee = db.query(User).filter(User.id == payload.assigned_to_id).first()
    if not elderly or not assignee:
        raise HTTPException(status_code=404, detail="Elderly profile or assignee not found.")

    # Duplicate prevention check (same title + assignee + calendar day)
    sched_date = payload.scheduled_at.date()
    existing_tasks = (
        db.query(Task)
        .filter(
            Task.elderly_id == elderly.id,
            Task.assigned_to_id == assignee.id,
            Task.status.notin_(["Cancelled", "Verified Completed"]),
        )
        .all()
    )
    for ex in existing_tasks:
        if ex.title.strip().lower() == payload.title.strip().lower() and ex.scheduled_at.date() == sched_date:
            raise HTTPException(
                status_code=409,
                detail=f"Duplicate task prevented: '{payload.title}' is already assigned to {assignee.full_name} on {sched_date}.",
            )

    task = Task(
        title=payload.title.strip(),
        title_hi=payload.title_hi.strip() or payload.title.strip(),
        description=payload.description.strip(),
        description_hi=payload.description_hi.strip() or payload.description.strip(),
        category=payload.category,
        elderly_id=elderly.id,
        created_by_id=current_user.id,
        assigned_to_id=assignee.id,
        scheduled_at=payload.scheduled_at,
        due_at=payload.due_at,
        status="Pending",
        care_instructions=payload.care_instructions.strip(),
        care_instructions_hi=payload.care_instructions_hi.strip() or payload.care_instructions.strip(),
        requires_otp=True,  # Enforce OTP verification policy
    )
    db.add(task)
    db.flush()

    create_notification(
        db,
        user_id=assignee.id,
        title="New responsibility assigned",
        title_hi="नया कार्य सौंपा गया",
        message=f"You have been assigned '{task.title}'. Please accept when ready.",
        message_hi=f"आपको '{task.title_hi}' सौंपा गया है। कृपया स्वीकार करें।",
        category="task",
        level="information",
        related_entity_type="task",
        related_entity_id=task.id,
    )
    create_notification(
        db,
        user_id=elderly.id,
        title="New scheduled visit/task",
        title_hi="नई मुलाकात / कार्य तय हुआ",
        message=f"{current_user.full_name} scheduled '{task.title}' with {assignee.full_name}.",
        message_hi=f"{current_user.full_name} ने {assignee.full_name} के साथ '{task.title_hi}' तय किया है।",
        category="task",
        level="information",
        related_entity_type="task",
        related_entity_id=task.id,
    )

    log_audit(
        db,
        actor=current_user,
        action="TASK_CREATED",
        resource_type="task",
        resource_id=task.id,
        details=f"Assigned '{task.title}' to {assignee.full_name} ({assignee.role}). OTP verification enforced.",
    )
    db.commit()
    db.refresh(task)
    emit_ws_safely({"type": "task_updated", "task_id": task.id, "status": task.status})
    return _serialize_task(db, task, current_user)


def _get_task_or_404(db: Session, task_id: int) -> Task:
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    return task


@router.post("/{task_id}/accept")
def accept_task(
    task_id: int,
    current_user: User = Depends(require_roles("neighbour", "caregiver", "family", "admin")),
    db: Session = Depends(get_db),
):
    task = _get_task_or_404(db, task_id)
    if current_user.role in ("neighbour", "caregiver") and task.assigned_to_id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only accept your own assigned tasks.")
    if task.status not in ("Pending", "Overdue"):
        raise HTTPException(status_code=400, detail=f"Cannot accept task in '{task.status}' status.")
    task.status = "Accepted"
    task.accepted_at = datetime.now(timezone.utc)
    log_audit(db, actor=current_user, action="TASK_ACCEPTED", resource_type="task", resource_id=task.id)
    db.commit()
    emit_ws_safely({"type": "task_updated", "task_id": task.id, "status": task.status})
    return _serialize_task(db, task, current_user)


@router.post("/{task_id}/reject")
def reject_task(
    task_id: int,
    payload: TaskRejectRequest,
    current_user: User = Depends(require_roles("neighbour", "caregiver")),
    db: Session = Depends(get_db),
):
    task = _get_task_or_404(db, task_id)
    if task.assigned_to_id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only reject your own assigned tasks.")
    task.status = "Cancelled"
    task.rejection_reason = payload.reason
    family_users = db.query(User).filter(User.role == "family").all()
    for fam in family_users:
        create_notification(
            db,
            user_id=fam.id,
            title=f"Task declined by {current_user.full_name}",
            title_hi=f"{current_user.full_name} ने कार्य अस्वीकार किया",
            message=f"'{task.title}' was declined: {payload.reason}",
            message_hi=f"'{task.title_hi or task.title}' अस्वीकार किया गया: {payload.reason}",
            category="task",
            level="warning",
            related_entity_type="task",
            related_entity_id=task.id,
        )
    log_audit(db, actor=current_user, action="TASK_REJECTED", resource_type="task", resource_id=task.id, details=payload.reason)
    db.commit()
    return _serialize_task(db, task, current_user)


@router.post("/{task_id}/start")
def start_task(
    task_id: int,
    current_user: User = Depends(require_roles("neighbour", "caregiver", "family", "admin")),
    db: Session = Depends(get_db),
):
    task = _get_task_or_404(db, task_id)
    if current_user.role in ("neighbour", "caregiver") and task.assigned_to_id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only start your own assigned tasks.")
    if task.status not in ("Accepted", "Pending", "Overdue"):
        raise HTTPException(status_code=400, detail=f"Cannot start task in '{task.status}' status.")
    task.status = "In Progress"
    task.started_at = datetime.now(timezone.utc)
    log_audit(db, actor=current_user, action="TASK_STARTED", resource_type="task", resource_id=task.id)
    db.commit()
    emit_ws_safely({"type": "task_updated", "task_id": task.id, "status": task.status})
    return _serialize_task(db, task, current_user)


@router.post("/{task_id}/request-verification")
def request_verification(
    task_id: int,
    current_user: User = Depends(require_roles("neighbour", "caregiver", "family", "admin")),
    db: Session = Depends(get_db),
):
    """
    CRITICAL SECURITY DESIGN:
    This NEVER marks a task Verified Completed!
    It generates a hashed time-limited OTP sent ONLY to the elderly person's SMS inbox.
    """
    task = _get_task_or_404(db, task_id)
    if current_user.role in ("neighbour", "caregiver") and task.assigned_to_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorised to request verification for this task.")
    if task.status == "Verified Completed":
        raise HTTPException(status_code=409, detail="Task is already verified completed.")
    if task.status == "Cancelled":
        raise HTTPException(status_code=400, detail="Cancelled tasks cannot be verified.")

    return issue_task_otp(db, task, current_user, is_resend=False)


@router.post("/{task_id}/resend-otp")
def resend_otp(
    task_id: int,
    current_user: User = Depends(require_roles("neighbour", "caregiver", "elderly", "family", "admin")),
    db: Session = Depends(get_db),
):
    task = _get_task_or_404(db, task_id)
    if current_user.role in ("neighbour", "caregiver") and task.assigned_to_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorised for this task.")
    if task.status == "Verified Completed":
        raise HTTPException(status_code=409, detail="Task is already verified completed.")
    return issue_task_otp(db, task, current_user, is_resend=True)


@router.post("/{task_id}/verify-otp")
def verify_otp_endpoint(
    task_id: int,
    payload: OTPVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Allows the assigned elderly resident OR the assigned Neighbour (entering the OTP shared by the resident) to verify completion."""
    task = _get_task_or_404(db, task_id)
    is_assigned_elderly = current_user.role == "elderly" and task.elderly_id == current_user.id
    is_assigned_neighbour = (
        current_user.role in ("neighbour", "caregiver")
        and task.assigned_to_id == current_user.id
    )
    if not (is_assigned_elderly or is_assigned_neighbour):
        log_audit(
            db,
            actor=current_user,
            action="UNAUTHORIZED_OTP_VERIFY_ATTEMPT",
            resource_type="task",
            resource_id=task_id,
            details=f"Blocked role '{current_user.role}' (user ID {current_user.id}) from OTP verification.",
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the assigned elderly resident or the assigned Neighbour (with the resident's OTP) can verify this task.",
        )
    return verify_task_otp(db, task, payload.otp_code, current_user)


@router.post("/{task_id}/alternative-verify")
def alternative_verify(
    task_id: int,
    payload: AlternativeVerifyRequest,
    current_user: User = Depends(require_roles("family", "admin")),
    db: Session = Depends(get_db),
):
    """
    Audited family fallback when elderly person cannot enter OTP.
    Requires explicit reason and records full audit trail. Never available to neighbours/caregivers!
    """
    task = _get_task_or_404(db, task_id)
    if task.status == "Verified Completed":
        raise HTTPException(status_code=409, detail="Task already verified completed.")
    if task.status not in ("Awaiting Verification", "Verification Failed", "Overdue"):
        raise HTTPException(
            status_code=400,
            detail="Alternative verification is only allowed after verification request or failure.",
        )

    now = datetime.now(timezone.utc)
    task.status = "Verified Completed"
    task.completed_at = now
    task.verification_method = "family_audited_override"
    task.verified_by_id = current_user.id
    task.alternative_reason = f"[{payload.verification_method}] {payload.reason}"

    # Invalidate remaining active OTPs
    for rec in (
        db.query(TaskOTP)
        .filter(TaskOTP.task_id == task.id, TaskOTP.invalidated.is_(False))
        .all()
    ):
        rec.invalidated = True

    open_alerts = (
        db.query(Alert)
        .filter(
            Alert.related_entity_type == "task",
            Alert.related_entity_id == task.id,
            Alert.status != "resolved",
        )
        .all()
    )
    for al in open_alerts:
        al.status = "resolved"
        al.resolved_at = now
        al.resolution_note = f"Audited family review by {current_user.full_name}: {payload.reason}"

    log_audit(
        db,
        actor=current_user,
        action="TASK_AUDITED_ALTERNATIVE_VERIFY",
        resource_type="task",
        resource_id=task.id,
        details=f"Method={payload.verification_method}. Reason={payload.reason}",
    )
    db.commit()
    emit_ws_safely({"type": "task_updated", "task_id": task.id, "status": task.status})
    return _serialize_task(db, task, current_user)


@router.post("/{task_id}/complete")
def blocked_direct_complete(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Explicit guard ensuring no direct unverified completion bypass exists."""
    log_audit(
        db,
        actor=current_user,
        action="BLOCKED_DIRECT_COMPLETE_BYPASS",
        resource_type="task",
        resource_id=task_id,
        details="Direct completion endpoint is permanently disabled. Use OTP verification workflow.",
    )
    db.commit()
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Direct completion is disabled for safety. Use 'Mark as Done' to trigger elderly resident OTP verification.",
    )


@router.post("/{task_id}/cancel")
def cancel_task(
    task_id: int,
    current_user: User = Depends(require_roles("family", "admin")),
    db: Session = Depends(get_db),
):
    task = _get_task_or_404(db, task_id)
    if task.status == "Verified Completed":
        raise HTTPException(status_code=400, detail="Verified completed tasks cannot be cancelled.")
    task.status = "Cancelled"
    log_audit(db, actor=current_user, action="TASK_CANCELLED", resource_type="task", resource_id=task.id)
    db.commit()
    return _serialize_task(db, task, current_user)
