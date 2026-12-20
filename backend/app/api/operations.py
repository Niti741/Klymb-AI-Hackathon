from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.ai.nvidia_service import get_ai_service
from app.api.helpers import get_active_festival
from app.core.database import get_db
from app.models import (
    AIExplanation,
    AuditLog,
    Disruption,
    Event,
    ScheduleRevision,
    Speaker,
    Sponsor,
    User,
    Venue,
    Volunteer,
)
from app.optimization.crisis_engine import (
    apply_disruption_sequential,
    run_exact_demo_case,
    run_initial_optimization,
    run_simulation,
)
from app.optimization.scoring import compute_score
from app.schemas.schemas import (
    AIClassifyRequest,
    AIQARequest,
    DisruptionSubmitRequest,
    FestivalSettingsUpdate,
    SimulationApplyRequest,
    SimulationRunRequest,
)
from app.security.auth import get_current_user, get_optional_user, require_roles
from app.services.report_service import build_report_data, generate_csv_report, generate_pdf_report
from app.services.seed_service import seed_festival
from app.utils.audit import log_audit
from app.utils.time_utils import format_slot

router = APIRouter(prefix="/api", tags=["Operations"])


def _block_volunteer(user: Optional[User]):
    if user and user.role and user.role.name == "volunteer":
        raise HTTPException(status_code=403, detail="Volunteers do not have access to organizer operations.")


def _serialize_revision(rev: ScheduleRevision, include_snapshots: bool = False, db: Optional[Session] = None) -> dict:
    ai_expl = rev.ai_explanations[-1] if rev.ai_explanations else None
    data = {
        "id": rev.id,
        "revision_number": rev.revision_number,
        "revision_code": rev.revision_code,
        "trigger_type": rev.trigger_type,
        "trigger_description": rev.trigger_description,
        "parent_revision_id": rev.parent_revision_id,
        "solver_status": rev.solver_status,
        "solver_time_ms": rev.solver_time_ms,
        "available_budget": rev.available_budget,
        "total_spending": rev.total_spending,
        "remaining_funds": rev.remaining_funds,
        "events_scheduled": rev.events_scheduled,
        "events_completed": rev.events_completed,
        "events_moved": rev.events_moved,
        "events_cancelled": rev.events_cancelled,
        "unassigned_volunteers": rev.unassigned_volunteers,
        "hard_violations": rev.hard_violations,
        "score_total": rev.score_total,
        "changes_summary": rev.changes_summary or [],
        "verification_report": rev.verification_report or {},
        "ai_explanation": {
            "source": ai_expl.source,
            "model_name": ai_expl.model_name,
            "summary": ai_expl.summary,
            "detailed_explanation": ai_expl.detailed_explanation,
            "financial_summary": ai_expl.financial_summary,
            "risk_assessment": ai_expl.risk_assessment,
            "recommendations": ai_expl.recommendations or [],
        } if ai_expl else None,
        "created_at": rev.created_at.isoformat() if rev.created_at else None,
    }
    if include_snapshots:
        ev_map = {}
        ven_map = {}
        if db is not None:
            ev_map = {e.id: e for e in db.query(Event).filter(Event.festival_id == rev.festival_id).all()}
            ven_map = {v.id: v for v in db.query(Venue).filter(Venue.festival_id == rev.festival_id).all()}
        data["snapshots"] = [
            {
                "event_id": s.event_id,
                "event_code": s.event_code,
                "event_name": s.event_name,
                "category": ev_map[s.event_id].category if s.event_id in ev_map else "General",
                "priority_label": ev_map[s.event_id].priority_label if s.event_id in ev_map else "Medium",
                "expected_attendees": ev_map[s.event_id].expected_attendees if s.event_id in ev_map else 0,
                "required_venue_capacity": ev_map[s.event_id].required_venue_capacity if s.event_id in ev_map else 0,
                "duration_minutes": ev_map[s.event_id].duration_minutes if s.event_id in ev_map else ((s.end_minute - s.start_minute) if (s.end_minute and s.start_minute) else 60),
                "required_equipment": list(ev_map[s.event_id].required_equipment or []) if s.event_id in ev_map else [],
                "min_volunteers": ev_map[s.event_id].min_volunteers if s.event_id in ev_map else 0,
                "venue_id": s.venue_id,
                "venue_code": s.venue_code,
                "venue_name": s.venue_name,
                "venue_capacity": ven_map[s.venue_id].capacity if (s.venue_id and s.venue_id in ven_map) else None,
                "speaker_name": s.speaker_name,
                "day": s.day,
                "start_minute": s.start_minute,
                "end_minute": s.end_minute,
                "slot": format_slot(s.day, s.start_minute, s.end_minute),
                "volunteer_codes": s.volunteer_codes or [],
                "volunteer_count": len(s.volunteer_codes or []),
                "total_cost": s.total_cost,
                "operating_cost": s.operating_cost,
                "venue_cost": s.venue_cost,
                "equipment_cost": s.equipment_cost,
                "status": s.status,
                "was_locked_completed": s.was_locked_completed,
                "change_type": s.change_type,
                "reason": s.reason,
            }
            for s in sorted(rev.snapshots, key=lambda x: (x.day or 99, x.start_minute or 9999, x.event_code))
        ]
    return data


@router.get("/schedule")
def get_current_schedule(
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    fest = get_active_festival(db, current_user)
    rev = (
        db.query(ScheduleRevision)
        .filter(ScheduleRevision.festival_id == fest.id)
        .order_by(ScheduleRevision.revision_number.desc())
        .first()
    )
    if not rev:
        return {"revision": None, "snapshots": []}
    return _serialize_revision(rev, include_snapshots=True, db=db)


@router.post("/schedule/optimize")
def trigger_optimization(
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("admin", "organizer")),
):
    fest = get_active_festival(db, actor)
    rev = run_initial_optimization(
        db=db,
        festival=fest,
        actor=actor,
        trigger_description="Manual OR-Tools CP-SAT schedule re-optimization triggered by organizer.",
        generate_ai=True,
    )
    return _serialize_revision(rev, include_snapshots=True, db=db)


@router.get("/schedule/revisions")
def list_revisions(
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    fest = get_active_festival(db, current_user)
    revs = (
        db.query(ScheduleRevision)
        .filter(ScheduleRevision.festival_id == fest.id)
        .order_by(ScheduleRevision.revision_number.desc())
        .all()
    )
    return [_serialize_revision(r, include_snapshots=False) for r in revs]


@router.get("/schedule/revisions/{revision_id}")
def get_revision(
    revision_id: int,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    fest = get_active_festival(db, current_user)
    rev = db.query(ScheduleRevision).filter(ScheduleRevision.id == revision_id, ScheduleRevision.festival_id == fest.id).first()
    if not rev:
        raise HTTPException(status_code=404, detail="Revision not found.")
    return _serialize_revision(rev, include_snapshots=True, db=db)


@router.get("/schedule/compare")
def compare_revisions(
    rev_a: int = Query(..., description="Older revision ID"),
    rev_b: int = Query(..., description="Newer revision ID"),
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    fest = get_active_festival(db, current_user)
    ra = db.query(ScheduleRevision).filter(ScheduleRevision.id == rev_a, ScheduleRevision.festival_id == fest.id).first()
    rb = db.query(ScheduleRevision).filter(ScheduleRevision.id == rev_b, ScheduleRevision.festival_id == fest.id).first()
    if not ra or not rb:
        raise HTTPException(status_code=404, detail="One or both revisions not found.")

    snap_a = {s.event_code: s for s in ra.snapshots}
    snap_b = {s.event_code: s for s in rb.snapshots}
    all_codes = sorted(set(snap_a.keys()) | set(snap_b.keys()))
    diffs = []
    for code in all_codes:
        sa = snap_a.get(code)
        sb = snap_b.get(code)
        changed = (
            (sa.venue_code if sa else None) != (sb.venue_code if sb else None)
            or (sa.day if sa else None) != (sb.day if sb else None)
            or (sa.start_minute if sa else None) != (sb.start_minute if sb else None)
            or (sa.status if sa else None) != (sb.status if sb else None)
            or (sa.speaker_name if sa else None) != (sb.speaker_name if sb else None)
        )
        if changed:
            diffs.append({
                "event_code": code,
                "event_name": sb.event_name if sb else sa.event_name,
                "before": {
                    "venue": sa.venue_name if sa else None,
                    "slot": format_slot(sa.day, sa.start_minute, sa.end_minute) if sa else "—",
                    "speaker": sa.speaker_name if sa else None,
                    "status": sa.status if sa else "—",
                    "cost": sa.total_cost if sa else 0.0,
                },
                "after": {
                    "venue": sb.venue_name if sb else None,
                    "slot": format_slot(sb.day, sb.start_minute, sb.end_minute) if sb else "—",
                    "speaker": sb.speaker_name if sb else None,
                    "status": sb.status if sb else "—",
                    "cost": sb.total_cost if sb else 0.0,
                },
                "reason": sb.reason if sb else "",
            })

    return {
        "rev_a": _serialize_revision(ra),
        "rev_b": _serialize_revision(rb),
        "delta": {
            "budget": round(rb.available_budget - ra.available_budget, 2),
            "spending": round(rb.total_spending - ra.total_spending, 2),
            "scheduled": rb.events_scheduled - ra.events_scheduled,
            "completed": rb.events_completed - ra.events_completed,
            "cancelled": rb.events_cancelled - ra.events_cancelled,
            "score": round(rb.score_total - ra.score_total, 2),
        },
        "event_diffs": diffs,
    }


@router.post("/schedule/reset")
def reset_demo_festival(
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("admin")),
):
    fest = seed_festival(db, reset=True, generate_initial_schedule=True, generate_ai=True)
    log_audit(
        db=db,
        action="festival.reset",
        entity_type="festival",
        entity_id=fest.code,
        festival_id=fest.id,
        actor=actor,
        description="Admin reset festival to clean initial state (₹5,00,000, 30 events, 10 venues, 50 volunteers).",
    )
    db.commit()
    return {"message": "Festival reset and initial OR-Tools schedule regenerated.", "festival_status": fest.status}


@router.get("/crisis/disruptions")
def list_disruptions(
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    _block_volunteer(current_user)
    fest = get_active_festival(db, current_user)
    rows = (
        db.query(Disruption)
        .filter(Disruption.festival_id == fest.id)
        .order_by(Disruption.sequence_order.desc())
        .all()
    )
    return [
        {
            "id": d.id,
            "update_code": d.update_code,
            "title": d.title,
            "description": d.description,
            "disruption_type": d.disruption_type,
            "severity": d.severity,
            "affected_resources": d.affected_resources or {},
            "financial_impact": d.financial_impact,
            "processing_status": d.processing_status,
            "sequence_order": d.sequence_order,
            "result_revision_id": d.result_revision_id,
            "summary": d.summary,
            "created_at": d.created_at.isoformat() if d.created_at else None,
            "processed_at": d.processed_at.isoformat() if d.processed_at else None,
        }
        for d in rows
    ]


@router.post("/crisis/disruptions")
def submit_disruption(
    payload: DisruptionSubmitRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("admin", "organizer")),
):
    fest = get_active_festival(db, actor)
    valid_types = {
        "speaker_cancellation", "venue_closure", "sponsor_withdrawal",
        "budget_reduction", "volunteer_shortage", "equipment_failure", "composite",
    }
    if payload.disruption_type not in valid_types:
        raise HTTPException(status_code=422, detail=f"Invalid disruption_type. Must be one of {sorted(valid_types)}.")

    disruption, revision = apply_disruption_sequential(
        db=db,
        festival=fest,
        disruption_type=payload.disruption_type,
        title=payload.title.strip(),
        description=payload.description.strip(),
        affected_resources=payload.affected_resources,
        financial_impact=payload.financial_impact,
        severity=payload.severity,
        actor=actor,
        generate_ai=True,
    )
    return {
        "disruption": {
            "id": disruption.id,
            "update_code": disruption.update_code,
            "title": disruption.title,
            "disruption_type": disruption.disruption_type,
            "processing_status": disruption.processing_status,
            "summary": disruption.summary,
            "financial_impact": disruption.financial_impact,
        },
        "revision": _serialize_revision(revision, include_snapshots=True),
    }


@router.post("/crisis/demo-step/{step}")
def run_hackathon_demo_step(
    step: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("admin", "organizer")),
):
    fest = get_active_festival(db, actor)
    if step == 1:
        # First lock EVT-01 & EVT-02 as Completed to prove completed-event immutability!
        for code in ("EVT-01", "EVT-02"):
            ev = db.query(Event).filter(Event.festival_id == fest.id, Event.event_code == code).first()
            if ev and ev.assigned_venue_id and ev.status != "Cancelled":
                ev.status = "Completed"
                ev.is_locked_completed = True
                ev.status_reason = "Confirmed completed prior to Update 1; frozen immutable."
        db.commit()

        d, rev = apply_disruption_sequential(
            db=db,
            festival=fest,
            disruption_type="speaker_cancellation",
            title="Update 1: Keynote Speaker Cancellation",
            description="Primary Robotics & AI speakers SPK-10 (Neha Bansal) and SPK-05 (Dr. Kabir Verma) cancel due to flight delays.",
            affected_resources={"speaker_codes": ["SPK-10", "SPK-05"]},
            financial_impact=0.0,
            severity="High",
            actor=actor,
            generate_ai=True,
        )
    elif step == 2:
        d, rev = apply_disruption_sequential(
            db=db,
            festival=fest,
            disruption_type="venue_closure",
            title="Update 2: Two Venues Close Unexpectedly",
            description="AI Computing Center (VEN-06) closed for electrical maintenance and Cultural Studio B (VEN-07) closed due to water leakage.",
            affected_resources={"venue_codes": ["VEN-06", "VEN-07"]},
            financial_impact=0.0,
            severity="Critical",
            actor=actor,
            generate_ai=True,
        )
    elif step == 3:
        d, rev = apply_disruption_sequential(
            db=db,
            festival=fest,
            disruption_type="sponsor_withdrawal",
            title="Update 3: Platinum Sponsor Withdraws ₹1,50,000",
            description="CloudScale India (SPN-02) withdraws ₹1,50,000 sponsorship, lowering festival budget from ₹5,00,000 to ₹3,50,000.",
            affected_resources={"sponsor_code": "SPN-02", "amount": 150000.0},
            financial_impact=150000.0,
            severity="Critical",
            actor=actor,
            generate_ai=True,
        )
    else:
        raise HTTPException(status_code=400, detail="Step must be 1, 2, or 3.")

    return {
        "step": step,
        "disruption_code": d.update_code,
        "summary": d.summary,
        "revision": _serialize_revision(rev, include_snapshots=True),
    }


@router.post("/crisis/exact-demo-case")
def execute_exact_demo_case(
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("admin", "organizer")),
):
    fest = get_active_festival(db, actor)
    # Reset cleanly first? Run on current clean festival state or report clearly if run sequentially
    try:
        return run_exact_demo_case(db, fest, actor=actor, generate_ai=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/simulation/run")
def execute_simulation(
    payload: SimulationRunRequest,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    _block_volunteer(current_user)
    fest = get_active_festival(db, current_user)
    return run_simulation(db, fest, payload.scenario_type, payload.params)


@router.post("/simulation/apply")
def apply_simulation_to_live(
    payload: SimulationApplyRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("admin", "organizer")),
):
    if not payload.confirm:
        raise HTTPException(status_code=400, detail="Explicit confirmation (confirm=true) is required to apply a simulation.")
    fest = get_active_festival(db, actor)
    d, rev = apply_disruption_sequential(
        db=db,
        festival=fest,
        disruption_type=payload.scenario_type,
        title=f"Applied Simulation: {payload.scenario_type.replace('_', ' ').title()}",
        description=f"Organizer confirmed and applied what-if simulation scenario ({payload.params}).",
        affected_resources=payload.params,
        financial_impact=float(payload.params.get("amount") or 0.0),
        severity="High",
        actor=actor,
        generate_ai=True,
    )
    return {"disruption_code": d.update_code, "revision": _serialize_revision(rev, include_snapshots=True)}


@router.get("/ai/status")
def ai_status(
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    return get_ai_service(user=current_user, db=db).status_info()


@router.post("/ai/classify")
def ai_classify(
    payload: AIClassifyRequest,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    _block_volunteer(current_user)
    return get_ai_service(user=current_user, db=db).classify_disruption(payload.description)


@router.post("/ai/ask")
def ai_ask(
    payload: AIQARequest,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    fest = get_active_festival(db, current_user)
    role = current_user.role.name if (current_user and current_user.role) else "viewer"
    ai = get_ai_service(user=current_user, db=db)

    # STRICT ROLE-BASED CONTEXT ISOLATION: Volunteers NEVER receive budget, sponsor, or other volunteer data!
    if role == "volunteer" and current_user:
        from app.models import VolunteerShift
        vl = db.query(Volunteer).filter(Volunteer.user_id == current_user.id, Volunteer.festival_id == fest.id).first()
        my_shifts = []
        if vl:
            ev_map = {e.id: e for e in db.query(Event).filter(Event.festival_id == fest.id).all()}
            v_map = {v.id: v for v in db.query(Venue).filter(Venue.festival_id == fest.id).all()}
            for sh in db.query(VolunteerShift).filter(VolunteerShift.volunteer_id == vl.id, VolunteerShift.is_active == True).all():
                ev = ev_map.get(sh.event_id)
                vn = v_map.get(ev.assigned_venue_id) if (ev and ev.assigned_venue_id) else None
                if ev:
                    my_shifts.append({
                        "event_code": ev.event_code,
                        "event_name": ev.name,
                        "status": ev.status,
                        "venue": f"{vn.name} ({vn.location})" if vn else "TBD",
                        "slot": format_slot(sh.day, sh.start_minute, sh.end_minute),
                    })
        ctx = {
            "festival_name": fest.name,
            "volunteer_name": vl.name if vl else current_user.full_name,
            "volunteer_code": vl.volunteer_code if vl else "Unlinked",
            "department": vl.department if vl else "Operations",
            "my_shifts": my_shifts,
        }
        return ai.answer_question(payload.question, ctx, role="volunteer")

    score = compute_score(db, fest)
    events = db.query(Event).filter(Event.festival_id == fest.id).all()
    venues = db.query(Venue).filter(Venue.festival_id == fest.id).all()
    vols = db.query(Volunteer).filter(Volunteer.festival_id == fest.id).all()
    disruptions = db.query(Disruption).filter(Disruption.festival_id == fest.id).order_by(Disruption.sequence_order.desc()).limit(5).all()
    unassigned_codes = [v.volunteer_code for v in vols if v.is_available and v.assignment_status == "Unassigned"]
    moved_list = [f"{e.event_code} ({e.name})" for e in events if e.status == "Moved"]
    cancelled_list = [f"{e.event_code} ({e.name})" for e in events if e.status == "Cancelled"]
    venues_200 = [f"{v.venue_code} {v.name} (cap {v.capacity})" for v in venues if v.is_available and v.capacity >= 200]
    ctx = {
        "festival_name": fest.name,
        "status": fest.status,
        "is_demo": bool(fest.is_demo),
        "currency": fest.currency or "INR",
        "initial_budget": fest.initial_budget,
        "revised_budget": fest.revised_budget,
        "total_spending": score["verification"]["verified_total_spending"],
        "remaining_funds": score["verification"]["verified_remaining_funds"],
        "total_venues": len(venues),
        "closed_venues": [f"{v.venue_code} ({v.name})" for v in venues if not v.is_available],
        "venues_capacity_200_plus": venues_200,
        "total_volunteers": len(vols),
        "available_volunteers": sum(1 for v in vols if v.is_available),
        "unassigned_volunteers": len(unassigned_codes),
        "unassigned_volunteer_codes": unassigned_codes[:20],
        "completed_events": sum(1 for e in events if e.status == "Completed"),
        "scheduled_events": sum(1 for e in events if e.status == "Scheduled"),
        "saved_events": sum(1 for e in events if e.status in ("Completed", "Scheduled", "Moved", "In Progress")),
        "moved_events": len(moved_list),
        "moved_events_list": moved_list[:12],
        "cancelled_events": len(cancelled_list),
        "cancelled_events_list": cancelled_list[:12],
        "recent_disruptions": [{"code": d.update_code, "title": d.title, "summary": d.summary} for d in disruptions],
        "score_total": score["total_score"],
        "hard_violations": score["hard_violations"],
    }
    return ai.answer_question(payload.question, ctx, role="organizer")


@router.get("/scoring")
def get_scoring(
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    _block_volunteer(current_user)
    fest = get_active_festival(db, current_user)
    return compute_score(db, fest)


@router.get("/reports")
def get_report(
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    _block_volunteer(current_user)
    fest = get_active_festival(db, current_user)
    return build_report_data(db, fest)


@router.get("/reports/export/csv")
def export_csv(
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    _block_volunteer(current_user)
    fest = get_active_festival(db, current_user)
    csv_text = generate_csv_report(build_report_data(db, fest))
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="festrescue-report.csv"'},
    )


@router.get("/reports/export/pdf")
def export_pdf(
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    _block_volunteer(current_user)
    fest = get_active_festival(db, current_user)
    pdf_bytes = generate_pdf_report(build_report_data(db, fest))
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="festrescue-report.pdf"'},
    )


@router.get("/audit")
def get_audit_logs(
    limit: int = Query(default=100, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "organizer", "viewer")),
):
    fest = get_active_festival(db, current_user)
    logs = (
        db.query(AuditLog)
        .filter((AuditLog.festival_id == fest.id))
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": l.id,
            "action": l.action,
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "actor_email": l.actor_email,
            "description": l.description,
            "metadata": l.metadata_json or {},
            "created_at": l.created_at.isoformat() if l.created_at else None,
        }
        for l in logs
    ]


@router.get("/settings")
def get_settings_info(
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    _block_volunteer(current_user)
    fest = get_active_festival(db, current_user)
    return {
        "festival": {
            "id": fest.id,
            "code": fest.code,
            "name": fest.name,
            "tagline": fest.tagline,
            "status": fest.status,
            "is_demo": bool(fest.is_demo),
            "currency": fest.currency or "INR",
            "total_attendees": fest.total_attendees,
            "initial_budget": fest.initial_budget,
            "revised_budget": fest.revised_budget,
            "days": fest.days,
        },
        "ai": get_ai_service(user=current_user, db=db).status_info(),
        "optimizer": {
            "engine": "Google OR-Tools CP-SAT",
            "version": "9.x",
            "hard_constraints": [
                "No overlapping venue usage",
                "No overlapping volunteer shifts",
                "Minimum event staffing enforced",
                "Venue capacity >= required capacity",
                "Exact event duration respected",
                "Venue equipment matches requirements",
                "Speaker availability & exclusivity",
                "Total spending <= available budget",
                "Completed events frozen immutable",
                "Independent post-solve verification",
            ],
        },
    }


@router.patch("/settings")
def update_settings(
    payload: FestivalSettingsUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("admin")),
):
    fest = get_active_festival(db, actor)
    if payload.name:
        fest.name = payload.name.strip()
    if payload.tagline is not None:
        fest.tagline = payload.tagline.strip()
    if payload.total_attendees:
        fest.total_attendees = payload.total_attendees
    log_audit(
        db=db,
        action="settings.updated",
        entity_type="festival",
        entity_id=fest.code,
        festival_id=fest.id,
        actor=actor,
        description="Updated festival general settings.",
    )
    db.commit()
    return {"message": "Settings saved.", "name": fest.name, "total_attendees": fest.total_attendees}

