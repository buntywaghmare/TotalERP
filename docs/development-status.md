# Global ERP SaaS — Development Status

**Last Updated:** 2026-12-13  
**Design Revision:** **Rev 6** (`database-design.md`, `acceptance-criteria.md`, `ADR-0001`)  
**Active Branch:** `feat/iter-001d-b1-r6-table-priv-matrix`  
**Parent Commit:** `2e30c9b` (`docs(review): archive ChatGPT review for iteration 001d-b1-r5`)

## Completed / In-Review Iterations
- **Iterations 001 → 001C-R2 (`b50d0b4`):** Pure-Python security foundation (**61/61 unit tests APPROVED & independently reproduced**).
- **Iteration 001D-A (`A` → `A9`, closed with documented harness limitations):** Native PG 18.7, 5-role bootstrap (`bootstrap_db.sql`), disposable cluster (`5433`).
- **Iteration 001D-B1 (`2f6403f`) → B1-R5 (`37f55c0`):** 11 Rev 6 tables, 5 triggers, grants, `ENABLE` + `FORCE RLS`, global seed (**36/36 policy predicates ACCEPTED; 72 offline tests independently passed**).
- **Iteration 001D-B1-R6 (`feat/iter-001d-b1-r6-table-priv-matrix`, pending independent ChatGPT review):**
  - **220-cell table-level `has_table_privilege` matrix** cleanly separated from column-scoped allowlists (`has_column_privilege`).
  - All 6 checks exited `0`: `uv sync --locked --extra dev`, `alembic upgrade head`, `pytest -v` (**103/103 passed**), `ruff check app tests alembic`, `mypy --strict app tests`, `pip-audit --skip-editable`.

## Next Increment: Iteration 001D-B2
- Alembic migration `0002_erp_auth_functions.py` (**23 approved `erp_auth.*` `SECURITY DEFINER` functions**) + live PostgreSQL 18.7 **`SEC-01`–`SEC-35`** integration tests.
