# Global ERP SaaS — Development Status

**Last Updated:** 2026-12-13  
**Design Revision:** **Rev 6** (`database-design.md`, `acceptance-criteria.md`, `ADR-0001`)  
**Active Branch:** `feat/iter-001d-a7-manifest-binding`  
**Parent Commit:** `b6e9143` (`docs(review): archive ChatGPT review for iteration 001d-a6`)

## Completed / In-Review Iterations
- **Iterations 001 → 001C-R2 (`b50d0b4`):** Pure-Python security foundation (**61/61 unit tests APPROVED & independently reproduced**).
- **Iterations 001D-A (`fd0a856`) → A6 (`b6e9143`):** Native PG 18.7, 5-role bootstrap (**SQL APPROVED**), startup tracking (**accepted**), manifest retention (**accepted**), shared snapshot validation (**accepted**), **72 offline tests independently passed**.
- **Iteration 001D-A7 (`feat/iter-001d-a7-manifest-binding`, pending independent ChatGPT review):**
  - Exact canonical `manifest["data_directory"] == live_data_directory` equality enforced in `_assert_disposable_cluster()`.
  - Isolated `try/catch/finally` around `pg_ctl stop` inside outer `finally`.
  - Native Windows PowerShell failure-injection suite (`backend/scripts/test_launcher_failure_paths.ps1`): `CASE 1 PASS=True`, `CASE 2 PASS=True`.
  - `uv sync --locked --extra dev` (0), `pytest -v` (**86/86 passed**), `ruff` (0), `mypy --strict` (0), `pip-audit --skip-editable` (0).
  - `CHECKS_OK=True RESIDUALS_OK=True STOPPED=True DELETED=True MANIFEST_DELETED=True SHARED_COMPARISON=UNCHANGED OVERALL_OK=True`.

## Next Stage (Upon 001D-A7 Review Approval)
- **Iteration 001D-B:** 11 application tables, Alembic migration `0001_auth_rls_foundation.py`, 23 `erp_auth.*` `SECURITY DEFINER` functions, RLS policies, integrity triggers, live `SEC-01`–`SEC-35` tenant-isolation tests.
