from typing import Optional
from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.models import Festival, User


def is_admin_role(role_name: Optional[str]) -> bool:
    return (role_name or "").lower() in ("admin", "super_admin")


def is_organizer_role(role_name: Optional[str]) -> bool:
    return (role_name or "").lower() in ("admin", "super_admin", "organizer")


def get_active_festival(db: Session, user: Optional[User] = None, force_demo: bool = False) -> Festival:
    """
    Strictly isolates real organizer festivals from the Demo festival (AURA2026).
    - Unauthenticated / Explore Demo / force_demo=True -> returns Demo festival (is_demo=True).
    - Authenticated user with their own festival_id -> returns THAT festival only (never mixes demo records).
    - Authenticated demo admin/organizer without a custom festival -> returns AURA2026 demo festival.
    """
    if user and not force_demo and user.festival_id:
        own = db.query(Festival).filter(Festival.id == user.festival_id).first()
        if own:
            return own

    fest = db.query(Festival).filter(Festival.code == "AURA2026").first()
    if not fest:
        fest = db.query(Festival).filter(Festival.is_demo == True).order_by(Festival.id).first()
    if not fest:
        fest = db.query(Festival).order_by(Festival.id).first()
    if not fest:
        raise HTTPException(status_code=404, detail="No festival initialized. Seed the database first.")
    return fest


def priority_to_int(label: str) -> int:
    mapping = {"critical": 1, "high": 2, "medium": 3, "low": 4}
    return mapping.get((label or "medium").strip().lower(), 3)
