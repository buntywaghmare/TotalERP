# Iteration 001D-A7 Implementation Report — Exact Manifest Binding & Native PS Failure Tests

**Date:** 2026-12-13  
**Branch:** `feat/iter-001d-a7-manifest-binding`  
**Parent Commit:** `b6e9143` (`docs(review): archive ChatGPT review for iteration 001d-a6`)

## 1. Fixes Implemented (Closing Both A6 Findings)
1. **Exact manifest-to-live `data_directory` equality (`backend/tests/test_pg_roles_bootstrap.py`):**
   - `_assert_disposable_cluster()` now canonicalizes **both** `manifest["data_directory"]` and the live PostgreSQL `current_setting('data_directory')` path and requires exact equality (`manifest_data_path == live_data_path`), closing the gap where two distinct directories inside the same approved root could both pass.
2. **Isolated cleanup error handling (`backend/scripts/run_disposable_pg18_tests.ps1`):**
   - Wrapped `pg_ctl stop` and PID polling inside its own `try/catch/finally` block inside the outer `finally`, guaranteeing that even if `Start-Process` throws, `clusterStopped` stays `$false`, the manifest is preserved, `RECOVERY_REQUIRED:` is logged, and the evidence file is always written.
3. **Native Windows PowerShell failure-injection suite (`backend/scripts/test_launcher_failure_paths.ps1`):**
   - Executes the actual `run_disposable_pg18_tests.ps1` script against:
     - Case 1: pre-existing unknown `pg18-test-cluster` dir (`sentinel.txt`) → `exit=1 sentinel_intact=True PASS=True`
     - Case 2: pre-existing `cluster-identity.manifest` → `exit=1 manifest_intact=True PASS=True`

## 2. Live Verification Summary
- Native PS failure-injection suite: **EXIT_CODE: 0** (`CASE 1 PASS=True`, `CASE 2 PASS=True`)
- `uv sync --locked --extra dev` (fresh venv) → **EXIT_CODE: 0**
- `pytest -v` → **EXIT_CODE: 0** (**86 passed**)
- `ruff check app tests` → **EXIT_CODE: 0**
- `mypy --strict app tests` → **EXIT_CODE: 0**
- `pip-audit --skip-editable` → **EXIT_CODE: 0**
- `CHECKS_OK=True RESIDUALS_OK=True STOPPED=True DELETED=True MANIFEST_DELETED=True SHARED_COMPARISON=UNCHANGED OVERALL_OK=True`

## 3. Ready for Stage Transition
All A-stage foundation items (native PG 18.7 install, 5-role bootstrap, fail-closed membership check, anchored disposable cluster identity, exact manifest-to-live path binding, startup recovery, manifest retention, strict 4-query shared-5432 snapshot, reproducible source package, native PS failure-injection tests) are complete. Next stage upon review: **Iteration 001D-B** (11 tables, Alembic migration `0001_auth_rls_foundation.py`, 23 `erp_auth.*` functions, RLS policies, integrity triggers, live `SEC-01`–`SEC-35` tenant-isolation tests).
