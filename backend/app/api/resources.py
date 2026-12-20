from typing import Optional
from collections import defaultdict
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.helpers import get_active_festival, priority_to_int
from app.core.database import get_db
from app.models import (
    BudgetTransaction,
    Disruption,
    Event,
    ScheduleRevision,
    Speaker,
    Sponsor,
    User,
    Venue,
    Volunteer,
    VolunteerShift,
)
from app.optimization.scoring import compute_score
from app.schemas.schemas import (
    BudgetAdjustRequest,
    EventCostAdjustRequest,
    EventCreateRequest,
    EventUpdateRequest,
    VenueStatusUpdate,
    VolunteerAvailabilityUpdate,
)
from app.security.auth import get_optional_user, require_roles
from app.utils.audit import log_audit
from app.utils.notifications import create_notification
from app.utils.time_utils import format_slot

router = APIRouter(prefix="/api", tags=["Resources"])


def _block_volunteer(user: Optional[User]):
    if user and user.role and user.role.name == "volunteer":
        raise HTTPException(status_code=403, detail="Volunteers do not have access to organizer resources.")


def _serialize_event(ev: Event, v_map: dict, sp_map: dict, snap_map: dict, vol_map: dict) -> dict:
    venue = v_map.get(ev.assigned_venue_id) if ev.assigned_venue_id else None
    sp = sp_map.get(ev.assigned_speaker_id) if ev.assigned_speaker_id else None
    pref_sp = sp_map.get(ev.preferred_speaker_id) if ev.preferred_speaker_id else None
    snap = snap_map.get(ev.id)
    v_ids = snap.volunteer_ids if snap else []
    total_cost = snap.total_cost if (snap and ev.status != "Cancelled") else 0.0
    return {
        "id": ev.id,
        "event_code": ev.event_code,
        "name": ev.name,
        "category": ev.category,
        "description": ev.description,
        "priority": ev.priority,
        "priority_label": ev.priority_label,
        "expected_attendees": ev.expected_attendees,
        "required_venue_capacity": ev.required_venue_capacity,
        "duration_minutes": ev.duration_minutes,
        "preferred_day": ev.preferred_day,
        "preferred_start_minute": ev.preferred_start_minute,
        "scheduled_day": ev.scheduled_day,
        "start_minute": ev.start_minute,
        "end_minute": ev.end_minute,
        "time_slot": format_slot(ev.scheduled_day, ev.start_minute, ev.end_minute),
        "min_volunteers": ev.min_volunteers,
        "required_equipment": list(ev.required_equipment or []),
        "required_skills": list(ev.required_skills or []),
        "requires_speaker": ev.requires_speaker,
        "speaker_expertise": ev.speaker_expertise,
        "preferred_speaker_name": pref_sp.name if pref_sp else None,
        "assigned_speaker_id": ev.assigned_speaker_id,
        "assigned_speaker_name": sp.name if sp else None,
        "assigned_venue_id": ev.assigned_venue_id,
        "assigned_venue_code": venue.venue_code if venue else None,
        "assigned_venue_name": venue.name if venue else None,
        "venue_capacity": venue.capacity if venue else None,
        "operating_cost": ev.operating_cost,
        "equipment_cost": ev.equipment_cost,
        "venue_cost": venue.operating_cost if (venue and ev.status != "Cancelled") else 0.0,
        "total_cost": round(total_cost, 2),
        "volunteer_ids": v_ids,
        "volunteer_codes": [vol_map[vid].volunteer_code for vid in v_ids if vid in vol_map],
        "status": ev.status,
        "is_locked_completed": ev.is_locked_completed,
        "status_reason": ev.status_reason,
    }


@router.get("/events")
def list_events(
    status_filter: str = "",
    category: str = "",
    search: str = "",
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    fest = get_active_festival(db, current_user)
    q = db.query(Event).filter(Event.festival_id == fest.id)
    if status_filter and status_filter != "All":
        q = q.filter(Event.status == status_filter)
    if category and category != "All":
        q = q.filter(Event.category == category)
    events = q.order_by(Event.scheduled_day.asc(), Event.start_minute.asc(), Event.event_code.asc()).all()
    if search:
        s = search.lower()
        events = [e for e in events if s in e.name.lower() or s in e.event_code.lower() or s in e.category.lower()]

    v_map = {v.id: v for v in db.query(Venue).filter(Venue.festival_id == fest.id).all()}
    sp_map = {sp.id: sp for sp in db.query(Speaker).filter(Speaker.festival_id == fest.id).all()}
    vol_map = {vl.id: vl for vl in db.query(Volunteer).filter(Volunteer.festival_id == fest.id).all()}
    latest_rev = (
        db.query(ScheduleRevision)
        .filter(ScheduleRevision.festival_id == fest.id)
        .order_by(ScheduleRevision.revision_number.desc())
        .first()
    )
    snap_map = {s.event_id: s for s in (latest_rev.snapshots if latest_rev else [])}
    return [_serialize_event(ev, v_map, sp_map, snap_map, vol_map) for ev in events]


@router.post("/events", status_code=status.HTTP_201_CREATED)
def create_event(
    payload: EventCreateRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("admin", "organizer")),
):
    fest = get_active_festival(db, actor)
    count = db.query(Event).filter(Event.festival_id == fest.id).count()
    code = f"EVT-{count + 1:02d}"
    while db.query(Event).filter(Event.festival_id == fest.id, Event.event_code == code).first():
        count += 1
        code = f"EVT-{count + 1:02d}"

    ev = Event(
        festival_id=fest.id,
        event_code=code,
        name=payload.name.strip(),
        category=payload.category.strip(),
        description=(payload.description or "").strip(),
        priority=priority_to_int(payload.priority_label),
        priority_label=payload.priority_label.capitalize(),
        expected_attendees=payload.expected_attendees,
        required_venue_capacity=payload.required_venue_capacity or payload.expected_attendees,
        duration_minutes=payload.duration_minutes,
        preferred_day=payload.preferred_day,
        preferred_start_minute=payload.preferred_start_minute,
        min_volunteers=payload.min_volunteers,
        required_equipment=payload.required_equipment,
        required_skills=payload.required_skills,
        requires_speaker=payload.requires_speaker,
        speaker_expertise=payload.speaker_expertise,
        operating_cost=payload.operating_cost,
        equipment_cost=payload.equipment_cost,
        status="Planned",
        status_reason="Newly created; run optimizer to assign venue, slot, and volunteers.",
    )
    db.add(ev)
    db.flush()
    log_audit(
        db=db,
        action="event.created",
        entity_type="event",
        entity_id=ev.event_code,
        festival_id=fest.id,
        actor=actor,
        description=f"Created event {ev.event_code} ({ev.name}).",
    )
    db.commit()
    db.refresh(ev)
    return {"id": ev.id, "event_code": ev.event_code, "name": ev.name, "status": ev.status}


@router.patch("/events/{event_id}")
def update_event(
    event_id: int,
    payload: EventUpdateRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("admin", "organizer")),
):
    fest = get_active_festival(db, actor)
    ev = db.query(Event).filter(Event.id == event_id, Event.festival_id == fest.id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found.")
    if ev.is_locked_completed:
        raise HTTPException(status_code=409, detail="Completed events are immutable and cannot be modified.")

    cost_changed = False
    old_cost = ev.operating_cost + ev.equipment_cost
    for field in ("name", "category", "expected_attendees", "required_venue_capacity", "duration_minutes", "min_volunteers", "required_equipment"):
        val = getattr(payload, field)
        if val is not None:
            setattr(ev, field, val)
    if payload.priority_label is not None:
        ev.priority_label = payload.priority_label.capitalize()
        ev.priority = priority_to_int(payload.priority_label)
    if payload.operating_cost is not None and payload.operating_cost != ev.operating_cost:
        ev.operating_cost = payload.operating_cost
        cost_changed = True
    if payload.equipment_cost is not None and payload.equipment_cost != ev.equipment_cost:
        ev.equipment_cost = payload.equipment_cost
        cost_changed = True

    if cost_changed:
        new_cost = ev.operating_cost + ev.equipment_cost
        diff = new_cost - old_cost
        txn_code = f"TXN-{db.query(BudgetTransaction).filter(BudgetTransaction.festival_id == fest.id).count() + 1:04d}"
        db.add(BudgetTransaction(
            festival_id=fest.id,
            transaction_code=txn_code,
            category="Event Cost Adjustment",
            description=f"{ev.event_code} cost modified from ₹{old_cost:,.0f} to ₹{new_cost:,.0f}. Reason: {payload.cost_change_reason or 'Organizer update'}",
            amount=-diff,
            previous_budget=fest.revised_budget,
            new_budget=fest.revised_budget,
            event_id=ev.id,
            recorded_by=actor.email,
        ))

    log_audit(
        db=db,
        action="event.updated",
        entity_type="event",
        entity_id=ev.event_code,
        festival_id=fest.id,
        actor=actor,
        description=f"Updated event {ev.event_code} ({ev.name}).",
    )
    db.commit()
    return {"id": ev.id, "event_code": ev.event_code, "status": ev.status}


@router.post("/events/{event_id}/complete")
def mark_event_completed(
    event_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("admin", "organizer")),
):
    fest = get_active_festival(db, actor)
    ev = db.query(Event).filter(Event.id == event_id, Event.festival_id == fest.id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found.")
    if ev.status == "Cancelled":
        raise HTTPException(status_code=409, detail="Cannot mark a cancelled event as completed.")
    if ev.assigned_venue_id is None or ev.scheduled_day is None:
        raise HTTPException(status_code=409, detail="Cannot complete an unscheduled event without a feasible venue and slot.")

    # Verify event is currently feasible before allowing completion confirmation
    score = compute_score(db, fest)
    violated = {v["event_code"] for v in score["verification"]["violations"]}
    if ev.event_code in violated:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot mark {ev.event_code} completed while it has hard constraint violations.",
        )

    ev.status = "Completed"
    ev.is_locked_completed = True
    ev.status_reason = f"Confirmed completed by {actor.email}. Frozen and protected from future revisions."
    log_audit(
        db=db,
        action="event.completed_locked",
        entity_type="event",
        entity_id=ev.event_code,
        festival_id=fest.id,
        actor=actor,
        description=f"Event {ev.event_code} ({ev.name}) confirmed completed and locked immutable.",
    )
    db.commit()
    return {"id": ev.id, "event_code": ev.event_code, "status": ev.status, "is_locked_completed": True}


@router.get("/venues")
def list_venues(
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    fest = get_active_festival(db, current_user)
    venues = db.query(Venue).filter(Venue.festival_id == fest.id).order_by(Venue.venue_code).all()
    events = db.query(Event).filter(Event.festival_id == fest.id).all()
    by_venue = defaultdict(list)
    for ev in events:
        if ev.assigned_venue_id and ev.status in ("Scheduled", "Moved", "Completed", "In Progress"):
            by_venue[ev.assigned_venue_id].append({
                "event_code": ev.event_code,
                "name": ev.name,
                "status": ev.status,
                "slot": format_slot(ev.scheduled_day, ev.start_minute, ev.end_minute),
                "duration_minutes": ev.duration_minutes,
                "attendees": ev.expected_attendees,
            })
    max_mins = max(1, fest.days * (fest.day_end_minute - fest.day_start_minute))
    out = []
    for v in venues:
        assigned_evs = by_venue[v.id]
        booked_mins = sum(x["duration_minutes"] for x in assigned_evs)
        out.append({
            "id": v.id,
            "venue_code": v.venue_code,
            "name": v.name,
            "capacity": v.capacity,
            "location": v.location,
            "equipment": list(v.equipment or []),
            "failed_equipment": list(v.failed_equipment or []),
            "operating_cost": v.operating_cost,
            "status": v.status,
            "is_available": v.is_available,
            "events_count": len(assigned_evs),
            "booked_hours": round(booked_mins / 60.0, 1),
            "utilization_pct": round((booked_mins / max_mins) * 100.0, 1),
            "assigned_events": assigned_evs,
        })
    return out


@router.patch("/venues/{venue_id}/status")
def toggle_venue_status(
    venue_id: int,
    payload: VenueStatusUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("admin", "organizer")),
):
    fest = get_active_festival(db, actor)
    v = db.query(Venue).filter(Venue.id == venue_id, Venue.festival_id == fest.id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Venue not found.")
    v.is_available = payload.is_available
    v.status = "Available" if payload.is_available else "Closed"
    v.notes = payload.reason
    create_notification(
        db=db,
        festival_id=fest.id,
        category="venue_closure",
        title=f"Venue {v.venue_code} {'Reopened' if v.is_available else 'Closed'}",
        message=f"{v.name} is now {v.status}. Reason: {payload.reason}",
        severity="info" if v.is_available else "warning",
        link_path="/venues",
        audience_role="all",
    )
    log_audit(
        db=db,
        action="venue.status_changed",
        entity_type="venue",
        entity_id=v.venue_code,
        festival_id=fest.id,
        actor=actor,
        description=f"Venue {v.venue_code} ({v.name}) set to {v.status}. Reason: {payload.reason}",
    )
    db.commit()
    return {"id": v.id, "venue_code": v.venue_code, "status": v.status, "is_available": v.is_available}


@router.get("/speakers")
def list_speakers(
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    _block_volunteer(current_user)
    fest = get_active_festival(db, current_user)
    speakers = db.query(Speaker).filter(Speaker.festival_id == fest.id).order_by(Speaker.speaker_code).all()
    events = db.query(Event).filter(Event.festival_id == fest.id).all()
    by_sp = defaultdict(list)
    for ev in events:
        if ev.assigned_speaker_id and ev.status != "Cancelled":
            by_sp[ev.assigned_speaker_id].append(f"{ev.event_code} ({ev.name})")
    return [
        {
            "id": s.id,
            "speaker_code": s.speaker_code,
            "name": s.name,
            "expertise": s.expertise,
            "organization": s.organization,
            "is_available": s.is_available,
            "is_backup": s.is_backup,
            "fee": s.fee,
            "assigned_events": by_sp[s.id],
        }
        for s in speakers
    ]


@router.get("/volunteers")
def list_volunteers(
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    _block_volunteer(current_user)
    fest = get_active_festival(db, current_user)
    volunteers = db.query(Volunteer).filter(Volunteer.festival_id == fest.id).order_by(Volunteer.volunteer_code).all()
    ev_map = {e.id: e for e in db.query(Event).filter(Event.festival_id == fest.id).all()}
    shifts = (
        db.query(VolunteerShift)
        .filter(VolunteerShift.festival_id == fest.id, VolunteerShift.is_active == True)
        .all()
    )
    by_vol = defaultdict(list)
    for sh in shifts:
        ev = ev_map.get(sh.event_id)
        if ev:
            by_vol[sh.volunteer_id].append({
                "event_code": ev.event_code,
                "event_name": ev.name,
                "day": sh.day,
                "start_minute": sh.start_minute,
                "end_minute": sh.end_minute,
                "slot": format_slot(sh.day, sh.start_minute, sh.end_minute),
                "duration_hours": round((sh.end_minute - sh.start_minute) / 60.0, 1),
            })

    out = []
    for vl in volunteers:
        vs = sorted(by_vol[vl.id], key=lambda x: (x["day"], x["start_minute"]))
        hours = round(sum(x["duration_hours"] for x in vs), 1)
        out.append({
            "id": vl.id,
            "volunteer_code": vl.volunteer_code,
            "name": vl.name,
            "email": vl.email,
            "phone": vl.phone,
            "department": vl.department or "Operations",
            "responsibilities": vl.responsibilities or "",
            "account_status": vl.account_status or "No Account",
            "has_account": bool(vl.user_id),
            "skills": list(vl.skills or []),
            "availability_days": list(vl.availability_days or [1, 2]),
            "shift_window": format_slot(1, vl.shift_start_minute, vl.shift_end_minute).replace("Day 1 · ", ""),
            "shift_start_minute": vl.shift_start_minute,
            "shift_end_minute": vl.shift_end_minute,
            "is_available": vl.is_available,
            "max_hours": vl.max_hours,
            "assigned_hours": hours,
            "assignment_status": vl.assignment_status,
            "shifts": vs,
            "assigned_events_count": len(vs),
        })
    return out


@router.patch("/volunteers/{volunteer_id}/availability")
def update_volunteer_availability(
    volunteer_id: int,
    payload: VolunteerAvailabilityUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("admin", "organizer")),
):
    fest = get_active_festival(db, actor)
    vl = db.query(Volunteer).filter(Volunteer.id == volunteer_id, Volunteer.festival_id == fest.id).first()
    if not vl:
        raise HTTPException(status_code=404, detail="Volunteer not found.")
    vl.is_available = payload.is_available
    if not payload.is_available:
        vl.assignment_status = "Unavailable"
    elif vl.assignment_status == "Unavailable":
        vl.assignment_status = "Unassigned"
    log_audit(
        db=db,
        action="volunteer.availability_changed",
        entity_type="volunteer",
        entity_id=vl.volunteer_code,
        festival_id=fest.id,
        actor=actor,
        description=f"Volunteer {vl.volunteer_code} ({vl.name}) availability set to {payload.is_available}. Reason: {payload.reason}",
    )
    db.commit()
    return {"id": vl.id, "volunteer_code": vl.volunteer_code, "is_available": vl.is_available, "assignment_status": vl.assignment_status}


@router.get("/budget")
def get_budget_overview(
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    _block_volunteer(current_user)
    fest = get_active_festival(db, current_user)
    sponsors = db.query(Sponsor).filter(Sponsor.festival_id == fest.id).order_by(Sponsor.committed_amount.desc()).all()
    txns = (
        db.query(BudgetTransaction)
        .filter(BudgetTransaction.festival_id == fest.id)
        .order_by(BudgetTransaction.created_at.desc(), BudgetTransaction.id.desc())
        .all()
    )
    latest_rev = (
        db.query(ScheduleRevision)
        .filter(ScheduleRevision.festival_id == fest.id)
        .order_by(ScheduleRevision.revision_number.desc())
        .first()
    )
    disruptions = db.query(Disruption).filter(Disruption.festival_id == fest.id).order_by(Disruption.sequence_order).all()
    events = {e.id: e for e in db.query(Event).filter(Event.festival_id == fest.id).all()}

    total_op = 0.0
    total_venue = 0.0
    total_eq = 0.0
    total_sp = 0.0
    by_event = []
    by_category = defaultdict(float)

    if latest_rev:
        for snap in latest_rev.snapshots:
            if snap.status == "Cancelled":
                continue
            ev = events.get(snap.event_id)
            total_op += snap.operating_cost
            total_venue += snap.venue_cost
            total_eq += snap.equipment_cost
            sp_cost = max(0.0, snap.total_cost - snap.operating_cost - snap.venue_cost - snap.equipment_cost)
            total_sp += sp_cost
            cat = ev.category if ev else "Other"
            by_category[cat] += snap.total_cost
            by_event.append({
                "event_code": snap.event_code,
                "event_name": snap.event_name,
                "category": cat,
                "status": snap.status,
                "operating_cost": snap.operating_cost,
                "venue_cost": snap.venue_cost,
                "equipment_cost": snap.equipment_cost,
                "speaker_cost": round(sp_cost, 2),
                "total_cost": snap.total_cost,
            })

    total_spending = round(total_op + total_venue + total_eq + total_sp, 2)
    remaining_funds = round(fest.revised_budget - total_spending, 2)
    total_committed = sum(s.committed_amount for s in sponsors)
    total_withdrawn = sum(s.withdrawn_amount for s in sponsors)

    return {
        "initial_budget": fest.initial_budget,
        "revised_budget": fest.revised_budget,
        "total_sponsor_contributions": round(total_committed, 2),
        "total_sponsor_withdrawals": round(total_withdrawn, 2),
        "total_spending": total_spending,
        "remaining_funds": remaining_funds,
        "utilization_pct": round((total_spending / max(1.0, fest.revised_budget)) * 100.0, 1),
        "cost_breakdown": {
            "operating_costs": round(total_op, 2),
            "venue_costs": round(total_venue, 2),
            "equipment_costs": round(total_eq, 2),
            "speaker_fees": round(total_sp, 2),
        },
        "spending_by_category": [
            {"category": c, "amount": round(a, 2)}
            for c, a in sorted(by_category.items(), key=lambda x: -x[1])
        ],
        "spending_by_event": sorted(by_event, key=lambda x: -x["total_cost"]),
        "sponsors": [
            {
                "id": s.id,
                "sponsor_code": s.sponsor_code,
                "name": s.name,
                "tier": s.tier,
                "committed_amount": s.committed_amount,
                "withdrawn_amount": s.withdrawn_amount,
                "net_contribution": round(s.committed_amount - s.withdrawn_amount, 2),
                "status": s.status,
                "contact_name": s.contact_name,
            }
            for s in sponsors
        ],
        "crisis_financial_impact": [
            {
                "update_code": d.update_code,
                "title": d.title,
                "type": d.disruption_type,
                "financial_impact": d.financial_impact,
                "status": d.processing_status,
            }
            for d in disruptions if d.financial_impact > 0
        ],
        "transactions": [
            {
                "id": t.id,
                "transaction_code": t.transaction_code,
                "category": t.category,
                "description": t.description,
                "amount": t.amount,
                "previous_budget": t.previous_budget,
                "new_budget": t.new_budget,
                "recorded_by": t.recorded_by,
                "created_at": t.created_at.isoformat() if t.created_at else None,
            }
            for t in txns
        ],
    }


@router.post("/budget/transactions", status_code=status.HTTP_201_CREATED)
def record_budget_transaction(
    payload: BudgetAdjustRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("admin", "organizer")),
):
    fest = get_active_festival(db, actor)
    prev_b = fest.revised_budget
    new_b = round(prev_b + payload.amount, 2)
    if new_b < 0:
        raise HTTPException(status_code=400, detail="Budget cannot become negative.")
    fest.revised_budget = new_b
    txn_code = f"TXN-{db.query(BudgetTransaction).filter(BudgetTransaction.festival_id == fest.id).count() + 1:04d}"
    txn = BudgetTransaction(
        festival_id=fest.id,
        transaction_code=txn_code,
        category=payload.category,
        description=payload.description,
        amount=payload.amount,
        previous_budget=prev_b,
        new_budget=new_b,
        recorded_by=actor.email,
    )
    db.add(txn)
    log_audit(
        db=db,
        action="budget.adjusted",
        entity_type="budget",
        entity_id=txn_code,
        festival_id=fest.id,
        actor=actor,
        description=f"Budget adjusted by ₹{payload.amount:,.0f} (₹{prev_b:,.0f} → ₹{new_b:,.0f}). {payload.description}",
    )
    db.commit()
    return {"transaction_code": txn_code, "previous_budget": prev_b, "new_budget": new_b}


@router.post("/budget/events/{event_id}/cost")
def adjust_event_cost(
    event_id: int,
    payload: EventCostAdjustRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("admin", "organizer")),
):
    fest = get_active_festival(db, actor)
    ev = db.query(Event).filter(Event.id == event_id, Event.festival_id == fest.id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found.")
    if ev.is_locked_completed:
        raise HTTPException(status_code=409, detail="Cannot modify cost of a locked completed event.")
    old_total = ev.operating_cost + ev.equipment_cost
    if payload.operating_cost is not None:
        ev.operating_cost = payload.operating_cost
    if payload.equipment_cost is not None:
        ev.equipment_cost = payload.equipment_cost
    new_total = ev.operating_cost + ev.equipment_cost
    txn_code = f"TXN-{db.query(BudgetTransaction).filter(BudgetTransaction.festival_id == fest.id).count() + 1:04d}"
    db.add(BudgetTransaction(
        festival_id=fest.id,
        transaction_code=txn_code,
        category="Event Cost Revision",
        description=f"{ev.event_code} cost revised ₹{old_total:,.0f} → ₹{new_total:,.0f}. Reason: {payload.reason}",
        amount=-(new_total - old_total),
        previous_budget=fest.revised_budget,
        new_budget=fest.revised_budget,
        event_id=ev.id,
        recorded_by=actor.email,
    ))
    log_audit(
        db=db,
        action="event.cost_revised",
        entity_type="event",
        entity_id=ev.event_code,
        festival_id=fest.id,
        actor=actor,
        description=f"Revised {ev.event_code} cost from ₹{old_total:,.0f} to ₹{new_total:,.0f}. Reason: {payload.reason}",
    )
    db.commit()
    return {"event_code": ev.event_code, "old_cost": old_total, "new_cost": new_total, "transaction_code": txn_code}

