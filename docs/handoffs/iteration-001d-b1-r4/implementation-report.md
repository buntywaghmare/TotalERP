# Iteration 001D-B1-R4 Implementation Report

**Date:** 2026-12-13  
**Branch:** `feat/iter-001d-b1-r4-exact-subquery-cols`  
**Parent Commit:** `1b5e896` (`docs(review): archive ChatGPT review for iteration 001d-b1-r3`)  
**Migration Changes:** **NONE** (`0001_auth_rls_foundation.py` passed every single exact check unchanged!)

## 1. B1-R3 Findings Closed
1. **Exact equality on all 4 subquery-bearing policies (`test_pg_policies_catalog_matches_rev6_contract`):** Replaced substring checks on `users_app_read`, `rp_app_read`, `rp_definer_write`, and `mr_prov_insert` with complete normalized exact string equality against Rev 6 §4 (including `EXISTS`, `OR`/`AND`, table aliases, and row correlation). **All 36/36 `pg_catalog.pg_policies` rows now match exactly.**
2. **Column-scoped allowlists for `erp_auth_definer` (`test_exhaustive_rev6_column_allowlists`):** Added exact column-level allowlist assertions for all 6 column-scoped `erp_auth_definer` grants (`tenants` SELECT, `organizations` SELECT, `users` UPDATE, `tenant_memberships` UPDATE, `user_sessions` UPDATE, `refresh_tokens` UPDATE) alongside the 4 `erp_app` column-scoped grants and the 220-cell table/op matrix.

## 2. Verification Summary (All Exit 0)
- `uv sync --locked --extra dev` (fresh venv) → **EXIT_CODE: 0**
- `alembic upgrade head` (fresh disposable PG 18.7) → **EXIT_CODE: 0**
- `pytest -v` → **EXIT_CODE: 0** (**103/103 passed**: 72 offline + 31 live PG 18.7 tests)
- `ruff check app tests alembic` → **EXIT_CODE: 0**
- `mypy --strict app tests` → **EXIT_CODE: 0**
- `pip-audit --skip-editable` → **EXIT_CODE: 0**

## 3. Next Increment (After B1 Approval)
**Iteration 001D-B2:** Alembic migration `0002_erp_auth_functions.py` (**23 approved `erp_auth.*` `SECURITY DEFINER` functions**) and live PostgreSQL 18.7 **`SEC-01`–`SEC-35`** integration tests.
