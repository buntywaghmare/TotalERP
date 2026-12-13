# Global ERP SaaS — Development Status

**Last Updated:** 2026-12-13  
**Design Revision:** **Rev 6** (`database-design.md`, `acceptance-criteria.md`, `ADR-0001`)  
**Active Branch:** `feat/iter-001d-b-auth-rls-foundation`  
**Parent Commit:** `b364ae1` (`docs(review): archive ChatGPT review for iteration 001d-a9`)

## Completed / In-Review Iterations
- **Iterations 001 → 001C-R2 (`b50d0b4`):** Pure-Python security foundation (**61/61 unit tests APPROVED & independently reproduced**).
- **Iteration 001D-A (`A` → `A9`, closed with documented harness limitations):** Native PG 18.7 installed (`localhost:5432`, `global_erp_dev` UTF8), 5-role bootstrap (`bootstrap_db.sql`, zero defects), anchored disposable cluster launcher (`5433`), 6/6 `.cmd` wrapper tests passed, 87/87 live tests passed.
- **Iteration 001D-B1 (`feat/iter-001d-b-auth-rls-foundation`, pending independent ChatGPT review):**
  - Pinned `sqlalchemy==2.1.10` + `alembic==1.20.1` (`backend/uv.lock`).
  - Implemented `backend/alembic/versions/0001_auth_rls_foundation.py`: 11 tables (PG18 `uuidv7()`), composite FKs, partial unique indexes, 5 integrity triggers, global system-role/permission seed, exact Rev 6 §2 privilege matrix, `ENABLE` + `FORCE ROW LEVEL SECURITY` + exact Rev 6 §4 policies.
  - Added live PG 18.7 tests (`backend/tests/test_pg_schema_rls.py`).
  - Verification: `uv sync --locked --extra dev` (0), `alembic upgrade head` (0), `pytest -v` (**95/95 passed**), `ruff check app tests alembic` (0), `mypy --strict app tests` (0, 18 files), `pip-audit --skip-editable` (0).

## Next Increment: Iteration 001D-B2
- Alembic migration `0002_erp_auth_functions.py` (all **23 approved `erp_auth.*` `SECURITY DEFINER` functions** per Rev 6 §5) + live PostgreSQL 18.7 **`SEC-01`–`SEC-35`** integration test suite.
