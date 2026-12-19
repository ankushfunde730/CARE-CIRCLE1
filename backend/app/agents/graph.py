import uuid
from sqlalchemy.orm import Session
from langgraph.graph import END, START, StateGraph

from ..config import settings
from .nodes import make_nodes
from .state import CareState


def run_care_intelligence_workflow(
    db: Session,
    elderly_id: int,
    trigger_event: str = "manual_care_analysis",
    focus_entity_id: int | None = None,
) -> dict:
    """
    Compiles and executes a genuine LangGraph StateGraph across all 6 Care Circle agents.
    Uses LLM summary enrichment only if OPENAI_API_KEY is configured; otherwise runs
    deterministic, database-backed rule-based fallback.
    """
    run_id = f"run-{uuid.uuid4().hex[:10]}"
    execution_mode = (
        "langgraph_llm_assisted"
        if settings.OPENAI_API_KEY
        else "langgraph_rule_based"
    )

    nodes = make_nodes(db)
    builder = StateGraph(CareState)

    builder.add_node("privacy_consent", nodes["privacy_consent"])
    builder.add_node("checkin_monitor", nodes["checkin_monitor"])
    builder.add_node("care_coordination", nodes["care_coordination"])
    builder.add_node("task_verification", nodes["task_verification"])
    builder.add_node("followup", nodes["followup"])
    builder.add_node("alert_emergency", nodes["alert_emergency"])

    builder.add_edge(START, "privacy_consent")
    builder.add_edge("privacy_consent", "checkin_monitor")
    builder.add_edge("checkin_monitor", "care_coordination")
    builder.add_edge("care_coordination", "task_verification")
    builder.add_edge("task_verification", "followup")
    builder.add_edge("followup", "alert_emergency")
    builder.add_edge("alert_emergency", END)

    compiled = builder.compile()
    initial_state: CareState = {
        "run_id": run_id,
        "trigger_event": trigger_event,
        "elderly_id": elderly_id,
        "focus_entity_id": focus_entity_id,
        "execution_mode": execution_mode,
        "logs": [],
    }
    final_state = compiled.invoke(initial_state)

    return {
        "run_id": run_id,
        "trigger_event": trigger_event,
        "execution_mode": final_state.get("execution_mode", execution_mode),
        "llm_configured": bool(settings.OPENAI_API_KEY),
        "summary": final_state.get("summary", ""),
        "missed_checkins": final_state.get("missed_checkins", []),
        "overdue_tasks": final_state.get("overdue_tasks", []),
        "awaiting_verification_tasks": final_state.get("awaiting_verification_tasks", []),
        "expired_otp_tasks": final_state.get("expired_otp_tasks", []),
        "duplicate_warnings": final_state.get("duplicate_warnings", []),
        "privacy_findings": final_state.get("privacy_findings", []),
        "followups_created": final_state.get("followups_created", []),
        "alerts_created": final_state.get("alerts_created", []),
        "logs": final_state.get("logs", []),
    }


AGENT_CATALOG = [
    {
        "key": "checkin_monitor",
        "name": "Check-in Monitor Agent",
        "name_hi": "चेक-इन मॉनिटर एजेंट",
        "description": "Monitors scheduled check-ins, detects missed and repeated misses without falsely classifying them as medical emergencies.",
        "olostep_connected": False,
    },
    {
        "key": "care_coordination",
        "name": "Care Coordination Agent",
        "name_hi": "देखभाल समन्वय एजेंट",
        "description": "Tracks task assignments, appointment conflicts, overdue responsibilities, and uses Olostep to discover elderly-care, home-care, and physiotherapy services.",
        "olostep_connected": True,
        "olostep_capabilities": ["Elderly-care services", "Home-care providers", "Physiotherapy centres", "Senior support organisations"],
    },
    {
        "key": "task_verification",
        "name": "Task Verification Agent",
        "name_hi": "कार्य सत्यापन एजेंट",
        "description": "Enforces HMAC-hashed, time-limited OTP verification exclusively with the elderly user so helpers cannot falsely mark tasks complete.",
        "olostep_connected": False,
    },
    {
        "key": "followup",
        "name": "Follow-up Agent",
        "name_hi": "फॉलो-अप एजेंट",
        "description": "Coordinates gentle reminders and follow-up notifications for overdue tasks, missed check-ins, and pending verifications.",
        "olostep_connected": False,
    },
    {
        "key": "privacy_consent",
        "name": "Privacy and Consent Agent",
        "name_hi": "गोपनीयता और सहमति एजेंट",
        "description": "Enforces role-based permissions, blocks neighbours from viewing private medical notes, sanitizes external web queries, and audits sensitive access.",
        "olostep_connected": False,
    },
    {
        "key": "alert_emergency",
        "name": "Emergency Assistance Agent",
        "name_hi": "आपातकालीन सहायता एजेंट",
        "description": "Synthesizes alerts recommending human intervention, handles confirmed 108/family calling independently of web search, and uses Olostep to find official hospital websites and emergency contacts.",
        "olostep_connected": True,
        "olostep_capabilities": ["Hospital discovery", "Official websites", "Published addresses & contacts", "Emergency dept info"],
    },
    {
        "key": "doctor_discovery",
        "name": "Doctor Discovery Agent",
        "name_hi": "डॉक्टर खोज एजेंट",
        "description": "Uses Olostep to discover doctors and clinics by medical specialty with source links, while checking internal calendar slots before booking registered doctors.",
        "olostep_connected": True,
        "olostep_capabilities": ["Specialty doctor search", "Clinic websites", "Published contact & appointment info"],
    },
    {
        "key": "care_intelligence",
        "name": "Care Intelligence Agent",
        "name_hi": "केयर इंटेलिजेंस एजेंट",
        "description": "Uses Olostep Answers & Search for official government elderly-care guidelines, welfare schemes, public health advisories, and senior helplines (general info only, not medical advice).",
        "olostep_connected": True,
        "olostep_capabilities": ["Govt elderly guidelines", "Public health advisories", "Senior welfare schemes", "Official helplines"],
    },
]
