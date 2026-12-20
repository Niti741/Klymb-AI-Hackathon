# FestRescue AI — System Architecture

FestRescue AI separates **hard constraint optimization** (deterministic Google OR-Tools CP-SAT) from **natural-language explanation & classification** (optional NVIDIA NIM API with validated JSON schemas and deterministic fallbacks).

## High-Level Flow

```
React + TypeScript + Vite (Light SaaS UI)
        │  HTTPS / REST JSON (JWT Bearer Auth)
        ▼
FastAPI Backend (CORS + Security Headers + Rate Limiting)
        ├── Auth & RBAC (bcrypt + JWT: admin / organizer / viewer)
        ├── Crisis Engine (sequential processing + DB transactions)
        ├── Optimization Engine (Google OR-Tools CP-SAT, 2-phase coupled)
        │     ├── Phase 1: Event selection + Venue + Time + Speaker + Budget cap
        │     └── Phase 2: Conflict-free Volunteer shift assignment & load balancing
        ├── Independent Verifier (audits all 10 hard constraints post-solve)
        ├── Scoring Engine (100-pt uninflated hackathon rubric)
        ├── NVIDIA NIM AI Service (optional; strict Pydantic validation + fallback)
        └── Report Generator (CSV + ReportLab PDF)
        ▼
SQLAlchemy 2.0 ORM (SQLite dev / PostgreSQL-compatible schema)
```

## Core Guarantee

The LLM can **never** override a hard scheduling constraint or budget cap. Every assignment returned by the backend passes `verify_schedule()` before persisting to an immutable `ScheduleRevision`.

