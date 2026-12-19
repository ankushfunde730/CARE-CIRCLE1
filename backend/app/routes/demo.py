from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User
from ..security import get_current_user
from ..seed import seed_demo_data

router = APIRouter(prefix="/api/demo", tags=["demo"])


@router.post("/reset")
def reset_demo_data(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    seed_demo_data(db, force_reset=True)
    return {"message": "Demo data reset to initial Nagpur Care Circle scenario."}
