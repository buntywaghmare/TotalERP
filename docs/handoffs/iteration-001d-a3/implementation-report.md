# Iteration 001D-A3 Implementation Report — Strict Disposable-Cluster Guard

**Date:** 2026-12-13  
**Branch:** `feat/iter-001d-a3-strict-cluster-guard`  
**Parent Commit:** `67a230f` (`docs(review): archive ChatGPT review for iteration 001d-a2`)

## 1. Defects Fixed
1. **Unguarded `_run_bootstrap()` / `test_bootstrap_script_is_idempotent`:** `_run_bootstrap()` now requires `ERP_PG_DISPOSABLE_TEST_CLUSTER=1` AND opens a read-only verification connection invoking `_assert_disposable_cluster(verify_conn)` **before** spawning `psql`. A failed guard executes **zero SQL**.
2. **Unsafe default connection params:** Removed default `5432` / `global_erp_dev` fallbacks in `_conn_params()`; tests now require explicit `ERP_PG_HOST`, `ERP_PG_PORT`, and `ERP_PG_DB`.
3. **Weak substring data-directory check:** Replaced `"test-cluster" in norm_dir` with canonical `Path.resolve(strict=False).is_relative_to(approved_root)` containment check against `ERP_PG_DISPOSABLE_TEST_ROOT`, rejecting `C:/tmp/not-a-real-test-cluster`, `Program Files/PostgreSQL/18/data`, `global_erp_dev`, port `5432`, unset flag, and non-PG18 versions.
4. **Shared dev `5432` before/after evidence:** Recorded exact read-only catalog state of `global_erp_dev` (`5432`) before and after the entire suite (`SHARED_5432_UNCHANGED: True`).

## 2. Preserved Approved Artifacts
- `backend/scripts/bootstrap_db.sql` is **unchanged** from approved Iteration 001D-A1.
- `backend/app/` is **unchanged** from approved Iteration 001C-R2.

## 3. Verification Summary
- Fresh temp venv `uv sync --locked --extra dev` → **EXIT_CODE: 0**
- `pytest -v` → **EXIT_CODE: 0** (`73 passed`)
- `ruff check app tests` → **EXIT_CODE: 0**
- `mypy --strict app tests` → **EXIT_CODE: 0**
- `pip-audit --skip-editable` → **EXIT_CODE: 0**
- Disposable `5433` post-suite cleanup: `0` residual roles, `0` residual memberships; stopped & deleted.
- Shared `5432` before/after catalog comparison: **`SHARED_5432_UNCHANGED: True`**.

## 4. Note on Exception Cleanup vs. External Process Termination
`finally` blocks reliably clean up ordinary Python exceptions and assertion failures (verified by `test_cleanup_after_assertion_failure_leaves_zero_residuals`). `finally` does **not** run on `SIGKILL` or sudden power loss. That is why isolation uses a **separate disposable PostgreSQL cluster** on port `5433` under `%LOCALAPPDATA%\GlobalERP-Dev\disposable-pg-root`: even a hard crash can never modify the shared `5432` cluster, and recovery simply stops and deletes the disposable directory (`pg18-isolation-report.md`).
