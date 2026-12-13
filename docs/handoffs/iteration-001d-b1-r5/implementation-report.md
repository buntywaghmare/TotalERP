# Iteration 001D-B1-R5 Implementation Report

**Date:** 2026-12-13  
**Branch:** `feat/iter-001d-b1-r5-clean-exact`  
**Parent Commit:** `4cf4ab8` (`docs(review): archive ChatGPT review for iteration 001d-b1-r4`)  
**Migration Changes:** **NONE** (`0001_auth_rls_foundation.py` passed every exact assertion unchanged!)

## 1. B1-R4 Findings Closed
1. **Removed all 4 dead substring `elif` blocks (`test_pg_policies_catalog_matches_rev6_contract`):** Now asserts unconditional `norm_q == exp_qual` and `norm_w == exp_wc` for **all 36/36** installed `pg_catalog.pg_policies` rows (including `users_app_read`, `rp_app_read`, `rp_definer_write`, and `mr_prov_insert`). Zero substring assertions remain.
2. **Completed `erp_auth_definer` column allowlists (`test_exhaustive_rev6_column_allowlists`):** Added exact `SELECT` and `INSERT` full-column assertions for `users`, `tenant_memberships`, `user_sessions`, and `refresh_tokens` alongside the 6 column-scoped `erp_auth_definer` grants and 4 `erp_app` column-scoped grants.

## 2. Verification Summary (All Exit 0)
- `uv sync --locked --extra dev` (fresh venv) → **EXIT_CODE: 0**
- `alembic upgrade head` (fresh disposable PG 18.7) → **EXIT_CODE: 0**
- `pytest -v` → **EXIT_CODE: 0** (**103/103 passed**: 72 offline + 31 live PG 18.7 tests)
- `ruff check app tests alembic` → **EXIT_CODE: 0**
- `mypy --strict app tests` → **EXIT_CODE: 0**
- `pip-audit --skip-editable` → **EXIT_CODE: 0**
