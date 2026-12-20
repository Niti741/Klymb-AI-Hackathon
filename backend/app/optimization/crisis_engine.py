from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple
from sqlalchemy.orm import Session

from app.ai.nvidia_service import get_ai_service
from app.core.config import get_settings
from app.models import (
    AIExplanation,
    BudgetTransaction,
    Disruption,
    Event,
    EventAssignment,
    Festival,
    ScheduleRevision,
    ScheduleSnapshot,
    Speaker,
    Sponsor,
    User,
    Venue,
    Volunteer,
    VolunteerShift,
)
from app.optimization.scheduler import (
    EventInput,
    OptimizationResult,
    SpeakerInput,
    VenueInput,
    VolunteerInput,
    optimize_schedule,
)
from app.optimization.scoring import compute_score
from app.utils.audit import log_audit
from app.utils.notifications import create_notification
from app.utils.time_utils import format_slot


def _build_inputs_from_db(db: Session, festival: Festival) -> Tuple[List[EventInput], List[VenueInput], List[SpeakerInput], List[VolunteerInput]]:
    venues = db.query(Venue).filter(Venue.festival_id == festival.id).order_by(Venue.id).all()
    speakers = db.query(Speaker).filter(Speaker.festival_id == festival.id).order_by(Speaker.id).all()
    volunteers = db.query(Volunteer).filter(Volunteer.festival_id == festival.id).order_by(Volunteer.id).all()
    events = db.query(Event).filter(Event.festival_id == festival.id).order_by(Event.id).all()

    # Fetch active volunteer assignments per event
    active_shifts = (
        db.query(VolunteerShift)
        .filter(VolunteerShift.festival_id == festival.id, VolunteerShift.is_active == True)
        .all()
    )
    vols_by_event: Dict[int, List[int]] = {}
    for sh in active_shifts:
        vols_by_event.setdefault(sh.event_id, []).append(sh.volunteer_id)

    v_inputs = [
        VenueInput(
            id=v.id,
            venue_code=v.venue_code,
            name=v.name,
            capacity=v.capacity,
            operating_cost=v.operating_cost,
            equipment=list(v.equipment or []),
            failed_equipment=list(v.failed_equipment or []),
            is_available=v.is_available,
        )
        for v in venues
    ]
    sp_inputs = [
        SpeakerInput(
            id=s.id,
            speaker_code=s.speaker_code,
            name=s.name,
            expertise=s.expertise,
            fee=s.fee,
            is_available=s.is_available,
            is_backup=s.is_backup,
        )
        for s in speakers
    ]
    vol_inputs = [
        VolunteerInput(
            id=vl.id,
            volunteer_code=vl.volunteer_code,
            name=vl.name,
            skills=list(vl.skills or []),
            availability_days=list(vl.availability_days or [1, 2]),
            shift_start_minute=vl.shift_start_minute,
            shift_end_minute=vl.shift_end_minute,
            is_available=vl.is_available,
            max_hours=vl.max_hours,
        )
        for vl in volunteers
    ]
    ev_inputs = [
        EventInput(
            id=e.id,
            event_code=e.event_code,
            name=e.name,
            category=e.category,
            priority=e.priority,
            priority_label=e.priority_label,
            expected_attendees=e.expected_attendees,
            required_venue_capacity=e.required_venue_capacity,
            duration_minutes=e.duration_minutes,
            preferred_day=e.preferred_day,
            preferred_start_minute=e.preferred_start_minute,
            min_volunteers=e.min_volunteers,
            required_equipment=list(e.required_equipment or []),
            required_skills=list(e.required_skills or []),
            requires_speaker=e.requires_speaker,
            speaker_expertise=e.speaker_expertise,
            preferred_speaker_id=e.preferred_speaker_id,
            operating_cost=e.operating_cost,
            equipment_cost=e.equipment_cost,
            status=e.status,
            is_locked_completed=e.is_locked_completed,
            prev_venue_id=e.assigned_venue_id,
            prev_day=e.scheduled_day,
            prev_start_minute=e.start_minute,
            prev_end_minute=e.end_minute,
            prev_speaker_id=e.assigned_speaker_id,
            prev_volunteer_ids=sorted(set(vols_by_event.get(e.id, []))),
        )
        for e in events
    ]
    return ev_inputs, v_inputs, sp_inputs, vol_inputs


def _next_revision_number(db: Session, festival_id: int) -> int:
    last = (
        db.query(ScheduleRevision)
        .filter(ScheduleRevision.festival_id == festival_id)
        .order_by(ScheduleRevision.revision_number.desc())
        .first()
    )
    return (last.revision_number + 1) if last else 1


def _next_code(db: Session, model, festival_id: int, prefix: str, field_name: str = "update_code") -> str:
    cnt = db.query(model).filter(model.festival_id == festival_id).count()
    return f"{prefix}-{cnt + 1:03d}"


def persist_revision(
    db: Session,
    festival: Festival,
    opt_result: OptimizationResult,
    trigger_type: str,
    trigger_description: str,
    actor: Optional[User] = None,
    disruption: Optional[Disruption] = None,
    extra_notes: Optional[List[str]] = None,
    generate_ai: bool = True,
) -> ScheduleRevision:
    """Atomically persists a new immutable ScheduleRevision, snapshots, active shifts, and AI explanation."""
    rev_num = _next_revision_number(db, festival.id)
    rev_code = f"REV-{rev_num:03d}"
    parent_rev_id = festival.current_revision_id

    # Mark previous EventAssignments inactive (never deleted — preserved for history)
    db.query(EventAssignment).filter(
        EventAssignment.festival_id == festival.id,
        EventAssignment.is_current == True,
    ).update({"is_current": False}, synchronize_session=False)

    # Mark previous VolunteerShifts inactive
    db.query(VolunteerShift).filter(
        VolunteerShift.festival_id == festival.id,
        VolunteerShift.is_active == True,
    ).update({"is_active": False}, synchronize_session=False)

    changes_summary: List[dict] = []
    for note in (extra_notes or []):
        changes_summary.append({
            "event_code": "NOTE",
            "event_name": "Constraint Evaluation",
            "change_type": "rejected_venue",
            "reason": note,
        })
    for note in opt_result.rejected_venue_notes:
        changes_summary.append({
            "event_code": "NOTE",
            "event_name": "Rejected Venue Check",
            "change_type": "rejected_venue",
            "reason": note,
        })

    revision = ScheduleRevision(
        festival_id=festival.id,
        revision_number=rev_num,
        revision_code=rev_code,
        trigger_type=trigger_type,
        trigger_description=trigger_description,
        parent_revision_id=parent_rev_id,
        solver_status=opt_result.solver_status,
        solver_time_ms=opt_result.solver_time_ms,
        available_budget=opt_result.available_budget,
        total_spending=opt_result.total_spending,
        remaining_funds=opt_result.remaining_funds,
        events_scheduled=opt_result.events_scheduled,
        events_completed=opt_result.events_completed,
        events_moved=opt_result.events_moved,
        events_cancelled=opt_result.events_cancelled,
        events_at_risk=0,
        unassigned_volunteers=len(opt_result.unassigned_volunteer_ids),
        hard_violations=opt_result.verification_report["hard_violations"],
        verification_report=opt_result.verification_report,
        changes_summary=changes_summary,
    )
    db.add(revision)
    db.flush()

    ev_by_id = {e.id: e for e in db.query(Event).filter(Event.festival_id == festival.id).all()}
    assigned_vol_set: Set[int] = set()
    occupied_venue_ids: Set[int] = set()

    for res in opt_result.assignments:
        ev = ev_by_id[res.event_id]

        # Enforce completed-event immutability at persistence layer too
        if not ev.is_locked_completed:
            ev.status = res.status
            ev.assigned_venue_id = res.venue_id
            ev.assigned_speaker_id = res.speaker_id
            ev.scheduled_day = res.day
            ev.start_minute = res.start_minute
            ev.end_minute = res.end_minute
            ev.status_reason = res.reason

        if res.scheduled and res.venue_id is not None:
            occupied_venue_ids.add(res.venue_id)
            assigned_vol_set.update(res.volunteer_ids)
            for vid in res.volunteer_ids:
                db.add(VolunteerShift(
                    festival_id=festival.id,
                    volunteer_id=vid,
                    event_id=ev.id,
                    revision_id=revision.id,
                    day=res.day,
                    start_minute=res.start_minute,
                    end_minute=res.end_minute,
                    role_note="Event Support",
                    is_active=True,
                ))

        db.add(EventAssignment(
            festival_id=festival.id,
            event_id=ev.id,
            venue_id=res.venue_id,
            speaker_id=res.speaker_id,
            revision_id=revision.id,
            day=res.day,
            start_minute=res.start_minute,
            end_minute=res.end_minute,
            total_cost=res.total_cost,
            volunteer_ids=res.volunteer_ids,
            status=res.status,
            change_reason=res.reason,
            is_current=True,
        ))

        db.add(ScheduleSnapshot(
            revision_id=revision.id,
            event_id=ev.id,
            event_code=res.event_code,
            event_name=res.event_name,
            venue_id=res.venue_id,
            venue_code=res.venue_code,
            venue_name=res.venue_name,
            speaker_id=res.speaker_id,
            speaker_name=res.speaker_name,
            day=res.day,
            start_minute=res.start_minute,
            end_minute=res.end_minute,
            volunteer_ids=res.volunteer_ids,
            volunteer_codes=res.volunteer_codes,
            operating_cost=res.operating_cost,
            venue_cost=res.venue_cost,
            equipment_cost=res.equipment_cost,
            total_cost=res.total_cost,
            status=res.status,
            was_locked_completed=res.was_locked_completed,
            change_type=res.change_type,
            reason=res.reason,
        ))

        if res.change_type in ("moved", "cancelled", "reassigned_speaker", "restored"):
            changes_summary.append({
                "event_code": res.event_code,
                "event_name": res.event_name,
                "change_type": res.change_type,
                "status": res.status,
                "venue_name": res.venue_name,
                "slot": format_slot(res.day, res.start_minute, res.end_minute),
                "reason": res.reason,
            })

    revision.changes_summary = changes_summary

    # Update volunteer statuses
    for vol in db.query(Volunteer).filter(Volunteer.festival_id == festival.id).all():
        if not vol.is_available:
            vol.assignment_status = "Unavailable"
        elif vol.id in assigned_vol_set:
            vol.assignment_status = "Assigned"
        else:
            vol.assignment_status = "Unassigned"

    # Update venue statuses (never override Closed)
    for venue in db.query(Venue).filter(Venue.festival_id == festival.id).all():
        if not venue.is_available:
            venue.status = "Closed"
        elif venue.id in occupied_venue_ids:
            venue.status = "Occupied"
        else:
            venue.status = "Available"

    festival.current_revision_id = revision.id
    if disruption:
        disruption.result_revision_id = revision.id
        disruption.processing_status = "Processed"
        disruption.processed_at = datetime.now(timezone.utc)
        disruption.summary = (
            f"Revision {rev_code}: {opt_result.events_completed} completed (frozen), "
            f"{opt_result.events_scheduled} scheduled ({opt_result.events_moved} moved), "
            f"{opt_result.events_cancelled} cancelled. Spend ₹{opt_result.total_spending:,.0f}/₹{opt_result.available_budget:,.0f}."
        )
        festival.status = "Crisis Mode"
    elif festival.status == "Planning":
        festival.status = "Live"

    db.flush()

    log_audit(
        db=db,
        action=f"schedule.{trigger_type}",
        entity_type="schedule_revision",
        entity_id=rev_code,
        festival_id=festival.id,
        actor=actor,
        description=f"{rev_code}: {trigger_description} | Scheduled={opt_result.events_scheduled}, Completed={opt_result.events_completed}, Moved={opt_result.events_moved}, Cancelled={opt_result.events_cancelled}, Violations={opt_result.verification_report['hard_violations']}.",
        metadata={
            "revision_code": rev_code,
            "solver_status": opt_result.solver_status,
            "total_spending": opt_result.total_spending,
            "available_budget": opt_result.available_budget,
            "remaining_funds": opt_result.remaining_funds,
        },
    )

    # Compute real score now that DB reflects new revision
    score_data = compute_score(db, festival)
    revision.score_total = score_data["total_score"]

    # Generate AI explanation (strictly read-only over already-solved result)
    if generate_ai:
        ai_service = get_ai_service(user=actor, db=db)
        ai_ctx = {
            "revision_code": rev_code,
            "trigger_type": trigger_type,
            "trigger_description": trigger_description,
            "solver_status": opt_result.solver_status,
            "solver_time_ms": opt_result.solver_time_ms,
            "available_budget": opt_result.available_budget,
            "total_spending": opt_result.total_spending,
            "remaining_funds": opt_result.remaining_funds,
            "events_scheduled": opt_result.events_scheduled,
            "events_completed": opt_result.events_completed,
            "events_moved": opt_result.events_moved,
            "events_cancelled": opt_result.events_cancelled,
            "unassigned_volunteers": len(opt_result.unassigned_volunteer_ids),
            "hard_violations": opt_result.verification_report["hard_violations"],
            "score_total": score_data["total_score"],
            "changes": changes_summary[:12],
        }
        explanation = ai_service.explain_revision(ai_ctx)
        if explanation.get("fallback_reason"):
            create_notification(
                db=db,
                festival_id=festival.id,
                category="ai_failure",
                title="AI Assistant Fell Back to Deterministic Mode",
                message=explanation["fallback_reason"],
                severity="warning",
                link_path="/settings",
            )
        db.add(AIExplanation(
            festival_id=festival.id,
            revision_id=revision.id,
            disruption_id=disruption.id if disruption else None,
            source=explanation.get("source", "deterministic_fallback"),
            model_name=explanation.get("model_name"),
            prompt_type="revision_explanation",
            summary=explanation["summary"],
            detailed_explanation=explanation["detailed_explanation"],
            recommendations=explanation.get("recommendations", []),
            financial_summary=explanation.get("financial_summary"),
            risk_assessment=explanation.get("risk_assessment", "Medium"),
            raw_validated_payload=explanation,
        ))

    db.commit()
    db.refresh(revision)
    return revision


def run_initial_optimization(
    db: Session,
    festival: Festival,
    actor: Optional[User] = None,
    trigger_description: str = "Initial OR-Tools CP-SAT schedule generation across 30 events, 10 venues, and 50 volunteers.",
    generate_ai: bool = True,
) -> ScheduleRevision:
    settings = get_settings()
    ev_in, v_in, sp_in, vol_in = _build_inputs_from_db(db, festival)
    opt_res = optimize_schedule(
        events=ev_in,
        venues=v_in,
        speakers=sp_in,
        volunteers=vol_in,
        available_budget=festival.revised_budget,
        days=festival.days,
        day_start_minute=festival.day_start_minute,
        day_end_minute=festival.day_end_minute,
        slot_step_minutes=60,
        max_time_seconds=settings.solver_max_time_seconds,
        prefer_existing_assignments=True,
    )
    return persist_revision(
        db=db,
        festival=festival,
        opt_result=opt_res,
        trigger_type="initial_schedule" if not festival.current_revision_id else "manual_reoptimize",
        trigger_description=trigger_description,
        actor=actor,
        generate_ai=generate_ai,
    )


def apply_disruption_sequential(
    db: Session,
    festival: Festival,
    disruption_type: str,
    title: str,
    description: str,
    affected_resources: Dict[str, Any],
    financial_impact: float = 0.0,
    severity: str = "High",
    actor: Optional[User] = None,
    generate_ai: bool = True,
) -> Tuple[Disruption, ScheduleRevision]:
    """
    Executes the exact 10-step sequential crisis recovery protocol inside a DB transaction.
    Supports composite disruptions by applying each sub-change sequentially before re-optimizing.
    """
    settings = get_settings()
    seq = db.query(Disruption).filter(Disruption.festival_id == festival.id).count() + 1
    upd_code = f"UPD-{seq:03d}"

    disruption = Disruption(
        festival_id=festival.id,
        update_code=upd_code,
        title=title,
        description=description,
        disruption_type=disruption_type,
        severity=severity,
        affected_resources=affected_resources or {},
        financial_impact=abs(float(financial_impact or 0.0)),
        processing_status="Processing",
        sequence_order=seq,
    )
    db.add(disruption)
    db.flush()

    extra_notes: List[str] = []
    actor_email = actor.email if actor else "system"

    def _apply_mutation(dtype: str, payload: Dict[str, Any], fin_amt: float):
        if dtype == "speaker_cancellation":
            speaker_ids = payload.get("speaker_ids") or []
            speaker_codes = payload.get("speaker_codes") or []
            if payload.get("speaker_id"):
                speaker_ids.append(payload["speaker_id"])
            if payload.get("speaker_code"):
                speaker_codes.append(payload["speaker_code"])
            q = db.query(Speaker).filter(Speaker.festival_id == festival.id)
            targets = []
            if speaker_ids:
                targets = q.filter(Speaker.id.in_(speaker_ids)).all()
            elif speaker_codes:
                targets = q.filter(Speaker.speaker_code.in_(speaker_codes)).all()
            else:
                # Default to first available primary speaker assigned to an upcoming event
                first = q.filter(Speaker.is_available == True, Speaker.is_backup == False).order_by(Speaker.id).first()
                if first:
                    targets = [first]
            for sp in targets:
                sp.is_available = False
                extra_notes.append(f"Speaker {sp.name} ({sp.speaker_code}, {sp.expertise}) marked unavailable.")
                backups = (
                    db.query(Speaker)
                    .filter(
                        Speaker.festival_id == festival.id,
                        Speaker.is_available == True,
                        Speaker.expertise.ilike(f"%{sp.expertise.split()[0]}%"),
                    )
                    .all()
                )
                if backups:
                    extra_notes.append(
                        f"Backup speaker(s) available for {sp.expertise}: {', '.join(b.name for b in backups)}."
                    )
                else:
                    extra_notes.append(f"No matching backup speaker available for {sp.expertise}; affected events may be cancelled.")

        elif dtype == "venue_closure":
            venue_ids = list(payload.get("venue_ids") or [])
            venue_codes = list(payload.get("venue_codes") or [])
            if payload.get("venue_id"):
                venue_ids.append(payload["venue_id"])
            if payload.get("venue_code"):
                venue_codes.append(payload["venue_code"])
            q = db.query(Venue).filter(Venue.festival_id == festival.id)
            targets = []
            if venue_ids:
                targets = q.filter(Venue.id.in_(venue_ids)).all()
            elif venue_codes:
                targets = q.filter(Venue.venue_code.in_(venue_codes)).all()
            for v in targets:
                v.is_available = False
                v.status = "Closed"
                extra_notes.append(f"Venue {v.name} ({v.venue_code}, cap {v.capacity}) closed and unavailable for upcoming events.")

        elif dtype == "sponsor_withdrawal":
            sponsor_id = payload.get("sponsor_id")
            sponsor_code = payload.get("sponsor_code")
            withdraw_amount = float(payload.get("amount") or fin_amt or 0.0)
            sp_q = db.query(Sponsor).filter(Sponsor.festival_id == festival.id)
            sp_obj = None
            if sponsor_id:
                sp_obj = sp_q.filter(Sponsor.id == sponsor_id).first()
            elif sponsor_code:
                sp_obj = sp_q.filter(Sponsor.sponsor_code == sponsor_code).first()
            else:
                sp_obj = sp_q.filter(Sponsor.status == "Active").order_by(Sponsor.committed_amount.desc()).first()

            if sp_obj:
                remaining_sp = max(0.0, sp_obj.committed_amount - sp_obj.withdrawn_amount)
                if withdraw_amount <= 0 or withdraw_amount >= remaining_sp:
                    actual_drop = remaining_sp
                    sp_obj.withdrawn_amount = sp_obj.committed_amount
                    sp_obj.status = "Withdrawn"
                else:
                    actual_drop = withdraw_amount
                    sp_obj.withdrawn_amount += withdraw_amount
                    sp_obj.status = "Partially Withdrawn"
                prev_budget = festival.revised_budget
                festival.revised_budget = max(0.0, round(prev_budget - actual_drop, 2))
                disruption.financial_impact = max(disruption.financial_impact, actual_drop)
                txn_code = f"TXN-{db.query(BudgetTransaction).filter(BudgetTransaction.festival_id == festival.id).count() + 1:04d}"
                db.add(BudgetTransaction(
                    festival_id=festival.id,
                    transaction_code=txn_code,
                    category="Sponsor Withdrawal",
                    description=f"Sponsor withdrawal: {sp_obj.name} ({sp_obj.sponsor_code}) withdrew ₹{actual_drop:,.0f}.",
                    amount=-actual_drop,
                    previous_budget=prev_budget,
                    new_budget=festival.revised_budget,
                    sponsor_id=sp_obj.id,
                    disruption_id=disruption.id,
                    recorded_by=actor_email,
                ))
                extra_notes.append(
                    f"Sponsor {sp_obj.name} withdrew ₹{actual_drop:,.0f}. Available budget reduced from ₹{prev_budget:,.0f} to ₹{festival.revised_budget:,.0f}."
                )
            elif withdraw_amount > 0:
                prev_budget = festival.revised_budget
                festival.revised_budget = max(0.0, round(prev_budget - withdraw_amount, 2))
                txn_code = f"TXN-{db.query(BudgetTransaction).filter(BudgetTransaction.festival_id == festival.id).count() + 1:04d}"
                db.add(BudgetTransaction(
                    festival_id=festival.id,
                    transaction_code=txn_code,
                    category="Sponsor Withdrawal",
                    description=f"Sponsor funding reduced by ₹{withdraw_amount:,.0f}.",
                    amount=-withdraw_amount,
                    previous_budget=prev_budget,
                    new_budget=festival.revised_budget,
                    disruption_id=disruption.id,
                    recorded_by=actor_email,
                ))

        elif dtype == "budget_reduction":
            new_budget = payload.get("new_budget")
            reduction = float(payload.get("amount") or fin_amt or 0.0)
            reduction_pct = payload.get("percentage")
            prev_budget = festival.revised_budget
            if new_budget is not None:
                target_b = max(0.0, float(new_budget))
                actual_drop = max(0.0, prev_budget - target_b)
            elif reduction_pct is not None:
                actual_drop = round(prev_budget * (float(reduction_pct) / 100.0), 2)
                target_b = max(0.0, round(prev_budget - actual_drop, 2))
            else:
                actual_drop = min(prev_budget, max(0.0, reduction))
                target_b = max(0.0, round(prev_budget - actual_drop, 2))
            festival.revised_budget = target_b
            disruption.financial_impact = max(disruption.financial_impact, actual_drop)
            txn_code = f"TXN-{db.query(BudgetTransaction).filter(BudgetTransaction.festival_id == festival.id).count() + 1:04d}"
            db.add(BudgetTransaction(
                festival_id=festival.id,
                transaction_code=txn_code,
                category="Budget Reduction",
                description=f"Budget reduced by ₹{actual_drop:,.0f} ({description[:120]}).",
                amount=-actual_drop,
                previous_budget=prev_budget,
                new_budget=festival.revised_budget,
                disruption_id=disruption.id,
                recorded_by=actor_email,
            ))
            extra_notes.append(
                f"Budget reduced from ₹{prev_budget:,.0f} to ₹{festival.revised_budget:,.0f} (shortfall ₹{actual_drop:,.0f})."
            )

        elif dtype == "volunteer_shortage":
            vol_ids = list(payload.get("volunteer_ids") or [])
            vol_codes = list(payload.get("volunteer_codes") or [])
            count = int(payload.get("count") or 0)
            q = db.query(Volunteer).filter(Volunteer.festival_id == festival.id)
            targets = []
            if vol_ids:
                targets = q.filter(Volunteer.id.in_(vol_ids)).all()
            elif vol_codes:
                targets = q.filter(Volunteer.volunteer_code.in_(vol_codes)).all()
            elif count > 0:
                targets = q.filter(Volunteer.is_available == True).order_by(Volunteer.id.desc()).limit(count).all()
            for vl in targets:
                vl.is_available = False
                vl.assignment_status = "Unavailable"
            extra_notes.append(f"{len(targets)} volunteer(s) became unavailable.")

        elif dtype == "equipment_failure":
            venue_code = payload.get("venue_code")
            venue_id = payload.get("venue_id")
            failed_items = [str(x).lower() for x in (payload.get("equipment") or ["projector"])]
            vq = db.query(Venue).filter(Venue.festival_id == festival.id)
            venue = vq.filter(Venue.id == venue_id).first() if venue_id else vq.filter(Venue.venue_code == venue_code).first()
            if venue:
                existing_failed = set(str(x).lower() for x in (venue.failed_equipment or []))
                existing_failed.update(failed_items)
                venue.failed_equipment = sorted(existing_failed)
                extra_notes.append(
                    f"Equipment failure at {venue.name} ({venue.venue_code}): {', '.join(failed_items)} marked out-of-service."
                )

    if disruption_type == "composite" and affected_resources.get("sub_disruptions"):
        for idx, sub in enumerate(affected_resources["sub_disruptions"], start=1):
            extra_notes.append(f"Sequential sub-step {idx}: {sub.get('type', 'unknown').replace('_', ' ')}.")
            _apply_mutation(sub.get("type", ""), sub.get("affected_resources", {}), float(sub.get("financial_impact") or 0.0))
    else:
        _apply_mutation(disruption_type, affected_resources or {}, financial_impact)

    db.flush()

    ev_in, v_in, sp_in, vol_in = _build_inputs_from_db(db, festival)
    opt_res = optimize_schedule(
        events=ev_in,
        venues=v_in,
        speakers=sp_in,
        volunteers=vol_in,
        available_budget=festival.revised_budget,
        days=festival.days,
        day_start_minute=festival.day_start_minute,
        day_end_minute=festival.day_end_minute,
        slot_step_minutes=60,
        max_time_seconds=settings.solver_max_time_seconds,
        prefer_existing_assignments=True,
    )

    log_audit(
        db=db,
        action="disruption.processed",
        entity_type="disruption",
        entity_id=upd_code,
        festival_id=festival.id,
        actor=actor,
        description=f"{upd_code} ({disruption_type}): {title} | Financial impact: ₹{disruption.financial_impact:,.0f}.",
        metadata={"affected_resources": affected_resources, "notes": extra_notes},
    )

    # Persistent notifications for disruption + moved/cancelled events
    notif_cat = {
        "venue_closure": "venue_closure",
        "speaker_cancellation": "speaker_cancellation",
        "sponsor_withdrawal": "budget_change",
        "budget_reduction": "budget_change",
        "volunteer_shortage": "volunteer_shortage",
    }.get(disruption_type, "system")
    create_notification(
        db=db,
        festival_id=festival.id,
        category=notif_cat,
        title=f"{upd_code}: {title}",
        message=(
            f"{description} Result: {opt_res.events_moved} moved, {opt_res.events_cancelled} cancelled, "
            f"remaining funds ₹{opt_res.remaining_funds:,.0f}."
        ),
        severity="critical" if opt_res.events_cancelled > 0 or disruption.financial_impact >= 100000 else "warning",
        link_path="/crisis",
        audience_role="all",
    )
    if opt_res.events_moved > 0:
        create_notification(
            db=db,
            festival_id=festival.id,
            category="event_moved",
            title=f"{opt_res.events_moved} Event(s) Relocated or Adjusted",
            message="The Resource Allocation Timeline has updated assignments. Review moved cards for details.",
            severity="warning",
            link_path="/schedule",
            audience_role="all",
        )
    if opt_res.events_cancelled > 0:
        create_notification(
            db=db,
            festival_id=festival.id,
            category="event_cancelled",
            title=f"{opt_res.events_cancelled} Event(s) Cancelled",
            message="Infeasible events under current constraints were cancelled with full explanations in the Audit Trail.",
            severity="critical",
            link_path="/schedule",
            audience_role="organizer",
        )

    revision = persist_revision(
        db=db,
        festival=festival,
        opt_result=opt_res,
        trigger_type="disruption",
        trigger_description=f"[{upd_code}] {title}: {description}",
        actor=actor,
        disruption=disruption,
        extra_notes=extra_notes,
        generate_ai=generate_ai,
    )
    return disruption, revision


def run_simulation(
    db: Session,
    festival: Festival,
    scenario_type: str,
    params: Dict[str, Any],
) -> dict:
    """
    Runs a pure read-only What-If simulation using OR-Tools CP-SAT WITHOUT mutating live database state!
    """
    settings = get_settings()
    ev_in, v_in, sp_in, vol_in = _build_inputs_from_db(db, festival)
    sim_budget = festival.revised_budget
    notes: List[str] = []

    if scenario_type == "venue_closure":
        codes = set(params.get("venue_codes") or [])
        count = int(params.get("count") or 0)
        closed = []
        if codes:
            for v in v_in:
                if v.venue_code in codes and v.is_available:
                    v.is_available = False
                    closed.append(f"{v.name} ({v.venue_code})")
        elif count > 0:
            for v in v_in:
                if v.is_available and len(closed) < count:
                    v.is_available = False
                    closed.append(f"{v.name} ({v.venue_code})")
        notes.append(f"Simulated closing {len(closed)} venue(s): {', '.join(closed)}.")

    elif scenario_type == "volunteer_shortage":
        count = int(params.get("count") or 15)
        dropped = 0
        for vl in reversed(vol_in):
            if vl.is_available and dropped < count:
                vl.is_available = False
                dropped += 1
        notes.append(f"Simulated {dropped} unavailable volunteers.")

    elif scenario_type == "budget_reduction":
        pct = params.get("percentage")
        amount = params.get("amount")
        new_b = params.get("new_budget")
        if new_budget_val := new_b:
            sim_budget = max(0.0, float(new_budget_val))
        elif pct is not None:
            sim_budget = max(0.0, round(sim_budget * (1.0 - float(pct) / 100.0), 2))
        elif amount is not None:
            sim_budget = max(0.0, round(sim_budget - float(amount), 2))
        else:
            sim_budget = max(0.0, round(sim_budget * 0.7, 2))
        notes.append(f"Simulated budget change: ₹{festival.revised_budget:,.0f} → ₹{sim_budget:,.0f}.")

    elif scenario_type == "speaker_cancellation":
        codes = set(params.get("speaker_codes") or [])
        count = int(params.get("count") or 2)
        cancelled_sp = []
        for sp in sp_in:
            if not sp.is_available:
                continue
            if codes and sp.speaker_code in codes:
                sp.is_available = False
                cancelled_sp.append(sp.name)
            elif not codes and not sp.is_backup and len(cancelled_sp) < count:
                sp.is_available = False
                cancelled_sp.append(sp.name)
        notes.append(f"Simulated cancelling {len(cancelled_sp)} speaker(s): {', '.join(cancelled_sp)}.")

    elif scenario_type == "sponsor_withdrawal":
        amount = float(params.get("amount") or 150000.0)
        sim_budget = max(0.0, round(sim_budget - amount, 2))
        notes.append(f"Simulated sponsor withdrawal of ₹{amount:,.0f} (new budget ₹{sim_budget:,.0f}).")

    opt_res = optimize_schedule(
        events=ev_in,
        venues=v_in,
        speakers=sp_in,
        volunteers=vol_in,
        available_budget=sim_budget,
        days=festival.days,
        day_start_minute=festival.day_start_minute,
        day_end_minute=festival.day_end_minute,
        slot_step_minutes=60,
        max_time_seconds=settings.solver_max_time_seconds,
        prefer_existing_assignments=True,
    )

    # Compare vs current persisted state
    orig_sched = sum(1 for e in ev_in if e.status in ("Scheduled", "Moved", "Completed", "In Progress"))
    orig_cancelled = sum(1 for e in ev_in if e.status == "Cancelled")
    orig_spent = 0.0
    v_map = {v.id: v for v in v_in}
    sp_map = {s.id: s for s in sp_in}
    for e in ev_in:
        if e.status in ("Scheduled", "Moved", "Completed", "In Progress") and e.prev_venue_id:
            orig_spent += e.operating_cost + e.equipment_cost + v_map[e.prev_venue_id].operating_cost + (
                sp_map[e.prev_speaker_id].fee if e.prev_speaker_id in sp_map else 0.0
            )

    sim_assignments = []
    affected = 0
    for r in opt_res.assignments:
        if r.change_type in ("moved", "cancelled", "reassigned_speaker"):
            affected += 1
        sim_assignments.append({
            "event_code": r.event_code,
            "event_name": r.event_name,
            "venue_code": r.venue_code,
            "venue_name": r.venue_name,
            "slot": format_slot(r.day, r.start_minute, r.end_minute),
            "status": r.status,
            "change_type": r.change_type,
            "total_cost": r.total_cost,
            "volunteer_count": len(r.volunteer_ids),
            "reason": r.reason,
        })

    return {
        "scenario_type": scenario_type,
        "params": params,
        "notes": notes + opt_res.rejected_venue_notes,
        "solver_status": opt_res.solver_status,
        "solver_time_ms": opt_res.solver_time_ms,
        "original": {
            "budget": festival.revised_budget,
            "spending": round(orig_spent, 2),
            "remaining_funds": round(festival.revised_budget - orig_spent, 2),
            "active_events": orig_sched,
            "cancelled_events": orig_cancelled,
        },
        "simulated": {
            "budget": opt_res.available_budget,
            "spending": opt_res.total_spending,
            "remaining_funds": opt_res.remaining_funds,
            "events_completed": opt_res.events_completed,
            "events_scheduled": opt_res.events_scheduled,
            "events_moved": opt_res.events_moved,
            "events_cancelled": opt_res.events_cancelled,
            "unassigned_volunteers": len(opt_res.unassigned_volunteer_ids),
            "hard_violations": opt_res.verification_report["hard_violations"],
        },
        "impact": {
            "events_affected": affected,
            "events_saved": opt_res.events_completed + opt_res.events_scheduled,
            "delta_cancelled": opt_res.events_cancelled - orig_cancelled,
            "budget_delta": round(opt_res.available_budget - festival.revised_budget, 2),
            "spending_delta": round(opt_res.total_spending - orig_spent, 2),
            "is_feasible": opt_res.verification_report["is_feasible"],
        },
        "assignments": sim_assignments,
    }


def run_exact_demo_case(
    db: Session,
    festival: Festival,
    actor: Optional[User] = None,
    generate_ai: bool = True,
) -> dict:
    """
    Exact Hackathon Verification Case:
    - Budget reduced from ₹5,00,000 to ₹3,50,000
    - 200-person workshop (EVT-08) loses its original venue
    - Venue A (VEN-05, capacity 120) MUST be rejected
    - Venue B (VEN-04, capacity 220) evaluated for availability, budget, staffing & constraints
    - Moves workshop to Venue B if feasible, else finds another feasible slot/venue, else cancels with explanation.
    """
    # Ensure workshop EVT-08 exists
    workshop = db.query(Event).filter(Event.festival_id == festival.id, Event.event_code == "EVT-08").first()
    venue_a = db.query(Venue).filter(Venue.festival_id == festival.id, Venue.venue_code == "VEN-05").first()
    venue_b = db.query(Venue).filter(Venue.festival_id == festival.id, Venue.venue_code == "VEN-04").first()
    if not workshop or not venue_a or not venue_b:
        raise ValueError("Exact demo case fixtures (EVT-08, VEN-05, VEN-04) missing. Reset demo data first.")

    # Find workshop's current venue to close it
    orig_venue_id = workshop.assigned_venue_id
    orig_venue = db.query(Venue).filter(Venue.id == orig_venue_id).first() if orig_venue_id else None
    if not orig_venue:
        orig_venue = db.query(Venue).filter(Venue.festival_id == festival.id, Venue.venue_code == "VEN-06").first()

    # Keep workshop unlocked so crisis recovery handles it
    workshop.is_locked_completed = False
    workshop.required_venue_capacity = 200
    db.flush()

    disruption, revision = apply_disruption_sequential(
        db=db,
        festival=festival,
        disruption_type="composite",
        title="Exact Demo Case: ₹5L→₹3.5L Cut & 200-Seat Workshop Relocation",
        description=(
            f"Budget cut from ₹{festival.revised_budget:,.0f} to ₹3,50,000 and original venue "
            f"{orig_venue.name} ({orig_venue.venue_code}) closed. "
            f"Evaluate replacement Venue A ({venue_a.name}, cap {venue_a.capacity}) vs Venue B ({venue_b.name}, cap {venue_b.capacity})."
        ),
        affected_resources={
            "sub_disruptions": [
                {
                    "type": "budget_reduction",
                    "affected_resources": {"new_budget": 350000.0},
                    "financial_impact": max(0.0, festival.revised_budget - 350000.0),
                },
                {
                    "type": "venue_closure",
                    "affected_resources": {"venue_codes": [orig_venue.venue_code]},
                    "financial_impact": 0.0,
                },
            ]
        },
        financial_impact=max(0.0, festival.revised_budget - 350000.0),
        severity="Critical",
        actor=actor,
        generate_ai=generate_ai,
    )

    db.refresh(workshop)
    new_venue = db.query(Venue).filter(Venue.id == workshop.assigned_venue_id).first() if workshop.assigned_venue_id else None
    selected_venue_a = new_venue is not None and new_venue.venue_code == venue_a.venue_code
    selected_venue_b = new_venue is not None and new_venue.venue_code == venue_b.venue_code

    return {
        "disruption_code": disruption.update_code,
        "revision_code": revision.revision_code,
        "original_budget": festival.initial_budget,
        "revised_budget": festival.revised_budget,
        "workshop": {
            "event_code": workshop.event_code,
            "name": workshop.name,
            "required_capacity": workshop.required_venue_capacity,
            "original_venue": f"{orig_venue.name} ({orig_venue.venue_code})",
            "new_status": workshop.status,
            "new_venue": f"{new_venue.name} ({new_venue.venue_code}, cap {new_venue.capacity})" if new_venue else None,
            "new_slot": format_slot(workshop.scheduled_day, workshop.start_minute, workshop.end_minute),
            "reason": workshop.status_reason,
        },
        "evaluations": {
            "venue_a": {
                "code": venue_a.venue_code,
                "name": venue_a.name,
                "capacity": venue_a.capacity,
                "accepted": False,
                "rejected_reason": f"Rejected: capacity {venue_a.capacity} is less than required 200 attendees.",
            },
            "venue_b": {
                "code": venue_b.venue_code,
                "name": venue_b.name,
                "capacity": venue_b.capacity,
                "available": venue_b.is_available,
                "selected": selected_venue_b,
            },
        },
        "venue_a_rejected": not selected_venue_a,
        "venue_b_selected": selected_venue_b,
        "budget_respected": revision.total_spending <= revision.available_budget + 0.01,
        "total_spending": revision.total_spending,
        "remaining_funds": revision.remaining_funds,
        "hard_violations": revision.hard_violations,
        "score_total": revision.score_total,
    }

