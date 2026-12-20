from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    AIExplanation,
    AuditLog,
    BudgetTransaction,
    Disruption,
    Event,
    EventAssignment,
    Festival,
    FestivalRule,
    Notification,
    Role,
    ScheduleRevision,
    ScheduleSnapshot,
    Speaker,
    Sponsor,
    User,
    Venue,
    Volunteer,
    VolunteerShift,
)
from app.optimization.crisis_engine import run_initial_optimization
from app.security.auth import hash_password
from app.utils.audit import log_audit
from app.utils.notifications import create_notification

DEFAULT_RULES = [
    # Attendee Rules
    ("attendee", "ATT-01", "Entry & Registration", "All attendees must check in with a valid digital pass or college ID.", "Registration desks open 60 minutes before the first session. Wristbands/badges must remain visible inside all event venues.", "Digital pass + ID check"),
    ("attendee", "ATT-02", "Venue Capacity Compliance", "Occupancy may never exceed posted venue seating limits.", "Organizers enforce hard headcount limits aligned with the Scheduling Engine's capacity constraints for safe evacuation.", "Hard capacity limit"),
    ("attendee", "ATT-03", "Prohibited Items", "Flammable materials, sharp objects, and unauthorized drones are banned.", "Security checks operate at all main gates. Violation results in immediate pass revocation.", "Safety screening"),
    ("attendee", "ATT-04", "Emergency Procedures", "Follow marked exit routes and volunteer guidance during alerts.", "Assembly points are located at the Central Campus Courtyard. Never use elevators during an evacuation.", "Evacuation protocol"),
    ("attendee", "ATT-05", "Code of Conduct", "Maintain respectful, inclusive conduct toward participants and staff.", "Harassment, vandalism, or disruption of scheduled events will result in removal from the festival.", "Conduct policy"),
    # Volunteer Rules
    ("volunteer", "VOL-01", "Reporting Time & Attendance", "Report to the assigned venue desk 20 minutes before shift start.", "Attendance is logged via the Volunteer Portal. Notify your sector lead at least 2 hours prior if unable to attend.", "20-min early reporting"),
    ("volunteer", "VOL-02", "Shift Completion & Handover", "Do not vacate a station until relieved by the next shift or lead.", "Complete a brief status handover (headcount, AV status, pending issues) before signing off a shift.", "No unstaffed posts"),
    ("volunteer", "VOL-03", "Communication Protocols", "Keep event notifications active and confirm schedule updates promptly.", "Use official Incident Management alerts for rapid relocations, speaker swaps, or venue closures.", "Alert acknowledgment"),
    ("volunteer", "VOL-04", "Emergency Escalation", "Escalate medical, power, crowd, or safety hazards immediately.", "Contact the Floor Lead first, then log an incident alert for Organizer review. Do not improvise unsafe fixes.", "Escalation chain"),
    # Organizer Rules
    ("organizer", "ORG-01", "Budget Approval Thresholds", "Committed spending can never exceed the revised available budget.", "Every cost change requires a documented reason and creates an immutable entry in the Financial Overview ledger.", "Zero budget overrun"),
    ("organizer", "ORG-02", "Venue & Resource Approvals", "Verify capacity, equipment, and staffing before locking any move.", "Manual overrides and drag-and-drop timeline edits pass backend constraint checks before updating the schedule.", "Constraint-gated edits"),
    ("organizer", "ORG-03", "Crisis Approval Procedures", "Process disruptions sequentially and preserve completed events.", "Completed events are immutable. Run the Simulation Lab first for high-impact changes before applying live.", "Sequential recovery"),
    # Event Rules
    ("event", "EVT-01", "Minimum Staffing Requirement", "No event may run below its defined minimum volunteer headcount.", "The Scheduling Engine blocks overlapping volunteer shifts and flags understaffed slots automatically.", "Staffing floor"),
    ("event", "EVT-02", "Equipment & Duration Limits", "Events must fit strictly inside their allocated duration and venue gear.", "Overtime requires organizer approval to avoid cascading delays to downstream venue bookings.", "Strict slot bounds"),
    ("event", "EVT-03", "Speaker Confirmation Policy", "Speaker-dependent sessions require an available primary or backup speaker.", "If both primary and compatible backup speakers are unavailable, the event must be rescheduled or cancelled.", "Speaker exclusivity"),
]


def ensure_default_rules(db: Session, festival_id: int):
    existing = db.query(FestivalRule).filter(FestivalRule.festival_id == festival_id).count()
    if existing > 0:
        return
    for cat, code, title, summary, details, tooltip in DEFAULT_RULES:
        db.add(FestivalRule(
            festival_id=festival_id,
            category=cat,
            rule_code=code,
            title=title,
            summary=summary,
            details=details,
            tooltip=tooltip,
            is_mandatory=True,
            version=1,
            updated_by="system",
        ))
    db.flush()


VENUES_SEED = [
    ("VEN-01", "Main Auditorium", 1200, "Academic Block A, Ground Floor", ["stage", "sound", "projector", "mic", "lighting", "ac"], 12000.0),
    ("VEN-02", "Innovation Seminar Hall", 300, "Tech Center, Floor 2", ["projector", "sound", "mic", "wifi", "ac", "whiteboard"], 5000.0),
    ("VEN-03", "Open Air Amphitheatre", 1500, "Central Campus Courtyard", ["stage", "sound", "lighting", "mic"], 13000.0),
    ("VEN-04", "Venue B: Robotics & Maker Lab", 220, "Engineering Wing, Block C", ["projector", "wifi", "mic", "power", "workbench", "safety_kit"], 4500.0),
    ("VEN-05", "Venue A: Lecture Hall A", 120, "Academic Block B, Room 101", ["projector", "wifi", "mic", "whiteboard", "ac"], 2500.0),
    ("VEN-06", "AI Computing Center", 200, "CS Building, Floor 3", ["projector", "wifi", "mic", "power", "computers", "ac"], 3800.0),
    ("VEN-07", "Cultural Studio B", 250, "Student Union, Floor 1", ["stage", "sound", "lighting", "mic", "ac"], 3500.0),
    ("VEN-08", "Media & Design Pavilion", 180, "Design Block, Atrium", ["projector", "wifi", "power", "whiteboard", "ac", "mic"], 3000.0),
    ("VEN-09", "Courtyard Lawn Arena", 800, "East Campus Grounds", ["stage", "sound", "mic", "power", "lighting"], 5500.0),
    ("VEN-10", "Executive Conference Suite", 100, "Admin Tower, Floor 4", ["projector", "wifi", "mic", "whiteboard", "ac"], 2000.0),
]

SPEAKERS_SEED = [
    ("SPK-01", "Dr. Ananya Rao", "Artificial Intelligence", "IIT Madras", True, False, 4000.0),
    ("SPK-02", "Vikram Malhotra", "Artificial Intelligence", "NVIDIA Developer Advocates", True, True, 3000.0),
    ("SPK-03", "Meera Nair", "Cloud & DevOps", "CloudScale India", True, False, 3500.0),
    ("SPK-04", "Rohan Kulkarni", "Cloud & DevOps", "DevOps Collective", True, True, 2500.0),
    ("SPK-05", "Dr. Kabir Verma", "Cybersecurity", "CERT-In Advisor", True, False, 3000.0),
    ("SPK-06", "Priya Subramanian", "Cybersecurity", "SecureStack Labs", True, True, 2000.0),
    ("SPK-07", "Arjun Deshmukh", "Product Design", "Studio Pixel", True, False, 2500.0),
    ("SPK-08", "Sneha Chatterjee", "Quantum Computing", "Quantum Research Hub", True, False, 3500.0),
    ("SPK-09", "Devansh Joshi", "Startup & Venture", "Apex Seed Fund", True, False, 2000.0),
    ("SPK-10", "Neha Bansal", "Robotics & IoT", "RoboCore Systems", True, False, 2500.0),
    ("SPK-11", "Siddharth Menon", "Robotics & IoT", "MakerGuild India", True, True, 2000.0),
]

SPONSORS_SEED = [
    ("SPN-01", "Vertex Tech Corp", "Title", 200000.0, "Radhika Sen"),
    ("SPN-02", "CloudScale India", "Platinum", 150000.0, "Karan Mehta"),
    ("SPN-03", "NovaLabs AI", "Gold", 100000.0, "Tanya Kapoor"),
    ("SPN-04", "Campus Spark Foundation", "Silver", 50000.0, "Rajesh Iyer"),
]

# 30 realistic college festival events calibrated cleanly under ₹5,00,000 initial budget.
# Columns: (code, name, category, priority, p_label, attendees, req_cap, dur_min, pref_day, pref_start, min_vol, eq, skills, req_sp, sp_exp, pref_sp_code, op_cost, eq_cost)
EVENTS_SEED = [
    ("EVT-01", "Grand Inaugural Ceremony & Welcome", "Ceremony", 1, "Critical", 950, 800, 60, 1, 540, 4, ["stage", "sound", "mic", "lighting"], ["stage", "crowd"], True, "Artificial Intelligence", "SPK-01", 10000, 2000),
    ("EVT-02", "Opening Tech Expo & Check-In", "Exhibition", 1, "Critical", 600, 500, 60, 1, 540, 3, ["stage", "sound", "mic"], ["registration", "crowd"], False, None, None, 6500, 1500),
    ("EVT-03", "Hackathon Kickoff & Problem Release", "Competition", 1, "Critical", 260, 250, 60, 1, 600, 3, ["projector", "wifi", "mic"], ["tech", "registration"], False, None, None, 8000, 1500),
    ("EVT-04", "Keynote: Future of Generative AI", "Keynote", 1, "Critical", 850, 800, 60, 1, 660, 3, ["stage", "sound", "projector", "mic"], ["av", "crowd"], True, "Artificial Intelligence", "SPK-01", 11000, 1500),
    ("EVT-05", "Cloud Native Architecture Deep Dive", "Tech Talk", 2, "High", 240, 220, 60, 1, 660, 2, ["projector", "wifi", "mic"], ["tech", "av"], True, "Cloud & DevOps", "SPK-03", 6500, 1000),
    ("EVT-06", "Capture The Flag (CTF) Finals", "Competition", 1, "Critical", 180, 160, 120, 1, 720, 3, ["projector", "wifi", "power"], ["tech", "safety"], True, "Cybersecurity", "SPK-05", 10000, 2000),
    ("EVT-07", "UI/UX Design Sprint Challenge", "Workshop", 2, "High", 150, 150, 90, 1, 720, 2, ["projector", "wifi", "whiteboard"], ["media", "hospitality"], True, "Product Design", "SPK-07", 6000, 1000),
    # Exact demo case target: 200-person workshop!
    ("EVT-08", "AI & Robotics Hands-On Workshop", "Workshop", 1, "Critical", 200, 200, 90, 1, 780, 3, ["projector", "wifi", "mic"], ["tech", "safety"], True, "Robotics & IoT", "SPK-10", 9500, 2000),
    ("EVT-09", "Battle of the Bands Prelims", "Cultural", 2, "High", 750, 700, 120, 1, 840, 4, ["stage", "sound", "lighting", "mic"], ["stage", "crowd"], False, None, None, 12000, 2500),
    ("EVT-10", "Startup Pitch Arena - Round 1", "Entrepreneurship", 2, "High", 220, 200, 90, 1, 840, 2, ["projector", "mic", "wifi"], ["hospitality", "media"], True, "Startup & Venture", "SPK-09", 7500, 1000),
    ("EVT-11", "Quantum Computing Fireside Chat", "Tech Talk", 3, "Medium", 160, 150, 60, 1, 900, 2, ["projector", "mic", "wifi"], ["av", "hospitality"], True, "Quantum Computing", "SPK-08", 5500, 800),
    ("EVT-12", "Classical Dance Showcase", "Cultural", 2, "High", 220, 200, 90, 1, 960, 3, ["stage", "sound", "lighting"], ["stage", "crowd"], False, None, None, 7500, 1500),
    ("EVT-13", "Drone Obstacle Arena Trials", "Competition", 2, "High", 550, 500, 90, 1, 960, 3, ["stage", "sound", "power"], ["safety", "crowd"], False, None, None, 9000, 2000),
    ("EVT-14", "Alumni Leadership Roundtable", "Networking", 3, "Medium", 85, 80, 60, 1, 600, 1, ["projector", "wifi", "mic"], ["hospitality"], False, None, None, 4000, 500),
    ("EVT-15", "Evening EDM & Fusion Concert", "Cultural", 1, "Critical", 1300, 1200, 120, 1, 1080, 5, ["stage", "sound", "lighting", "mic"], ["crowd", "safety", "stage"], False, None, None, 17000, 3500),
    ("EVT-16", "Day 2 Morning Standup & Safety Brief", "Operations", 2, "High", 90, 80, 60, 2, 540, 2, ["projector", "mic"], ["registration", "safety"], False, None, None, 3200, 500),
    ("EVT-17", "Cyber Defense Workshop", "Workshop", 2, "High", 180, 180, 90, 2, 600, 2, ["projector", "wifi", "power"], ["tech", "av"], True, "Cybersecurity", "SPK-05", 7000, 1000),
    ("EVT-18", "Autonomous Bot Maze Finale", "Competition", 1, "Critical", 210, 200, 90, 2, 600, 3, ["projector", "wifi", "power"], ["tech", "safety"], True, "Robotics & IoT", "SPK-10", 9500, 1800),
    ("EVT-19", "Women in Tech Panel Discussion", "Keynote", 2, "High", 280, 260, 60, 2, 660, 2, ["projector", "sound", "mic"], ["hospitality", "media"], True, "Cloud & DevOps", "SPK-03", 6800, 1000),
    ("EVT-20", "Photography & Film Walk Critique", "Creative", 3, "Medium", 110, 100, 60, 2, 660, 1, ["projector", "wifi"], ["media"], False, None, None, 3800, 700),
    ("EVT-21", "E-Sports Valorant Semifinals", "Gaming", 3, "Medium", 190, 180, 90, 2, 720, 2, ["projector", "wifi", "power"], ["tech", "crowd"], False, None, None, 7500, 1500),
    ("EVT-22", "Street Play (Nukkad Natak)", "Cultural", 2, "High", 650, 600, 60, 2, 780, 3, ["stage", "sound", "mic"], ["stage", "crowd"], False, None, None, 6000, 1000),
    ("EVT-23", "Competitive Coding Grand Final", "Competition", 1, "Critical", 190, 180, 120, 2, 840, 3, ["projector", "wifi", "power"], ["tech", "registration"], False, None, None, 9000, 1500),
    ("EVT-24", "Acoustic Unplugged Lounge", "Cultural", 4, "Low", 160, 150, 60, 2, 840, 2, ["stage", "sound", "mic"], ["stage", "hospitality"], False, None, None, 4500, 800),
    ("EVT-25", "Investor Demo Day & Pitch Finals", "Entrepreneurship", 2, "High", 270, 250, 90, 2, 900, 3, ["projector", "sound", "mic", "wifi"], ["hospitality", "av"], True, "Startup & Venture", "SPK-09", 8500, 1200),
    ("EVT-26", "Creative Writing & Slam Poetry", "Cultural", 4, "Low", 95, 90, 60, 2, 900, 1, ["mic", "projector"], ["media", "hospitality"], False, None, None, 3200, 500),
    ("EVT-27", "Fashion Walk Rehearsal & Prep", "Cultural", 3, "Medium", 220, 200, 60, 2, 960, 2, ["stage", "sound", "lighting"], ["stage", "safety"], False, None, None, 5800, 1200),
    ("EVT-28", "Stand-Up Comedy Night", "Cultural", 3, "Medium", 700, 650, 60, 2, 960, 3, ["stage", "sound", "mic", "lighting"], ["crowd", "av"], False, None, None, 10500, 1500),
    ("EVT-29", "Sustainability & Green Campus Forum", "Workshop", 4, "Low", 110, 100, 60, 2, 1020, 1, ["projector", "wifi", "whiteboard"], ["registration"], False, None, None, 3500, 500),
    ("EVT-30", "Valedictory, Awards & Closing Gala", "Ceremony", 1, "Critical", 1150, 1000, 90, 2, 1080, 4, ["stage", "sound", "projector", "mic", "lighting"], ["crowd", "stage", "hospitality"], True, "Artificial Intelligence", "SPK-02", 13000, 2500),
]

FIRST_NAMES = [
    "Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Sai", "Reyansh", "Ayaan", "Krishna", "Ishaan",
    "Diya", "Ananya", "Pari", "Aadhya", "Saanvi", "Kiara", "Myra", "Riya", "Aarohi", "Ira",
    "Rohan", "Karan", "Nikhil", "Siddharth", "Pranav", "Varun", "Tanvi", "Shreya", "Nandini", "Kavya",
    "Rahul", "Gaurav", "Harsh", "Yash", "Samar", "Meera", "Pooja", "Ritika", "Sanya", "Simran",
    "Akash", "Deepak", "Manish", "Pankaj", "Vikash", "Neha", "Swati", "Kriti", "Payal", "Divya",
]
LAST_NAMES = ["Sharma", "Patel", "Nair", "Verma", "Reddy", "Kulkarni", "Iyer", "Gupta", "Joshi", "Rao"]
SKILL_POOLS = [
    ["crowd", "safety"],
    ["av", "tech"],
    ["registration", "hospitality"],
    ["stage", "sound"],
    ["media", "hospitality"],
    ["tech", "registration"],
    ["crowd", "stage"],
    ["safety", "av"],
]


def ensure_roles_and_users(db: Session):
    settings = get_settings()
    role_defs = [
        ("super_admin", "Super Admin with full platform, security, settings, and reset control.", ["*"]),
        ("admin", "Full administrative access including reset, security, and destructive operations.", ["*"]),
        ("organizer", "Festival Organizer managing events, venues, workforce, incidents, simulations, and reports.", ["read", "write", "optimize", "crisis", "simulate", "export"]),
        ("volunteer", "Restricted Volunteer Portal access to personal shifts, venue info, updates, and rules.", ["volunteer_portal"]),
        ("viewer", "Read-only dashboard and reporting access.", ["read"]),
    ]
    roles = {}
    for name, desc, perms in role_defs:
        r = db.query(Role).filter(Role.name == name).first()
        if not r:
            r = Role(name=name, description=desc, permissions=perms)
            db.add(r)
            db.flush()
        roles[name] = r

    if not db.query(User).filter(User.email == settings.demo_admin_email).first():
        db.add(User(
            email=settings.demo_admin_email,
            full_name="Fest Admin",
            hashed_password=hash_password(settings.demo_admin_password),
            role_id=roles["admin"].id,
            is_active=True,
        ))
    if not db.query(User).filter(User.email == settings.demo_organizer_email).first():
        db.add(User(
            email=settings.demo_organizer_email,
            full_name="Priya Deshmukh (Lead Organizer)",
            hashed_password=hash_password(settings.demo_organizer_password),
            role_id=roles["organizer"].id,
            is_active=True,
        ))
    db.commit()


def seed_festival(db: Session, reset: bool = False, generate_initial_schedule: bool = True, generate_ai: bool = False) -> Festival:
    """Seeds (or resets) the complete 5,000-attendee, 50-volunteer, 10-venue, 30-event, ₹5,00,000 festival."""
    ensure_roles_and_users(db)

    existing = db.query(Festival).filter(Festival.code == "AURA2026").first()
    if existing and not reset:
        existing.is_demo = True
        ensure_default_rules(db, existing.id)
        db.commit()
        return existing

    if existing and reset:
        # Delete dependent records cleanly (SQLAlchemy cascades handle most, explicit order for SQLite safety)
        db.query(Notification).filter(Notification.festival_id == existing.id).delete(synchronize_session=False)
        db.query(FestivalRule).filter(FestivalRule.festival_id == existing.id).delete(synchronize_session=False)
        db.query(AIExplanation).filter(AIExplanation.festival_id == existing.id).delete(synchronize_session=False)
        db.query(BudgetTransaction).filter(BudgetTransaction.festival_id == existing.id).delete(synchronize_session=False)
        db.query(Disruption).filter(Disruption.festival_id == existing.id).delete(synchronize_session=False)
        db.query(VolunteerShift).filter(VolunteerShift.festival_id == existing.id).delete(synchronize_session=False)
        db.query(EventAssignment).filter(EventAssignment.festival_id == existing.id).delete(synchronize_session=False)
        revs = db.query(ScheduleRevision).filter(ScheduleRevision.festival_id == existing.id).all()
        for rev in revs:
            db.query(ScheduleSnapshot).filter(ScheduleSnapshot.revision_id == rev.id).delete(synchronize_session=False)
        db.query(ScheduleRevision).filter(ScheduleRevision.festival_id == existing.id).delete(synchronize_session=False)
        db.query(AuditLog).filter(AuditLog.festival_id == existing.id).delete(synchronize_session=False)
        db.query(Event).filter(Event.festival_id == existing.id).delete(synchronize_session=False)
        db.query(Speaker).filter(Speaker.festival_id == existing.id).delete(synchronize_session=False)
        db.query(Venue).filter(Venue.festival_id == existing.id).delete(synchronize_session=False)
        db.query(Volunteer).filter(Volunteer.festival_id == existing.id).delete(synchronize_session=False)
        db.query(Sponsor).filter(Sponsor.festival_id == existing.id).delete(synchronize_session=False)
        db.delete(existing)
        db.commit()

    festival = Festival(
        code="AURA2026",
        name="AURA '26 Tech & Cultural Fest",
        tagline="Annual Inter-College Innovation, Engineering & Arts Festival",
        festival_date="2026-12-20",
        currency="INR",
        event_categories=["Ceremony", "Competition", "Workshop", "Keynote", "Tech Talk", "Cultural", "Entrepreneurship", "Networking", "Exhibition", "Creative", "Gaming", "Operations"],
        is_demo=True,
        status="Planning",
        total_attendees=5000,
        initial_budget=500000.0,
        revised_budget=500000.0,
        days=2,
        day_start_minute=540,   # 09:00
        day_end_minute=1200,    # 20:00
        slot_step_minutes=30,
    )
    db.add(festival)
    db.flush()
    ensure_default_rules(db, festival.id)
    create_notification(
        db,
        festival_id=festival.id,
        category="system",
        title="Demo Festival Workspace Ready",
        message="AURA '26 sample data is isolated from real organizer accounts. Explore the schedule, simulate crises, or reset anytime.",
        severity="info",
        link_path="/",
    )

    # 10 Venues
    for vcode, name, cap, loc, eq, cost in VENUES_SEED:
        db.add(Venue(
            festival_id=festival.id,
            venue_code=vcode,
            name=name,
            capacity=cap,
            location=loc,
            equipment=eq,
            failed_equipment=[],
            operating_cost=cost,
            status="Available",
            is_available=True,
        ))
    db.flush()

    # Speakers (with backups)
    sp_by_code = {}
    for scode, name, exp, org, avail, backup, fee in SPEAKERS_SEED:
        sp = Speaker(
            festival_id=festival.id,
            speaker_code=scode,
            name=name,
            expertise=exp,
            organization=org,
            is_available=avail,
            is_backup=backup,
            fee=fee,
        )
        db.add(sp)
        db.flush()
        sp_by_code[scode] = sp

    # 50 Volunteers
    for i in range(50):
        name = f"{FIRST_NAMES[i]} {LAST_NAMES[i % len(LAST_NAMES)]}"
        skills = SKILL_POOLS[i % len(SKILL_POOLS)]
        # Generous overlapping shift coverage (09:00-20:00) so staffing is realistic & balanced
        shift_start = 540 if i % 5 != 4 else 600
        shift_end = 1200
        db.add(Volunteer(
            festival_id=festival.id,
            volunteer_code=f"VOL-{i + 1:02d}",
            name=name,
            email=f"vol{i + 1:02d}@aura2026.edu",
            skills=skills,
            availability_days=[1, 2],
            shift_start_minute=shift_start,
            shift_end_minute=shift_end,
            is_available=True,
            max_hours=12.0,
            assignment_status="Unassigned",
        ))
    db.flush()

    # 30 Events
    for row in EVENTS_SEED:
        (
            ecode, name, cat, prio, plabel, att, req_cap, dur,
            pday, pstart, min_vol, eq, skills, req_sp, sp_exp, pref_sp_code, op_cost, eq_cost
        ) = row
        pref_sp_id = sp_by_code[pref_sp_code].id if pref_sp_code and pref_sp_code in sp_by_code else None
        db.add(Event(
            festival_id=festival.id,
            event_code=ecode,
            name=name,
            category=cat,
            description=f"{name} hosted as part of AURA '26 {cat} track for {att} expected attendees.",
            priority=prio,
            priority_label=plabel,
            expected_attendees=att,
            required_venue_capacity=req_cap,
            duration_minutes=dur,
            preferred_day=pday,
            preferred_start_minute=pstart,
            min_volunteers=min_vol,
            required_equipment=eq,
            required_skills=skills,
            requires_speaker=req_sp,
            speaker_expertise=sp_exp,
            preferred_speaker_id=pref_sp_id,
            operating_cost=float(op_cost),
            equipment_cost=float(eq_cost),
            status="Planned",
        ))
    db.flush()

    # 4 Sponsors totaling exactly ₹5,00,000
    running_budget = 0.0
    for idx, (spcode, sname, tier, amt, contact) in enumerate(SPONSORS_SEED, start=1):
        sp = Sponsor(
            festival_id=festival.id,
            sponsor_code=spcode,
            name=sname,
            tier=tier,
            committed_amount=amt,
            withdrawn_amount=0.0,
            status="Active",
            contact_name=contact,
        )
        db.add(sp)
        db.flush()
        prev_b = running_budget
        running_budget += amt
        db.add(BudgetTransaction(
            festival_id=festival.id,
            transaction_code=f"TXN-{idx:04d}",
            category="Sponsor Income",
            description=f"Initial {tier} sponsor commitment from {sname} ({spcode}).",
            amount=amt,
            previous_budget=prev_b,
            new_budget=running_budget,
            sponsor_id=sp.id,
            recorded_by="system",
        ))

    log_audit(
        db=db,
        action="festival.seeded",
        entity_type="festival",
        entity_id=festival.code,
        festival_id=festival.id,
        description="Seeded AURA '26 with 5,000 attendees, 10 venues, 50 volunteers, 30 events, 11 speakers, and ₹5,00,000 initial budget.",
        metadata={"reset": reset},
    )
    db.commit()
    db.refresh(festival)

    if generate_initial_schedule:
        run_initial_optimization(
            db=db,
            festival=festival,
            trigger_description="Initial feasible schedule generated by Google OR-Tools CP-SAT for 30 events, 10 venues, and 50 volunteers (₹5,00,000 budget).",
            generate_ai=generate_ai,
        )
        # Lock first two Day-1 morning events (EVT-01 & EVT-02) as Completed to reflect live festival execution?
        # Keep them Scheduled on initial seed so organizer can mark complete OR demo runner marks them complete before crisis!
        db.refresh(festival)

    return festival
