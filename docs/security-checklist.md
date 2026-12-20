# FestRescue AI — Security Checklist

- [x] **Password Hashing**: `bcrypt` with per-user salt (12 rounds).
- [x] **Authentication**: JWT Bearer tokens (`HS256`) with expiry and signature validation.
- [x] **RBAC**: Least-privilege roles (`admin`, `organizer`, `viewer`). Self-registration defaults to `viewer`. Reset and Settings updates restricted to `admin`.
- [x] **Input Validation**: Strict Pydantic v2 schemas on all request payloads and query parameters.
- [x] **SQL Injection Prevention**: Parameterized SQLAlchemy 2.0 ORM queries throughout.
- [x] **XSS Prevention**: React auto-escaping; zero unsafe `dangerouslySetInnerHTML`.
- [x] **CORS Restrictions**: Configurable `CORS_ORIGINS` allowlist via environment variables.
- [x] **HTTP Hardening Headers**: `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`.
- [x] **Rate Limiting**: Per-client IP sliding-window middleware (`RATE_LIMIT_PER_MINUTE`).
- [x] **Secrets Management**: `.env.example` provided; `.env` gitignored; `NVIDIA_API_KEY` stays strictly server-side and is never returned in API responses or frontend bundles.
- [x] **Safe Error Handling**: Global handler returns generic 500 JSON without stack traces.
- [x] **Destructive Action Confirmation**: UI confirmation dialogs and explicit `confirm=true` API flag for simulation apply.
- [x] **Audit Logging**: Login, registration, event edits, venue changes, cost revisions, disruptions, and resets logged with actor identity.

