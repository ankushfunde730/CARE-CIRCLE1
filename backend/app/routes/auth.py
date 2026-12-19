from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User
from ..schemas import (
    AuthResponse,
    DemoLoginRequest,
    LanguageUpdate,
    LoginRequest,
    RegisterRequest,
    UserOut,
)
from ..security import (
    create_access_token,
    get_current_user,
    hash_password,
    log_audit,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled.")
    token = create_access_token(user)
    log_audit(db, actor=user, action="USER_LOGIN", resource_type="user", resource_id=user.id)
    db.commit()
    return AuthResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/demo-login", response_model=AuthResponse)
def demo_login(payload: DemoLoginRequest, db: Session = Depends(get_db)):
    """Hackathon demo quick sign-in for switching between clearly labelled fictional personas."""
    role = payload.role.strip().lower()
    if role not in ("elderly", "family", "neighbour", "caregiver", "doctor", "admin"):
        raise HTTPException(status_code=400, detail="Unknown demo role.")
    user = db.query(User).filter(User.role == role).order_by(User.id.asc()).first()
    if not user:
        raise HTTPException(status_code=404, detail="Demo account not found.")
    token = create_access_token(user)
    log_audit(
        db,
        actor=user,
        action="DEMO_PERSONA_LOGIN",
        resource_type="user",
        resource_id=user.id,
        details=f"Signed into fictional demo role '{role}'.",
    )
    db.commit()
    return AuthResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/register", response_model=AuthResponse, status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    allowed_roles = {"elderly", "family", "neighbour", "caregiver", "doctor"}
    if payload.role not in allowed_roles:
        raise HTTPException(status_code=400, detail="Invalid role selected.")
    email = payload.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="Email is already registered.")
    user = User(
        full_name=payload.full_name.strip(),
        email=email,
        phone=payload.phone.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,
        relationship_label=payload.relationship_label.strip() or payload.role.title(),
        preferred_language=payload.preferred_language if payload.preferred_language in ("en", "hi") else "en",
    )
    db.add(user)
    db.flush()
    log_audit(db, actor=user, action="USER_REGISTERED", resource_type="user", resource_id=user.id)
    db.commit()
    token = create_access_token(user)
    return AuthResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return UserOut.model_validate(current_user)


@router.patch("/preferences", response_model=UserOut)
def update_preferences(
    payload: LanguageUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    current_user.preferred_language = payload.preferred_language
    if payload.voice_rate is not None:
        current_user.voice_rate = payload.voice_rate
    db.commit()
    db.refresh(current_user)
    return UserOut.model_validate(current_user)


@router.get("/demo-accounts")
def list_demo_accounts(db: Session = Depends(get_db)):
    """Public metadata for the login screen demo switcher (no secrets or OTPs)."""
    users = db.query(User).order_by(User.id.asc()).all()
    return [
        {
            "role": u.role,
            "full_name": u.full_name,
            "email": u.email,
            "relationship_label": u.relationship_label,
            "relationship_label_hi": u.relationship_label_hi,
        }
        for u in users
    ]
