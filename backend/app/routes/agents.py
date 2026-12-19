import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..agents.graph import AGENT_CATALOG, run_care_intelligence_workflow
from ..config import settings
from ..database import get_db
from ..models import AgentExecutionLog, User
from ..schemas import AgentRunRequest
from ..security import get_current_user, require_roles
from ..seed import get_primary_elderly

router = APIRouter(prefix="/api/agents", tags=["agents"])


@router.get("/catalog")
def get_agent_catalog(_current_user: User = Depends(get_current_user)):
    return {
        "orchestrator": "LangGraph StateGraph",
        "llm_configured": bool(settings.OPENAI_API_KEY),
        "olostep_configured": bool(settings.OLOSTEP_API_KEY),
        "execution_mode": "langgraph_llm_assisted" if settings.OPENAI_API_KEY else "langgraph_rule_based",
        "olostep_connected_agents": [
            a["name"] for a in AGENT_CATALOG if a.get("olostep_connected")
        ],
        "agents": AGENT_CATALOG,
    }


@router.post("/run")
def run_agents(
    payload: AgentRunRequest,
    _current_user: User = Depends(require_roles("family", "admin", "doctor")),
    db: Session = Depends(get_db),
):
    elderly = get_primary_elderly(db)
    if not elderly:
        raise HTTPException(status_code=404, detail="Elderly profile not found.")
    result = run_care_intelligence_workflow(
        db,
        elderly_id=elderly.id,
        trigger_event=payload.trigger_event,
        focus_entity_id=payload.focus_entity_id,
    )
    return result


@router.get("/logs")
def get_agent_logs(
    limit: int = 60,
    _current_user: User = Depends(require_roles("family", "admin", "doctor")),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(AgentExecutionLog)
        .order_by(AgentExecutionLog.created_at.desc(), AgentExecutionLog.step_order.desc())
        .limit(min(limit, 200))
        .all()
    )
    return [
        {
            "id": r.id,
            "run_id": r.run_id,
            "trigger_event": r.trigger_event,
            "agent_name": r.agent_name,
            "step_order": r.step_order,
            "execution_mode": r.execution_mode,
            "status": r.status,
            "decision": r.decision,
            "action_taken": r.action_taken,
            "details": json.loads(r.details_json) if r.details_json else {},
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
