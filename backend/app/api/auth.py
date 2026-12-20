from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Festival, PasswordResetToken, Role, User, Volunteer
from app.schemas.schemas import LoginRequest, RegisterRequest, TokenResponse
from app.security.auth import create_access_token, get_current_user, hash_password, verify_password
from app.utils.audit import log_audit

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=40)
    organization: Optional[str] = Field(default=None, max_length=150)
    avatar_url: Optional[str] = Field(default=None, max_length=500)
    preferences: Optional[Dict[str, Any]] = None


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=12, max_length=256)
    new_password: str = Field(..., min_length=8, max_length=128)


def _serialize_user(user: User, db: Optional[Session] = None) -> dict:
    fest_info = None
    if user.festival_id and db is not None:
        f = db.query(Festival).filter(Festival.id == user.festival_id).first()
        if f:
            fest_info = {"id": f.id, "code": f.code, "name": f.name, "is_demo": f.is_demo, "currency": f.currency}
    vol_code = None
    if db is not None and user.role and user.role.name == "volunteer":
        vl = db.query(Volunteer).filter(Volunteer.user_id == user.id).first()
        vol_code = vl.volunteer_code if vl else None
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "phone": user.phone,
        "organization": user.organization,
        "avatar_url": user.avatar_url,
        "preferences": user.preferences or {},
        "role": user.role.name if user.role else "viewer",
        "is_active": user.is_active,
        "must_change_password": bool(user.must_change_password),
        "needs_onboarding": bool(user.needs_onboarding),
        "festival_id": user.festival_id,
        "festival": fest_info,
        "volunteer_code": vol_code,
        "permissions": user.role.permissions if user.role else [],
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
    }


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email, User.is_active == True).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    user.last_login_at = datetime.now(timezone.utc)
    role_name = user.role.name if user.role else "viewer"
    token = create_access_token(subject=user.email, role=role_name)
    log_audit(
        db=db,
        action="auth.login",
        entity_type="user",
        entity_id=str(user.id),
        festival_id=user.festival_id,
        actor=user,
        description=f"User {user.email} signed in ({role_name}).",
    )
    db.commit()
    return TokenResponse(access_token=token, user=_serialize_user(user, db))


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=422, detail="Please provide a valid email address.")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    # Newly registered users become Festival Organizers isolated to their OWN workspace via onboarding!
    org_role = db.query(Role).filter(Role.name == "organizer").first()
    if not org_role:
        org_role = Role(
            name="organizer",
            description="Festival Organizer managing their own isolated festival workspace.",
            permissions=["read", "write", "optimize", "crisis", "simulate", "export"],
        )
        db.add(org_role)
        db.flush()

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role_id=org_role.id,
        is_active=True,
        needs_onboarding=True,
        must_change_password=False,
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.flush()
    log_audit(
        db=db,
        action="auth.register",
        entity_type="user",
        entity_id=str(user.id),
        actor=user,
        description=f"New organizer account registered (pending onboarding): {user.email}.",
    )
    db.commit()
    db.refresh(user)
    token = create_access_token(subject=user.email, role="organizer")
    return TokenResponse(access_token=token, user=_serialize_user(user, db))


@router.get("/me")
def me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _serialize_user(current_user, db)


@router.patch("/profile")
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.phone is not None:
        current_user.phone = payload.phone.strip()
    if payload.organization is not None:
        current_user.organization = payload.organization.strip()
    if payload.avatar_url is not None:
        url = payload.avatar_url.strip()
        if url and not (url.startswith("https://") or url.startswith("http://") or url.startswith("data:image/")):
            raise HTTPException(status_code=422, detail="Invalid avatar URL scheme.")
        current_user.avatar_url = url
    if payload.preferences is not None:
        current_user.preferences = payload.preferences
    log_audit(
        db=db,
        action="profile.updated",
        entity_type="user",
        entity_id=str(current_user.id),
        festival_id=current_user.festival_id,
        actor=current_user,
        description=f"Updated profile for {current_user.email}.",
    )
    db.commit()
    db.refresh(current_user)
    return _serialize_user(current_user, db)


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    if payload.new_password == payload.current_password:
        raise HTTPException(status_code=400, detail="New password must be different from current password.")
    current_user.hashed_password = hash_password(payload.new_password)
    current_user.must_change_password = False
    log_audit(
        db=db,
        action="auth.password_changed",
        entity_type="user",
        entity_id=str(current_user.id),
        festival_id=current_user.festival_id,
        actor=current_user,
        description=f"Password updated for {current_user.email}.",
    )
    db.commit()
    return {"message": "Password changed successfully.", "must_change_password": False}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email, User.is_active == True).first()
    # Always return consistent message to avoid account enumeration
    response = {
        "message": "If an account exists for that email, a password reset link has been generated (valid for 30 minutes).",
    }
    if user:
        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        db.add(PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
        ))
        log_audit(
            db=db,
            action="auth.password_reset_requested",
            entity_type="user",
            entity_id=str(user.id),
            actor=user,
            description=f"Password reset token issued for {user.email}.",
        )
        db.commit()
        # Provided only in development environment for interactive verification without SMTP
        from app.core.config import get_settings
        if get_settings().environment.lower() == "development":
            response["dev_reset_token"] = raw_token
    return response


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    token_hash = hashlib.sha256(payload.token.strip().encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)
    rec = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == token_hash, PasswordResetToken.used_at == None)
        .first()
    )
    if not rec:
        raise HTTPException(status_code=400, detail="Invalid or already used password reset token.")
    exp = rec.expires_at if rec.expires_at.tzinfo else rec.expires_at.replace(tzinfo=timezone.utc)
    if exp < now:
        raise HTTPException(status_code=400, detail="Password reset token has expired.")
    user = db.query(User).filter(User.id == rec.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Associated user account not found.")
    user.hashed_password = hash_password(payload.new_password)
    user.must_change_password = False
    rec.used_at = now
    log_audit(
        db=db,
        action="auth.password_reset_completed",
        entity_type="user",
        entity_id=str(user.id),
        actor=user,
        description=f"Password reset completed for {user.email}.",
    )
    db.commit()
    return {"message": "Password has been reset successfully. You can now sign in."}
