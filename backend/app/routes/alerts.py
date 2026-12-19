from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Alert, User
from ..schemas import AlertAcknowledge, AlertFollowUpAssign
from ..security import get_current_user, log_audit, require_roles
from ..services.notification_service import create_notification

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


def _serialize(a: Alert) -> dict:
    return {
        "id": a.id,
        "elderly_id": a.elderly_id,
        "level": a.level,
        "category": a.category,
        "title": a.title,
        "title_hi": a.title_hi or a.title,
        "message": a.message,
        "message_hi": a.message_hi or a.message,
        "reason": a.reason,
        "status": a.status,
        "assigned_followup_id": a.assigned_followup_id,
        "assigned_followup_name": a.assigned_followup.full_name if a.assigned_followup else None,
        "related_entity_type": a.related_entity_type,
        "related_entity_id": a.related_entity_id,
        "resolution_note": a.resolution_note,
        "resolved_at": a.resolved_at.isoformat() if a.resolved_at else None,
        "created_at": a.created_at.isoformat(),
    }


@router.get("")
def list_alerts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role == "neighbour":
        return []
    rows = db.query(Alert).order_by(Alert.created_at.desc()).all()
    return [_serialize(r) for r in rows]


@router.post("/{alert_id}/acknowledge")
def acknowledge_alert(
    alert_id: int,
    payload: AlertAcknowledge,
    current_user: User = Depends(require_roles("family", "admin", "elderly")),
    db: Session = Depends(get_db),
):
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found.")
    alert.status = "acknowledged"
    if payload.resolution_note:
        alert.resolution_note = payload.resolution_note
    log_audit(db, actor=current_user, action="ALERT_ACKNOWLEDGED", resource_type="alert", resource_id=alert.id)
    db.commit()
    return _serialize(alert)


@router.post("/{alert_id}/assign-followup")
def assign_followup(
    alert_id: int,
    payload: AlertFollowUpAssign,
    current_user: User = Depends(require_roles("family", "admin")),
    db: Session = Depends(get_db),
):
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    member = db.query(User).filter(User.id == payload.assigned_followup_id).first()
    if not alert or not member:
        raise HTTPException(status_code=404, detail="Alert or member not found.")
    alert.status = "in_followup"
    alert.assigned_followup_id = member.id
    if payload.note:
        alert.resolution_note = payload.note
    create_notification(
        db,
        user_id=member.id,
        title=f"Follow-up requested: {alert.title}",
        title_hi=f"फॉलो-अप अनुरोध: {alert.title_hi or alert.title}",
        message=payload.note or alert.message,
        message_hi=payload.note or alert.message_hi,
        category="followup",
        level=alert.level,
        related_entity_type="alert",
        related_entity_id=alert.id,
    )
    log_audit(
        db,
        actor=current_user,
        action="ALERT_FOLLOWUP_ASSIGNED",
        resource_type="alert",
        resource_id=alert.id,
        details=f"Assigned follow-up to {member.full_name}.",
    )
    db.commit()
    return _serialize(alert)


@router.post("/{alert_id}/resolve")
def resolve_alert(
    alert_id: int,
    payload: AlertAcknowledge,
    current_user: User = Depends(require_roles("family", "admin")),
    db: Session = Depends(get_db),
):
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found.")
    alert.status = "resolved"
    alert.resolved_at = datetime.now(timezone.utc)
    alert.resolution_note = payload.resolution_note or "Resolved after family review."
    log_audit(
        db,
        actor=current_user,
        action="ALERT_RESOLVED",
        resource_type="alert",
        resource_id=alert.id,
        details=alert.resolution_note,
    )
    db.commit()
    return _serialize(alert)
