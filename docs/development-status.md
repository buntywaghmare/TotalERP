# Global ERP SaaS — Development Status

**Last Updated:** 2026-12-13  
**Design Revision:** **Rev 6** (`database-design.md`, `acceptance-criteria.md`, `ADR-0001`)  
**Active Branch:** `feat/iter-001d-b1-r4-exact-subquery-cols`  
**Parent Commit:** `1b5e896` (`docs(review): archive ChatGPT review for iteration 001d-b1-r3`)

## Completed / In-Review Iterations
- **Iterations 001 → 001C-R2 (`b50d0b4`):** Pure-Python security foundation (**61/61 unit tests APPROVED & independently reproduced**).
- **Iteration 001D-A (`A` → `A9`, closed with documented harness limitations):** Native PG 18.7, 5-role bootstrap (`bootstrap_db.sql`), disposable cluster (`5433`).
- **Iteration 001D-B1 (`2f6403f`) → B1-R3 (`fe73c74`):** 11 Rev 6 tables, 5 triggers, grants, `ENABLE` + `FORCE RLS`, global seed (**72 offline tests independently passed**).
- **Iteration 001D-B1-R4 (`feat/iter-001d-b1-r4-exact-subquery-cols`, pending independent ChatGPT review):**
  - **36/36 `pg_policies` rows** verified via exact normalized `USING`/`WITH CHECK` equality (including all 4 subquery policies).
  - **220-cell table/op matrix** + **10 column-scoped allowlists** (`erp_app` and `erp_auth_definer`).
  - All 6 checks exited `0`: `uv sync --locked --extra dev`, `alembic upgrade head`, `pytest -v` (**103/103 passed**: 72 offline + 31 live PG 18.7), `ruff check app tests alembic`, `mypy --strict app tests`, `pip-audit --skip-editable`.

## Next Increment: Iteration 001D-B2
- Alembic migration `0002_erp_auth_functions.py` (**23 approved `erp_auth.*` `SECURITY DEFINER` functions**) + live PostgreSQL 18.7 **`SEC-01`–`SEC-35`** integration tests.
