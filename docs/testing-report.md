# FestRescue AI — Automated Testing Report

## Checkpoints Verified

| Checkpoint | Coverage | Status |
|---|---|---|
| 1. Project Setup | Python 3.14 venv, OR-Tools 9.15, FastAPI, Node 24, Vite 8 build | Passed |
| 2. Database & Seed | 16 normalized tables, 5,000 attendees, 10 venues, 50 volunteers, 30 events, ₹5,00,000 pool | Passed |
| 3. Scheduling Engine | Venue capacity, equipment, volunteer overlap, shift windows, min staffing, speaker availability, budget cap | Passed |
| 4. Crisis Engine | Sequential speaker cancellation, 2 venue closures, sponsor withdrawal, completed-event immutability | Passed |
| 5. Exact Demo Case | ₹5L → ₹3.5L cut, 200-seat workshop (`EVT-08`), rejects `VEN-05` (cap 120), evaluates `VEN-04` (cap 220) | Passed |
| 6. AI Integration | Missing key fallback, valid NVIDIA NIM JSON parsing, invalid JSON fallback, timeout fallback | Passed |
| 7. Security | 401 unauth/invalid JWT, 403 RBAC (`viewer` vs `organizer` vs `admin`), Pydantic 422 validation, headers, secret isolation | Passed |
| 8. Frontend | Production TypeScript/Vite build (`tsc -b && vite build`), Vitest unit & navigation tests | Passed |
| 9. Final End-to-End | Initial → Update 1 → Update 2 → Update 3, zero violations, CSV & PDF exports verified | Passed |

## Test Commands

Backend (`pytest`):
```bash
cd backend
.\.venv\Scripts\pytest.exe -v
```
Result: **9 passed / 0 failed**.

Frontend (`vitest` & production build):
```bash
cd frontend
npm run build
npx vitest run
```
Result: **Build succeeded (0 errors), 4 passed / 0 failed**.

Playwright E2E (`frontend/tests/e2e.spec.ts`):
Ready to run against running servers with `npx playwright test` (after `npx playwright install chromium`).

