# Iteration 001D-A9 Implementation Report — Final Test-Harness Closure

**Date:** 2026-12-13  
**Branch:** `feat/iter-001d-a9-wrapper-closure`  
**Parent Commit:** `9a42c93` (`docs(review): archive ChatGPT review for iteration 001d-a8`)  
**Role:** Final planned A-stage launcher hardening iteration.

## 1. Corrections Implemented
1. **Removed `-FaultInjectMode` completely (`backend/scripts/run_disposable_pg18_tests.ps1`):** Zero internal fault-injection branches remain in the production launcher. Optional `-PgBinDir` / `-UvExe` overrides default to real PostgreSQL 18 / `uv.exe` binaries.
2. **Real temporary `.cmd` executable wrappers (`backend/scripts/test_launcher_failure_paths.ps1`):** Creates isolated `initdb.cmd`, `pg_ctl.cmd`, `pg_isready.cmd`, `psql.cmd`, and `uv.cmd` wrappers that record every invocation (`97` recorded) and return native exit codes across all 6 failure cases.
3. **Ownership-safe harness cleanup:** Replaced unconditional `Clear-DisposableArtifacts` with `Remove-OwnedArtifact` (deletes only manifests/directories containing the test case's marker/sentinel).
4. **Real wrapper-bug caught & fixed during execution:** In Case 5 (`stop_fail`), `pg_ctl.cmd` needed `findstr /C:"stop"` with `exit 4` (not `exit /b 4`) so `Start-Process` propagated exit code `4` accurately — verified live (`manifest_kept=True recovery_logged=True PASS=True`).

## 2. Verification Summary
- **Native executable-wrapper suite:** **EXIT_CODE: 0** (`6/6 PASS=True`, `97` wrapper invocations recorded; verbatim log `wrapper-failure-output.txt`).
- **Full live PostgreSQL 18.7 disposable-cluster suite:**
  - `uv sync --locked --extra dev` (fresh venv) → **EXIT_CODE: 0**
  - `pytest -v` → **EXIT_CODE: 0** (**87/87 passed**, incl. `test_manifest_rejects_different_directory_inside_same_approved_root`)
  - `ruff check app tests` → **EXIT_CODE: 0**
  - `mypy --strict app tests` → **EXIT_CODE: 0**
  - `pip-audit --skip-editable` → **EXIT_CODE: 0**
  - `CHECKS_OK=True RESIDUALS_OK=True STOPPED=True DELETED=True MANIFEST_DELETED=True VENV_DELETED=True SHARED_COMPARISON=UNCHANGED OVERALL_OK=True`

## 3. Preserved Artifacts & Next Stage
- `backend/scripts/bootstrap_db.sql` unchanged from approved `001D-A1`.
- `backend/app/` unchanged from approved `001C-R2`.
- Next stage: **Iteration 001D-B** (11 application tables, Alembic migration `0001_auth_rls_foundation.py`, 23 `erp_auth.*` `SECURITY DEFINER` functions, RLS policies, integrity triggers, live `SEC-01`–`SEC-35` tests).
