# Iteration 001D-B1-R6 Implementation Report

**Date:** 2026-12-13  
**Branch:** `feat/iter-001d-b1-r6-table-priv-matrix`  
**Parent Commit:** `2e30c9b` (`docs(review): archive ChatGPT review for iteration 001d-b1-r5`)  
**Migration Changes:** **NONE** (`0001_auth_rls_foundation.py` passed every exact check unchanged!)

## 1. B1-R5 Findings Closed (Finding C & Finding D)
- **`test_exhaustive_5role_11table_privilege_matrix` now uses `has_table_privilege` unconditionally for all 220 cells** (`public`, `erp_provisioner`, `erp_app`, `erp_auth_definer`, `erp_provision_definer` × 11 tables × `SELECT`/`INSERT`/`UPDATE`/`DELETE`).
- Column-scoped grants (`erp_app` `organizations` I/U, `users` S, `tenant_memberships` S; `erp_auth_definer` `tenants` S, `organizations` S, `users` U, `tenant_memberships` U, `user_sessions` U, `refresh_tokens` U) are explicitly asserted as **`False`** at the table level and verified column-by-column in `test_exhaustive_rev6_column_allowlists`.
- `erp_provision_definer` exact table-level grants (`tenants`/`organizations`/`tenant_memberships` S+I; `permissions`/`roles` S; `membership_roles`/`auth_audit_logs` I; all other cells `False`) are now explicitly verified via `has_table_privilege`.

## 2. Verification Summary (All Exit 0)
- `uv sync --locked --extra dev` (fresh venv) → **EXIT_CODE: 0**
- `alembic upgrade head` (fresh disposable PG 18.7) → **EXIT_CODE: 0**
- `pytest -v` → **EXIT_CODE: 0** (**103/103 passed**: 72 offline + 31 live PG 18.7 tests)
- `ruff check app tests alembic` → **EXIT_CODE: 0**
- `mypy --strict app tests` → **EXIT_CODE: 0**
- `pip-audit --skip-editable` → **EXIT_CODE: 0**
