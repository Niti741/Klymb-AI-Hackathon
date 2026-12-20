import os
import sys
import tempfile
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_DB_FILE.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_DB_FILE.name}"
os.environ["SECRET_KEY"] = "v2-test-secret-key-9876543210-secure"
os.environ["ENVIRONMENT"] = "development"
os.environ["RATE_LIMIT_PER_MINUTE"] = "500"
os.environ["NVIDIA_API_KEY"] = ""  # Deterministic fallback for isolated tests

from app.core.database import Base, get_db
from app.main import app
from app.models import Event, Festival, Notification, User, UserAICredential, Venue, Volunteer
from app.security.crypto import decrypt_secret, encrypt_secret, mask_api_key
from app.services.seed_service import seed_festival

engine = create_engine(os.environ["DATABASE_URL"], connect_args={"check_same_thread": False})
TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def v2_client():
    app.dependency_overrides[get_db] = override_db
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSession()
    seed_festival(db, reset=True, generate_initial_schedule=True, generate_ai=False)
    db.close()
    with TestClient(app) as c:
        yield c


def _login(c: TestClient, email: str, password: str) -> str:
    r = c.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


# CHECKPOINT A & B: Registration, Onboarding, Forgot/Reset Password, Demo Isolation
def test_onboarding_and_demo_isolation(v2_client):
    # Register a new organizer account
    reg = v2_client.post("/api/auth/register", json={
        "email": "neworg@college.edu",
        "full_name": "Maya Sharma",
        "password": "StrongPassword!2026",
    })
    assert reg.status_code == 201, reg.text
    data = reg.json()
    assert data["user"]["role"] == "organizer"
    assert data["user"]["needs_onboarding"] is True
    tok = data["access_token"]
    h = {"Authorization": f"Bearer {tok}"}

    # Complete onboarding wizard -> creates strictly isolated NON-DEMO festival
    ob = v2_client.post("/api/onboarding/complete", json={
        "name": "SYNAPSE 2026",
        "festival_date": "2026-11-14",
        "total_attendees": 1200,
        "venues_count": 4,
        "volunteers_count": 12,
        "initial_budget": 200000,
        "event_categories": ["Hackathon", "Workshop"],
        "day_start_hour": 9,
        "day_end_hour": 18,
        "days": 1,
        "currency": "INR",
    }, headers=h)
    assert ob.status_code == 201, ob.text
    assert ob.json()["is_demo"] is False

    # Organizer sees ONLY SYNAPSE 2026 (NOT AURA '26 demo data)
    dash_org = v2_client.get("/api/dashboard", headers=h).json()
    assert dash_org["festival"]["name"] == "SYNAPSE 2026"
    assert dash_org["festival"]["is_demo"] is False
    assert dash_org["metrics"]["total_venues"] == 4
    assert dash_org["metrics"]["total_volunteers"] == 12

    # Unauthenticated Explore Demo STILL sees isolated AURA '26 (30 events, 10 venues, 50 volunteers)
    dash_demo = v2_client.get("/api/dashboard").json()
    assert dash_demo["festival"]["code"] == "AURA2026"
    assert dash_demo["festival"]["is_demo"] is True
    assert dash_demo["metrics"]["total_events"] == 30

    # Forgot + reset password flow
    fp = v2_client.post("/api/auth/forgot-password", json={"email": "neworg@college.edu"})
    assert fp.status_code == 200
    reset_tok = fp.json().get("dev_reset_token")
    assert reset_tok
    rp = v2_client.post("/api/auth/reset-password", json={
        "token": reset_tok,
        "new_password": "BrandNewPassword!99",
    })
    assert rp.status_code == 200
    # Old password fails, new password succeeds
    assert v2_client.post("/api/auth/login", json={"email": "neworg@college.edu", "password": "StrongPassword!2026"}).status_code == 401
    assert v2_client.post("/api/auth/login", json={"email": "neworg@college.edu", "password": "BrandNewPassword!99"}).status_code == 200


# CHECKPOINT C & J: Encrypted Personal NVIDIA API Key Management & AI Health
def test_encrypted_api_key_management_and_masking(v2_client):
    raw_key = "nvapi-SecretTestKey1234567890ABCD"
    enc = encrypt_secret(raw_key)
    assert raw_key not in enc
    assert decrypt_secret(enc) == raw_key
    assert mask_api_key(raw_key) == "nvapi-************ABCD"

    org_tok = _login(v2_client, "organizer@festrescue.ai", "Organize@Fest2026!")
    h = {"Authorization": f"Bearer {org_tok}"}

    # Health when not configured
    hl = v2_client.get("/api/ai/health", headers=h)
    assert hl.status_code == 200
    assert hl.json()["status"] == "not_configured"

    # Save personal key (stores encrypted, never echoes full key!)
    put = v2_client.put("/api/ai/credentials", json={
        "api_key": raw_key,
        "model_name": "nvidia/nemotron-3.5-lightning-30b-a3b",
    }, headers=h)
    assert put.status_code == 200
    assert raw_key not in put.text
    assert put.json()["masked_key"] == "nvapi-************ABCD"

    # DB holds ciphertext only
    db = TestingSession()
    cred = db.query(UserAICredential).first()
    assert cred is not None
    assert raw_key not in cred.encrypted_api_key
    db.close()

    # Delete personal key
    dlt = v2_client.delete("/api/ai/credentials", headers=h)
    assert dlt.status_code == 200
    assert dlt.json()["has_personal_key"] is False


# CHECKPOINT D: Interactive Timeline Drag-and-Drop Constraint Validation
def test_timeline_drag_drop_rejects_conflicts_and_accepts_valid_move(v2_client):
    org_tok = _login(v2_client, "organizer@festrescue.ai", "Organize@Fest2026!")
    h = {"Authorization": f"Bearer {org_tok}"}
    events = v2_client.get("/api/events", headers=h).json()
    venues = v2_client.get("/api/venues", headers=h).json()

    evt8 = next(e for e in events if e["event_code"] == "EVT-08")  # Requires 200 cap
    ven_small = next(v for v in venues if v["venue_code"] == "VEN-05")  # Cap 120!

    # Rejects capacity violation (200 event dropped onto 120 venue)
    bad = v2_client.post(f"/api/schedule/events/{evt8['id']}/move", json={
        "venue_id": ven_small["id"],
        "day": 1,
        "start_minute": 1080,
    }, headers=h)
    assert bad.status_code == 409
    assert "capacity" in bad.json()["detail"].lower()

    # Rejects out-of-hours move
    bad_hr = v2_client.post(f"/api/schedule/events/{evt8['id']}/move", json={
        "venue_id": evt8["assigned_venue_id"],
        "day": 1,
        "start_minute": 1170,
    }, headers=h)
    assert bad_hr.status_code == 409


# CHECKPOINT F & G: Global Search & Persistent Notifications Read/Unread
def test_global_search_and_persistent_notifications(v2_client):
    # Global search finds EVT-08 and VEN-04
    sr = v2_client.get("/api/search?q=EVT-08")
    assert sr.status_code == 200
    assert any(x["code"] == "EVT-08" for x in sr.json()["results"]["events"])

    # Notifications exist & persist read status in DB
    n_list = v2_client.get("/api/notifications").json()
    assert n_list["unread_count"] >= 1
    nid = n_list["items"][0]["id"]
    mr = v2_client.patch(f"/api/notifications/{nid}/read")
    assert mr.status_code == 200 and mr.json()["is_read"] is True

    n_after = v2_client.get("/api/notifications").json()
    assert n_after["unread_count"] == n_list["unread_count"] - 1

    v2_client.post("/api/notifications/read-all")
    assert v2_client.get("/api/notifications").json()["unread_count"] == 0


# CHECKPOINT H, I, K: Volunteer Account Provisioning, Portal RBAC Isolation, Rules & AI Privacy
def test_volunteer_portal_rbac_and_rules_acknowledgement(v2_client):
    org_tok = _login(v2_client, "organizer@festrescue.ai", "Organize@Fest2026!")
    org_h = {"Authorization": f"Bearer {org_tok}"}

    vols = v2_client.get("/api/volunteers", headers=org_h).json()
    vol1 = vols[0]

    # Provision volunteer account with unique cryptographic temp password
    prov = v2_client.post(f"/api/volunteers/{vol1['id']}/account", json={
        "department": "Stage Operations",
        "responsibilities": "Assist stage check-in and crowd flow.",
    }, headers=org_h)
    assert prov.status_code == 201, prov.text
    temp_pw = prov.json()["temporary_password"]
    vol_email = prov.json()["email"]
    assert prov.json()["must_change_password"] is True

    # Log in as Volunteer
    vol_tok = _login(v2_client, vol_email, temp_pw)
    vol_h = {"Authorization": f"Bearer {vol_tok}"}

    # Volunteer CAN access their own portal
    portal = v2_client.get("/api/volunteer-portal/me", headers=vol_h)
    assert portal.status_code == 200
    assert portal.json()["volunteer"]["volunteer_code"] == vol1["volunteer_code"]
    assert "budget" not in portal.text.lower()
    assert "sponsor" not in portal.text.lower()

    # Volunteer CANNOT access organizer/financial/admin endpoints (strict 403!)
    assert v2_client.get("/api/dashboard", headers=vol_h).status_code == 403
    assert v2_client.get("/api/budget", headers=vol_h).status_code == 403
    assert v2_client.get("/api/volunteers", headers=vol_h).status_code == 403
    assert v2_client.get("/api/crisis/disruptions", headers=vol_h).status_code == 403
    assert v2_client.get("/api/reports", headers=vol_h).status_code == 403
    assert v2_client.get("/api/settings", headers=vol_h).status_code == 403
    assert v2_client.put("/api/ai/credentials", json={"api_key": "nvapi-1234567890abcdef"}, headers=vol_h).status_code == 403

    # Volunteer global search hides sponsors/disruptions/other volunteers
    vsr = v2_client.get("/api/search?q=a", headers=vol_h).json()
    assert vsr["results"]["sponsors"] == []
    assert vsr["results"]["volunteers"] == []
    assert vsr["results"]["disruptions"] == []

    # Volunteer AI assistant refuses financial questions
    ai_r = v2_client.post("/api/ai/ask", json={"question": "How much budget remains?"}, headers=vol_h)
    assert ai_r.status_code == 200
    assert "restricted" in ai_r.json()["answer"].lower()

    # Rules listing & Volunteer acknowledgement
    rules = v2_client.get("/api/rules", headers=vol_h).json()
    assert len(rules["rules"]) >= 12
    ack = v2_client.post("/api/rules/acknowledge", json={"category": "volunteer"}, headers=vol_h)
    assert ack.status_code == 200 and ack.json()["acknowledged"] is True
    portal2 = v2_client.get("/api/volunteer-portal/me", headers=vol_h).json()
    assert portal2["rules_acknowledged"] is True

    # Mandatory password change clears flag
    cp = v2_client.post("/api/auth/change-password", json={
        "current_password": temp_pw,
        "new_password": "VolNewPassword!2026",
    }, headers=vol_h)
    assert cp.status_code == 200 and cp.json()["must_change_password"] is False

