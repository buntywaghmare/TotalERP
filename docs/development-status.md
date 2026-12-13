# Global ERP SaaS — Development Status

**Last Updated:** 2026-12-13  
**Design Revision:** **Rev 6** (`database-design.md`, `acceptance-criteria.md`, `ADR-0001`)  
**Active Branch:** `feat/iter-001d-a-pg18-bootstrap`  
**Parent Commit:** `b50d0b4` (`feat/iter-001c-r2-traceability`)

## Completed Iterations
- **Environment Setup (`main` `9d4f1a9`):** Tools, 9 agents, 4 skills, UI/UX Pro Max (<24 KB), Graphify.
- **Iteration 001 (`0f75d6c`) → 001A (`7f0af8d` / `4762130`) → 001B (`efcd5fc` / `63a3be8`):** Pure-Python security foundation, `uv.lock`, and verified automated ChatGPT handoff controller.
- **Iteration 001C (`a327daf`) → 001C-R (`c22b461`) → 001C-R1 (`23f2bbc`) → 001C-R2 (`71df6e8` / `b50d0b4`):** JWT TTL `[60, 900]` + mandatory `oid` claim (allowing `null`) + fresh temp venv `uv sync --locked --extra dev` (61/61 tests) + real Git traceability. **APPROVED by independent ChatGPT review.**
- **Iteration 001D-A (`feat/iter-001d-a-pg18-bootstrap`, pending independent ChatGPT review):**
  - Native Windows **PostgreSQL 18.7-4** installed (official EDB installer, SHA-256 verified against `winget`), bound strictly to `localhost:5432`, UTF8 dev database `global_erp_dev`.
  - Executed idempotent **5-role bootstrap** (`backend/scripts/bootstrap_db.sql`): `erp_migrator`, `erp_provisioner`, `erp_provision_definer`, `erp_auth_definer`, `erp_app`, schema `erp_auth` owned by `erp_migrator`, `PUBLIC` / `CREATE` locked down, zero hardcoded passwords.
  - Added real PG18 test suite (`backend/tests/test_pg_roles_bootstrap.py`) with `psycopg[binary]` (`3.3.10`) locked in `backend/uv.lock`.
  - Verification suite: `uv lock --check` (0), `pytest -v` (**68/68 passed**), `ruff check app tests` (0), `mypy --strict app tests` (0, 16 files), `pip-audit --skip-editable` (0).

## Implementation Status Classification (Honest Truth)
- **Implemented & tested Python:** `config.py`, `audit/validation.py`, `identity/security.py`, `authorization/policy.py` (**61/61 unit tests**).
- **Implemented & tested PostgreSQL 18 local foundation (001D-A):** Native PG 18.7 running on `localhost:5432`, `global_erp_dev` DB, 5-role bootstrap (`bootstrap_db.sql`), **7/7 live PG18 role/privilege/idempotency tests passed**.
- **Specified but unimplemented SQL contracts (001D-B):** 11 tables, Alembic migration `0001_auth_rls_foundation.py`, 23 `erp_auth.*` `SECURITY DEFINER` functions, RLS policies, integrity triggers.
- **Untested PG18 RLS:** `SEC-01`–`SEC-35` NOT executed yet (belongs to 001D-B).
- **Pending API / UI:** FastAPI routers, cookie/CSRF middleware, frontend screens.

## Current Gate
- **Iteration 001D-A:** Submitted to verified ChatGPT conversation (`docs/handoffs/iteration-001d-a.zip`) for independent review.
- **Next Stage (after 001D-A passes review):** **Iteration 001D-B** (Alembic migration `0001_auth_rls_foundation.py`, 11 tables, 23 `erp_auth.*` functions, RLS policies, triggers, and live `SEC-01`–`SEC-35` integration tests).
