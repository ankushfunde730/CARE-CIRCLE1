import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import OlostepResearchLog, User
from ..schemas import (
    ResearchCareServiceRequest,
    ResearchDoctorRequest,
    ResearchGuidelinesRequest,
    ResearchHospitalRequest,
    ResearchScrapeRequest,
)
from ..security import get_current_user, log_audit, require_roles
from ..seed import get_primary_elderly
from services.olostep_service import (
    discover_care_services,
    discover_doctors,
    discover_hospitals,
    get_olostep_status,
    research_elderly_guidelines,
    scrape_url,
)

router = APIRouter(prefix="/api/research", tags=["research"])


@router.get("/status")
def research_status(_current_user: User = Depends(get_current_user)):
    """Returns Olostep integration readiness without ever exposing API keys."""
    return get_olostep_status()


@router.post("/hospitals")
def research_hospitals(
    payload: ResearchHospitalRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    elderly = get_primary_elderly(db)
    result = discover_hospitals(
        db,
        user=current_user,
        elderly_id=elderly.id if elderly else None,
        city=payload.city,
        query_extra=payload.query_extra,
        force_refresh=payload.force_refresh,
    )
    log_audit(
        db,
        actor=current_user,
        action="OLOSTEP_HOSPITAL_SEARCH",
        resource_type="research",
        details=f"city={payload.city}, status={result.get('status')}, mode={result.get('source_mode')}",
    )
    db.commit()
    return result


@router.post("/doctors")
def research_doctors(
    payload: ResearchDoctorRequest,
    current_user: User = Depends(require_roles("elderly", "family", "doctor", "admin")),
    db: Session = Depends(get_db),
):
    elderly = get_primary_elderly(db)
    result = discover_doctors(
        db,
        user=current_user,
        elderly_id=elderly.id if elderly else None,
        specialty=payload.specialty,
        city=payload.city,
        force_refresh=payload.force_refresh,
    )
    log_audit(
        db,
        actor=current_user,
        action="OLOSTEP_DOCTOR_DISCOVERY",
        resource_type="research",
        details=f"specialty={payload.specialty}, city={payload.city}, status={result.get('status')}",
    )
    db.commit()
    return result


@router.post("/care-services")
def research_care_services(
    payload: ResearchCareServiceRequest,
    current_user: User = Depends(require_roles("elderly", "family", "doctor", "admin")),
    db: Session = Depends(get_db),
):
    elderly = get_primary_elderly(db)
    result = discover_care_services(
        db,
        user=current_user,
        elderly_id=elderly.id if elderly else None,
        service_type=payload.service_type,
        city=payload.city,
        force_refresh=payload.force_refresh,
    )
    log_audit(
        db,
        actor=current_user,
        action="OLOSTEP_CARE_SERVICES_SEARCH",
        resource_type="research",
        details=f"service={payload.service_type}, city={payload.city}, status={result.get('status')}",
    )
    db.commit()
    return result


@router.post("/guidelines")
def research_guidelines(
    payload: ResearchGuidelinesRequest,
    current_user: User = Depends(require_roles("elderly", "family", "doctor", "admin")),
    db: Session = Depends(get_db),
):
    elderly = get_primary_elderly(db)
    result = research_elderly_guidelines(
        db,
        user=current_user,
        elderly_id=elderly.id if elderly else None,
        topic=payload.topic,
        force_refresh=payload.force_refresh,
    )
    log_audit(
        db,
        actor=current_user,
        action="OLOSTEP_GUIDELINES_RESEARCH",
        resource_type="research",
        details=f"topic={payload.topic[:80]}, status={result.get('status')}",
    )
    db.commit()
    return result


@router.post("/scrape")
def scrape_public_page(
    payload: ResearchScrapeRequest,
    current_user: User = Depends(require_roles("family", "doctor", "admin")),
    db: Session = Depends(get_db),
):
    result = scrape_url(db, payload.url, force_refresh=payload.force_refresh)
    if result.get("status") == "blocked_url":
        raise HTTPException(status_code=400, detail=result.get("error"))
    log_audit(
        db,
        actor=current_user,
        action="OLOSTEP_PAGE_SCRAPED",
        resource_type="research",
        details=f"url={payload.url[:120]}, status={result.get('status')}",
    )
    db.commit()
    return result


@router.get("/history")
def list_research_history(
    research_type: str | None = None,
    limit: int = 40,
    _current_user: User = Depends(require_roles("family", "doctor", "admin")),
    db: Session = Depends(get_db),
):
    q = db.query(OlostepResearchLog)
    if research_type:
        q = q.filter(OlostepResearchLog.research_type == research_type)
    rows = q.order_by(OlostepResearchLog.retrieved_at.desc()).limit(min(limit, 100)).all()
    return [
        {
            "id": r.id,
            "requested_by": r.user.full_name if r.user else "System",
            "agent_name": r.agent_name,
            "research_type": r.research_type,
            "query": r.query,
            "location": r.location,
            "status": r.status,
            "source_count": r.source_count,
            "summary": r.summary,
            "sources": json.loads(r.sources_json) if r.sources_json else [],
            "results": json.loads(r.results_json) if r.results_json else {},
            "error_message": r.error_message,
            "retrieved_at": r.retrieved_at.isoformat(),
        }
        for r in rows
    ]
