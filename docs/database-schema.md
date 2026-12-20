# FestRescue AI — Database Schema

SQLAlchemy 2.0 normalized schema with foreign keys, check constraints, unique constraints, and indexes. Works on SQLite (with `PRAGMA foreign_keys=ON`) and PostgreSQL.

## Entities (16 tables)

1. `roles` — RBAC roles (`admin`, `organizer`, `viewer`) and permission lists.
2. `users` — Authenticated users linked to `roles` with bcrypt-hashed passwords.
3. `festivals` — Master festival configuration, initial/revised budget, status, current revision pointer.
4. `venues` — 10 venues with capacity, location, equipment list, `failed_equipment`, cost, availability status.
5. `speakers` — Primary and backup speakers with expertise, fee, and availability.
6. `volunteers` — 50 volunteers with skills, shift window, max hours, availability, assignment status.
7. `volunteer_shifts` — Active and historical shift allocations linking volunteers to events and revisions.
8. `events` — 30 events with priority, attendees, required capacity, duration, equipment, speaker requirement, costs, `is_locked_completed`.
9. `event_assignments` — Historical and current assignment records per event per revision.
10. `sponsors` — Sponsor commitments, withdrawn amounts, and status (`Active`, `Partially Withdrawn`, `Withdrawn`).
11. `budget_transactions` — Immutable financial ledger recording every income, withdrawal, reduction, or cost revision.
12. `disruptions` — Logged crisis updates with `update_code`, type, severity, affected resources, financial impact, linked revision.
13. `schedule_revisions` — Immutable revision headers with solver status/time, metrics, verification report, score.
14. `schedule_snapshots` — Full per-event snapshot for each revision enabling arbitrary revision diffing.
15. `ai_explanations` — Stored NVIDIA NIM / deterministic fallback summaries, recommendations, and validated payloads.
16. `audit_logs` — Chronological security and operational audit trail.

