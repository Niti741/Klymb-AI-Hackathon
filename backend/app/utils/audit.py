from typing import Any, Dict, Optional
from sqlalchemy.orm import Session
from app.models import AuditLog, User


def log_audit(
    db: Session,
    action: str,
    entity_type: str,
    description: str,
    festival_id: Optional[int] = None,
    entity_id: Optional[str] = None,
    actor: Optional[User] = None,
    actor_email: str = "system",
    metadata: Optional[Dict[str, Any]] = None,
) -> AuditLog:
    entry = AuditLog(
        festival_id=festival_id,
        actor_id=actor.id if actor else None,
        actor_email=actor.email if actor else actor_email,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        description=description,
        metadata_json=metadata or {},
    )
    db.add(entry)
    return entry

