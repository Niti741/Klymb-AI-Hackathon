# FestRescue AI — API Documentation

Interactive OpenAPI docs are available when running the backend at `http://localhost:8000/docs`.

## Auth & Security
- `POST /api/auth/login` — Authenticate and receive JWT Bearer token.
- `POST /api/auth/register` — Register a least-privilege `viewer` account.
- `GET /api/auth/me` — Get current authenticated user profile (JWT required).

## Dashboard & Scoring
- `GET /api/health` — Service health and AI configuration status (no secrets exposed).
- `GET /api/dashboard` — Live KPI metrics, health indicator, score, charts, alerts.
- `GET /api/scoring` — Full 100-point rubric breakdown and post-solve verification report.

## Resources
- `GET /api/events`, `POST /api/events` (org/admin), `PATCH /api/events/{id}` (org/admin), `POST /api/events/{id}/complete` (org/admin)
- `GET /api/venues`, `PATCH /api/venues/{id}/status` (org/admin)
- `GET /api/speakers`
- `GET /api/volunteers`, `PATCH /api/volunteers/{id}/availability` (org/admin)
- `GET /api/budget`, `POST /api/budget/transactions` (org/admin), `POST /api/budget/events/{id}/cost` (org/admin)

## Scheduling & Revisions
- `GET /api/schedule` — Current revision and event snapshots.
- `POST /api/schedule/optimize` — Run OR-Tools CP-SAT re-optimization (org/admin).
- `GET /api/schedule/revisions` & `GET /api/schedule/revisions/{id}`
- `GET /api/schedule/compare?rev_a=1&rev_b=2`
- `POST /api/schedule/reset` — Reset baseline demo festival (admin only).

## Crisis Control Center
- `GET /api/crisis/disruptions`
- `POST /api/crisis/disruptions` — Process custom or composite disruption sequentially (org/admin).
- `POST /api/crisis/demo-step/{1|2|3}` — Official sequential hackathon scenario (org/admin).
- `POST /api/crisis/exact-demo-case` — Exact ₹5L → ₹3.5L + 200-seat workshop verification (org/admin).

## Simulation Lab, AI & Reports
- `POST /api/simulation/run` — Pure read-only what-if sandbox.
- `POST /api/simulation/apply` — Requires `confirm: true` (org/admin).
- `GET /api/ai/status`, `POST /api/ai/classify`, `POST /api/ai/ask`
- `GET /api/reports`, `GET /api/reports/export/csv`, `GET /api/reports/export/pdf`
- `GET /api/audit` (JWT required)
- `GET /api/settings`, `PATCH /api/settings` (admin only)

