"""
Single source of truth for doctor appointment availability and conflict checking.
Used by both /api/appointments routes and the Care Assistant LangGraph engine.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from ..models import Appointment, User
from ..security import log_audit
from ..seed import get_primary_elderly
from .notification_service import create_notification

DEMO_TIME_SLOTS = ["10:00", "10:30", "11:15", "12:00", "17:00", "17:30", "18:15"]
ACTIVE_BOOKING_STATUSES = ["Requested", "Confirmed", "Rescheduled"]


def normalize_time_str(raw: str) -> str:
    """Normalizes common time formats like '10:30 AM', '5 pm', '9:00' to 'HH:MM' 24-hour."""
    text = (raw or "").strip().lower()
    if not text:
        return ""
    for fmt in ("%H:%M", "%I:%M %p", "%I:%M%p", "%I %p", "%I%p"):
        try:
            return datetime.strptime(text.upper(), fmt).strftime("%H:%M")
        except ValueError:
            continue
    return text


def get_doctor_day_availability(
    db: Session,
    doctor_id: int,
    target_date: str,
    viewer: User | None = None,
    exclude_appointment_id: int | None = None,
) -> dict[str, Any]:
    doctor = db.query(User).filter(User.id == doctor_id, User.role == "doctor").first()
    if not doctor:
        return {
            "found": False,
            "doctor_id": doctor_id,
            "date": target_date,
            "slots": [],
            "available_times": [],
            "booked_times": [],
        }

    q = db.query(Appointment).filter(
        Appointment.doctor_id == doctor.id,
        Appointment.scheduled_date == target_date,
        Appointment.status.in_(ACTIVE_BOOKING_STATUSES),
    )
    if exclude_appointment_id is not None:
        q = q.filter(Appointment.id != exclude_appointment_id)
    booked = q.all()
    booked_map = {b.scheduled_time: b for b in booked}

    slots = []
    available_times = []
    for s in DEMO_TIME_SLOTS:
        b = booked_map.get(s)
        is_free = b is None
        if is_free:
            available_times.append(s)
        conflict_label = ""
        if b is not None:
            if viewer and viewer.id == b.elderly_id:
                conflict_label = "You already have an appointment"
            elif viewer and viewer.role in ("doctor", "family", "admin"):
                conflict_label = f"Booked ({b.status})"
            else:
                conflict_label = "Doctor already has another appointment"
        slots.append(
            {
                "time": s,
                "available": is_free,
                "status": "free" if is_free else "booked",
                "conflict_label": conflict_label,
            }
        )

    return {
        "found": True,
        "doctor_id": doctor.id,
        "doctor_name": doctor.full_name,
        "doctor_specialization": doctor.specialization,
        "date": target_date,
        "slots": slots,
        "available_times": available_times,
        "booked_times": sorted(booked_map.keys()),
        "total_booked": len(booked_map),
    }


def check_doctor_slot_conflict(
    db: Session,
    doctor_id: int,
    scheduled_date: str,
    scheduled_time: str,
    *,
    viewer: User | None = None,
    exclude_appointment_id: int | None = None,
    language: str = "en",
) -> dict[str, Any]:
    """
    Explicitly checks whether the doctor is free or already has another appointment
    at the requested date and time. Returns alternative free slots on conflict.
    """
    norm_time = normalize_time_str(scheduled_time)
    doctor = db.query(User).filter(User.id == doctor_id, User.role == "doctor").first()
    if not doctor:
        return {
            "found": False,
            "is_free": False,
            "message": "Doctor not found.",
            "message_hi": "डॉक्टर नहीं मिले।",
            "next_available_slots": [],
        }

    day_info = get_doctor_day_availability(
        db,
        doctor.id,
        scheduled_date,
        viewer=viewer,
        exclude_appointment_id=exclude_appointment_id,
    )

    q = db.query(Appointment).filter(
        Appointment.doctor_id == doctor.id,
        Appointment.scheduled_date == scheduled_date,
        Appointment.scheduled_time == norm_time,
        Appointment.status.in_(ACTIVE_BOOKING_STATUSES),
    )
    if exclude_appointment_id is not None:
        q = q.filter(Appointment.id != exclude_appointment_id)
    conflict = q.first()

    # Also find next day's free slots if requested day is completely full
    next_available = list(day_info["available_times"])
    next_available_date = scheduled_date
    if not next_available:
        try:
            dt = datetime.strptime(scheduled_date, "%Y-%m-%d") + timedelta(days=1)
            next_date_str = dt.strftime("%Y-%m-%d")
            next_day = get_doctor_day_availability(db, doctor.id, next_date_str, viewer=viewer)
            if next_day["available_times"]:
                next_available = next_day["available_times"]
                next_available_date = next_date_str
        except ValueError:
            pass

    if conflict:
        same_patient = bool(viewer and viewer.id == conflict.elderly_id)
        if same_patient:
            msg_en = (
                f"{doctor.full_name} is not free on {scheduled_date} at {norm_time} — "
                f"you already have a {conflict.status.lower()} appointment then."
            )
            msg_hi = (
                f"{doctor.full_name} {scheduled_date} को {norm_time} बजे उपलब्ध नहीं हैं — "
                f"उस समय आपकी पहले से अपॉइंटमेंट बुक है।"
            )
        else:
            msg_en = (
                f"{doctor.full_name} already has another appointment on {scheduled_date} at {norm_time}."
            )
            msg_hi = (
                f"{doctor.full_name} के पास {scheduled_date} को {norm_time} बजे पहले से दूसरी अपॉइंटमेंट है।"
            )

        if next_available:
            preview = ", ".join(next_available[:4])
            msg_en += f" Next free slots ({next_available_date}): {preview}."
            msg_hi += f" अगले खाली समय ({next_available_date}): {preview}।"

        return {
            "found": True,
            "is_free": False,
            "doctor_id": doctor.id,
            "doctor_name": doctor.full_name,
            "date": scheduled_date,
            "time": norm_time,
            "conflict_status": conflict.status,
            "conflict_with_self": same_patient,
            "next_available_date": next_available_date,
            "next_available_slots": next_available[:5],
            "message": msg_hi if language == "hi" else msg_en,
            "message_en": msg_en,
            "message_hi": msg_hi,
        }

    msg_en = f"{doctor.full_name} is free on {scheduled_date} at {norm_time}."
    msg_hi = f"{doctor.full_name} {scheduled_date} को {norm_time} बजे खाली (उपलब्ध) हैं।"
    return {
        "found": True,
        "is_free": True,
        "doctor_id": doctor.id,
        "doctor_name": doctor.full_name,
        "date": scheduled_date,
        "time": norm_time,
        "conflict_status": None,
        "conflict_with_self": False,
        "next_available_date": scheduled_date,
        "next_available_slots": next_available[:5],
        "message": msg_hi if language == "hi" else msg_en,
        "message_en": msg_en,
        "message_hi": msg_hi,
    }


def book_appointment_checked(
    db: Session,
    *,
    doctor_id: int,
    scheduled_date: str,
    scheduled_time: str,
    reason: str,
    actor: User,
) -> tuple[bool, Appointment | None, dict[str, Any]]:
    """Atomically verifies doctor availability BEFORE creating a new appointment."""
    elderly = get_primary_elderly(db)
    doctor = db.query(User).filter(User.id == doctor_id, User.role == "doctor").first()
    if not elderly or not doctor:
        return False, None, {"error": "Doctor or resident not found.", "status_code": 404}

    norm_time = normalize_time_str(scheduled_time)
    check = check_doctor_slot_conflict(
        db,
        doctor.id,
        scheduled_date,
        norm_time,
        viewer=actor,
        language=actor.preferred_language or "en",
    )
    if not check["is_free"]:
        return False, None, {
            "error": check["message_en"],
            "error_hi": check["message_hi"],
            "status_code": 409,
            "next_available_date": check["next_available_date"],
            "next_available_slots": check["next_available_slots"],
        }

    appt = Appointment(
        elderly_id=elderly.id,
        doctor_id=doctor.id,
        booked_by_id=actor.id,
        scheduled_date=scheduled_date,
        scheduled_time=norm_time,
        reason=(reason or "General check-up requested via Care Assistant").strip(),
        status="Confirmed",
    )
    db.add(appt)
    db.flush()

    create_notification(
        db,
        user_id=doctor.id,
        title="New appointment booked",
        title_hi="नया अपॉइंटमेंट बुक हुआ",
        message=f"{elderly.full_name} booked {scheduled_date} at {norm_time}: {appt.reason}",
        message_hi=f"{elderly.full_name} ने {scheduled_date} को {norm_time} बजे अपॉइंटमेंट बुक किया।",
        category="appointment",
        level="information",
        related_entity_type="appointment",
        related_entity_id=appt.id,
    )
    if actor.role == "elderly":
        for fam in db.query(User).filter(User.role == "family").all():
            create_notification(
                db,
                user_id=fam.id,
                title="Doctor appointment booked",
                title_hi="डॉक्टर अपॉइंटमेंट बुक हुआ",
                message=f"{elderly.full_name} booked {doctor.full_name} on {scheduled_date} at {norm_time}.",
                message_hi=f"{elderly.full_name} ने {doctor.full_name} के साथ {scheduled_date} {norm_time} पर अपॉइंटमेंट बुक किया।",
                category="appointment",
                level="information",
                related_entity_type="appointment",
                related_entity_id=appt.id,
            )

    log_audit(
        db,
        actor=actor,
        action="APPOINTMENT_BOOKED",
        resource_type="appointment",
        resource_id=appt.id,
        details=f"Doctor={doctor.full_name}, date={scheduled_date}, time={norm_time} (availability verified free first)",
    )
    return True, appt, {"status_code": 201}
