# FestRescue AI — V2 Code Quality & Optimization Report

## Audit Summary

| Area | Finding | Action Taken |
|---|---|---|
| Dead code | `frontend/src/App.css` unused Vite template file | Deleted `src/App.css` |
| AI integration bug | `meta/llama-3.1-70b-instruct` returned HTTP 410 Gone (retired 2026-08-26); Nemotron reasoning tokens consumed `max_tokens=700` leaving empty `content` | Switched default to live `nvidia/nemotron-3.5-lightning-30b-a3b`, added `chat_template_kwargs: { enable_thinking: false }`, `<think>` stripping, and explicit 6-state health endpoint (`/api/ai/health`) |
| Secret storage | User-specific API keys were not supported | Added `user_ai_credentials` table with **Fernet authenticated encryption** (`app/security/crypto.py`), masked previews (`nvapi-************1234`), zero plaintext logging |
| Search fragmentation | Duplicate search bars existed inside header and tables | Implemented single universal debounced **`GlobalSearchBar`** (`GET /api/search?q=...`) with keyboard navigation across events, venues, volunteers, sponsors, disruptions, and revisions |
| Notifications | Notifications were read-only disruption snapshots without persistence | Created persistent `notifications` DB table with auto-mark-as-read on view, Mark All Read, Archive, and DB-backed unread badge counter |
| Timeline UX | Basic static timeline bars without drag-drop or playback | Redesigned **`TimelineBoard`** with horizontal time axis, vertical venue lanes, zoom, filters, current-time line, event inspector modal, animated revision comparison stepper, and backend-validated drag-and-drop (`POST /api/schedule/events/{id}/move`) |
| Workforce scalability | 50-row volunteer table lacked pagination and portal accounts | Added pagination (`PAGE_SIZE = 15`), unique cryptographic temp password provisioning (`must_change_password=True`), password reset, deactivate/revoke, and isolated **Volunteer Portal** |
| Demo vs Organizer isolation | Single global festival context | Added `is_demo` & `owner_user_id` scoping inside `get_active_festival(db, user)`; new organizer registrations go through the 3-step `OnboardingWizard` creating an isolated non-demo workspace |
| Lint & React hygiene | `useEffect` missing callback dependencies in `SchedulePage`, `SettingsPage`, `VolunteersPage`, `NotificationCenter`, and synchronous `setAuthReady` in `AuthContext` | Refactored with `useCallback`, cleanup flags, and lazy state initialization |
| Consistent Terminology | Mixed casual vs operational labels | Standardized across sidebar, headers, modals, and API docs (`Resource Allocation Timeline`, `Venue Operations`, `Workforce Management`, `Financial Overview`, `Incident Management`, `Policies & Guidelines`, `Reports & Audit Trail`, `AI Operations Assistant`) |

