# Global ERP SaaS — Development Status

**Last Updated:** 2026-12-13  
**Design Revision:** **Rev 6** (`database-design.md`, `acceptance-criteria.md`, `ADR-0001`)  
**Active Branch:** `feat/iter-001d-b2-erp-auth-functions`  
**Parent Commit:** `92f8f40` (`docs(review): archive APPROVED ChatGPT review for iteration 001d-b1-r6`)

## Completed / In-Review Iterations
- **Iterations 001 → 001C-R2 (`b50d0b4`):** Pure-Python security foundation (**61/61 unit tests APPROVED & independently reproduced**).
- **Iteration 001D-A (`A` → `A9`, closed with documented harness limitations):** Native PG 18.7, 5-role bootstrap (`bootstrap_db.sql`), disposable cluster (`5433`).
- **Iteration 001D-B1 → B1-R6 (`92f8f40`, APPROVED by ChatGPT):** 11 Rev 6 tables, 5 triggers, grants, `ENABLE` + `FORCE RLS`, global seed, 36/36 policy predicates, 220-cell `has_table_privilege` matrix (**103/103 passed**).
- **Iteration 001D-B2 (`feat/iter-001d-b2-erp-auth-functions`, ready for independent ChatGPT review):**
  - Alembic migration `0002_erp_auth_functions.py` (**23 approved `erp_auth.*` `SECURITY DEFINER` functions**, fixed `normalize(..., NFKC)` PG grammar, clean `downgrade()`/`upgrade()` round-trip).
  - `backend/tests/test_pg_erp_auth_functions.py` (**8 new live PG 18.7 integration tests** covering catalog audit, provisioning, invite lifecycle, auth/lockout/refresh reuse/password change, custom roles & last-owner RBAC, split audit functions).
  - All 8 checks exited `0`: `uv sync --locked --extra dev`, `alembic upgrade head`, `alembic downgrade 0001_auth_rls_foundation`, `alembic upgrade head`, `pytest -v` (**111/111 passed**), `ruff check app tests alembic`, `mypy --strict app tests`, `pip-audit --skip-editable`.

## Next Increment: Iteration 001D-B3 (after B2 approval)
- Full `SEC-01`–`SEC-35` concurrency/traceability closure and FastAPI auth/RLS integration layer (`SET LOCAL` middleware, JWT `tid`/`oid` binding, HttpOnly refresh cookie + CSRF).
