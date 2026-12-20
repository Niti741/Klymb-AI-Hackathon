from __future__ import annotations

from typing import Dict, List
from sqlalchemy.orm import Session

from app.models import (
    AuditLog,
    BudgetTransaction,
    Disruption,
    Event,
    Festival,
    ScheduleRevision,
    ScheduleSnapshot,
    Speaker,
    Venue,
    Volunteer,
)
from app.optimization.scheduler import (
    EventInput,
    ScheduledEventResult,
    SpeakerInput,
    VenueInput,
    VolunteerInput,
    verify_schedule,
)


def compute_score(db: Session, festival: Festival) -> dict:
    """Computes the real, uninflated 100-point hackathon evaluation score from live database data."""
    events: List[Event] = db.query(Event).filter(Event.festival_id == festival.id).order_by(Event.id).all()
    venues: List[Venue] = db.query(Venue).filter(Venue.festival_id == festival.id).all()
    speakers: List[Speaker] = db.query(Speaker).filter(Speaker.festival_id == festival.id).all()
    volunteers: List[Volunteer] = db.query(Volunteer).filter(Volunteer.festival_id == festival.id).all()
    revisions: List[ScheduleRevision] = (
        db.query(ScheduleRevision)
        .filter(ScheduleRevision.festival_id == festival.id)
        .order_by(ScheduleRevision.revision_number.asc())
        .all()
    )
    disruptions: List[Disruption] = db.query(Disruption).filter(Disruption.festival_id == festival.id).all()
    audit_logs: List[AuditLog] = db.query(AuditLog).filter(AuditLog.festival_id == festival.id).all()
    current_rev = revisions[-1] if revisions else None

    v_map = {v.id: v for v in venues}
    sp_map = {s.id: s for s in speakers}
    vol_map = {vl.id: vl for vl in volunteers}

    # Build verification inputs from persisted current state
    ev_inputs: List[EventInput] = []
    res_items: List[ScheduledEventResult] = []
    snapshots_by_ev: Dict[int, ScheduleSnapshot] = {}
    if current_rev:
        for snap in current_rev.snapshots:
            snapshots_by_ev[snap.event_id] = snap

    for ev in events:
        snap = snapshots_by_ev.get(ev.id)
        vol_ids = snap.volunteer_ids if snap else [sh.volunteer_id for sh in ev.volunteer_shifts if sh.is_active]
        v_obj = v_map.get(ev.assigned_venue_id) if ev.assigned_venue_id else None
        sp_obj = sp_map.get(ev.assigned_speaker_id) if ev.assigned_speaker_id else None

        ev_inputs.append(EventInput(
            id=ev.id,
            event_code=ev.event_code,
            name=ev.name,
            category=ev.category,
            priority=ev.priority,
            priority_label=ev.priority_label,
            expected_attendees=ev.expected_attendees,
            required_venue_capacity=ev.required_venue_capacity,
            duration_minutes=ev.duration_minutes,
            preferred_day=ev.preferred_day,
            preferred_start_minute=ev.preferred_start_minute,
            min_volunteers=ev.min_volunteers,
            required_equipment=list(ev.required_equipment or []),
            required_skills=list(ev.required_skills or []),
            requires_speaker=ev.requires_speaker,
            speaker_expertise=ev.speaker_expertise,
            preferred_speaker_id=ev.preferred_speaker_id,
            operating_cost=ev.operating_cost,
            equipment_cost=ev.equipment_cost,
            status=ev.status,
            is_locked_completed=ev.is_locked_completed,
            prev_venue_id=ev.assigned_venue_id,
            prev_day=ev.scheduled_day,
            prev_start_minute=ev.start_minute,
            prev_end_minute=ev.end_minute,
            prev_speaker_id=ev.assigned_speaker_id,
            prev_volunteer_ids=list(vol_ids or []),
        ))

        is_sched = ev.status in ("Scheduled", "Moved", "In Progress", "Completed") and ev.assigned_venue_id is not None
        total_c = 0.0
        if is_sched:
            total_c = ev.operating_cost + ev.equipment_cost + (v_obj.operating_cost if v_obj else 0.0) + (sp_obj.fee if sp_obj else 0.0)
        res_items.append(ScheduledEventResult(
            event_id=ev.id,
            event_code=ev.event_code,
            event_name=ev.name,
            scheduled=is_sched,
            status=ev.status,
            venue_id=ev.assigned_venue_id if is_sched else None,
            venue_code=v_obj.venue_code if (is_sched and v_obj) else None,
            venue_name=v_obj.name if (is_sched and v_obj) else None,
            speaker_id=ev.assigned_speaker_id if is_sched else None,
            speaker_name=sp_obj.name if (is_sched and sp_obj) else None,
            day=ev.scheduled_day if is_sched else None,
            start_minute=ev.start_minute if is_sched else None,
            end_minute=ev.end_minute if is_sched else None,
            volunteer_ids=list(vol_ids or []) if is_sched else [],
            volunteer_codes=[vol_map[vid].volunteer_code for vid in (vol_ids or []) if vid in vol_map] if is_sched else [],
            operating_cost=ev.operating_cost,
            venue_cost=v_obj.operating_cost if (is_sched and v_obj) else 0.0,
            equipment_cost=ev.equipment_cost,
            speaker_cost=sp_obj.fee if (is_sched and sp_obj) else 0.0,
            total_cost=round(total_c, 2),
            was_locked_completed=ev.is_locked_completed,
        ))

    verification = verify_schedule(
        res_items,
        ev_inputs,
        [VenueInput(v.id, v.venue_code, v.name, v.capacity, v.operating_cost, list(v.equipment or []), list(v.failed_equipment or []), v.is_available) for v in venues],
        [SpeakerInput(s.id, s.speaker_code, s.name, s.expertise, s.fee, s.is_available, s.is_backup) for s in speakers],
        [VolunteerInput(vl.id, vl.volunteer_code, vl.name, list(vl.skills or []), list(vl.availability_days or [1, 2]), vl.shift_start_minute, vl.shift_end_minute, vl.is_available, vl.max_hours) for vl in volunteers],
        festival.revised_budget,
    )

    total_events = max(1, len(events))
    violated_codes = {v["event_code"] for v in verification["violations"]}
    feasible_events = sum(
        1 for r in res_items
        if r.scheduled and r.event_code not in violated_codes
    )
    actually_completed = sum(1 for r in res_items if r.was_locked_completed and r.event_code not in violated_codes)
    cancelled_events = sum(1 for ev in events if ev.status == "Cancelled")

    # 1. Completed / feasibly scheduled events (30 pts)
    ev_ratio = feasible_events / total_events
    events_score = round(30.0 * ev_ratio, 2)
    events_reasons: List[str] = []
    if cancelled_events > 0:
        events_reasons.append(f"{cancelled_events} event(s) cancelled due to constraints or disruptions.")
    if verification["hard_violations"] > 0:
        penalty = min(events_score, verification["hard_violations"] * 3.0)
        events_score = round(events_score - penalty, 2)
        events_reasons.append(f"Deducted {penalty:.2f} pts for {verification['hard_violations']} hard constraint violation(s).")
    if feasible_events == total_events and verification["hard_violations"] == 0:
        events_reasons.append(f"All {total_events} events are feasibly scheduled ({actually_completed} confirmed completed).")

    # 2. Budget efficiency (20 pts)
    total_spending = verification["verified_total_spending"]
    budget_avail = max(1.0, festival.revised_budget)
    util_pct = (total_spending / budget_avail) * 100.0
    budget_reasons: List[str] = []
    if total_spending > festival.revised_budget + 0.01:
        budget_score = 0.0
        budget_reasons.append(
            f"Budget exceeded: ₹{total_spending:,.0f} spent vs ₹{festival.revised_budget:,.0f} available (0/20 pts)."
        )
    elif current_rev is None:
        budget_score = 0.0
        budget_reasons.append("No generated schedule revision yet.")
    else:
        # Optimal sweet spot: 70%-98% utilization without exceeding budget
        if util_pct >= 65 and util_pct <= 98:
            budget_score = 20.0
            budget_reasons.append(f"Healthy budget utilization at {util_pct:.1f}% with ₹{festival.revised_budget - total_spending:,.0f} remaining.")
        elif util_pct > 98:
            budget_score = 18.5
            budget_reasons.append(f"Budget strictly respected ({util_pct:.1f}% used), very tight reserve of ₹{festival.revised_budget - total_spending:,.0f}.")
        else:
            # Under-utilization reflects dropped events or overly conservative spend
            budget_score = round(max(6.0, 20.0 * (util_pct / 65.0)), 2)
            budget_reasons.append(f"Budget utilization is {util_pct:.1f}%; unused funds remain unallocated.")

    # 3. Resource allocation (20 pts): Venue fit (10) + Volunteer coverage & balance (10)
    sched_res = [r for r in res_items if r.scheduled]
    venue_fit_score = 10.0
    resource_reasons: List[str] = []
    cap_violations = [v for v in verification["violations"] if v["type"] == "venue_capacity"]
    if cap_violations:
        venue_fit_score = max(0.0, 10.0 - len(cap_violations) * 4.0)
        resource_reasons.append(f"{len(cap_violations)} venue capacity violation(s) detected.")
    elif sched_res:
        ratios = []
        ev_by_id = {e.id: e for e in events}
        for r in sched_res:
            if r.venue_id in v_map:
                req = ev_by_id[r.event_id].required_venue_capacity
                cap = v_map[r.venue_id].capacity
                ratios.append(min(1.0, req / max(1, cap)))
        avg_fill = sum(ratios) / len(ratios) if ratios else 0.0
        venue_fit_score = round(6.0 + 4.0 * avg_fill, 2)
        resource_reasons.append(f"Average venue seating fill efficiency is {avg_fill * 100:.1f}%.")

    vol_overlap_viol = [v for v in verification["violations"] if v["type"] in ("volunteer_overlap", "volunteer_unavailable", "insufficient_staffing")]
    if vol_overlap_viol:
        vol_score = max(0.0, 10.0 - len(vol_overlap_viol) * 3.0)
        resource_reasons.append(f"{len(vol_overlap_viol)} volunteer staffing/conflict violation(s).")
    elif not sched_res:
        vol_score = 0.0
    else:
        avail_vols = [vl for vl in volunteers if vl.is_available]
        load_counts: Dict[int, int] = {vl.id: 0 for vl in avail_vols}
        for r in sched_res:
            for vid in r.volunteer_ids:
                if vid in load_counts:
                    load_counts[vid] += 1
        active_assigned = sum(1 for c in load_counts.values() if c > 0)
        max_load = max(load_counts.values()) if load_counts else 0
        min_nonzero = min((c for c in load_counts.values() if c > 0), default=0)
        spread = max(0, max_load - min_nonzero)
        coverage = active_assigned / max(1, len(avail_vols))
        balance_penalty = max(0.0, (spread - 2) * 0.8)
        vol_score = round(max(4.0, min(10.0, 7.0 + 3.0 * coverage - balance_penalty)), 2)
        resource_reasons.append(
            f"{active_assigned}/{len(avail_vols)} available volunteers assigned (max {max_load} events/volunteer, spread {spread})."
        )
    resource_score = round(venue_fit_score + vol_score, 2)

    # 4. Crisis adaptation (20 pts)
    crisis_reasons: List[str] = []
    processed_disruptions = [d for d in disruptions if d.processing_status == "Processed"]
    immutability_viol = [v for v in verification["violations"] if v["type"] == "completed_event_modified"]
    if immutability_viol:
        crisis_score = 0.0
        crisis_reasons.append("Completed-event immutability violated!")
    elif not verification["is_feasible"]:
        crisis_score = 5.0
        crisis_reasons.append(f"{verification['hard_violations']} hard constraint violations remain after optimization.")
    elif not processed_disruptions:
        crisis_score = 18.0 if current_rev else 0.0
        crisis_reasons.append(
            "Schedule verified feasible with zero violations; no crisis disruptions processed yet (process crisis updates to validate full recovery)."
        )
    else:
        save_rate = feasible_events / total_events
        crisis_score = round(10.0 + 10.0 * save_rate, 2)
        crisis_reasons.append(
            f"Successfully adapted sequentially through {len(processed_disruptions)} disruption(s) with {feasible_events}/{total_events} feasible events preserved and 0 violations."
        )

    # 5. Schedule & change-log consistency (10 pts)
    consistency_score = 10.0
    consistency_reasons: List[str] = []
    if not current_rev:
        consistency_score = 0.0
        consistency_reasons.append("No revision history exists yet.")
    else:
        if len(current_rev.snapshots) != len(events):
            consistency_score -= 4.0
            consistency_reasons.append(
                f"Snapshot count ({len(current_rev.snapshots)}) mismatches event count ({len(events)})."
            )
        missing_reasons = sum(1 for s in current_rev.snapshots if not (s.reason or "").strip())
        if missing_reasons:
            consistency_score -= min(3.0, missing_reasons * 0.5)
            consistency_reasons.append(f"{missing_reasons} snapshot(s) missing decision explanations.")
        if len(audit_logs) < len(revisions):
            consistency_score -= 2.0
            consistency_reasons.append("Fewer audit log records than schedule revisions.")
        # Cross-check budget snapshot matches verifier
        if abs(current_rev.total_spending - total_spending) > 1.0:
            consistency_score -= 3.0
            consistency_reasons.append(
                f"Revision spending (₹{current_rev.total_spending:,.0f}) differs from verified spending (₹{total_spending:,.0f})."
            )
        # Ensure all processed disruptions link to a revision
        unlinked = sum(1 for d in processed_disruptions if not d.result_revision_id)
        if unlinked:
            consistency_score -= min(3.0, unlinked * 1.5)
            consistency_reasons.append(f"{unlinked} processed disruption(s) missing revision link.")
        consistency_score = round(max(0.0, consistency_score), 2)
        if consistency_score == 10.0:
            consistency_reasons.append(
                f"All {len(revisions)} revision(s), {len(current_rev.snapshots)} event snapshot(s), and {len(audit_logs)} audit logs are fully consistent."
            )

    total_score = round(events_score + budget_score + resource_score + crisis_score + consistency_score, 2)
    return {
        "total_score": total_score,
        "max_score": 100.0,
        "grade": (
            "A+" if total_score >= 92 else
            "A" if total_score >= 85 else
            "B+" if total_score >= 78 else
            "B" if total_score >= 70 else
            "C" if total_score >= 55 else "D"
        ),
        "is_feasible": verification["is_feasible"],
        "hard_violations": verification["hard_violations"],
        "breakdown": [
            {
                "key": "completed_events",
                "label": "Completed & Feasible Events",
                "score": events_score,
                "max_score": 30.0,
                "reasons": events_reasons,
            },
            {
                "key": "budget_efficiency",
                "label": "Budget Efficiency",
                "score": budget_score,
                "max_score": 20.0,
                "reasons": budget_reasons,
            },
            {
                "key": "resource_allocation",
                "label": "Resource Allocation",
                "score": resource_score,
                "max_score": 20.0,
                "reasons": resource_reasons,
            },
            {
                "key": "crisis_adaptation",
                "label": "Crisis Adaptation",
                "score": crisis_score,
                "max_score": 20.0,
                "reasons": crisis_reasons,
            },
            {
                "key": "consistency",
                "label": "Schedule & Change-Log Consistency",
                "score": consistency_score,
                "max_score": 10.0,
                "reasons": consistency_reasons,
            },
        ],
        "verification": verification,
    }

