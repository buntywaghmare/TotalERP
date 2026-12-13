# Global ERP SaaS — Development Status

**Last Updated:** 2026-12-13  
**Design Revision:** **Rev 6** (`database-design.md`, `acceptance-criteria.md`, `ADR-0001`)  
**Active Branch:** `feat/iter-001d-a3-strict-cluster-guard`  
**Parent Commit:** `67a230f` (`docs(review): archive ChatGPT review for iteration 001d-a2`)

## Completed / In-Review Iterations
- **Iterations 001 → 001C-R2 (`b50d0b4`):** Pure-Python security foundation (**61/61 unit tests APPROVED & independently reproduced**).
- **Iteration 001D-A (`fd0a856`):** Native PostgreSQL `18.7-4` (`localhost:5432`, `global_erp_dev` UTF8) + 5-role bootstrap.
- **Iteration 001D-A1 (`762e8dc`):** Fail-closed pre-flight role-membership check in `bootstrap_db.sql` (**SQL APPROVED**).
- **Iteration 001D-A2 (`67a230f`):** Full reproducible `source-package.zip` (**61/61 independently reproduced**); guard defect identified in `_run_bootstrap()`.
- **Iteration 001D-A3 (`feat/iter-001d-a3-strict-cluster-guard`, pending independent ChatGPT review):**
  - Every mutation path (including `_run_bootstrap()` / `test_bootstrap_script_is_idempotent`) gated by strict canonical `Path.resolve().is_relative_to(approved_test_root)` + explicit port/DB/PG18 guard.
  - Unsafe `5432` / `global_erp_dev` default fallbacks removed.
  - Fresh venv `uv sync --locked --extra dev` (0), `pytest -v` (**73/73 passed**), `ruff` (0), `mypy --strict` (0), `pip-audit --skip-editable` (0).
  - Disposable `5433` residuals: `0` roles / `0` memberships. Shared `5432` before/after: **`SHARED_5432_UNCHANGED: True`**.

## Deferred to 001D-B (Next Stage)
- 11 application tables, Alembic migration `0001_auth_rls_foundation.py`, 23 `erp_auth.*` `SECURITY DEFINER` functions, RLS policies, integrity triggers, live `SEC-01`–`SEC-35` integration tests.
