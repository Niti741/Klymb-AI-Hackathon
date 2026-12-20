from collections import defaultdict
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.ai.nvidia_service import get_ai_service
from app.api.helpers import get_active_festival
from app.core.database import get_db
from app.models import (
    Disruption,
    Event,
    Notification,
    ScheduleRevision,
    Speaker,
    User,
    Venue,
    Volunteer,
)
from app.optimization.scoring import compute_score
from app.security.auth import get_optional_user
from app.utils.time_utils import format_slot

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("")
def get_dashboard(
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    if current_user and current_user.role and current_user.role.name == "volunteer":
        raise HTTPException(status_code=403, detail="Volunteers should use the Volunteer Portal (/api/volunteer-portal/me).")
    festival = get_active_festival(db, current_user)
    events = db.query(Event).filter(Event.festival_id == festival.id).all()
    venues = db.query(Venue).filter(Venue.festival_id == festival.id).all()
    volunteers = db.query(Volunteer).filter(Volunteer.festival_id == festival.id).all()
    speakers = db.query(Speaker).filter(Speaker.festival_id == festival.id).all()
    disruptions = db.query(Disruption).filter(Disruption.festival_id == festival.id).all()
    latest_rev = (
        db.query(ScheduleRevision)
        .filter(ScheduleRevision.festival_id == festival.id)
        .order_by(ScheduleRevision.revision_number.desc())
        .first()
    )

    score = compute_score(db, festival)
    v_map = {v.id: v for v in venues}
    snap_by_ev = {s.event_id: s for s in (latest_rev.snapshots if latest_rev else [])}

    status_counts = defaultdict(int)
    category_spend = defaultdict(float)
    for ev in events:
        status_counts[ev.status] += 1
        snap = snap_by_ev.get(ev.id)
        if snap and ev.status in ("Scheduled", "Moved", "Completed", "In Progress"):
            category_spend[ev.category] += snap.total_cost

    completed_cnt = status_counts["Completed"]
    scheduled_cnt = status_counts["Scheduled"]
    moved_cnt = status_counts["Moved"]
    cancelled_cnt = status_counts["Cancelled"]
    at_risk_cnt = status_counts["At Risk"]
    in_progress_cnt = status_counts["In Progress"]
    planned_cnt = status_counts["Planned"]
    upcoming_cnt = scheduled_cnt + moved_cnt + in_progress_cnt

    total_spending = score["verification"]["verified_total_spending"]
    remaining_budget = round(festival.revised_budget - total_spending, 2)
    budget_util_pct = round((total_spending / max(1.0, festival.revised_budget)) * 100.0, 1)

    avail_vols = [vl for vl in volunteers if vl.is_available]
    assigned_vols = [vl for vl in avail_vols if vl.assignment_status == "Assigned"]
    unassigned_vols = [vl for vl in avail_vols if vl.assignment_status == "Unassigned"]
    unavailable_vols = [vl for vl in volunteers if not vl.is_available]

    # Venue utilization (minutes booked out of 2 days * 11 hrs = 1320 mins)
    venue_mins = defaultdict(int)
    venue_event_cnt = defaultdict(int)
    for ev in events:
        if ev.assigned_venue_id and ev.status in ("Scheduled", "Moved", "Completed", "In Progress"):
            venue_mins[ev.assigned_venue_id] += ev.duration_minutes
            venue_event_cnt[ev.assigned_venue_id] += 1
    max_venue_mins = max(1, festival.days * (festival.day_end_minute - festival.day_start_minute))
    venue_utilization = [
        {
            "venue_code": v.venue_code,
            "name": v.name.replace("Venue A: ", "").replace("Venue B: ", ""),
            "capacity": v.capacity,
            "status": v.status,
            "events_count": venue_event_cnt[v.id],
            "booked_hours": round(venue_mins[v.id] / 60.0, 1),
            "utilization_pct": round((venue_mins[v.id] / max_venue_mins) * 100.0, 1),
        }
        for v in venues
    ]

    # Completion % (distinguishing confirmed completed vs feasibly scheduled)
    feasible_total = completed_cnt + upcoming_cnt
    completion_pct = round((completed_cnt / max(1, len(events))) * 100.0, 1)
    feasibility_pct = round((feasible_total / max(1, len(events))) * 100.0, 1)

    # Festival health indicator
    if score["hard_violations"] > 0 or remaining_budget < 0:
        health = {"status": "Critical", "color": "red", "message": "Constraint or budget violation detected."}
    elif cancelled_cnt >= 5 or remaining_budget < festival.revised_budget * 0.03:
        health = {"status": "At Risk", "color": "orange", "message": "Tight budget reserve or high cancellations."}
    elif cancelled_cnt > 0 or festival.status == "Crisis Mode":
        health = {"status": "Recovering", "color": "orange", "message": "Crisis recovery active; all remaining constraints satisfied."}
    else:
        health = {"status": "Healthy", "color": "green", "message": "All constraints satisfied with feasible assignments."}

    # Recent persistent notifications
    unread_notifs = db.query(Notification).filter(
        Notification.festival_id == festival.id,
        Notification.is_read == False,
        Notification.is_archived == False,
    ).count()
    recent_changes = (latest_rev.changes_summary or [])[:6] if latest_rev else []
    notifications = [
        {
            "id": n.id,
            "title": n.title,
            "message": n.message,
            "type": n.category,
            "severity": n.severity,
            "is_read": n.is_read,
            "link_path": n.link_path,
            "timestamp": n.created_at.isoformat() if n.created_at else None,
        }
        for n in db.query(Notification)
        .filter(Notification.festival_id == festival.id, Notification.is_archived == False)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(8)
        .all()
    ]

    # Upcoming highlights
    upcoming_events = [
        {
            "event_code": e.event_code,
            "name": e.name,
            "status": e.status,
            "priority": e.priority_label,
            "venue": v_map[e.assigned_venue_id].name if e.assigned_venue_id in v_map else "Unassigned",
            "slot": format_slot(e.scheduled_day, e.start_minute, e.end_minute),
        }
        for e in sorted(events, key=lambda x: (x.scheduled_day or 99, x.start_minute or 9999))[:8]
    ]

    return {
        "festival": {
            "id": festival.id,
            "name": festival.name,
            "code": festival.code,
            "tagline": festival.tagline,
            "status": festival.status,
            "is_demo": bool(festival.is_demo),
            "currency": festival.currency or "INR",
            "festival_date": festival.festival_date,
            "days": festival.days,
            "current_revision_code": latest_rev.revision_code if latest_rev else None,
            "revision_count": db.query(ScheduleRevision).filter(ScheduleRevision.festival_id == festival.id).count(),
        },
        "metrics": {
            "total_attendees": festival.total_attendees,
            "total_events": len(events),
            "total_venues": len(venues),
            "open_venues": sum(1 for v in venues if v.is_available),
            "closed_venues": sum(1 for v in venues if not v.is_available),
            "total_volunteers": len(volunteers),
            "available_volunteers": len(avail_vols),
            "assigned_volunteers": len(assigned_vols),
            "unassigned_volunteers": len(unassigned_vols),
            "unavailable_volunteers": len(unavailable_vols),
            "available_speakers": sum(1 for s in speakers if s.is_available),
            "total_speakers": len(speakers),
            "completed_events": completed_cnt,
            "scheduled_events": scheduled_cnt,
            "upcoming_events": upcoming_cnt,
            "moved_events": moved_cnt,
            "cancelled_events": cancelled_cnt,
            "at_risk_events": at_risk_cnt,
            "planned_events": planned_cnt,
            "initial_budget": festival.initial_budget,
            "revised_budget": festival.revised_budget,
            "total_spending": total_spending,
            "remaining_budget": remaining_budget,
            "budget_utilization_pct": budget_util_pct,
            "completion_pct": completion_pct,
            "feasibility_pct": feasibility_pct,
            "disruptions_processed": sum(1 for d in disruptions if d.processing_status == "Processed"),
            "hard_violations": score["hard_violations"],
        },
        "health": health,
        "score": {
            "total_score": score["total_score"],
            "max_score": 100.0,
            "grade": score["grade"],
            "breakdown": score["breakdown"],
        },
        "charts": {
            "budget_utilization": [
                {"name": "Spent", "value": round(total_spending, 2), "fill": "#2563EB"},
                {"name": "Remaining", "value": max(0.0, round(remaining_budget, 2)), "fill": "#16A34A"},
                {"name": "Withdrawn / Cut", "value": max(0.0, round(festival.initial_budget - festival.revised_budget, 2)), "fill": "#F59E0B"},
            ],
            "event_status": [
                {"name": "Scheduled", "value": scheduled_cnt, "fill": "#2563EB"},
                {"name": "Completed", "value": completed_cnt, "fill": "#16A34A"},
                {"name": "Moved", "value": moved_cnt, "fill": "#F59E0B"},
                {"name": "Cancelled", "value": cancelled_cnt, "fill": "#DC2626"},
                {"name": "Planned", "value": planned_cnt, "fill": "#94A3B8"},
            ],
            "venue_utilization": venue_utilization,
            "volunteer_allocation": [
                {"name": "Assigned", "value": len(assigned_vols), "fill": "#2563EB"},
                {"name": "Unassigned Reserve", "value": len(unassigned_vols), "fill": "#16A34A"},
                {"name": "Unavailable", "value": len(unavailable_vols), "fill": "#DC2626"},
            ],
            "spending_by_category": [
                {"category": cat, "amount": round(amt, 2)}
                for cat, amt in sorted(category_spend.items(), key=lambda x: -x[1])
            ],
        },
        "ai_status": get_ai_service(user=current_user, db=db).status_info(),
        "unread_notifications": unread_notifs,
        "notifications": notifications,
        "recent_changes": recent_changes,
        "upcoming_events": upcoming_events,
    }

