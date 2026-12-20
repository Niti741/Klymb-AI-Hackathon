# FestRescue AI — Master Prompt Export (V1 + V2)

> **Project**: FestRescue AI (`AURA '26 Tech & Cultural Fest` demo dataset)  
> **Repository**: https://github.com/Niti741/Klymb-AI-Hackathon  
> **Stack**: React + TypeScript + Vite + Tailwind CSS + Recharts · FastAPI + Pydantic + SQLAlchemy + Google OR-Tools CP-SAT · NVIDIA NIM API (optional, with deterministic fallback) · SQLite / PostgreSQL-compatible  
> **Security Note**: No real API keys or credentials are included in this export.

---

## 1. Project Objective

Build **FestRescue AI**, a production-quality AI-powered college festival planning, optimization, and crisis management platform.

Default demo scale (`AURA '26 Tech & Cultural Fest`):
- **5,000 attendees**
- **50 volunteers**
- **10 venues**
- **30 events**
- **₹5,00,000 initial budget**

The system generates a mathematically feasible schedule using **Google OR-Tools CP-SAT**, verifies all hard constraints independently post-solve, and sequentially re-optimizes when unexpected disruptions occur while **freezing completed events**, respecting the revised budget, and maximizing successfully conducted events.

---

## 2. Technology Stack

- **Frontend**: React, TypeScript, Vite, Tailwind CSS v4, Lucide icons, Recharts, React Router, Vitest, Playwright
- **Backend**: Python, FastAPI, Pydantic v2, SQLAlchemy 2.0, ReportLab (PDF), bcrypt, PyJWT, cryptography (Fernet)
- **Database**: SQLite (development, WAL + foreign keys) with PostgreSQL-compatible normalized schema (16+ tables)
- **Optimization**: Google OR-Tools CP-SAT (two-phase coupled solver + independent post-solve constraint verifier)
- **AI**: NVIDIA NIM API (`nvidia/nemotron-3.5-lightning-30b-a3b`), server-side only, strict Pydantic output validation, deterministic fallback mode when unavailable

---

## 3. UI/UX Design System

- **Mandatory Light Theme**:
  - Main background: `#F8FAFC`
  - Card surface: `#FFFFFF`
  - Primary blue: `#2563EB` / soft `#EFF6FF`
  - Success green: `#16A34A`
  - Warning orange: `#F59E0B`
  - Danger red: `#DC2626`
  - Ink text: `#172033` / secondary `#64748B`
  - Borders: `#E2E8F0`
- Inspiration: Linear, Stripe Dashboard, Notion — clean enterprise SaaS aesthetic, rounded white cards, subtle borders/shadows, responsive layout, collapsible sidebar.
- Consistent operational terminology:
  - `Overview`
  - `Resource Allocation Timeline`
  - `Events`
  - `Venue Operations`
  - `Workforce Management`
  - `Financial Overview`
  - `Incident Management`
  - `Simulation Lab`
  - `Policies & Guidelines`
  - `Reports & Audit Trail`
  - `Settings`
  - `Volunteer Portal` (isolated role view)

---

## 4. Core Functional Modules (V1)

1. **Overview Dashboard**: Live DB KPIs (attendees, events, venues, volunteers, completed/upcoming/moved/cancelled, remaining budget, total spending, unassigned reserve), health indicator, rubric score card, and Recharts visualizations (budget utilization, event status distribution, volunteer allocation, venue utilization).
2. **Scheduling Engine (OR-Tools CP-SAT)**:
   - Hard constraints: no overlapping venue use, no overlapping volunteer shifts, minimum staffing enforced, venue capacity >= required capacity, exact duration respected, equipment availability matched, speaker availability & exclusivity, hard budget cap never exceeded, completed events frozen immutable, independent post-solve verification.
   - Optimization maximizes completed/high-priority events while minimizing cancellations, unnecessary movements, and cost waste.
3. **Incident Management (Crisis Control Center)**:
   - Supports speaker cancellation, venue closure, sponsor withdrawal, budget reduction, volunteer shortage, equipment failure, and composite multi-disruptions.
   - Processes disruptions **sequentially** inside DB transactions, preserving every prior revision.
   - Includes the **3-step hackathon demo scenario**:
     - Update 1: Lock `EVT-01` & `EVT-02` as Completed; cancel primary speakers `SPK-10` & `SPK-05`.
     - Update 2: Close two venues (`VEN-06` & `VEN-07`).
     - Update 3: Platinum sponsor `SPN-02` withdraws ₹1,50,000 (`₹5,00,000 → ₹3,50,000`).
4. **Exact Demo Case Verification**:
   - Budget reduced `₹5,00,000 → ₹3,50,000`.
   - 200-attendee workshop (`EVT-08`) loses its venue.
   - **Venue A (`VEN-05`, cap 120)** must be rejected.
   - **Venue B (`VEN-04`, cap 220)** is evaluated for availability, cost, staffing, and constraints — selected if feasible, else alternate slot/venue or explained cancellation.
5. **Financial Overview & Workforce Management**: Immutable budget transaction ledger, sponsor tracking, event/category cost breakdown, conflict-free volunteer shift tracking, reserve counts.
6. **Simulation Lab**: Read-only what-if sandbox (3 venues close, 15 volunteers away, 30% budget cut, 2 speakers cancel, sponsor withdrawal) with side-by-side comparison and confirmation-gated apply.
7. **Scoring Engine (100 Points)**:
   - Completed & feasible events: 30 pts
   - Budget efficiency: 20 pts
   - Resource allocation: 20 pts
   - Crisis adaptation: 20 pts
   - Schedule & change-log consistency: 10 pts
8. **Reports & Exports**: Chronological revision history, diff comparator between any two revisions, CSV & ReportLab PDF export.

---

## 5. V2 Enhancements & Security Architecture

1. **Onboarding & Demo Isolation**:
   - Two entry flows: **Explore Demo** (`is_demo=True`, `AURA2026` badge) vs **Create Account / Login / Forgot & Reset Password**.
   - 3-step Onboarding Wizard (`POST /api/onboarding/complete`) creates an isolated non-demo festival scoped to `owner_user_id` — never mixing demo and real records.
2. **Personal Encrypted NVIDIA API Key Management (`Settings → AI Integrations`)**:
   - Fernet authenticated encryption server-side (`user_ai_credentials`).
   - Add, update, remove, test connectivity, select live model, view latency and last connected timestamp.
   - Keys are masked (`nvapi-************1234`), never logged, never returned in full, never committed to Git.
   - Explicit `/api/ai/health` states: `connected`, `not_configured`, `auth_failed`, `rate_limited`, `service_unavailable`, `timeout`.
   - Nemotron reasoning models run with `chat_template_kwargs: {"enable_thinking": false}` and `<think>` stripping for fast structured JSON responses.
3. **Interactive Gantt-Style Resource Allocation Timeline**:
   - Horizontal time axis, vertical venue lanes with capacities, zoom (`70%–160%`), filters (venue, category, status, day), current-time marker, click-to-inspect event modal, cancelled-events strip.
   - Drag-and-drop calls backend validator `POST /api/schedule/events/{id}/move` and rejects conflicts with `409` before modifying the database.
   - Animated revision playback stepper (`REV-001 → REV-002 → ...`).
4. **Single Universal Global Search (`Ctrl+K`)**:
   - Debounced role-scoped search across events, venues, volunteers, sponsors, incidents, and revisions with keyboard navigation and direct navigation.
5. **Persistent Notification Center**:
   - DB-backed `notifications` table with unread counter, auto-mark-as-read on open, Mark All Read, Archive, and automatic generation on venue closures, speaker cancellations, budget cuts, event moves/cancellations, and AI fallback warnings.
6. **Profile Management, Workforce Accounts & Isolated Volunteer Portal**:
   - Paginated workforce table (`15/page`), one-time cryptographic temp passwords (`must_change_password=True`), password reset, deactivate/revoke access.
   - Restricted **Volunteer Portal** (`/volunteer-portal`) with strict backend `403` isolation from budgets, sponsors, settings, reports, crisis endpoints, and other volunteers' private data; role-scoped AI Operations Assistant refuses financial queries for volunteers.
7. **Policies & Guidelines (Rules Module)**:
   - Editable attendee, volunteer, organizer, and event policies with technical tooltips, disclaimer that policies are configurable (not legal advice), and volunteer acknowledgement tracking.
8. **Security Hardening**:
   - bcrypt password hashing, JWT Bearer auth, RBAC (`super_admin` / `admin`, `organizer`, `volunteer`, `viewer`), CORS allowlist, HTTP security headers, per-IP rate limiting, Pydantic validation, SQLAlchemy ORM parameterization, audit logging, and confirmation dialogs for destructive actions.

---

## 6. Automated QA Checkpoints

- **Backend (`pytest`)**: 14 / 14 passing (`tests/test_festrescue.py` + `tests/test_v2.py`) covering DB seeding, all hard scheduling constraints, 3-step sequential crisis recovery, immutability, exact 200-seat demo case, sandbox simulation isolation, NVIDIA AI valid/invalid/timeout/missing-key fallbacks, onboarding & demo isolation, Fernet key encryption & masking, timeline drag-drop conflict rejection, global search, persistent notifications, volunteer portal RBAC, and rules acknowledgement.
- **Frontend (`tsc -b && vite build` + `vitest`)**: Production build passes with 0 errors; Vitest suite passes 4 / 4.
- **Playwright E2E**: `frontend/tests/e2e.spec.ts` covers full V2 navigation, light-theme background check, and mobile responsiveness.

---

## 7. Deployment Configuration

- **Frontend (Netlify)**: Configured via `netlify.toml` (`base = "frontend"`, `command = "npm run build"`, `publish = "dist"`, SPA redirect + security headers) and `frontend/public/_redirects`. Set `VITE_API_BASE_URL` to your deployed backend URL.
- **Backend (Render / Railway / Fly.io)**: Configured via `render.yaml` (`rootDir: backend`, `startCommand: uvicorn app.main:app --host 0.0.0.0 --port $PORT`). Configure `SECRET_KEY`, `CORS_ORIGINS`, `DATABASE_URL`, and optional `NVIDIA_API_KEY` in the host's environment variables.
