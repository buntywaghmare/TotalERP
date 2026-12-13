# Global ERP SaaS — Development Status

**Last Updated:** 2026-12-13  
**Design Revision:** **Rev 6** (`database-design.md`, `acceptance-criteria.md`, `ADR-0001`)  
**Active Branch:** `feat/iter-001d-a8-full-failure-injection`  
**Parent Commit:** `881a153` (`docs(review): archive ChatGPT review for iteration 001d-a7`)

## Completed / In-Review Iterations
- **Iterations 001 → 001C-R2 (`b50d0b4`):** Pure-Python security foundation (**61/61 unit tests APPROVED & independently reproduced**).
- **Iterations 001D-A (`fd0a856`) → A7 (`881a153`):** Native PG 18.7, 5-role bootstrap (**SQL APPROVED**), exact manifest-to-live dir equality, **72 offline tests independently passed**.
- **Iteration 001D-A8 (`feat/iter-001d-a8-full-failure-injection`, pending independent ChatGPT review):**
  - 7/7 real native Windows PowerShell failure-injection cases passed (`backend/scripts/test_launcher_failure_paths.ps1`).
  - Added `test_manifest_rejects_different_directory_inside_same_approved_root`.
  - Isolated cleanup `try/catch` blocks + `VENV_DELETED=True` gate + synchronized `001D-A8` heading/output path + separate handoff reports.
  - `uv sync --locked --extra dev` (0), `pytest -v` (**87/87 passed**), `ruff` (0), `mypy --strict` (0), `pip-audit --skip-editable` (0).
  - `CHECKS_OK=True RESIDUALS_OK=True STOPPED=True DELETED=True MANIFEST_DELETED=True VENV_DELETED=True SHARED_COMPARISON=UNCHANGED OVERALL_OK=True`.

## Next Stage (Automatically Proceed Once 001D-A Approved)
- **Iteration 001D-B:** 11 application tables, Alembic migration `0001_auth_rls_foundation.py`, 23 `erp_auth.*` `SECURITY DEFINER` functions, RLS policies, integrity triggers, live `SEC-01`–`SEC-35` integration tests.
