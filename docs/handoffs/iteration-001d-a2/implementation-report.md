# Iteration 001D-A2 Implementation Report — Reproducible Source & Isolated PG18 Cluster

**Date:** 2026-12-13  
**Branch:** `feat/iter-001d-a2-isolated-cluster`  
**Parent Commit:** `762e8dc` (`docs(review): archive conditional-approval ChatGPT review for iteration 001d-a1`)

## 1. Review Findings Closed
1. **Reproducible full source package (Issue A):** Built `source-package.zip` containing the complete tested source tree (`backend/app/`, `backend/tests/`, `backend/scripts/bootstrap_db.sql`, `backend/pyproject.toml`, `backend/uv.lock`, `database-design.md`, `acceptance-criteria.md`) with zero `.venv`, caches, secrets, or runtime data, plus SHA-256 checksum recorded in `git-traceability.md`.
2. **Isolated disposable PostgreSQL 18 test cluster (Issue B):** All cluster-wide role mutation tests now run exclusively against a disposable PostgreSQL `18.7` cluster initialized via `initdb.exe` at `%LOCALAPPDATA%\GlobalERP-Dev\pg18-test-cluster` on `localhost:5433` (database `erp_role_test_disposable`), completely isolated from the shared dev cluster (`global_erp_dev` on `localhost:5432`).
   - Added `_validate_disposable_cluster_params` / `_assert_disposable_cluster` guard that refuses cluster-wide role mutations unless `ERP_PG_DISPOSABLE_TEST_CLUSTER=1`, `dbname != global_erp_dev`, `port != 5432`, and `data_directory` points to a `test-cluster` directory outside `Program Files\PostgreSQL\18\data`.
   - Added `test_disposable_cluster_guard_blocks_shared_dev_settings` and `test_cleanup_after_assertion_failure_leaves_zero_residuals`.

## 2. Preserved A1 Implementation
- `backend/scripts/bootstrap_db.sql` is **unchanged** from approved Iteration 001D-A1 (fail-closed pre-flight `pg_catalog.pg_auth_members` check, exact 5 roles, `erp_auth` owned by `erp_migrator`, zero `CREATE` for non-migrators, zero silent revocations, ignores unrelated external roles).
- `backend/app/` JWT, Argon2id, audit validation, and authorization policy code are **unchanged**.

## 3. Verification Summary (Fresh Locked Venv + Isolated PG18 5433 Cluster)
- `uv sync --locked --extra dev` (fresh temp venv) → **EXIT_CODE: 0**
- `pytest -v` → **EXIT_CODE: 0** (`72 passed` — 61 unit + 1 guard + 10 live PG18 disposable-cluster tests)
- `ruff check app tests` → **EXIT_CODE: 0**
- `mypy --strict app tests` → **EXIT_CODE: 0**
- `pip-audit --skip-editable` → **EXIT_CODE: 0** (dependency audit; editable ERP package excluded)
- Post-suite cleanup on disposable cluster (`5433`): **0 residual `_erp_test_%` roles, 0 residual managed memberships**; cluster stopped & deleted after run.

## 4. Strict Scope Boundaries
Deferred to **Iteration 001D-B**: 11 application tables, Alembic migration `0001_auth_rls_foundation.py`, 23 `erp_auth.*` functions, RLS policies, integrity triggers, and live `SEC-01`–`SEC-35` tests.
