# Global ERP SaaS — Development Status

**Last Updated:** 2026-12-13  
**Design Revision:** **Rev 6** (`database-design.md`, `acceptance-criteria.md`, `ADR-0001`)  
**Active Branch:** `feat/iter-001d-a1-membership-reconcile`  
**Parent Commit:** `fd0a856` (`docs(review): archive conditional-approval ChatGPT review for iteration 001d-a`)

## Completed / In-Review Iterations
- **Environment Setup (`main` `9d4f1a9`):** Tools, 9 agents, 4 skills, UI/UX Pro Max (<24 KB), Graphify.
- **Iterations 001 → 001A → 001B → 001C → 001C-R → 001C-R1 → 001C-R2 (`b50d0b4`):** Pure-Python security foundation, `uv.lock`, JWT TTL/oid hardening, fresh venv reproduction (61/61 tests), real Git traceability. **APPROVED by independent ChatGPT review.**
- **Iteration 001D-A (`75ad446` / `553c26f` / `fd0a856`):** Original native PostgreSQL `18.7-4` installation (`localhost:5432`, `global_erp_dev` UTF8) + 5-role bootstrap (`bootstrap_db.sql`) + 7 live PG18 tests (`68/68` total). **Conditionally approved by independent ChatGPT review** (1 gap: unintended pre-existing role memberships not rejected).
- **Iteration 001D-A1 (`feat/iter-001d-a1-membership-reconcile`, pending independent ChatGPT review):**
  - Added fail-closed pre-flight `pg_catalog.pg_auth_members` check at Step 0 of `backend/scripts/bootstrap_db.sql` (aborts transactionally before altering roles/privileges on any unintended membership involving the 5 managed roles; never silently revokes; ignores unrelated roles).
  - Added live PG18 regression tests: `test_bootstrap_fails_closed_on_unintended_membership` and `test_bootstrap_ignores_unrelated_role_memberships`.
  - Verification: `uv lock --check` (0), `pytest -v` (**70/70 passed**), `ruff check app tests` (0), `mypy --strict app tests` (0, 16 files), `pip-audit --skip-editable` (0).

## Implementation Status Classification (Honest Truth)
- **Implemented & tested Python:** `config.py`, `audit/validation.py`, `identity/security.py`, `authorization/policy.py` (**61/61 unit tests**).
- **Implemented & tested PostgreSQL 18 local foundation (001D-A + 001D-A1):** Native PG 18.7 (`localhost:5432`), `global_erp_dev` DB, 5-role bootstrap with fail-closed membership check, **9/9 live PG18 tests passed**.
- **Deferred to 001D-B (NOT yet implemented):** 11 application tables, Alembic migration `0001_auth_rls_foundation.py`, 23 `erp_auth.*` functions, RLS policies, integrity triggers, live `SEC-01`–`SEC-35` tests.
- **Pending API / UI:** FastAPI routers, cookie/CSRF middleware, frontend screens.

## Current Gate
- **Iteration 001D-A1:** Submitted to verified ChatGPT conversation (`docs/handoffs/iteration-001d-a1.zip`) for independent review.
- **Next Stage (after 001D-A1 passes review):** **Iteration 001D-B** (Alembic migration `0001_auth_rls_foundation.py`, 11 tables, 23 `erp_auth.*` functions, RLS policies, triggers, and live `SEC-01`–`SEC-35` integration tests).
