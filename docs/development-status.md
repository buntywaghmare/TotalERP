# Global ERP SaaS — Development Status

**Last Updated:** 2026-12-13  
**Design Revision:** **Rev 6** (`database-design.md`, `acceptance-criteria.md`, `ADR-0001`)  
**Active Branch:** `feat/iter-001d-a5-lifecycle-hardening`  
**Parent Commit:** `cef8e2f` (`docs(review): archive ChatGPT review for iteration 001d-a4`)

## Completed / In-Review Iterations
- **Iterations 001 → 001C-R2 (`b50d0b4`):** Pure-Python security foundation (**61/61 unit tests APPROVED & independently reproduced**).
- **Iteration 001D-A (`fd0a856`) → A1 (`762e8dc`) → A2 (`67a230f`) → A3 (`56d8248`) → A4 (`cef8e2f`):** Native PG 18.7, 5-role bootstrap with fail-closed membership check (**SQL APPROVED**), reproducible source package (**61/61 reproduced**), strict mutation-path guard.
- **Iteration 001D-A5 (`feat/iter-001d-a5-lifecycle-hardening`, pending independent ChatGPT review):**
  - Synchronous `pg_ctl stop -w -t 30` + `pg_isready` down check + retry delete + all acceptance gates tied to exit code.
  - Pre-existing directory & reparse-point fail-closed guard (verified `PREEXISTING_DIR_EXIT: 1`, `SENTINEL_INTACT: True`).
  - Protected `cluster-identity.manifest` loaded & validated directly inside `_assert_disposable_cluster()`.
  - `uv sync --locked --extra dev` (0), `pytest -v` (**75/75 passed**), `ruff` (0), `mypy --strict` (0), `pip-audit --skip-editable` (0).
  - `CHECKS_OK=True RESIDUALS_OK=True STOPPED=True DELETED=True MANIFEST_DELETED=True SHARED_UNCHANGED=True OVERALL_OK=True`.

## Deferred to 001D-B (Next Stage)
- 11 application tables, Alembic migration `0001_auth_rls_foundation.py`, 23 `erp_auth.*` `SECURITY DEFINER` functions, RLS policies, integrity triggers, live `SEC-01`–`SEC-35` integration tests.
