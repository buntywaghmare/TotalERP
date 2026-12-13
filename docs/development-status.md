# Global ERP SaaS — Development Status

**Last Updated:** 2026-12-13  
**Design Revision:** **Rev 6** (`database-design.md`, `acceptance-criteria.md`, `ADR-0001`)  
**Active Branch:** `feat/iter-001d-b1-r3-exact-contracts`  
**Parent Commit:** `04dab61` (`docs(review): archive ChatGPT review for iteration 001d-b1-r2`)

## Completed / In-Review Iterations
- **Iterations 001 → 001C-R2 (`b50d0b4`):** Pure-Python security foundation (**61/61 unit tests APPROVED & independently reproduced**).
- **Iteration 001D-A (`A` → `A9`, closed with documented harness limitations):** Native PG 18.7, 5-role bootstrap (`bootstrap_db.sql`), disposable cluster (`5433`).
- **Iteration 001D-B1 (`2f6403f`) → B1-R2 (`075bc56`):** 11 Rev 6 tables, 5 triggers, grants, `ENABLE` + `FORCE RLS`, global seed (**72 offline tests independently passed**).
- **Iteration 001D-B1-R3 (`feat/iter-001d-b1-r3-exact-contracts`, pending independent ChatGPT review):**
  - Exact normalized `USING`/`WITH CHECK` predicates verified for all 36 `pg_policies` rows (Rev 6 §4).
  - Exhaustive **220-cell** 5-role × 11-table × 4-op privilege matrix verified (Rev 6 §2).
  - `role_permissions` write denials + Tenant A/User B + malformed `app.user_id` UUID verified.
  - All 6 checks exited `0`: `uv sync --locked --extra dev`, `alembic upgrade head`, `pytest -v` (**103/103 passed**: 72 offline + 31 live PG 18.7), `ruff check app tests alembic`, `mypy --strict app tests`, `pip-audit --skip-editable`.

## Next Increment: Iteration 001D-B2
- Alembic migration `0002_erp_auth_functions.py` (**23 approved `erp_auth.*` `SECURITY DEFINER` functions**) + live PostgreSQL 18.7 **`SEC-01`–`SEC-35`** integration tests.
