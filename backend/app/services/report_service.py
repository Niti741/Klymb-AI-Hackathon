from __future__ import annotations

import csv
import io
from typing import List
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.models import Disruption, Event, Festival, ScheduleRevision, Speaker, Venue, Volunteer
from app.optimization.scoring import compute_score
from app.utils.time_utils import format_slot


def build_report_data(db: Session, festival: Festival) -> dict:
    revisions: List[ScheduleRevision] = (
        db.query(ScheduleRevision)
        .filter(ScheduleRevision.festival_id == festival.id)
        .order_by(ScheduleRevision.revision_number.asc())
        .all()
    )
    events = db.query(Event).filter(Event.festival_id == festival.id).order_by(Event.event_code).all()
    venues = {v.id: v for v in db.query(Venue).filter(Venue.festival_id == festival.id).all()}
    volunteers = db.query(Volunteer).filter(Volunteer.festival_id == festival.id).all()
    disruptions = (
        db.query(Disruption)
        .filter(Disruption.festival_id == festival.id)
        .order_by(Disruption.sequence_order.asc())
        .all()
    )
    score = compute_score(db, festival)
    latest_rev = revisions[-1] if revisions else None
    snap_by_ev = {s.event_id: s for s in (latest_rev.snapshots if latest_rev else [])}

    rows = []
    for ev in events:
        snap = snap_by_ev.get(ev.id)
        venue = venues.get(ev.assigned_venue_id) if ev.assigned_venue_id else None
        rows.append({
            "event_code": ev.event_code,
            "event_name": ev.name,
            "category": ev.category,
            "priority": ev.priority_label,
            "time_slot": format_slot(ev.scheduled_day, ev.start_minute, ev.end_minute),
            "venue": f"{venue.name} ({venue.venue_code})" if venue else "—",
            "assigned_volunteers": ", ".join(snap.volunteer_codes) if snap and snap.volunteer_codes else "—",
            "volunteer_count": len(snap.volunteer_codes) if snap and snap.volunteer_codes else 0,
            "event_cost": round(snap.total_cost if snap else 0.0, 2),
            "status": ev.status,
            "reason": ev.status_reason or (snap.reason if snap else ""),
        })

    initial_rev = revisions[0] if revisions else None
    unassigned_vols = sum(1 for v in volunteers if v.is_available and v.assignment_status == "Unassigned")
    saved_events = sum(1 for e in events if e.status in ("Completed", "Scheduled", "Moved", "In Progress"))
    cancelled_events = sum(1 for e in events if e.status == "Cancelled")
    completed_events = sum(1 for e in events if e.status == "Completed")
    total_spending = score["verification"]["verified_total_spending"]
    remaining_funds = round(festival.revised_budget - total_spending, 2)

    return {
        "festival_name": festival.name,
        "status": festival.status,
        "initial_budget": festival.initial_budget,
        "revised_budget": festival.revised_budget,
        "budget_impact": round(festival.initial_budget - festival.revised_budget, 2),
        "total_spending": total_spending,
        "remaining_funds": remaining_funds,
        "unassigned_volunteers": unassigned_vols,
        "total_volunteers": len(volunteers),
        "saved_events": saved_events,
        "completed_events": completed_events,
        "cancelled_events": cancelled_events,
        "hard_violations": score["hard_violations"],
        "score": score,
        "initial_revision_code": initial_rev.revision_code if initial_rev else None,
        "latest_revision_code": latest_rev.revision_code if latest_rev else None,
        "revision_count": len(revisions),
        "disruptions": [
            {
                "update_code": d.update_code,
                "title": d.title,
                "type": d.disruption_type,
                "severity": d.severity,
                "financial_impact": d.financial_impact,
                "status": d.processing_status,
                "summary": d.summary,
            }
            for d in disruptions
        ],
        "schedule_rows": rows,
        "revisions_timeline": [
            {
                "revision_code": r.revision_code,
                "trigger_type": r.trigger_type,
                "trigger_description": r.trigger_description,
                "events_scheduled": r.events_scheduled,
                "events_completed": r.events_completed,
                "events_moved": r.events_moved,
                "events_cancelled": r.events_cancelled,
                "total_spending": r.total_spending,
                "available_budget": r.available_budget,
                "remaining_funds": r.remaining_funds,
                "score_total": r.score_total,
                "hard_violations": r.hard_violations,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in revisions
        ],
    }


def generate_csv_report(report: dict) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["FestRescue AI Report", report["festival_name"]])
    writer.writerow(["Status", report["status"], "Revision", report["latest_revision_code"] or "—"])
    writer.writerow(["Initial Budget (INR)", report["initial_budget"], "Revised Budget (INR)", report["revised_budget"]])
    writer.writerow(["Total Spending (INR)", report["total_spending"], "Remaining Funds (INR)", report["remaining_funds"]])
    writer.writerow(["Saved Events", report["saved_events"], "Cancelled Events", report["cancelled_events"]])
    writer.writerow(["Unassigned Volunteers", report["unassigned_volunteers"], "Score (/100)", report["score"]["total_score"]])
    writer.writerow([])
    writer.writerow([
        "Event ID", "Event Name", "Category", "Priority", "Time Slot",
        "Venue", "Assigned Volunteers", "Cost (INR)", "Status", "Reason / Notes"
    ])
    for r in report["schedule_rows"]:
        writer.writerow([
            r["event_code"], r["event_name"], r["category"], r["priority"], r["time_slot"],
            r["venue"], r["assigned_volunteers"], r["event_cost"], r["status"], r["reason"],
        ])
    return buf.getvalue()


def generate_pdf_report(report: dict) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=0.45 * inch,
        rightMargin=0.45 * inch,
        topMargin=0.45 * inch,
        bottomMargin=0.45 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TitleCustom", parent=styles["Heading1"], textColor=colors.HexColor("#172033"), fontSize=18, spaceAfter=6)
    sub_style = ParagraphStyle("SubCustom", parent=styles["Normal"], textColor=colors.HexColor("#64748B"), fontSize=9, spaceAfter=12)
    cell_style = ParagraphStyle("CellCustom", parent=styles["Normal"], fontSize=7, leading=9, textColor=colors.HexColor("#172033"))

    story = [
        Paragraph(f"FestRescue AI — {report['festival_name']}", title_style),
        Paragraph(
            f"Revision: {report['latest_revision_code'] or 'N/A'} | Status: {report['status']} | "
            f"Score: {report['score']['total_score']:.1f}/100 (Grade {report['score']['grade']}) | "
            f"Hard Violations: {report['hard_violations']}",
            sub_style,
        ),
    ]

    kpi_data = [
        ["Initial Budget", "Revised Budget", "Total Spending", "Remaining Funds", "Saved Events", "Cancelled", "Unassigned Vols"],
        [
            f"INR {report['initial_budget']:,.0f}",
            f"INR {report['revised_budget']:,.0f}",
            f"INR {report['total_spending']:,.0f}",
            f"INR {report['remaining_funds']:,.0f}",
            str(report["saved_events"]),
            str(report["cancelled_events"]),
            str(report["unassigned_volunteers"]),
        ],
    ]
    kpi_tbl = Table(kpi_data, colWidths=[1.4 * inch] * 7)
    kpi_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EFF6FF")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#2563EB")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 1), (-1, 1), 9),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(kpi_tbl)
    story.append(Spacer(1, 14))

    table_data = [[
        "Event ID", "Event Name", "Priority", "Time Slot", "Venue", "Vols", "Cost (INR)", "Status", "Reason for Changes"
    ]]
    for r in report["schedule_rows"]:
        table_data.append([
            r["event_code"],
            Paragraph(r["event_name"], cell_style),
            r["priority"],
            Paragraph(r["time_slot"], cell_style),
            Paragraph(r["venue"], cell_style),
            str(r["volunteer_count"]),
            f"{r['event_cost']:,.0f}",
            r["status"],
            Paragraph((r["reason"] or "")[:140], cell_style),
        ])

    tbl = Table(
        table_data,
        colWidths=[0.7 * inch, 1.85 * inch, 0.65 * inch, 1.15 * inch, 1.45 * inch, 0.42 * inch, 0.72 * inch, 0.75 * inch, 2.3 * inch],
        repeatRows=1,
    )
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2563EB")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 7.5),
        ("FONTSIZE", (0, 1), (-1, -1), 7),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#E2E8F0")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(tbl)
    doc.build(story)
    return buf.getvalue()

