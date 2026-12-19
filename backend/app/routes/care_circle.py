from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import CareConsent, ElderlyProfile, Task, User
from ..schemas import ConsentUpdate, ElderlyProfileUpdate
from ..security import get_current_user, log_audit, require_roles
from ..seed import get_primary_elderly

router = APIRouter(prefix="/api/care-circle", tags=["care-circle"])


def _can_view_medical(db: Session, user: User, elderly_id: int) -> bool:
    if user.role in ("elderly", "family", "admin"):
        return True
    consent = (
        db.query(CareConsent)
        .filter(CareConsent.elderly_id == elderly_id, CareConsent.member_id == user.id)
        .first()
    )
    return bool(consent and consent.can_view_medical_notes)


def _can_view_emergency_contacts(db: Session, user: User, elderly_id: int) -> bool:
    if user.role in ("elderly", "family", "doctor", "admin"):
        return True
    consent = (
        db.query(CareConsent)
        .filter(CareConsent.elderly_id == elderly_id, CareConsent.member_id == user.id)
        .first()
    )
    return bool(consent and consent.can_view_emergency_contacts)


@router.get("/profile")
def get_elderly_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    elderly = get_primary_elderly(db)
    if not elderly:
        raise HTTPException(status_code=404, detail="Elderly profile not found.")
    profile = db.query(ElderlyProfile).filter(ElderlyProfile.user_id == elderly.id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Profile record missing.")

    can_med = _can_view_medical(db, current_user, elderly.id)
    can_em = _can_view_emergency_contacts(db, current_user, elderly.id)

    doctor = (
        db.query(User).filter(User.id == profile.family_doctor_id).first()
        if profile.family_doctor_id
        else None
    )

    if can_med and current_user.role in ("doctor", "family"):
        log_audit(
            db,
            actor=current_user,
            action="MEDICAL_PROFILE_VIEWED",
            resource_type="elderly_profile",
            resource_id=profile.id,
            details=f"Authorised role '{current_user.role}' accessed elderly medical notes.",
        )
        db.commit()

    return {
        "id": profile.id,
        "user_id": profile.user_id,
        "display_name": profile.display_name,
        "age": profile.age,
        "address": profile.address if (can_em or current_user.role in ("neighbour", "caregiver")) else "Nagpur, Maharashtra",
        "city": profile.city,
        "primary_contact_name": profile.primary_contact_name if can_em else "Restricted (Family Privacy)",
        "primary_contact_phone": profile.primary_contact_phone if can_em else "",
        "secondary_contact_name": profile.secondary_contact_name if can_em else "",
        "secondary_contact_phone": profile.secondary_contact_phone if can_em else "",
        "preferred_hospital": profile.preferred_hospital if can_em else "",
        "emergency_priority": profile.emergency_priority if can_em else "",
        "medical_notes": profile.medical_notes if can_med else None,
        "medical_notes_restricted": not can_med,
        "family_doctor": (
            {
                "id": doctor.id,
                "full_name": doctor.full_name,
                "phone": doctor.phone if can_em else "",
                "specialization": doctor.specialization,
                "availability": doctor.availability,
            }
            if doctor
            else None
        ),
    }


@router.put("/profile")
def update_elderly_profile(
    payload: ElderlyProfileUpdate,
    current_user: User = Depends(require_roles("family", "admin")),
    db: Session = Depends(get_db),
):
    elderly = get_primary_elderly(db)
    if not elderly:
        raise HTTPException(status_code=404, detail="Elderly profile not found.")
    profile = db.query(ElderlyProfile).filter(ElderlyProfile.user_id == elderly.id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found.")

    update_data = payload.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(profile, key, value)

    log_audit(
        db,
        actor=current_user,
        action="ELDERLY_PROFILE_UPDATED",
        resource_type="elderly_profile",
        resource_id=profile.id,
        details=f"Updated fields: {', '.join(update_data.keys())}",
    )
    db.commit()
    db.refresh(profile)
    return {"message": "Emergency contacts and profile updated.", "id": profile.id}


@router.get("/members")
def list_members(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    elderly = get_primary_elderly(db)
    elderly_id = elderly.id if elderly else None
    users = db.query(User).order_by(User.id.asc()).all()
    results = []
    for u in users:
        consent = (
            db.query(CareConsent)
            .filter(CareConsent.elderly_id == elderly_id, CareConsent.member_id == u.id)
            .first()
            if elderly_id
            else None
        )
        assigned_tasks = (
            db.query(Task).filter(Task.assigned_to_id == u.id).all()
        )
        # Protect personal phone numbers from unrelated neighbour views
        show_contact = current_user.role in ("family", "admin", "elderly", "doctor") or u.id == current_user.id
        results.append(
            {
                "id": u.id,
                "full_name": u.full_name,
                "email": u.email if show_contact else "",
                "phone": u.phone if show_contact else "",
                "role": u.role,
                "relationship_label": u.relationship_label,
                "relationship_label_hi": u.relationship_label_hi,
                "specialization": u.specialization,
                "availability": u.availability,
                "assigned_task_count": len(assigned_tasks),
                "accepted_task_count": sum(
                    1
                    for t in assigned_tasks
                    if t.status in ("Accepted", "In Progress", "Awaiting Verification", "Verified Completed")
                ),
                "permissions": (
                    {
                        "can_view_medical_notes": consent.can_view_medical_notes,
                        "can_view_emergency_contacts": consent.can_view_emergency_contacts,
                        "can_view_checkins": consent.can_view_checkins,
                        "can_receive_alerts": consent.can_receive_alerts,
                        "can_book_appointments": consent.can_book_appointments,
                        "notes": consent.notes,
                    }
                    if consent
                    else None
                ),
            }
        )
    return results


@router.put("/consents/{member_id}")
def update_member_consent(
    member_id: int,
    payload: ConsentUpdate,
    current_user: User = Depends(require_roles("family", "elderly", "admin")),
    db: Session = Depends(get_db),
):
    elderly = get_primary_elderly(db)
    member = db.query(User).filter(User.id == member_id).first()
    if not member or not elderly:
        raise HTTPException(status_code=404, detail="Member not found.")

    # Hard privacy guardrail: neighbours can never be granted private medical records
    can_medical = payload.can_view_medical_notes
    if member.role == "neighbour" and can_medical:
        raise HTTPException(
            status_code=403,
            detail="Privacy Policy blocks granting private medical notes access to neighbours.",
        )

    consent = (
        db.query(CareConsent)
        .filter(CareConsent.elderly_id == elderly.id, CareConsent.member_id == member.id)
        .first()
    )
    if not consent:
        consent = CareConsent(elderly_id=elderly.id, member_id=member.id)
        db.add(consent)

    consent.can_view_medical_notes = can_medical
    consent.can_view_emergency_contacts = payload.can_view_emergency_contacts
    consent.can_view_checkins = payload.can_view_checkins
    consent.can_receive_alerts = payload.can_receive_alerts
    consent.can_book_appointments = payload.can_book_appointments
    consent.notes = payload.notes
    consent.granted_by_id = current_user.id

    log_audit(
        db,
        actor=current_user,
        action="CONSENT_UPDATED",
        resource_type="care_consent",
        resource_id=member.id,
        details=f"Updated permissions for {member.full_name} ({member.role}): medical={can_medical}, emergency={payload.can_view_emergency_contacts}, checkins={payload.can_view_checkins}",
    )
    db.commit()
    return {"message": "Consent permissions saved.", "member_id": member.id}
