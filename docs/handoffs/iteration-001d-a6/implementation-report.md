# Iteration 001D-A6 Implementation Report — Startup Recovery & Trustworthy Evidence

**Date:** 2026-12-13  
**Branch:** `feat/iter-001d-a6-lifecycle-recovery`  
**Parent Commit:** `74276cc` (`docs(review): archive ChatGPT review for iteration 001d-a5`)

## 1. Fixes Implemented (Closing All Three A5 Defects)
1. **Startup-from-launch tracking & process identity (`backend/scripts/run_disposable_pg18_tests.ps1`):**
   - Explicit lifecycle states logged verbatim: `NOT_CREATED` → `INITIALIZED` → `START_REQUESTED` → `STARTED` → `STOP_REQUESTED` → `STOPPED` → `DELETED`.
   - `START_REQUESTED` is recorded **before** launching `pg_ctl start` (capturing launcher PID), so even a readiness timeout runs verified shutdown in `finally`.
   - `Get-DisposablePostgresPids()` queries `Win32_Process` for exact `postgres.exe` `ExecutablePath` and `CommandLine` matching the disposable `data_directory` (never stops solely by port `5433`; never touches shared `5432`).
2. **Manifest retention until verified deletion:**
   - Manifest is written before `START_REQUESTED` so recovery metadata exists even on startup failure.
   - `cluster-identity.manifest` is deleted **only** when `$clusterStopped -and $clusterDeleted` are both verified `$true`; otherwise both paths are preserved and printed with `RECOVERY_REQUIRED:`.
3. **Trustworthy shared-5432 snapshots:**
   - `Invoke-SharedSnapshot` checks exit code (`== 0`), non-empty roles output, and integer membership count (`^\d+$`) for **all four** queries (`BEFORE roles`, `BEFORE mems`, `AFTER roles`, `AFTER mems`).
   - Empty failed outputs can never produce a false match (`SHARED_COMPARISON=FAILED` on any failure/malformed/empty result; `NOT_CHECKED` when secret absent).
4. **Failure-injection tests (`backend/tests/test_lifecycle_logic.py`):**
   - 11 offline unit tests covering startup timeout recovery, stop-zero-but-PID-alive, delete failure manifest retention, happy-path manifest deletion, and full 7-case shared-snapshot matrix.

## 2. Live Verification Summary
- `uv sync --locked --extra dev` (fresh venv) → **EXIT_CODE: 0**
- `pytest -v` → **EXIT_CODE: 0** (**86 passed**)
- `ruff check app tests` → **EXIT_CODE: 0**
- `mypy --strict app tests` → **EXIT_CODE: 0**
- `pip-audit --skip-editable` → **EXIT_CODE: 0**
- `CHECKS_OK=True RESIDUALS_OK=True STOPPED=True DELETED=True MANIFEST_DELETED=True SHARED_COMPARISON=UNCHANGED OVERALL_OK=True`
