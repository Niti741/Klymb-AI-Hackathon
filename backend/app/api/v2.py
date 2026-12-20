from __future__ import annotations

import secrets
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.nvidia_service import NvidiaAIService, get_ai_service
from app.api.helpers import get_active_festival, is_admin_role, is_organizer_role
from app.core.config import get_settings
from app.core.database import get_db
from app.models import (
    BudgetTransaction,
    Disruption,
    Event,
    Festival,
    FestivalRule,
    Notification,
    Role,
    RuleAcknowledgement,
    ScheduleRevision,
    ScheduleSnapshot,
    Speaker,
    Sponsor,
    User,
    UserAICredential,
    Venue,
    Volunteer,
    VolunteerShift,
)
from app.optimization.crisis_engine import run_initial_optimization
from app.optimization.scheduler import (
    EventInput,
    SpeakerInput,
    VenueInput,
    VolunteerInput,
    verify_schedule,
    ScheduledEventResult,
)
from app.security.auth import get_current_user, get_optional_user, hash_password, require_roles
from app.security.crypto import encrypt_secret, mask_api_key
from app.services.seed_service import ensure_default_rules
from app.utils.audit import log_audit
from app.utils.notifications import create_notification
from app.utils.time_utils import format_slot, intervals_overlap

router = APIRouter(prefix="/api", tags=["V2 Platform"])


# ---------------------------------------------------------------------------
# SCHEMAS
# ---------------------------------------------------------------------------
class OnboardingCompleteRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    festival_date: str = Field(default="2026-12-20", max_length=40)
    total_attendees: int = Field(..., ge=50, le=100000)
    venues_count: int = Field(default=6, ge=1, le=30)
    volunteers_count: int = Field(default=20, ge=1, le=200)
    initial_budget: float = Field(..., ge=10000, le=100000000)
    event_categories: List[str] = Field(default_factory=lambda: ["Keynote", "Workshop", "Competition", "Cultural"])
    day_start_hour: int = Field(default=9, ge=6, le=12)
    day_end_hour: int = Field(default=20, ge=14, le=23)
    days: int = Field(default=2, ge=1, le=5)
    currency: str = Field(default="INR", max_length=10)


class AICredentialUpsertRequest(BaseModel):
    api_key: Optional[str] = Field(default=None, min_length=8, max_length=256)
    base_url: Optional[str] = Field(default="https://integrate.api.nvidia.com/v1", max_length=255)
    model_name: str = Field(default="nvidia/nemotron-3.5-lightning-30b-a3b", max_length=150)


class MoveEventRequest(BaseModel):
    venue_id: int
    day: int = Field(..., ge=1, le=5)
    start_minute: int = Field(..., ge=360, le=1380)


class VolunteerAccountCreateRequest(BaseModel):
    email: Optional[str] = Field(default=None, max_length=150)
    phone: Optional[str] = Field(default=None, max_length=40)
    department: Optional[str] = Field(default="Operations", max_length=80)
    responsibilities: Optional[str] = Field(default="", max_length=400)


class VolunteerAccountStatusRequest(BaseModel):
    account_status: str = Field(..., description="Active, Deactivated, Revoked")


class VolunteerUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    email: Optional[str] = Field(default=None, max_length=150)
    phone: Optional[str] = Field(default=None, max_length=40)
    department: Optional[str] = Field(default=None, max_length=80)
    responsibilities: Optional[str] = Field(default=None, max_length=400)
    skills: Optional[List[str]] = None
    is_available: Optional[bool] = None


class RuleUpsertRequest(BaseModel):
    category: str = Field(..., description="attendee, volunteer, organizer, event")
    title: str = Field(..., min_length=3, max_length=160)
    summary: str = Field(..., min_length=5, max_length=300)
    details: str = Field(..., min_length=5, max_length=2000)
    tooltip: Optional[str] = Field(default=None, max_length=255)
    is_mandatory: bool = True


class RuleAckRequest(BaseModel):
    category: str = Field(default="volunteer")


# ---------------------------------------------------------------------------
# 1. ONBOARDING WIZARD (Creates strictly isolated non-demo festival!)
# ---------------------------------------------------------------------------
@router.post("/onboarding/complete", status_code=status.HTTP_201_CREATED)
def complete_onboarding(
    payload: OnboardingCompleteRequest,
    current_user: User = Depends(require_roles("organizer", "admin")),
    db: Session = Depends(get_db),
):
    if payload.day_end_hour <= payload.day_start_hour:
        raise HTTPException(status_code=422, detail="Operating end hour must be after start hour.")

    code = f"FEST-{current_user.id}-{secrets.token_hex(2).upper()}"
    fest = Festival(
        code=code,
        name=payload.name.strip(),
        tagline=f"Organized by {current_user.organization or current_user.full_name}",
        festival_date=payload.festival_date,
        currency=payload.currency.upper(),
        event_categories=payload.event_categories or ["Keynote", "Workshop", "Competition", "Cultural"],
        is_demo=False,
        owner_user_id=current_user.id,
        status="Planning",
        total_attendees=payload.total_attendees,
        initial_budget=payload.initial_budget,
        revised_budget=payload.initial_budget,
        days=payload.days,
        day_start_minute=payload.day_start_hour * 60,
        day_end_minute=payload.day_end_hour * 60,
        slot_step_minutes=30,
    )
    db.add(fest)
    db.flush()

    # Seed requested initial venues (scalable capacities)
    cap_templates = [1200, 600, 350, 220, 180, 120, 250, 150, 500, 100]
    for i in range(payload.venues_count):
        cap = cap_templates[i % len(cap_templates)]
        db.add(Venue(
            festival_id=fest.id,
            venue_code=f"VEN-{i + 1:02d}",
            name=f"Campus Venue {i + 1}",
            capacity=cap,
            location=f"Building {chr(65 + (i % 6))}, Floor {(i % 3) + 1}",
            equipment=["projector", "mic", "wifi", "sound", "stage", "power", "lighting", "whiteboard"],
            failed_equipment=[],
            operating_cost=round(min(payload.initial_budget * 0.03, 3000 + (cap * 4)), 0),
            status="Available",
            is_available=True,
        ))

    # Seed requested volunteer slots
    for i in range(payload.volunteers_count):
        db.add(Volunteer(
            festival_id=fest.id,
            volunteer_code=f"VOL-{i + 1:02d}",
            name=f"Volunteer {i + 1}",
            skills=["crowd", "tech", "registration"],
            availability_days=list(range(1, payload.days + 1)),
            shift_start_minute=payload.day_start_hour * 60,
            shift_end_minute=payload.day_end_hour * 60,
            is_available=True,
            max_hours=float(payload.day_end_hour - payload.day_start_hour),
            assignment_status="Unassigned",
            department="Operations",
        ))

    # Seed initial opening event so workspace is immediately usable
    cats = fest.event_categories or ["Keynote"]
    db.add(Event(
        festival_id=fest.id,
        event_code="EVT-01",
        name=f"{fest.name} Opening Ceremony",
        category=cats[0],
        description="Auto-created inaugural session. Add more events in the Events module and run the Scheduling Engine.",
        priority=1,
        priority_label="Critical",
        expected_attendees=min(payload.total_attendees, 500),
        required_venue_capacity=min(payload.total_attendees, 500),
        duration_minutes=60,
        preferred_day=1,
        preferred_start_minute=payload.day_start_hour * 60,
        min_volunteers=min(payload.volunteers_count, 2),
        required_equipment=["mic", "sound"],
        required_skills=["crowd"],
        requires_speaker=False,
        operating_cost=round(min(payload.initial_budget * 0.08, 15000.0), 0),
        equipment_cost=round(min(payload.initial_budget * 0.02, 2000.0), 0),
        status="Planned",
    ))

    # Record opening budget ledger transaction
    db.add(BudgetTransaction(
        festival_id=fest.id,
        transaction_code="TXN-0001",
        category="Sponsor Income",
        description=f"Initial festival budget configured during onboarding ({fest.currency}).",
        amount=payload.initial_budget,
        previous_budget=0.0,
        new_budget=payload.initial_budget,
        recorded_by=current_user.email,
    ))

    ensure_default_rules(db, fest.id)
    create_notification(
        db=db,
        festival_id=fest.id,
        category="system",
        title="Your Festival Workspace Is Ready",
        message=f"Configured {fest.name} with {payload.venues_count} venues, {payload.volunteers_count} volunteers, and {fest.currency} {payload.initial_budget:,.0f} budget.",
        severity="success",
        link_path="/events",
    )

    current_user.festival_id = fest.id
    current_user.needs_onboarding = False
    log_audit(
        db=db,
        action="onboarding.completed",
        entity_type="festival",
        entity_id=fest.code,
        festival_id=fest.id,
        actor=current_user,
        description=f"Completed onboarding for isolated festival {fest.name} ({fest.code}).",
    )
    db.commit()
    db.refresh(fest)

    # Generate initial feasible schedule cleanly
    run_initial_optimization(db, fest, actor=current_user, trigger_description="Initial schedule generated after organizer onboarding.", generate_ai=False)

    return {
        "festival_id": fest.id,
        "festival_code": fest.code,
        "name": fest.name,
        "is_demo": False,
        "needs_onboarding": False,
        "message": "Onboarding completed! Your isolated festival workspace is live.",
    }


# ---------------------------------------------------------------------------
# 2. PERSONAL ENCRYPTED NVIDIA API KEY MANAGEMENT & AI HEALTH
# ---------------------------------------------------------------------------
@router.get("/ai/health")
def ai_health(
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    ai = get_ai_service(user=current_user, db=db)
    res = ai.check_health()
    # Update stored credential status if personal key exists
    if current_user and res["credential_source"] == "personal":
        cred = db.query(UserAICredential).filter(UserAICredential.user_id == current_user.id).first()
        if cred:
            now = datetime.now(timezone.utc)
            cred.last_tested_at = now
            cred.connection_status = res["status"]
            if res["status"] == "connected":
                cred.last_connected_at = now
                cred.last_error = None
            else:
                cred.last_error = res["message"][:250]
            db.commit()
    return res


@router.get("/ai/models")
def ai_models(
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    ai = get_ai_service(user=current_user, db=db)
    return {"models": ai.list_models(), "active_model": ai.model}


@router.get("/ai/credentials")
def get_my_ai_credentials(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cred = db.query(UserAICredential).filter(UserAICredential.user_id == current_user.id).first()
    sys_cfg = get_settings()
    if cred:
        return {
            "has_personal_key": True,
            "provider": cred.provider,
            "base_url": cred.base_url,
            "model_name": cred.model_name,
            "masked_key": cred.masked_key,
            "connection_status": cred.connection_status,
            "last_connected_at": cred.last_connected_at.isoformat() if cred.last_connected_at else None,
            "last_tested_at": cred.last_tested_at.isoformat() if cred.last_tested_at else None,
            "last_error": cred.last_error,
            "system_fallback_available": sys_cfg.ai_configured,
        }
    return {
        "has_personal_key": False,
        "provider": "nvidia_nim",
        "base_url": sys_cfg.nvidia_base_url,
        "model_name": sys_cfg.nvidia_model,
        "masked_key": None,
        "connection_status": "not_configured" if not sys_cfg.ai_configured else "using_system_default",
        "last_connected_at": None,
        "last_tested_at": None,
        "last_error": None,
        "system_fallback_available": sys_cfg.ai_configured,
    }


@router.put("/ai/credentials")
def save_my_ai_credentials(
    payload: AICredentialUpsertRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role and current_user.role.name == "volunteer":
        raise HTTPException(status_code=403, detail="Volunteers cannot manage organization AI credentials.")

    cred = db.query(UserAICredential).filter(UserAICredential.user_id == current_user.id).first()
    base_url = (payload.base_url or "https://integrate.api.nvidia.com/v1").strip().rstrip("/")
    if not base_url.startswith("https://"):
        raise HTTPException(status_code=422, detail="AI base URL must use HTTPS.")

    if not payload.api_key and not cred:
        raise HTTPException(status_code=422, detail="Please provide an NVIDIA API key.")

    # Resolve key to validate BEFORE activating!
    if payload.api_key:
        plain_key = payload.api_key.strip()
        if not plain_key.startswith("nvapi-") and len(plain_key) < 16:
            raise HTTPException(status_code=422, detail="Invalid NVIDIA API key format.")
    else:
        from app.security.crypto import decrypt_secret
        plain_key = decrypt_secret(cred.encrypted_api_key)

    probe = NvidiaAIService(
        api_key=plain_key,
        base_url=base_url,
        model=payload.model_name.strip(),
        credential_source="personal",
    ).check_health()

    now = datetime.now(timezone.utc)
    if not cred:
        cred = UserAICredential(
            user_id=current_user.id,
            provider="nvidia_nim",
            base_url=base_url,
            model_name=payload.model_name.strip(),
            encrypted_api_key=encrypt_secret(plain_key),
            masked_key=mask_api_key(plain_key),
            connection_status=probe["status"],
            last_tested_at=now,
            last_connected_at=now if probe["status"] == "connected" else None,
            last_error=None if probe["status"] == "connected" else probe["message"][:250],
        )
        db.add(cred)
    else:
        if payload.api_key:
            cred.encrypted_api_key = encrypt_secret(plain_key)
            cred.masked_key = mask_api_key(plain_key)
        cred.base_url = base_url
        cred.model_name = payload.model_name.strip()
        cred.connection_status = probe["status"]
        cred.last_tested_at = now
        if probe["status"] == "connected":
            cred.last_connected_at = now
            cred.last_error = None
        else:
            cred.last_error = probe["message"][:250]

    log_audit(
        db=db,
        action="ai.credentials_updated",
        entity_type="ai_credential",
        entity_id=str(current_user.id),
        festival_id=current_user.festival_id,
        actor=current_user,
        description=f"Updated personal encrypted NVIDIA NIM credential (status={probe['status']}, model={payload.model_name.strip()}).",
    )
    db.commit()
    db.refresh(cred)
    return {
        "has_personal_key": True,
        "masked_key": cred.masked_key,
        "model_name": cred.model_name,
        "connection_status": cred.connection_status,
        "last_connected_at": cred.last_connected_at.isoformat() if cred.last_connected_at else None,
        "test_result": probe,
    }


@router.post("/ai/credentials/test")
def test_my_ai_credentials(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ai = get_ai_service(user=current_user, db=db)
    probe = ai.check_health()
    cred = db.query(UserAICredential).filter(UserAICredential.user_id == current_user.id).first()
    if cred:
        now = datetime.now(timezone.utc)
        cred.last_tested_at = now
        cred.connection_status = probe["status"]
        if probe["status"] == "connected":
            cred.last_connected_at = now
            cred.last_error = None
        else:
            cred.last_error = probe["message"][:250]
        db.commit()
    return probe


@router.delete("/ai/credentials")
def remove_my_ai_credentials(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cred = db.query(UserAICredential).filter(UserAICredential.user_id == current_user.id).first()
    if cred:
        db.delete(cred)
        log_audit(
            db=db,
            action="ai.credentials_removed",
            entity_type="ai_credential",
            entity_id=str(current_user.id),
            festival_id=current_user.festival_id,
            actor=current_user,
            description="Removed stored personal NVIDIA NIM API credential.",
        )
        db.commit()
    return {"message": "Personal API credential cleared. System fallback remains available.", "has_personal_key": False}


# ---------------------------------------------------------------------------
# 3. SINGLE GLOBAL SEARCH (Role-scoped!)
# ---------------------------------------------------------------------------
@router.get("/search")
def global_search(
    q: str = Query(..., min_length=1, max_length=100),
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    fest = get_active_festival(db, current_user)
    term = q.strip().lower()
    role = current_user.role.name if (current_user and current_user.role) else "viewer"
    is_volunteer = role == "volunteer"

    results: Dict[str, List[dict]] = {
        "events": [],
        "venues": [],
        "volunteers": [],
        "sponsors": [],
        "disruptions": [],
        "revisions": [],
    }

    for ev in db.query(Event).filter(Event.festival_id == fest.id).all():
        if term in ev.event_code.lower() or term in ev.name.lower() or term in ev.category.lower():
            results["events"].append({
                "id": ev.id,
                "code": ev.event_code,
                "title": ev.name,
                "subtitle": f"{ev.category} · {ev.status} · {format_slot(ev.scheduled_day, ev.start_minute, ev.end_minute)}",
                "path": f"/events?q={ev.event_code}",
            })
            if len(results["events"]) >= 6:
                break

    for v in db.query(Venue).filter(Venue.festival_id == fest.id).all():
        if term in v.venue_code.lower() or term in v.name.lower() or term in v.location.lower():
            results["venues"].append({
                "id": v.id,
                "code": v.venue_code,
                "title": v.name,
                "subtitle": f"Cap {v.capacity} · {v.status} · {v.location}",
                "path": "/venues",
            })
            if len(results["venues"]) >= 5:
                break

    if not is_volunteer:
        for vl in db.query(Volunteer).filter(Volunteer.festival_id == fest.id).all():
            if term in vl.volunteer_code.lower() or term in vl.name.lower() or any(term in str(sk).lower() for sk in (vl.skills or [])):
                results["volunteers"].append({
                    "id": vl.id,
                    "code": vl.volunteer_code,
                    "title": vl.name,
                    "subtitle": f"{vl.assignment_status} · {', '.join(vl.skills or [])}",
                    "path": "/volunteers",
                })
                if len(results["volunteers"]) >= 5:
                    break

        for sp in db.query(Sponsor).filter(Sponsor.festival_id == fest.id).all():
            if term in sp.sponsor_code.lower() or term in sp.name.lower() or term in sp.tier.lower():
                results["sponsors"].append({
                    "id": sp.id,
                    "code": sp.sponsor_code,
                    "title": sp.name,
                    "subtitle": f"{sp.tier} · {sp.status}",
                    "path": "/budget",
                })
                if len(results["sponsors"]) >= 5:
                    break

        for d in db.query(Disruption).filter(Disruption.festival_id == fest.id).all():
            if term in d.update_code.lower() or term in d.title.lower() or term in d.disruption_type.lower():
                results["disruptions"].append({
                    "id": d.id,
                    "code": d.update_code,
                    "title": d.title,
                    "subtitle": f"{d.disruption_type.replace('_', ' ')} · {d.processing_status}",
                    "path": "/crisis",
                })
                if len(results["disruptions"]) >= 5:
                    break

        for r in db.query(ScheduleRevision).filter(ScheduleRevision.festival_id == fest.id).all():
            if term in r.revision_code.lower() or term in r.trigger_description.lower() or term in r.trigger_type.lower():
                results["revisions"].append({
                    "id": r.id,
                    "code": r.revision_code,
                    "title": f"{r.revision_code} ({r.trigger_type})",
                    "subtitle": r.trigger_description[:90],
                    "path": "/schedule",
                })
                if len(results["revisions"]) >= 4:
                    break

    total = sum(len(v) for v in results.values())
    return {"query": q, "total": total, "results": results}


# ---------------------------------------------------------------------------
# 4. PERSISTENT NOTIFICATIONS (Read / Read-All / Archive)
# ---------------------------------------------------------------------------
@router.get("/notifications")
def list_notifications(
    include_archived: bool = False,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    fest = get_active_festival(db, current_user)
    role = current_user.role.name if (current_user and current_user.role) else "organizer"
    q = db.query(Notification).filter(Notification.festival_id == fest.id)
    if not include_archived:
        q = q.filter(Notification.is_archived == False)
    if role == "volunteer" and current_user:
        q = q.filter(
            ((Notification.user_id == current_user.id) | (Notification.audience_role.in_(["volunteer", "all"])))
        )
    rows = q.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(60).all()
    unread_count = sum(1 for n in rows if not n.is_read)
    return {
        "unread_count": unread_count,
        "items": [
            {
                "id": n.id,
                "category": n.category,
                "title": n.title,
                "message": n.message,
                "severity": n.severity,
                "link_path": n.link_path,
                "is_read": n.is_read,
                "is_archived": n.is_archived,
                "created_at": n.created_at.isoformat() if n.created_at else None,
                "read_at": n.read_at.isoformat() if n.read_at else None,
            }
            for n in rows
        ],
    }


@router.patch("/notifications/{notif_id}/read")
def mark_notification_read(
    notif_id: int,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    fest = get_active_festival(db, current_user)
    n = db.query(Notification).filter(Notification.id == notif_id, Notification.festival_id == fest.id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found.")
    if not n.is_read:
        n.is_read = True
        n.read_at = datetime.now(timezone.utc)
        db.commit()
    return {"id": n.id, "is_read": True, "read_at": n.read_at.isoformat() if n.read_at else None}


@router.post("/notifications/read-all")
def mark_all_notifications_read(
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    fest = get_active_festival(db, current_user)
    now = datetime.now(timezone.utc)
    updated = (
        db.query(Notification)
        .filter(
            Notification.festival_id == fest.id,
            Notification.is_read == False,
            Notification.is_archived == False,
        )
        .update({"is_read": True, "read_at": now}, synchronize_session=False)
    )
    db.commit()
    return {"marked_read": updated}


@router.delete("/notifications/{notif_id}")
def archive_notification(
    notif_id: int,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    fest = get_active_festival(db, current_user)
    n = db.query(Notification).filter(Notification.id == notif_id, Notification.festival_id == fest.id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_archived = True
    n.is_read = True
    n.read_at = n.read_at or datetime.now(timezone.utc)
    db.commit()
    return {"id": n.id, "is_archived": True}


# ---------------------------------------------------------------------------
# 5. INTERACTIVE GANTT TIMELINE DRAG-AND-DROP VALIDATOR
# ---------------------------------------------------------------------------
@router.post("/schedule/events/{event_id}/move")
def move_event_with_validation(
    event_id: int,
    payload: MoveEventRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("organizer", "admin")),
):
    fest = get_active_festival(db, actor)
    ev = db.query(Event).filter(Event.id == event_id, Event.festival_id == fest.id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found.")
    if ev.is_locked_completed:
        raise HTTPException(status_code=409, detail="Completed events are locked immutable and cannot be dragged.")

    target_venue = db.query(Venue).filter(Venue.id == payload.venue_id, Venue.festival_id == fest.id).first()
    if not target_venue:
        raise HTTPException(status_code=404, detail="Target venue not found.")

    end_minute = payload.start_minute + ev.duration_minutes
    if payload.start_minute < fest.day_start_minute or end_minute > fest.day_end_minute:
        raise HTTPException(
            status_code=409,
            detail=f"Time slot {format_slot(payload.day, payload.start_minute, end_minute)} exceeds festival operating hours ({fest.day_start_minute // 60:02d}:00–{fest.day_end_minute // 60:02d}:00).",
        )

    if not target_venue.is_available:
        raise HTTPException(status_code=409, detail=f"Venue {target_venue.name} ({target_venue.venue_code}) is closed.")

    if target_venue.capacity < ev.required_venue_capacity:
        raise HTTPException(
            status_code=409,
            detail=f"Capacity conflict: {target_venue.name} seats {target_venue.capacity}, but {ev.event_code} requires {ev.required_venue_capacity}.",
        )

    req_eq = {str(x).lower() for x in (ev.required_equipment or [])}
    avail_eq = {str(x).lower() for x in (target_venue.equipment or [])} - {str(x).lower() for x in (target_venue.failed_equipment or [])}
    missing = req_eq - avail_eq
    if missing:
        raise HTTPException(
            status_code=409,
            detail=f"Equipment conflict: {target_venue.name} lacks required {', '.join(sorted(missing))}.",
        )

    # Check venue overlap against other active events
    others = db.query(Event).filter(Event.festival_id == fest.id, Event.id != ev.id, Event.status.in_(["Scheduled", "Moved", "In Progress", "Completed"])).all()
    for o in others:
        if o.assigned_venue_id == target_venue.id and intervals_overlap(payload.day, payload.start_minute, end_minute, o.scheduled_day, o.start_minute, o.end_minute):
            raise HTTPException(
                status_code=409,
                detail=f"Venue overlap conflict with {o.event_code} ({o.name}) at {format_slot(o.scheduled_day, o.start_minute, o.end_minute)}.",
            )
        if ev.assigned_speaker_id and o.assigned_speaker_id == ev.assigned_speaker_id and intervals_overlap(payload.day, payload.start_minute, end_minute, o.scheduled_day, o.start_minute, o.end_minute):
            raise HTTPException(
                status_code=409,
                detail=f"Speaker overlap conflict with {o.event_code} ({o.name}).",
            )

    # Check volunteer overlap for currently assigned volunteers
    my_shifts = db.query(VolunteerShift).filter(VolunteerShift.event_id == ev.id, VolunteerShift.is_active == True).all()
    my_vol_ids = [s.volunteer_id for s in my_shifts]
    if my_vol_ids:
        other_shifts = (
            db.query(VolunteerShift)
            .filter(
                VolunteerShift.festival_id == fest.id,
                VolunteerShift.is_active == True,
                VolunteerShift.event_id != ev.id,
                VolunteerShift.volunteer_id.in_(my_vol_ids),
            )
            .all()
        )
        for sh in other_shifts:
            if intervals_overlap(payload.day, payload.start_minute, end_minute, sh.day, sh.start_minute, sh.end_minute):
                vol = db.query(Volunteer).filter(Volunteer.id == sh.volunteer_id).first()
                raise HTTPException(
                    status_code=409,
                    detail=f"Volunteer shift conflict: {vol.volunteer_code if vol else 'Volunteer'} is busy in another event during {format_slot(payload.day, payload.start_minute, end_minute)}.",
                )

    # Check budget impact
    old_venue = db.query(Venue).filter(Venue.id == ev.assigned_venue_id).first() if ev.assigned_venue_id else None
    latest_rev = (
        db.query(ScheduleRevision)
        .filter(ScheduleRevision.festival_id == fest.id)
        .order_by(ScheduleRevision.revision_number.desc())
        .first()
    )
    old_v_cost = old_venue.operating_cost if old_venue else 0.0
    cost_delta = target_venue.operating_cost - old_v_cost
    projected_spend = (latest_rev.total_spending if latest_rev else 0.0) + cost_delta
    if projected_spend > fest.revised_budget + 0.01:
        raise HTTPException(
            status_code=409,
            detail=f"Budget conflict: moving to {target_venue.name} increases total spending to ₹{projected_spend:,.0f}, exceeding ₹{fest.revised_budget:,.0f}.",
        )

    # All constraints passed — commit move atomically!
    old_slot = format_slot(ev.scheduled_day, ev.start_minute, ev.end_minute)
    new_slot = format_slot(payload.day, payload.start_minute, end_minute)
    ev.assigned_venue_id = target_venue.id
    ev.scheduled_day = payload.day
    ev.start_minute = payload.start_minute
    ev.end_minute = end_minute
    ev.status = "Moved"
    ev.status_reason = (
        f"Manually relocated on Timeline by {actor.email}: "
        f"{old_venue.name if old_venue else 'Previous'} ({old_slot}) → {target_venue.name} ({new_slot})."
    )
    for sh in my_shifts:
        sh.day = payload.day
        sh.start_minute = payload.start_minute
        sh.end_minute = end_minute

    # Update latest revision snapshot for timeline consistency
    if latest_rev:
        snap = db.query(ScheduleSnapshot).filter(ScheduleSnapshot.revision_id == latest_rev.id, ScheduleSnapshot.event_id == ev.id).first()
        if snap:
            snap.venue_id = target_venue.id
            snap.venue_code = target_venue.venue_code
            snap.venue_name = target_venue.name
            snap.day = payload.day
            snap.start_minute = payload.start_minute
            snap.end_minute = end_minute
            snap.venue_cost = target_venue.operating_cost
            snap.total_cost = round(snap.operating_cost + snap.equipment_cost + target_venue.operating_cost, 2)
            snap.status = "Moved"
            snap.change_type = "moved"
            snap.reason = ev.status_reason
        latest_rev.total_spending = round(projected_spend, 2)
        latest_rev.remaining_funds = round(fest.revised_budget - projected_spend, 2)

    create_notification(
        db=db,
        festival_id=fest.id,
        category="event_moved",
        title=f"{ev.event_code} Moved on Timeline",
        message=f"{ev.name} moved to {target_venue.name} ({new_slot}). All constraints verified.",
        severity="info",
        link_path="/schedule",
        audience_role="all",
    )
    log_audit(
        db=db,
        action="schedule.manual_drag_move",
        entity_type="event",
        entity_id=ev.event_code,
        festival_id=fest.id,
        actor=actor,
        description=ev.status_reason,
    )
    db.commit()
    return {
        "event_code": ev.event_code,
        "venue_name": target_venue.name,
        "slot": new_slot,
        "status": "Moved",
        "cost_delta": round(cost_delta, 2),
        "reason": ev.status_reason,
    }


# ---------------------------------------------------------------------------
# 6. VOLUNTEER ACCOUNT PROVISIONING & VOLUNTEER PORTAL (Strict RBAC!)
# ---------------------------------------------------------------------------
@router.post("/volunteers/{volunteer_id}/account", status_code=status.HTTP_201_CREATED)
def create_volunteer_account(
    volunteer_id: int,
    payload: VolunteerAccountCreateRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("organizer", "admin")),
):
    fest = get_active_festival(db, actor)
    vl = db.query(Volunteer).filter(Volunteer.id == volunteer_id, Volunteer.festival_id == fest.id).first()
    if not vl:
        raise HTTPException(status_code=404, detail="Volunteer not found.")

    email = (payload.email or vl.email or f"{vl.volunteer_code.lower()}.{fest.code.lower()}@festrescue.local").strip().lower()
    if vl.user_id:
        raise HTTPException(status_code=409, detail="This volunteer already has an account.")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail=f"An account with email {email} already exists.")

    vol_role = db.query(Role).filter(Role.name == "volunteer").first()
    if not vol_role:
        vol_role = Role(name="volunteer", description="Volunteer Portal access", permissions=["volunteer_portal"])
        db.add(vol_role)
        db.flush()

    # Generate unique cryptographic one-time temporary password (never a shared default!)
    temp_password = f"Vr!{secrets.token_urlsafe(8)}"
    user = User(
        email=email,
        full_name=vl.name,
        phone=payload.phone or vl.phone,
        organization=fest.name,
        hashed_password=hash_password(temp_password),
        role_id=vol_role.id,
        festival_id=fest.id,
        is_active=True,
        must_change_password=True,
        needs_onboarding=False,
    )
    db.add(user)
    db.flush()

    vl.user_id = user.id
    vl.email = email
    if payload.phone:
        vl.phone = payload.phone
    if payload.department:
        vl.department = payload.department
    if payload.responsibilities:
        vl.responsibilities = payload.responsibilities
    vl.account_status = "Active"

    create_notification(
        db=db,
        festival_id=fest.id,
        user_id=user.id,
        audience_role="volunteer",
        category="system",
        title="Welcome to the Volunteer Portal",
        message="Please change your temporary password and review Volunteer Guidelines on first sign-in.",
        severity="info",
        link_path="/rules",
    )
    log_audit(
        db=db,
        action="volunteer.account_created",
        entity_type="volunteer",
        entity_id=vl.volunteer_code,
        festival_id=fest.id,
        actor=actor,
        description=f"Provisioned login account for {vl.volunteer_code} ({email}) with mandatory password change.",
    )
    db.commit()
    return {
        "volunteer_code": vl.volunteer_code,
        "email": email,
        "temporary_password": temp_password,  # Shown ONCE to organizer to deliver securely
        "must_change_password": True,
        "account_status": "Active",
    }


@router.post("/volunteers/{volunteer_id}/reset-password")
def reset_volunteer_password(
    volunteer_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("organizer", "admin")),
):
    fest = get_active_festival(db, actor)
    vl = db.query(Volunteer).filter(Volunteer.id == volunteer_id, Volunteer.festival_id == fest.id).first()
    if not vl or not vl.user_id:
        raise HTTPException(status_code=404, detail="Volunteer account not found.")
    user = db.query(User).filter(User.id == vl.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Linked user not found.")
    temp_password = f"Vr!{secrets.token_urlsafe(8)}"
    user.hashed_password = hash_password(temp_password)
    user.must_change_password = True
    log_audit(
        db=db,
        action="volunteer.password_reset",
        entity_type="volunteer",
        entity_id=vl.volunteer_code,
        festival_id=fest.id,
        actor=actor,
        description=f"Reset password for volunteer account {vl.volunteer_code}.",
    )
    db.commit()
    return {"volunteer_code": vl.volunteer_code, "email": user.email, "temporary_password": temp_password, "must_change_password": True}


@router.patch("/volunteers/{volunteer_id}/account-status")
def update_volunteer_account_status(
    volunteer_id: int,
    payload: VolunteerAccountStatusRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("organizer", "admin")),
):
    fest = get_active_festival(db, actor)
    vl = db.query(Volunteer).filter(Volunteer.id == volunteer_id, Volunteer.festival_id == fest.id).first()
    if not vl or not vl.user_id:
        raise HTTPException(status_code=404, detail="Volunteer does not have an account.")
    if payload.account_status not in ("Active", "Deactivated", "Revoked"):
        raise HTTPException(status_code=422, detail="Status must be Active, Deactivated, or Revoked.")
    user = db.query(User).filter(User.id == vl.user_id).first()
    if user:
        user.is_active = payload.account_status == "Active"
    vl.account_status = payload.account_status
    if payload.account_status == "Revoked":
        vl.user_id = None
    log_audit(
        db=db,
        action="volunteer.account_status",
        entity_type="volunteer",
        entity_id=vl.volunteer_code,
        festival_id=fest.id,
        actor=actor,
        description=f"Volunteer account {vl.volunteer_code} set to {payload.account_status}.",
    )
    db.commit()
    return {"volunteer_code": vl.volunteer_code, "account_status": vl.account_status}


@router.patch("/volunteers/{volunteer_id}")
def update_volunteer_details(
    volunteer_id: int,
    payload: VolunteerUpdateRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("organizer", "admin")),
):
    fest = get_active_festival(db, actor)
    vl = db.query(Volunteer).filter(Volunteer.id == volunteer_id, Volunteer.festival_id == fest.id).first()
    if not vl:
        raise HTTPException(status_code=404, detail="Volunteer not found.")
    for field in ("name", "email", "phone", "department", "responsibilities", "skills", "is_available"):
        val = getattr(payload, field)
        if val is not None:
            setattr(vl, field, val)
    db.commit()
    return {"id": vl.id, "volunteer_code": vl.volunteer_code, "name": vl.name}


@router.get("/volunteer-portal/me")
def get_volunteer_portal_dashboard(
    current_user: User = Depends(require_roles("volunteer", "organizer", "admin")),
    db: Session = Depends(get_db),
):
    fest = get_active_festival(db, current_user)
    vl = db.query(Volunteer).filter(Volunteer.user_id == current_user.id, Volunteer.festival_id == fest.id).first()
    if not vl:
        # Allow organizer previewing portal gracefully
        if is_organizer_role(current_user.role.name if current_user.role else ""):
            return {
                "preview": True,
                "festival_name": fest.name,
                "volunteer": None,
                "shifts": [],
                "notifications": [],
                "rules_acknowledged": False,
                "message": "Preview mode: provision a volunteer account under Workforce Management to test the dedicated Volunteer login.",
            }
        raise HTTPException(status_code=404, detail="Volunteer profile not linked to this account.")

    shifts = db.query(VolunteerShift).filter(VolunteerShift.volunteer_id == vl.id, VolunteerShift.is_active == True).all()
    ev_map = {e.id: e for e in db.query(Event).filter(Event.festival_id == fest.id).all()}
    v_map = {v.id: v for v in db.query(Venue).filter(Venue.festival_id == fest.id).all()}

    assigned_shifts = []
    for sh in sorted(shifts, key=lambda s: (s.day, s.start_minute)):
        ev = ev_map.get(sh.event_id)
        if not ev:
            continue
        venue = v_map.get(ev.assigned_venue_id) if ev.assigned_venue_id else None
        assigned_shifts.append({
            "event_code": ev.event_code,
            "event_name": ev.name,
            "category": ev.category,
            "status": ev.status,
            "venue_name": venue.name if venue else "TBD",
            "venue_location": venue.location if venue else "Campus",
            "slot": format_slot(sh.day, sh.start_minute, sh.end_minute),
            "role_note": sh.role_note or vl.responsibilities or "General Event Support",
            "update_note": ev.status_reason,
        })

    ack = db.query(RuleAcknowledgement).filter(
        RuleAcknowledgement.festival_id == fest.id,
        RuleAcknowledgement.user_id == current_user.id,
        RuleAcknowledgement.category == "volunteer",
    ).first()

    notifs = (
        db.query(Notification)
        .filter(
            Notification.festival_id == fest.id,
            Notification.is_archived == False,
            ((Notification.user_id == current_user.id) | (Notification.audience_role.in_(["volunteer", "all"]))),
        )
        .order_by(Notification.created_at.desc())
        .limit(15)
        .all()
    )

    # STRICTLY NO financial/sponsor/other-volunteer private info returned here!
    return {
        "preview": False,
        "festival_name": fest.name,
        "must_change_password": bool(current_user.must_change_password),
        "volunteer": {
            "volunteer_code": vl.volunteer_code,
            "name": vl.name,
            "email": vl.email,
            "phone": vl.phone,
            "department": vl.department,
            "responsibilities": vl.responsibilities or "Event crowd guidance, check-in desk, and safety escalation.",
            "skills": vl.skills or [],
            "shift_window": format_slot(1, vl.shift_start_minute, vl.shift_end_minute).replace("Day 1 · ", ""),
            "assignment_status": vl.assignment_status,
        },
        "shifts": assigned_shifts,
        "rules_acknowledged": ack is not None,
        "rules_acknowledged_at": ack.acknowledged_at.isoformat() if ack else None,
        "notifications": [
            {
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "severity": n.severity,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in notifs
        ],
    }


# ---------------------------------------------------------------------------
# 7. RULES & REGULATIONS MODULE
# ---------------------------------------------------------------------------
@router.get("/rules")
def list_rules(
    category: Optional[str] = None,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    fest = get_active_festival(db, current_user)
    ensure_default_rules(db, fest.id)
    q = db.query(FestivalRule).filter(FestivalRule.festival_id == fest.id)
    if category and category != "all":
        q = q.filter(FestivalRule.category == category)
    rows = q.order_by(FestivalRule.category.asc(), FestivalRule.rule_code.asc()).all()
    acks = []
    if current_user:
        acks = [
            a.category for a in db.query(RuleAcknowledgement).filter(
                RuleAcknowledgement.festival_id == fest.id,
                RuleAcknowledgement.user_id == current_user.id,
            ).all()
        ]
    return {
        "disclaimer": "These are configurable festival operational policies, not legal compliance advice.",
        "acknowledged_categories": acks,
        "rules": [
            {
                "id": r.id,
                "category": r.category,
                "rule_code": r.rule_code,
                "title": r.title,
                "summary": r.summary,
                "details": r.details,
                "tooltip": r.tooltip,
                "is_mandatory": r.is_mandatory,
                "version": r.version,
                "updated_by": r.updated_by,
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            }
            for r in rows
        ],
    }


@router.post("/rules", status_code=status.HTTP_201_CREATED)
def create_rule(
    payload: RuleUpsertRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("organizer", "admin")),
):
    fest = get_active_festival(db, actor)
    if payload.category not in ("attendee", "volunteer", "organizer", "event"):
        raise HTTPException(status_code=422, detail="Category must be attendee, volunteer, organizer, or event.")
    prefix = payload.category[:3].upper()
    count = db.query(FestivalRule).filter(FestivalRule.festival_id == fest.id, FestivalRule.category == payload.category).count()
    code = f"{prefix}-{count + 1:02d}"
    while db.query(FestivalRule).filter(FestivalRule.festival_id == fest.id, FestivalRule.rule_code == code).first():
        count += 1
        code = f"{prefix}-{count + 1:02d}"

    rule = FestivalRule(
        festival_id=fest.id,
        category=payload.category,
        rule_code=code,
        title=payload.title.strip(),
        summary=payload.summary.strip(),
        details=payload.details.strip(),
        tooltip=payload.tooltip,
        is_mandatory=payload.is_mandatory,
        version=1,
        updated_by=actor.email,
    )
    db.add(rule)
    log_audit(db=db, action="rule.created", entity_type="festival_rule", entity_id=code, festival_id=fest.id, actor=actor, description=f"Created rule {code}: {rule.title}")
    db.commit()
    db.refresh(rule)
    return {"id": rule.id, "rule_code": rule.rule_code}


@router.patch("/rules/{rule_id}")
def update_rule(
    rule_id: int,
    payload: RuleUpsertRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("organizer", "admin")),
):
    fest = get_active_festival(db, actor)
    rule = db.query(FestivalRule).filter(FestivalRule.id == rule_id, FestivalRule.festival_id == fest.id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found.")
    rule.title = payload.title.strip()
    rule.summary = payload.summary.strip()
    rule.details = payload.details.strip()
    rule.tooltip = payload.tooltip
    rule.is_mandatory = payload.is_mandatory
    rule.version += 1
    rule.updated_by = actor.email
    db.commit()
    return {"id": rule.id, "version": rule.version}


@router.delete("/rules/{rule_id}")
def delete_rule(
    rule_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("organizer", "admin")),
):
    fest = get_active_festival(db, actor)
    rule = db.query(FestivalRule).filter(FestivalRule.id == rule_id, FestivalRule.festival_id == fest.id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found.")
    db.delete(rule)
    db.commit()
    return {"deleted": True}


@router.post("/rules/acknowledge")
def acknowledge_rules(
    payload: RuleAckRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    fest = get_active_festival(db, current_user)
    existing = db.query(RuleAcknowledgement).filter(
        RuleAcknowledgement.festival_id == fest.id,
        RuleAcknowledgement.user_id == current_user.id,
        RuleAcknowledgement.category == payload.category,
    ).first()
    if existing:
        existing.acknowledged_at = datetime.now(timezone.utc)
    else:
        db.add(RuleAcknowledgement(
            festival_id=fest.id,
            user_id=current_user.id,
            category=payload.category,
        ))
    log_audit(
        db=db,
        action="rule.acknowledged",
        entity_type="festival_rule",
        entity_id=payload.category,
        festival_id=fest.id,
        actor=current_user,
        description=f"{current_user.email} acknowledged {payload.category} guidelines.",
    )
    db.commit()
    return {"acknowledged": True, "category": payload.category}

