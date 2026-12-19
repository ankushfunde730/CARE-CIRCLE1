from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Alert, ElderlyProfile, EmergencyEvent, User
from ..schemas import EmergencyTriggerRequest
from ..security import get_current_user, log_audit, require_roles
from ..seed import get_primary_elderly
from ..services.hospital_service import get_nearby_hospitals
from ..services.notification_service import create_notification

router = APIRouter(prefix="/api/emergency", tags=["emergency"])


@router.get("/contacts")
def get_emergency_contacts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role == "neighbour":
        raise HTTPException(
            status_code=403,
            detail="Neighbours are not authorised to view private emergency contact records.",
        )
    elderly = get_primary_elderly(db)
    if not elderly:
        raise HTTPException(status_code=404, detail="Elderly profile not found.")
    profile = db.query(ElderlyProfile).filter(ElderlyProfile.user_id == elderly.id).first()
    doctor = (
        db.query(User).filter(User.id == profile.family_doctor_id).first()
        if profile and profile.family_doctor_id
        else None
    )
    return {
        "ambulance_number": "108",
        "elderly_name": profile.display_name if profile else elderly.full_name,
        "city": profile.city if profile else "Nagpur",
        "address": profile.address if profile else "Nagpur, Maharashtra",
        "primary_contact_name": profile.primary_contact_name if profile else "",
        "primary_contact_phone": profile.primary_contact_phone if profile else "",
        "secondary_contact_name": profile.secondary_contact_name if profile else "",
        "secondary_contact_phone": profile.secondary_contact_phone if profile else "",
        "preferred_hospital": profile.preferred_hospital if profile else "",
        "emergency_priority": profile.emergency_priority if profile else "",
        "medical_notes": (
            profile.medical_notes
            if current_user.role in ("elderly", "family", "doctor", "admin")
            else "Restricted to family and doctor"
        ),
        "family_doctor": (
            {
                "id": doctor.id,
                "full_name": doctor.full_name,
                "phone": doctor.phone,
                "specialization": doctor.specialization,
            }
            if doctor
            else None
        ),
    }


@router.get("/hospitals")
def nearby_hospitals(
    city: str = Query("Nagpur"),
    lat: float | None = Query(None),
    lng: float | None = Query(None),
    _current_user: User = Depends(get_current_user),
):
    return get_nearby_hospitals(city=city, lat=lat, lng=lng)


@router.get("/events")
def list_emergency_events(
    limit: int = 40,
    _current_user: User = Depends(require_roles("elderly", "family", "doctor", "admin")),
    db: Session = Depends(get_db),
):
    """Returns recorded emergency call requests (honestly distinguishing dialer-initiated vs completed)."""
    rows = (
        db.query(EmergencyEvent)
        .order_by(EmergencyEvent.created_at.desc())
        .limit(min(limit, 100))
        .all()
    )
    users_by_id = {u.id: u.full_name for u in db.query(User).all()}
    return [
        {
            "id": e.id,
            "action_type": e.action_type,
            "triggered_by_name": users_by_id.get(e.triggered_by_id, "Unknown"),
            "target_name": e.target_name,
            "target_phone": e.target_phone,
            "confirmed": e.confirmed,
            "call_status": "dialer_requested_not_completed",
            "notes": e.notes,
            "created_at": e.created_at.isoformat(),
        }
        for e in rows
    ]


@router.post("/trigger")
def trigger_emergency_action(
    payload: EmergencyTriggerRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    elderly = get_primary_elderly(db)
    if not elderly:
        raise HTTPException(status_code=404, detail="Elderly profile not found.")
    note_text = payload.notes.strip()
    honest_note = (
        f"{note_text} | " if note_text else ""
    ) + "Device calling interface requested — app cannot confirm whether the call connected or completed."
    event = EmergencyEvent(
        elderly_id=elderly.id,
        triggered_by_id=current_user.id,
        action_type=payload.action_type,
        target_name=payload.target_name,
        target_phone=payload.target_phone,
        confirmed=payload.confirmed,
        notes=honest_note,
    )
    db.add(event)
    db.flush()

    if payload.action_type in ("ambulance_108", "sos_alert"):
        al = Alert(
            elderly_id=elderly.id,
            level="emergency",
            category="emergency_request",
            title=f"Emergency Request Logged: {payload.target_name or payload.action_type}",
            title_hi="आपातकालीन सहायता अनुरोध दर्ज हुआ",
            message=(
                f"{current_user.full_name} confirmed emergency request ({payload.action_type} — {payload.target_name or '108'}). "
                "The calling interface was opened on the device; call completion is NOT automatically confirmed. Please contact immediately."
            ),
            message_hi=(
                f"{current_user.full_name} ने आपातकालीन सहायता ({payload.action_type}) की पुष्टि की है। "
                "डिवाइस पर कॉल स्क्रीन खोली गई है; कॉल लग गई या पूरी हुई इसकी पुष्टि ऐप नहीं कर सकता। कृपया तुरंत संपर्क करें।"
            ),
            reason="Explicit user-confirmed emergency request.",
            related_entity_type="emergency_event",
            related_entity_id=event.id,
        )
        db.add(al)
        db.flush()
        family_users = db.query(User).filter(User.role == "family").all()
        for fam in family_users:
            create_notification(
                db,
                user_id=fam.id,
                title="EMERGENCY HELP REQUESTED",
                title_hi="आपातकालीन सहायता अनुरोध",
                message=f"{current_user.full_name} confirmed {payload.action_type}. Calling screen requested (connection not confirmed) — reach out immediately!",
                message_hi=f"{current_user.full_name} ने आपातकालीन सहायता की पुष्टि की है। कृपया तुरंत संपर्क करें!",
                category="emergency",
                level="emergency",
                related_entity_type="alert",
                related_entity_id=al.id,
            )

    log_audit(
        db,
        actor=current_user,
        action="EMERGENCY_ACTION_LOGGED",
        resource_type="emergency_event",
        resource_id=event.id,
        details=f"Type={payload.action_type}, target={payload.target_name}, phone={payload.target_phone}, status=dialer_requested_not_completed",
    )
    db.commit()
    return {
        "id": event.id,
        "action_type": event.action_type,
        "call_status": "dialer_requested_not_completed",
        "message": (
            "Emergency request recorded and authorised family notified where connectivity is available. "
            "Opening the calling interface initiates a dial request and does NOT confirm the call has connected."
        ),
    }
