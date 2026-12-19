from typing import Any
from sqlalchemy.orm import Session

from ..agents.assistant_graph import run_care_assistant_graph
from ..models import User


def process_voice_command(
    db: Session,
    user: User,
    transcript: str,
    language: str = "en",
    confirmed: bool = False,
    pending_intent: str | None = None,
    pending_payload: dict[str, Any] | None = None,
    location: str | None = None,
) -> dict:
    """
    Delegates bilingual EN/HI Care Assistant voice/text requests to the real
    LangGraph StateGraph pipeline (`app.agents.assistant_graph`).
    """
    return run_care_assistant_graph(
        db,
        user=user,
        transcript=transcript,
        language=language,
        confirmed=confirmed,
        pending_intent=pending_intent,
        pending_payload=pending_payload,
        location=location,
    )
