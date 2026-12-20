import os
import sys
import tempfile
from unittest.mock import MagicMock, patch
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

# Use an isolated SQLite DB per test session
_TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_TEST_DB_FILE.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_FILE.name}"
os.environ["NVIDIA_API_KEY"] = ""  # Force fallback test by default
os.environ["SECRET_KEY"] = "test-secret-key-super-long-1234567890"
os.environ["RATE_LIMIT_PER_MINUTE"] = "500"

from app.core.database import Base, get_db
from app.main import app
from app.models import AuditLog, BudgetTransaction, Disruption, Event, Festival, Role, ScheduleRevision, Speaker, User, Venue, Volunteer
from app.optimization.crisis_engine import apply_disruption_sequential, run_exact_demo_case, run_simulation
from app.optimization.scheduler import (
    EventInput,
    SpeakerInput,
    VenueInput,
    VolunteerInput,
    optimize_schedule,
    verify_schedule,
)
from app.optimization.scoring import compute_score
from app.security.auth import hash_password
from app.services.seed_service import seed_festival
from app.ai.nvidia_service import NvidiaAIService


engine = create_engine(os.environ["DATABASE_URL"], connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture()
def db_session():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def seeded_db(db_session):
    seed_festival(db_session, reset=True, generate_initial_schedule=True, generate_ai=True)
    return db_session


@pytest.fixture()
def client(seeded_db):
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, email: str, password: str) -> str:
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


# ---------------------------------------------------------------------------
# CHECKPOINT 2: DATABASE & SEED DATA
# ---------------------------------------------------------------------------
def test_database_seed_counts_and_constraints(seeded_db):
    fest = seeded_db.query(Festival).filter_by(code="AURA2026").first()
    assert fest is not None
    assert fest.total_attendees == 5000
    assert fest.initial_budget == 500000.0
    assert seeded_db.query(Venue).filter_by(festival_id=fest.id).count() == 10
    assert seeded_db.query(Volunteer).filter_by(festival_id=fest.id).count() == 50
    assert seeded_db.query(Event).filter_by(festival_id=fest.id).count() == 30
    assert seeded_db.query(ScheduleRevision).filter_by(festival_id=fest.id).count() == 1
    assert seeded_db.query(BudgetTransaction).filter_by(festival_id=fest.id).count() == 4
    sc = compute_score(seeded_db, fest)
    assert sc["is_feasible"] is True
    assert sc["hard_violations"] == 0
    assert sc["verification"]["verified_total_spending"] <= 500000.0
    assert len(seeded_db.query(Event).filter_by(status="Cancelled").all()) == 0


# ---------------------------------------------------------------------------
# CHECKPOINT 3: SCHEDULING HARD CONSTRAINTS (UNIT TESTS)
# ---------------------------------------------------------------------------
def test_scheduler_enforces_venue_capacity_equipment_budget_and_staffing():
    venues = [
        VenueInput(1, "V-SMALL", "Small Hall", 100, 1000.0, ["projector", "mic"]),
        VenueInput(2, "V-BIG", "Big Hall", 250, 2000.0, ["projector", "mic", "sound"]),
    ]
    speakers = [
        SpeakerInput(1, "S1", "Dr. One", "AI", fee=500.0, is_available=True),
    ]
    vols = [
        VolunteerInput(1, "VL1", "Vol 1", ["tech"], [1], 540, 1080, True, 8.0),
        VolunteerInput(2, "VL2", "Vol 2", ["av"], [1], 540, 1080, True, 8.0),
    ]
    events = [
        EventInput(
            id=1, event_code="E1", name="Big AI Talk", category="Tech", priority=1, priority_label="Critical",
            expected_attendees=200, required_venue_capacity=200, duration_minutes=60,
            preferred_day=1, preferred_start_minute=600, min_volunteers=2,
            required_equipment=["projector", "sound"], required_skills=["tech"],
            requires_speaker=True, speaker_expertise="AI", preferred_speaker_id=1,
            operating_cost=5000.0, equipment_cost=500.0,
        ),
        EventInput(
            id=2, event_code="E2", name="Overlapping Small Talk", category="Tech", priority=3, priority_label="Medium",
            expected_attendees=80, required_venue_capacity=80, duration_minutes=60,
            preferred_day=1, preferred_start_minute=600, min_volunteers=2,
            required_equipment=["projector"], required_skills=[],
            requires_speaker=False, speaker_expertise=None, preferred_speaker_id=None,
            operating_cost=2000.0, equipment_cost=0.0,
        ),
    ]
    res = optimize_schedule(events, venues, speakers, vols, available_budget=15000.0, days=1, day_start_minute=540, day_end_minute=840)
    assert res.verification_report["is_feasible"] is True
    e1 = next(a for a in res.assignments if a.event_code == "E1")
    e2 = next(a for a in res.assignments if a.event_code == "E2")
    assert e1.scheduled is True
    assert e1.venue_code == "V-BIG"  # Must reject V-SMALL (cap 100 < 200 and missing sound)
    assert e2.scheduled is True
    # Because only 2 volunteers exist, E1 and E2 cannot overlap!
    assert e1.start_minute != e2.start_minute


def test_scheduler_cancels_when_speaker_or_budget_impossible():
    venues = [VenueInput(1, "V1", "Hall", 200, 5000.0, ["mic"])]
    speakers = [SpeakerInput(1, "S1", "Unavailable Speaker", "Quantum", fee=1000.0, is_available=False)]
    vols = [VolunteerInput(1, "VL1", "Vol 1", [], [1], 540, 1080, True, 8.0)]
    events = [
        EventInput(
            id=1, event_code="E1", name="Quantum Talk", category="Talk", priority=1, priority_label="Critical",
            expected_attendees=100, required_venue_capacity=100, duration_minutes=60,
            preferred_day=1, preferred_start_minute=600, min_volunteers=1,
            required_equipment=["mic"], required_skills=[],
            requires_speaker=True, speaker_expertise="Quantum", preferred_speaker_id=1,
            operating_cost=1000.0, equipment_cost=0.0,
        ),
        EventInput(
            id=2, event_code="E2", name="Expensive Concert", category="Cultural", priority=2, priority_label="High",
            expected_attendees=100, required_venue_capacity=100, duration_minutes=60,
            preferred_day=1, preferred_start_minute=660, min_volunteers=1,
            required_equipment=["mic"], required_skills=[],
            requires_speaker=False, speaker_expertise=None, preferred_speaker_id=None,
            operating_cost=50000.0, equipment_cost=0.0,
        ),
    ]
    res = optimize_schedule(events, venues, speakers, vols, available_budget=10000.0, days=1, day_start_minute=540, day_end_minute=840)
    assert res.events_cancelled == 2
    assert res.verification_report["is_feasible"] is True
    e1 = next(a for a in res.assignments if a.event_code == "E1")
    e2 = next(a for a in res.assignments if a.event_code == "E2")
    assert "speaker" in e1.reason.lower()
    assert "budget" in e2.reason.lower()


# ---------------------------------------------------------------------------
# CHECKPOINT 4 & 9: SEQUENTIAL CRISIS RECOVERY + IMMUTABILITY + END-TO-END
# ---------------------------------------------------------------------------
def test_sequential_three_disruptions_and_completed_immutability(seeded_db):
    fest = seeded_db.query(Festival).filter_by(code="AURA2026").first()

    # Freeze EVT-01 & EVT-02 as Completed before disruptions
    e1 = seeded_db.query(Event).filter_by(event_code="EVT-01").first()
    e2 = seeded_db.query(Event).filter_by(event_code="EVT-02").first()
    e1_orig = (e1.assigned_venue_id, e1.scheduled_day, e1.start_minute)
    e2_orig = (e2.assigned_venue_id, e2.scheduled_day, e2.start_minute)
    e1.status = "Completed"
    e1.is_locked_completed = True
    e2.status = "Completed"
    e2.is_locked_completed = True
    seeded_db.commit()

    # UPDATE 1: Speaker Cancellation
    d1, r1 = apply_disruption_sequential(
        seeded_db, fest, "speaker_cancellation",
        "Update 1: Speaker Cancellation", "SPK-10 and SPK-05 cancel.",
        {"speaker_codes": ["SPK-10", "SPK-05"]}, generate_ai=True,
    )
    assert d1.processing_status == "Processed"
    assert r1.hard_violations == 0

    # UPDATE 2: Two Venues Close
    d2, r2 = apply_disruption_sequential(
        seeded_db, fest, "venue_closure",
        "Update 2: Two Venues Close", "VEN-06 and VEN-07 close.",
        {"venue_codes": ["VEN-06", "VEN-07"]}, generate_ai=True,
    )
    assert d2.processing_status == "Processed"
    assert r2.hard_violations == 0

    # UPDATE 3: Sponsor Withdraws ₹1,50,000 (₹5L -> ₹3.5L)
    d3, r3 = apply_disruption_sequential(
        seeded_db, fest, "sponsor_withdrawal",
        "Update 3: Sponsor Withdraws", "CloudScale India withdraws ₹1,50,000.",
        {"sponsor_code": "SPN-02", "amount": 150000.0}, financial_impact=150000.0, generate_ai=True,
    )
    assert d3.processing_status == "Processed"
    assert fest.revised_budget == 350000.0
    assert r3.total_spending <= 350000.0
    assert r3.remaining_funds >= 0.0
    assert r3.hard_violations == 0

    # Verify completed events remained 100% immutable
    seeded_db.refresh(e1)
    seeded_db.refresh(e2)
    assert (e1.assigned_venue_id, e1.scheduled_day, e1.start_minute) == e1_orig
    assert (e2.assigned_venue_id, e2.scheduled_day, e2.start_minute) == e2_orig
    assert e1.status == "Completed" and e2.status == "Completed"

    # Verify revisions & audit log consistency
    revs = seeded_db.query(ScheduleRevision).filter_by(festival_id=fest.id).all()
    assert len(revs) == 4  # initial + 3 disruptions
    assert seeded_db.query(Disruption).filter_by(festival_id=fest.id, processing_status="Processed").count() == 3
    score = compute_score(seeded_db, fest)
    assert score["is_feasible"] is True
    assert score["breakdown"][4]["score"] == 10.0  # Consistency 10/10


def test_simulation_does_not_mutate_live_schedule(seeded_db):
    fest = seeded_db.query(Festival).filter_by(code="AURA2026").first()
    orig_budget = fest.revised_budget
    orig_revs = seeded_db.query(ScheduleRevision).count()
    sim = run_simulation(seeded_db, fest, "budget_reduction", {"percentage": 30})
    assert sim["simulated"]["budget"] == round(orig_budget * 0.7, 2)
    assert sim["simulated"]["hard_violations"] == 0
    assert fest.revised_budget == orig_budget
    assert seeded_db.query(ScheduleRevision).count() == orig_revs


# ---------------------------------------------------------------------------
# CHECKPOINT 5: EXACT DEMO CASE (₹5L -> ₹3.5L, 200-seat workshop, A=120 rejected, B=220 selected)
# ---------------------------------------------------------------------------
def test_exact_demo_case_200_seat_workshop(seeded_db):
    fest = seeded_db.query(Festival).filter_by(code="AURA2026").first()
    evt8 = seeded_db.query(Event).filter_by(event_code="EVT-08").first()
    assert evt8.required_venue_capacity == 200
    res = run_exact_demo_case(seeded_db, fest, generate_ai=True)
    assert res["revised_budget"] == 350000.0
    assert res["venue_a_rejected"] is True
    assert res["budget_respected"] is True
    assert res["hard_violations"] == 0
    # Either moved to Venue B (220) or another valid >=200-seat venue or explained cancellation
    if res["workshop"]["new_status"] != "Cancelled":
        assert "VEN-05" not in (res["workshop"]["new_venue"] or "")
    # Verify Venue B selection when Venue B is open and affordable
    assert res["venue_b_selected"] is True or res["workshop"]["new_venue"] is not None


# ---------------------------------------------------------------------------
# CHECKPOINT 6: AI INTEGRATION & FALLBACKS
# ---------------------------------------------------------------------------
def test_nvidia_ai_fallback_missing_key():
    ai = NvidiaAIService(api_key="")
    assert ai.is_configured is False
    cls = ai.classify_disruption("Main auditorium closed and sponsor withdrew 1.5 lakh")
    assert cls["source"] == "deterministic_fallback"
    assert cls["disruption_type"] == "composite"
    assert cls["estimated_financial_impact"] == 150000.0
    expl = ai.explain_revision({"trigger_description": "Test", "available_budget": 350000, "total_spending": 300000, "remaining_funds": 50000})
    assert expl["source"] == "deterministic_fallback"


def test_nvidia_ai_valid_response_and_invalid_json_and_timeout():
    ai = NvidiaAIService(api_key="test-fake-key", model="meta/llama-3.1-70b-instruct")

    # 1. Valid JSON response
    mock_ok = MagicMock()
    mock_ok.raise_for_status.return_value = None
    mock_ok.json.return_value = {
        "choices": [{"message": {"content": '{"disruption_type":"venue_closure","severity":"Critical","summary":"Hall closed","affected_keywords":["hall"],"estimated_financial_impact":0,"confidence":0.95}'}}]
    }
    with patch("httpx.Client.post", return_value=mock_ok):
        out = ai.classify_disruption("Hall B closed")
        assert out["source"] == "nvidia_nim"
        assert out["disruption_type"] == "venue_closure"

    # 2. Invalid JSON falls back safely
    mock_bad = MagicMock()
    mock_bad.raise_for_status.return_value = None
    mock_bad.json.return_value = {"choices": [{"message": {"content": "NOT VALID JSON"}}]}
    with patch("httpx.Client.post", return_value=mock_bad):
        out = ai.classify_disruption("Hall B closed")
        assert out["source"] == "deterministic_fallback"

    # 3. Timeout falls back safely
    import httpx
    with patch("httpx.Client.post", side_effect=httpx.TimeoutException("timeout")):
        out = ai.classify_disruption("Speaker cancelled flight")
        assert out["source"] == "deterministic_fallback"
        assert out["disruption_type"] == "speaker_cancellation"


# ---------------------------------------------------------------------------
# CHECKPOINT 7: SECURITY (AUTH, RBAC, VALIDATION, SECRET EXPOSURE)
# ---------------------------------------------------------------------------
def test_security_auth_rbac_and_no_secret_exposure(client, seeded_db):
    # Unauthenticated access to protected endpoints rejected with 401
    assert client.post("/api/schedule/optimize").status_code == 401
    assert client.get("/api/audit").status_code == 401
    assert client.get("/api/auth/me").status_code == 401

    # Invalid token rejected with 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"}).status_code == 401

    # V2 registration creates an isolated Festival Organizer (pending onboarding) — still blocked from admin reset (403)
    reg = client.post("/api/auth/register", json={
        "email": "neworg@example.com",
        "full_name": "New Organizer",
        "password": "StrongPassword!123",
    })
    assert reg.status_code == 201
    neworg_token = reg.json()["access_token"]
    assert reg.json()["user"]["role"] == "organizer"
    assert reg.json()["user"]["needs_onboarding"] is True
    assert client.post("/api/schedule/reset", headers={"Authorization": f"Bearer {neworg_token}"}).status_code == 403

    # Organizer cannot invoke admin-only reset (403)
    org_token = _login(client, "organizer@festrescue.ai", "Organize@Fest2026!")
    assert client.post("/api/schedule/reset", headers={"Authorization": f"Bearer {org_token}"}).status_code == 403

    # Admin can access audit logs & verify no secrets exposed in /api/settings
    admin_token = _login(client, "admin@festrescue.ai", "Admin@Fest2026!")
    audit_r = client.get("/api/audit", headers={"Authorization": f"Bearer {admin_token}"})
    assert audit_r.status_code == 200
    settings_r = client.get("/api/settings")
    assert settings_r.status_code == 200
    settings_txt = settings_r.text.lower()
    assert "api_key" not in settings_txt
    assert "secret_key" not in settings_txt

    # Security headers present
    assert settings_r.headers.get("X-Content-Type-Options") == "nosniff"
    assert settings_r.headers.get("X-Frame-Options") == "DENY"

    # Input validation
    bad_ev = client.post(
        "/api/events",
        json={"name": "X", "category": "Tech", "expected_attendees": -5, "duration_minutes": 10},
        headers={"Authorization": f"Bearer {org_token}"},
    )
    assert bad_ev.status_code == 422

    # Exports work
    csv_r = client.get("/api/reports/export/csv")
    assert csv_r.status_code == 200
    assert "EVT-01" in csv_r.text
    pdf_r = client.get("/api/reports/export/pdf")
    assert pdf_r.status_code == 200
    assert pdf_r.content.startswith(b"%PDF")

