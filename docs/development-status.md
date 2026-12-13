# Global ERP SaaS — Development Status

**Last Updated:** 2026-12-13  
**Design Revision:** **Rev 6** (`database-design.md`, `acceptance-criteria.md`, `ADR-0001`)  
**Active Branch:** `feat/iter-001d-a6-lifecycle-recovery`  
**Parent Commit:** `74276cc` (`docs(review): archive ChatGPT review for iteration 001d-a5`)

## Completed / In-Review Iterations
- **Iterations 001 → 001C-R2 (`b50d0b4`):** Pure-Python security foundation (**61/61 unit tests APPROVED & independently reproduced**).
- **Iterations 001D-A (`fd0a856`) → A5 (`74276cc`):** Native PG 18.7, 5-role bootstrap with fail-closed membership check (**SQL APPROVED**), manifest validation (**accepted**), existing-dir protection (**accepted**).
- **Iteration 001D-A6 (`feat/iter-001d-a6-lifecycle-recovery`, pending independent ChatGPT review):**
  - Explicit lifecycle state machine (`NOT_CREATED` → `INITIALIZED` → `START_REQUESTED` → `STARTED` → `STOP_REQUESTED` → `STOPPED` → `DELETED`).
  - `Win32_Process` exact disposable `postgres.exe` PID/path verification.
  - Manifest retained on any shutdown/deletion failure; deleted only when both verified complete.
  - Strict 4-query shared-5432 snapshot validation (`FAILED` on error/empty/malformed).
  - 11 offline failure-injection tests (`backend/tests/test_lifecycle_logic.py`).
  - `uv sync --locked --extra dev` (0), `pytest -v` (**86/86 passed**), `ruff` (0), `mypy --strict` (0), `pip-audit --skip-editable` (0).
  - `CHECKS_OK=True RESIDUALS_OK=True STOPPED=True DELETED=True MANIFEST_DELETED=True SHARED_COMPARISON=UNCHANGED OVERALL_OK=True`.

## Deferred to 001D-B (Next Stage)
- 11 application tables, Alembic migration `0001_auth_rls_foundation.py`, 23 `erp_auth.*` `SECURITY DEFINER` functions, RLS policies, integrity triggers, live `SEC-01`–`SEC-35` integration tests.
