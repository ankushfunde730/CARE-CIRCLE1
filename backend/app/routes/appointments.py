from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Appointment, User
from ..schemas import AppointmentCreate, AppointmentStatusUpdate
from ..security import get_current_user, log_audit, require_roles
from ..services.appointment_service import (
    DEMO_TIME_SLOTS,
    book_appointment_checked,
    check_doctor_slot_conflict,
    get_doctor_day_availability,
    normalize_time_str,
)

router = APIRouter(prefix="/api/appointments", tags=["appointments"])


def _serialize(a: Appointment) -> dict:
    return {
        "id": a.id,
        "elderly_id": a.elderly_id,
        "elderly_name": a.elderly.full_name if a.elderly else "Resident",
        "doctor_id": a.doctor_id,
        "doctor_name": a.doctor.full_name if a.doctor else "Doctor",
        "doctor_phone": a.doctor.phone if a.doctor else "",
        "doctor_specialization": a.doctor.specialization if a.doctor else "",
        "booked_by_name": a.booked_by.full_name if a.booked_by else "",
        "scheduled_date": a.scheduled_date,
        "scheduled_time": a.scheduled_time,
        "reason": a.reason,
        "status": a.status,
        "doctor_notes": a.doctor_notes,
        "created_at": a.created_at.isoformat(),
    }


@router.get("/doctors")
def list_doctors(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    docs = db.query(User).filter(User.role == "doctor").all()
    return [
        {
            "id": d.id,
            "full_name": d.full_name,
            "phone": d.phone,
            "specialization": d.specialization,
            "availability": d.availability,
        }
        for d in docs
    ]


@router.get("/availability")
def get_available_slots(
    doctor_id: int,
    date: str | None = None,
    time: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_date = date or (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%d")
    day_info = get_doctor_day_availability(db, doctor_id, target_date, viewer=current_user)
    if not day_info["found"]:
        raise HTTPException(status_code=404, detail="Doctor not found.")
    result = {
        "doctor_id": doctor_id,
        "doctor_name": day_info["doctor_name"],
        "date": target_date,
        "slots": day_info["slots"],
        "available_times": day_info["available_times"],
        "booked_times": day_info["booked_times"],
    }
    if time:
        result["requested_slot"] = check_doctor_slot_conflict(
            db,
            doctor_id,
            target_date,
            time,
            viewer=current_user,
            language=current_user.preferred_language or "en",
        )
    return result


@router.get("/check-conflict")
def check_appointment_conflict(
    doctor_id: int = Query(...),
    date: str = Query(...),
    time: str = Query(...),
    exclude_appointment_id: int | None = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Explicitly checks whether the doctor is free or has another appointment at date+time."""
    check = check_doctor_slot_conflict(
        db,
        doctor_id,
        date,
        time,
        viewer=current_user,
        exclude_appointment_id=exclude_appointment_id,
        language=current_user.preferred_language or "en",
    )
    if not check["found"]:
        raise HTTPException(status_code=404, detail="Doctor not found.")
    return check


@router.get("")
def list_appointments(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role == "neighbour":
        raise HTTPException(status_code=403, detail="Neighbours cannot view private medical appointments.")
    rows = db.query(Appointment).order_by(Appointment.scheduled_date.asc(), Appointment.scheduled_time.asc()).all()
    return [_serialize(r) for r in rows]


@router.post("", status_code=201)
def book_appointment(
    payload: AppointmentCreate,
    current_user: User = Depends(require_roles("elderly", "family", "admin")),
    db: Session = Depends(get_db),
):
    ok, appt, meta = book_appointment_checked(
        db,
        doctor_id=payload.doctor_id,
        scheduled_date=payload.scheduled_date,
        scheduled_time=payload.scheduled_time,
        reason=payload.reason,
        actor=current_user,
    )
    if not ok or appt is None:
        raise HTTPException(
            status_code=meta.get("status_code", 409),
            detail=meta.get("error", "That time slot is already booked. Please choose another time."),
        )
    db.commit()
    db.refresh(appt)
    return _serialize(appt)


@router.patch("/{appointment_id}")
def update_appointment_status(
    appointment_id: int,
    payload: AppointmentStatusUpdate,
    current_user: User = Depends(require_roles("doctor", "family", "admin", "elderly")),
    db: Session = Depends(get_db),
):
    allowed = {"Requested", "Confirmed", "Rescheduled", "Cancelled", "Completed"}
    if payload.status not in allowed:
        raise HTTPException(status_code=400, detail="Invalid appointment status.")
    appt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found.")

    # Check conflict when rescheduling to a new date or time!
    new_date = payload.scheduled_date or appt.scheduled_date
    new_time = normalize_time_str(payload.scheduled_time) if payload.scheduled_time else appt.scheduled_time
    if (
        payload.status in ("Requested", "Confirmed", "Rescheduled")
        and (new_date != appt.scheduled_date or new_time != appt.scheduled_time)
    ):
        conflict = check_doctor_slot_conflict(
            db,
            appt.doctor_id,
            new_date,
            new_time,
            viewer=current_user,
            exclude_appointment_id=appt.id,
            language=current_user.preferred_language or "en",
        )
        if not conflict["is_free"]:
            raise HTTPException(status_code=409, detail=conflict["message_en"])

    appt.status = payload.status
    if payload.scheduled_date:
        appt.scheduled_date = new_date
    if payload.scheduled_time:
        appt.scheduled_time = new_time
    if payload.doctor_notes is not None:
        appt.doctor_notes = payload.doctor_notes
    log_audit(
        db,
        actor=current_user,
        action="APPOINTMENT_UPDATED",
        resource_type="appointment",
        resource_id=appt.id,
        details=f"Status updated to {payload.status} ({appt.scheduled_date} {appt.scheduled_time}).",
    )
    db.commit()
    db.refresh(appt)
    return _serialize(appt)
