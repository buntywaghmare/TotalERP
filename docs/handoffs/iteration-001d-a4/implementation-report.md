# Iteration 001D-A4 Implementation Report — Independently Anchored Disposable Cluster

**Date:** 2026-12-13  
**Branch:** `feat/iter-001d-a4-anchored-cluster`  
**Parent Commit:** `56d8248` (`docs(review): archive ChatGPT review for iteration 001d-a3`)

## 1. Corrections Implemented
1. **Independently anchored constants (`backend/tests/test_pg_roles_bootstrap.py`):**
   - `APPROVED_DISPOSABLE_PORT = 5433`
   - `APPROVED_DISPOSABLE_DB = "erp_role_test_disposable"`
   - Fixed OS-user canonical root `_anchored_disposable_root()` (`%LOCALAPPDATA%\GlobalERP-Dev\disposable-pg-root` — **never** read from `ERP_PG_*` env vars).
   - Loopback-only enforcement on **both** `conn_host` AND live `inet_server_addr()` (using `ipaddress.ip_interface(clean).ip.is_loopback` to handle PostgreSQL `/32` and `/128` CIDR format).
   - Live server identity query verifies `current_database()`, `inet_server_addr()`, `inet_server_port()`, `current_setting('port')`, `current_setting('data_directory')`, `current_setting('server_version_num')` (`18xxxx`), and `pg_catalog.shobj_description(oid, 'pg_database')`.
2. **Controlled cluster launcher (`backend/scripts/run_disposable_pg18_tests.ps1`, included in `source-package.zip`):**
   - Creates fresh PG 18.7 cluster strictly inside the anchored root on `127.0.0.1:5433`.
   - Stamps unique CSPRNG UUID marker (`global_erp_disposable_cluster:<uuid>`) onto `pg_database` comment and restricted-ACL manifest.
   - Executes `uv sync --locked --extra dev` (fresh venv), `pytest -v`, `ruff check app tests`, `mypy --strict app tests`, `pip-audit --skip-editable`.
   - Verifies zero residual roles/memberships, stops & deletes disposable cluster and temp venv in `finally`, and records read-only before/after snapshot of shared `5432`.
3. **Regression tests added:**
   - `test_disposable_cluster_guard_anchored_matrix` (correct identity, wrong DB, wrong port, wrong data dir, remote host, shared data dir, missing/mismatched marker, non-PG18 version).
   - `test_caller_cannot_override_anchored_root_via_env` (proves setting `ERP_PG_DISPOSABLE_TEST_ROOT` + matching `ERP_PG_PORT=5433` + `ERP_PG_DB` cannot bypass anchored root).
   - `test_run_bootstrap_refuses_without_flag_and_executes_zero_sql`.

## 2. Verification Summary
- `uv sync --locked --extra dev` (fresh venv) → **EXIT_CODE: 0**
- `pytest -v` → **EXIT_CODE: 0** (`74 passed`)
- `ruff check app tests` → **EXIT_CODE: 0**
- `mypy --strict app tests` → **EXIT_CODE: 0**
- `pip-audit --skip-editable` → **EXIT_CODE: 0**
- Disposable `5433` post-suite residuals: `0` roles, `0` memberships; stopped & deleted.
- Shared `5432` before/after: **`SHARED_5432_UNCHANGED: True`**.

## 3. Preserved Artifacts & Scope
- `backend/scripts/bootstrap_db.sql` unchanged from approved Iteration 001D-A1.
- `backend/app/` unchanged from approved Iteration 001C-R2.
- 11 application tables, Alembic migration `0001_auth_rls_foundation.py`, 23 `erp_auth.*` functions, RLS policies, triggers, and `SEC-01`–`SEC-35` remain deferred to **Iteration 001D-B**.
