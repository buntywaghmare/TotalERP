# Global ERP SaaS — Development Status

**Last Updated:** 2026-12-13  
**Design Revision:** **Rev 6** (`database-design.md`, `acceptance-criteria.md`, `ADR-0001`)  
**Active Branch:** `feat/iter-001d-a2-isolated-cluster`  
**Parent Commit:** `762e8dc` (`docs(review): archive conditional-approval ChatGPT review for iteration 001d-a1`)

## Completed / In-Review Iterations
- **Environment Setup (`main` `9d4f1a9`):** Tools, 9 agents, 4 skills, UI/UX Pro Max (<24 KB), Graphify.
- **Iterations 001 → 001C-R2 (`b50d0b4`):** Pure-Python security foundation, `uv.lock`, JWT TTL/oid hardening, fresh venv reproduction (61/61 tests), real Git traceability. **APPROVED by independent ChatGPT review.**
- **Iteration 001D-A (`75ad446` / `553c26f` / `fd0a856`):** Native PostgreSQL `18.7-4` (`localhost:5432`, `global_erp_dev` UTF8) + 5-role bootstrap. **Conditionally approved.**
- **Iteration 001D-A1 (`4657ec5` / `bc23527` / `762e8dc`):** Fail-closed pre-flight role-membership check in `bootstrap_db.sql`. **SQL implementation APPROVED; handoff conditional on reproducible source package + isolated PG18 test cluster.**
- **Iteration 001D-A2 (`feat/iter-001d-a2-isolated-cluster`, pending independent ChatGPT review):**
  - Built reproducible `source-package.zip` containing full `backend/app/`, `backend/tests/`, `backend/scripts/bootstrap_db.sql`, `backend/pyproject.toml`, `backend/uv.lock`, `database-design.md`, and `acceptance-criteria.md`.
  - Isolated all cluster-wide role mutation tests onto a disposable PostgreSQL `18.7` cluster (`localhost:5433`, `%LOCALAPPDATA%\GlobalERP-Dev\pg18-test-cluster`), guarded by `_assert_disposable_cluster` (refuses `global_erp_dev` / port `5432` / unset flag), stopped & deleted after test run.
  - Fresh venv `uv sync --locked --extra dev` (0), `pytest -v` (**72/72 passed**), `ruff check app tests` (0), `mypy --strict app tests` (0), `pip-audit --skip-editable` (0), **0 residual roles / 0 residual memberships**.

## Deferred to 001D-B (Next Stage)
- 11 application tables, Alembic migration `0001_auth_rls_foundation.py`, 23 `erp_auth.*` `SECURITY DEFINER` functions, RLS policies, integrity triggers, live `SEC-01`–`SEC-35` integration tests.
