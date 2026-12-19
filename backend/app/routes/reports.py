from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User
from ..security import require_roles
from ..seed import get_primary_elderly
from ..services.report_service import build_daily_report, export_report_csv

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("/daily")
def get_daily_report(
    _current_user: User = Depends(require_roles("family", "admin", "doctor")),
    db: Session = Depends(get_db),
):
    elderly = get_primary_elderly(db)
    if not elderly:
        raise HTTPException(status_code=404, detail="Elderly profile not found.")
    return build_daily_report(db, elderly.id)


@router.get("/daily/export")
def export_daily_report(
    _current_user: User = Depends(require_roles("family", "admin", "doctor")),
    db: Session = Depends(get_db),
):
    elderly = get_primary_elderly(db)
    if not elderly:
        raise HTTPException(status_code=404, detail="Elderly profile not found.")
    report = build_daily_report(db, elderly.id)
    csv_text = export_report_csv(report)
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="care-circle-daily-report.csv"'},
    )
