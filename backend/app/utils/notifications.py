from __future__ import annotations

from typing import Optional
from sqlalchemy.orm import Session
from app.models import Notification


def create_notification(
    db: Session,
    festival_id: int,
    category: str,
    title: str,
    message: str,
    severity: str = "info",
    link_path: Optional[str] = None,
    user_id: Optional[int] = None,
    audience_role: str = "organizer",
) -> Notification:
    notif = Notification(
        festival_id=festival_id,
        user_id=user_id,
        audience_role=audience_role,
        category=category,
        title=title[:160],
        message=message,
        severity=severity,
        link_path=link_path,
        is_read=False,
        is_archived=False,
    )
    db.add(notif)
    return notif

