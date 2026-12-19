from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Alert, CheckIn, User
from ..schemas import CheckInCreate, CheckInRespond
from ..security import get_current_user, log_audit, require_roles
from ..seed import get_primary_elderly
from ..services.notification_service import create_notification, emit_ws_safely

router = APIRouter(prefix="/api/checkins", tags=["checkins"])


def _serialize(ci: CheckIn) -> dict:
    return {
        "id": ci.id,
        "elderly_id": ci.elderly_id,
        "label": ci.label,
        "label_hi": ci.label_hi,
        "period": ci.period,
        "scheduled_at": ci.scheduled_at.isoformat(),
        "status": ci.status,
        "completed_at": ci.completed_at.isoformat() if ci.completed_at else None,
        "mood": ci.mood,
        "response_note": ci.response_note,
    }


@router.get("")
def list_checkins(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role == "neighbour":
        raise HTTPException(
            status_code=403,
            detail="Neighbours are not authorised to access private check-in history.",
        )
    elderly = get_primary_elderly(db)
    if not elderly:
        return []
    rows = (
        db.query(CheckIn)
        .filter(CheckIn.elderly_id == elderly.id)
        .order_by(CheckIn.scheduled_at.desc())
        .all()
    )
    return [_serialize(r) for r in rows]


@router.post("", status_code=201)
def create_checkin(
    payload: CheckInCreate,
    current_user: User = Depends(require_roles("family", "admin")),
    db: Session = Depends(get_db),
):
    elderly = get_primary_elderly(db)
    if not elderly:
        raise HTTPException(status_code=404, detail="Elderly profile not found.")
    ci = CheckIn(
        elderly_id=elderly.id,
        label=payload.label,
        label_hi=payload.label_hi or payload.label,
        period=payload.period,
        scheduled_at=payload.scheduled_at,
        status="pending",
    )
    db.add(ci)
    db.commit()
    db.refresh(ci)
    return _serialize(ci)


@router.post("/{checkin_id}/respond")
def respond_to_checkin(
    checkin_id: int,
    payload: CheckInRespond,
    current_user: User = Depends(require_roles("elderly", "family", "admin")),
    db: Session = Depends(get_db),
):
    ci = db.query(CheckIn).filter(CheckIn.id == checkin_id).first()
    if not ci:
        raise HTTPException(status_code=404, detail="Check-in not found.")
    now = datetime.now(timezone.utc)
    ci.status = "completed"
    ci.completed_at = now
    ci.mood = payload.mood
    ci.response_note = payload.response_note

    # Resolve open missed check-in alerts for this item
    open_alerts = (
        db.query(Alert)
        .filter(
            Alert.related_entity_type == "check_in",
            Alert.related_entity_id == ci.id,
            Alert.status != "resolved",
        )
        .all()
    )
    for al in open_alerts:
        al.status = "resolved"
        al.resolved_at = now
        al.resolution_note = "Resolved — elderly user completed check-in."

    family_users = db.query(User).filter(User.role == "family").all()
    for fam in family_users:
        create_notification(
            db,
            user_id=fam.id,
            title="Check-in completed",
            title_hi="चेक-इन पूरा हुआ",
            message=f"{current_user.full_name} completed '{ci.label}' (feeling: {payload.mood}).",
            message_hi=f"{current_user.full_name} ने '{ci.label_hi or ci.label}' पूरा कर लिया है।",
            category="checkin",
            level="information",
            related_entity_type="check_in",
            related_entity_id=ci.id,
        )

    log_audit(
        db,
        actor=current_user,
        action="CHECKIN_COMPLETED",
        resource_type="check_in",
        resource_id=ci.id,
        details=f"Check-in '{ci.label}' marked completed. Mood={payload.mood}",
    )
    db.commit()
    emit_ws_safely({"type": "checkin_updated", "id": ci.id, "status": "completed"})
    return _serialize(ci)


@router.post("/quick-checkin")
def quick_checkin(
    payload: CheckInRespond,
    current_user: User = Depends(require_roles("elderly")),
    db: Session = Depends(get_db),
):
    """Big elderly Check In button — completes the most urgent missed/pending check-in."""
    ci = (
        db.query(CheckIn)
        .filter(
            CheckIn.elderly_id == current_user.id,
            CheckIn.status.in_(["missed", "pending"]),
        )
        .order_by(CheckIn.scheduled_at.asc())
        .first()
    )
    if not ci:
        ci = CheckIn(
            elderly_id=current_user.id,
            label="Instant Check-in",
            label_hi="तुरंत चेक-इन",
            period="wellness",
            scheduled_at=datetime.now(timezone.utc),
            status="pending",
        )
        db.add(ci)
        db.flush()
    return respond_to_checkin(ci.id, payload, current_user, db)
