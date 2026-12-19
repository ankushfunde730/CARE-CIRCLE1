from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import CareAssistantActivity, User
from ..schemas import VoiceCommandRequest
from ..security import get_current_user, log_audit, require_roles
from ..seed import get_primary_elderly
from ..services.voice_service import process_voice_command

router = APIRouter(prefix="/api/voice", tags=["voice"])


def _iso_utc(dt) -> str:
    if dt is None:
        return ""
    s = dt.isoformat()
    if not (s.endswith("Z") or "+" in s[10:]):
        return f"{s}Z"
    return s


@router.post("/command")
def handle_voice_command(
    payload: VoiceCommandRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not payload.transcript or not payload.transcript.strip():
        raise HTTPException(
            status_code=400,
            detail="Please type or speak a message before sending.",
        )
    result = process_voice_command(
        db,
        user=current_user,
        transcript=payload.transcript,
        language=payload.language,
        confirmed=payload.confirmed,
        pending_intent=payload.pending_intent,
        pending_payload=payload.pending_payload,
        location=payload.location,
    )
    log_audit(
        db,
        actor=current_user,
        action="VOICE_COMMAND_PROCESSED",
        resource_type="voice",
        details=f"Lang={result['language']}, intent={result['intent']}, agent={result.get('agent_used')}, confirmed={payload.confirmed}",
    )
    db.commit()
    return result


@router.get("/history")
def get_care_assistant_history(
    limit: int = 40,
    current_user: User = Depends(require_roles("elderly", "family", "admin", "doctor")),
    db: Session = Depends(get_db),
):
    """Returns Care Assistant interaction history for authorised family/admin/elderly review."""
    q = db.query(CareAssistantActivity)
    if current_user.role == "elderly":
        q = q.filter(CareAssistantActivity.user_id == current_user.id)
    else:
        elderly = get_primary_elderly(db)
        if elderly:
            q = q.filter(CareAssistantActivity.elderly_id == elderly.id)
    rows = q.order_by(CareAssistantActivity.created_at.desc()).limit(min(limit, 100)).all()
    return [
        {
            "id": r.id,
            "user_id": r.user_id,
            "user_name": r.user.full_name if r.user else "",
            "transcript": r.transcript,
            "language": r.language,
            "intent": r.intent,
            "agent_used": r.agent_used,
            "execution_mode": r.execution_mode,
            "action_taken": r.action_taken,
            "response_text": r.response_text,
            "requires_confirmation": r.requires_confirmation,
            "confirmed": r.confirmed,
            "status": r.status,
            "created_at": _iso_utc(r.created_at),
        }
        for r in rows
    ]


@router.post("/cancel/{activity_id}")
def cancel_pending_assistant_action(
    activity_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Marks a pending Care Assistant confirmation record as cancelled by the user."""
    row = (
        db.query(CareAssistantActivity)
        .filter(
            CareAssistantActivity.id == activity_id,
            CareAssistantActivity.user_id == current_user.id,
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Activity record not found.")
    if row.status == "awaiting_confirmation":
        row.status = "cancelled_by_user"
        row.action_taken = "cancelled"
        log_audit(
            db,
            actor=current_user,
            action="VOICE_ACTION_CANCELLED",
            resource_type="care_assistant_activity",
            resource_id=row.id,
            details=f"User cancelled pending {row.intent} confirmation.",
        )
        db.commit()
    return {"id": row.id, "status": row.status}
