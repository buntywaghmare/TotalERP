# Global ERP SaaS — Development Status

**Last Updated:** 2026-12-13  
**Design Revision:** **Rev 6** (`database-design.md`, `acceptance-criteria.md`, `ADR-0001`)  
**Active Branch:** `feat/iter-001d-b1-r1-rls-matrix`  
**Parent Commit:** `3d2605f` (`docs(review): archive ChatGPT review for iteration 001d-b1`)

## Completed / In-Review Iterations
- **Iterations 001 → 001C-R2 (`b50d0b4`):** Pure-Python security foundation (**61/61 unit tests APPROVED & independently reproduced**).
- **Iteration 001D-A (`A` → `A9`, closed with documented harness limitations):** Native PG 18.7 (`localhost:5432`), 5-role bootstrap (`bootstrap_db.sql`), disposable cluster (`5433`).
- **Iteration 001D-B1 (`2f6403f` / `d4e2d51` / `3d2605f`):** 11 Rev 6 tables, 5 triggers, grants, `ENABLE` + `FORCE RLS`, global seed (**72 offline tests independently passed**).
- **Iteration 001D-B1-R1 (`feat/iter-001d-b1-r1-rls-matrix`, pending independent ChatGPT review):**
  - Expanded live Rev 6 §2 privilege-matrix test (`PUBLIC`, `erp_provisioner`, `erp_app`, `erp_auth_definer`, `erp_provision_definer`), full RLS isolation test (all 11 tables + `app.user_id` + global visibility), 5-trigger check, and disposable `upgrade -> downgrade -> upgrade` round-trip.
  - Corrected dependency wording (`pyproject.toml` ranges, `uv.lock` exact versions).
  - All 8 checks exited `0`: `uv sync --locked --extra dev`, `alembic upgrade head` (1st), `alembic downgrade base`, `alembic upgrade head` (2nd), `pytest -v` (**96/96 passed**), `ruff check app tests alembic`, `mypy --strict app tests`, `pip-audit --skip-editable`.

## Next Increment (After B1-R1 Approval): Iteration 001D-B2
- Alembic migration `0002_erp_auth_functions.py` (**23 approved `erp_auth.*` `SECURITY DEFINER` functions**) + live PostgreSQL 18.7 **`SEC-01`–`SEC-35`** tests.
