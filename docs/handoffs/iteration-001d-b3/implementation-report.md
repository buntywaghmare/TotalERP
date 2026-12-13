# Iteration 001D-B3 — Implementation Report (FastAPI Auth, RLS & Browser Preview)

- **Branch:** `feat/iter-001d-b3-fastapi-auth-rls`
- **Base Commit:** `68aa5eb1ec4efc02fa0f4e4cbe5104f23a937377` (`001D-B2-R3` formally approved)
- **Safety:** Shared local dev DB `global_erp_dev` (`5432`) untouched. Isolated preview DB runs strictly on `127.0.0.1:5434` (`global_erp_preview`). No production credentials committed.

## Deliverables

### Backend (`backend/app/`)
- `app/core/runtime.py` — Environment-driven runtime config & Ed25519 key loader (fails closed outside `local`).
- `app/core/db.py` — `psycopg_pool.ConnectionPool` connecting strictly as low-privilege `erp_app`, with transaction-local `pg_catalog.set_config(..., true)` RLS context (`rls_connection`) cleared automatically on commit/rollback.
- `app/modules/identity/auth_service.py` — **Single AC-19 gated authentication service**:
  - `dummy_verify_password(password)` on unknown/disabled/locked paths (prevents timing enumeration, creates 0 sessions).
  - `verify_password(stored_hash, password)` strictly precedes the **single** `erp_auth.create_session(...)` call site.
  - Refresh-token rotation & reuse detection (`erp_auth.rotate_refresh_token`), logout (`erp_auth.revoke_session_by_refresh`).
  - Live session + `auth_version` + `tid`/`oid`/`sid` binding inside RLS-scoped `verify_session_and_load_me`.
- `app/main.py` — Runnable FastAPI app (`GET /health`, `GET /ready`, `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/me`, `GET /api/v1/auth/rls-context`, explicit CORS allowlist, double-submit CSRF + `Origin` validation, `HttpOnly; SameSite=Lax` refresh cookies, `_safe_inet()` IP parsing).

### Frontend (`frontend/`)
- React + TypeScript + Vite shell (`vite.config.ts`, `index.html`, `src/api.ts`, `src/App.tsx`, `src/index.css`, `src/main.tsx`, `src/vite-env.d.ts`) proxying `/api`, `/health`, `/ready` to `http://127.0.0.1:8000`.
- Real authenticated login, in-memory access token only (no `localStorage`), cookie refresh bootstrap, responsive sidebar/topbar layout, live PostgreSQL 18.7 RLS-scoped organization table, clearly labelled module placeholders, and real Sign Out.

### Tests (`backend/tests/test_api_auth_rls.py`)
- `test_ac19_single_create_session_call_site_is_gated_by_argon2` (static AC-19 enforcement)
- `test_health_ready_and_ac19_login_negative_cases` (unknown, wrong password, disabled user → 401 & 0 sessions)
- `test_full_auth_lifecycle_csrf_rotation_reuse_and_logout` (HttpOnly/SameSite=Lax, CSRF + Origin 403, rotation, replay revocation, logout revocation)
- `test_rls_pool_reuse_rollback_hygiene_and_concurrent_tenants` (forced `max_size=1` pool reuse, rollback GUC cleanup, concurrent multi-tenant requests)

## Verification Results

| Check | Exit Code | Result |
|---|---|---|
| `uv sync --locked --extra dev` | `0` | Clean locked install |
| `alembic upgrade head` / `downgrade` / `upgrade` | `0` | Disposable PG 18.7 (`5433`) round-trip clean |
| `pytest -v` | `0` | **120/120 passed** (verbatim: `docs/handoffs/iteration-001d-b3/verification-output.txt`) |
| `ruff check app tests alembic` | `0` | `All checks passed!` |
| `mypy --strict app tests` | `0` | `Success: no issues found in 24 source files` |
| `pip-audit --skip-editable` | `0` | `No known vulnerabilities found` |
| `frontend npm run typecheck && npm run build` | `0` | `built in 445ms` |
| Live Browser E2E (`http://127.0.0.1:5173/`) | `PASS` | Login (`200 OK`) → Dashboard (`HQ` RLS row) → Accounting placeholder → Sign Out → Login screen |

## Running Preview Services (Kept Alive)
- **Frontend:** `http://127.0.0.1:5173` (or `http://localhost:5173`)
- **Backend API:** `http://127.0.0.1:8000`
- **API Docs (OpenAPI):** `http://127.0.0.1:8000/docs`
- **Health / Ready:** `http://127.0.0.1:8000/health`, `http://127.0.0.1:8000/ready`
- **Isolated Preview PostgreSQL 18.7:** `127.0.0.1:5434` (`global_erp_preview`)
- **Dev-only Login:** `admin@acme-erp.local` / `GlobalERP-Demo-2026!`
