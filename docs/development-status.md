# Global ERP SaaS — Development Status

**Last Updated:** 2026-12-13  
**Design Revision:** **Rev 6** (`database-design.md`, `acceptance-criteria.md`, `ADR-0001`)  
**Active Branch:** `feat/iter-001d-b3-fastapi-auth-rls`  
**Base Approved Commit:** `68aa5eb1ec4efc02fa0f4e4cbe5104f23a937377` (`001D-B2-R3` formally approved)

## Completed / In-Review Iterations
- **Iterations 001 → 001C-R2 (`b50d0b4`):** Pure-Python security foundation (**61/61 unit tests APPROVED & independently reproduced**).
- **Iteration 001D-A (`A` → `A9`, closed with documented harness limitations):** Native PG 18.7, 5-role bootstrap (`bootstrap_db.sql`), disposable cluster (`5433`).
- **Iteration 001D-B1 → B1-R6 (`92f8f40`, APPROVED by ChatGPT):** 11 Rev 6 tables, 5 triggers, grants, `ENABLE` + `FORCE RLS`, global seed, 36/36 policy predicates, 220-cell `has_table_privilege` matrix (**103/103 passed**).
- **Iteration 001D-B2 → B2-R3 (`68aa5eb`, **FORMALLY APPROVED by ChatGPT**):** 23 `erp_auth.*` functions, org-scope authz, permission-subset checks, Rev 6.1 addendum, digest-pinned Semgrep `1.188.0` (`26/26` files, `0` findings, Run `49107494718`), Trivy `31/31` reconciled, **116/116 PG 18.7 passed**.
- **Iteration 001D-B3 (`feat/iter-001d-b3-fastapi-auth-rls`, locally verified & running in browser):**
  - FastAPI backend (`runtime.py`, `db.py` transaction-local RLS pool, `auth_service.py` AC-19 Argon2id gate, `main.py` with `/health`, `/ready`, `/api/v1/auth/{login,refresh,logout,me,rls-context}`).
  - React + TypeScript + Vite frontend shell (`src/App.tsx`, `src/api.ts`, responsive layout, real auth + RLS dashboard + labelled module placeholders).
  - **120/120 backend pytest**, `ruff`, `mypy --strict`, `pip-audit`, `alembic upgrade/downgrade/upgrade`, frontend `typecheck` + `vite build`, and live browser E2E login → dashboard → placeholder → logout ALL passed.
  - Preview running at `http://127.0.0.1:5173` (API `http://127.0.0.1:8000`, DB `127.0.0.1:5434/global_erp_preview`).

## Next Increment: Iteration 001D-B3 (after B2 approval)
- Full `SEC-01`–`SEC-35` concurrency/traceability closure and FastAPI auth/RLS integration layer (`SET LOCAL` middleware, JWT `tid`/`oid` binding, HttpOnly refresh cookie + CSRF).
