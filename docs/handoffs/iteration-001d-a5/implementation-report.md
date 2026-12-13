# Iteration 001D-A5 Implementation Report — Fail-Closed Disposable Cluster Lifecycle

**Date:** 2026-12-13  
**Branch:** `feat/iter-001d-a5-lifecycle-hardening`  
**Parent Commit:** `cef8e2f` (`docs(review): archive ChatGPT review for iteration 001d-a4`)

## 1. Corrections Implemented (Closing All A4 Findings)
1. **Synchronous, verifiable shutdown (`backend/scripts/run_disposable_pg18_tests.ps1`):**
   - Replaced async stop + fixed sleep with `pg_ctl.exe -D "$testData" -m fast stop -w -t 30` via `Start-Process -Wait -PassThru` with redirected stdout/stderr files (zero pipe hang).
   - Verifies server is truly down via `pg_isready.exe -h 127.0.0.1 -p 5433 -q` returning non-zero.
   - Retries directory removal cleanly and verifies `!(Test-Path -LiteralPath $testData)`.
2. **Pre-existing directory & reparse-point protection:**
   - Removed automatic stop/deletion of pre-existing `pg18-test-cluster` directories. Launcher fails closed immediately if either `pg18-test-cluster` or `cluster-identity.manifest` exists.
   - Rejects symlinks, junctions, and reparse points (`FileAttributes.ReparsePoint`).
   - Verified live: dummy `pg18-test-cluster\sentinel.txt` caused `PREEXISTING_DIR_EXIT: 1` and `SENTINEL_INTACT: True`.
3. **Protected manifest actually loaded and validated (`backend/tests/test_pg_roles_bootstrap.py`):**
   - Manifest now records `marker`, `host`, `port`, `dbname`, `data_directory`, `pg_major_version`, `created_at`, and `run_id` with restricted NTFS ACL.
   - `_assert_disposable_cluster()` loads and validates `cluster-identity.manifest` directly, verifying every field matches both anchored constants and live PostgreSQL server identity (plus env marker agreement if supplied).
   - Added `test_manifest_validation_rejects_missing_and_mismatched`.
4. **All acceptance gates tied to launcher exit code:**
   - `$overallOk = $checksOk -and $residualsOk -and $clusterStopped -and $clusterDeleted -and $manifestDeleted -and ((-not $sharedChecked) -or $sharedUnchanged)`.
   - When shared `5432` secret is absent, logs explicitly `NOT_CHECKED` instead of falsely claiming unchanged.
5. **Complete handoff structure:** Outer ZIP includes `cluster-identity-design.md`, `mutation-path-inventory.md`, `pg18-isolation-report.md`, `implementation-report.md`, `known-issues.md`, `verification-output.txt`, `git-traceability.md`, and `source-package.zip`.

## 2. Live Verification Summary
- `uv sync --locked --extra dev` (fresh venv) → **EXIT_CODE: 0**
- `pytest -v` → **EXIT_CODE: 0** (**75 passed**)
- `ruff check app tests` → **EXIT_CODE: 0**
- `mypy --strict app tests` → **EXIT_CODE: 0**
- `pip-audit --skip-editable` → **EXIT_CODE: 0**
- `CHECKS_OK=True RESIDUALS_OK=True STOPPED=True DELETED=True MANIFEST_DELETED=True SHARED_UNCHANGED=True OVERALL_OK=True`
- `MAIN_LAUNCHER_EXIT: 0`
- `PREEXISTING_DIR_EXIT: 1  SENTINEL_INTACT: True`
