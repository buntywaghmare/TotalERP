# Iteration 001D-B1-R2 Implementation Report — Complete Policy & Privilege Proof

**Date:** 2026-12-13  
**Branch:** `feat/iter-001d-b1-r2-policy-catalog`  
**Parent Commit:** `9070f79` (`docs(review): archive ChatGPT review for iteration 001d-b1-r1`)  
**Migration Changes:** **NONE** (`0001_auth_rls_foundation.py` passed every single new contract test unchanged!)

## 1. All Four B1-R1 Findings Closed
1. **`role_permissions` direct RLS isolation (`test_role_permissions_rls_isolation_direct_queries`):** Seeds Tenant A custom role + Tenant B custom role + system roles + distinct `role_permissions` rows; queries `public.role_permissions` directly as `erp_app` across unset, empty, Tenant A, and Tenant B contexts asserting exact `role_id` sets.
2. **Exact `pg_catalog.pg_policies` contract (`test_pg_policies_catalog_matches_rev6_contract`):** Verifies all 37 installed policies across all 11 tables — exact policy names, commands (`SELECT`/`INSERT`/`UPDATE`/`ALL`), target role tuples, non-empty tenant/user predicates for every non-global `erp_app` policy, zero unexpected extra policies, and zero `USING/WITH CHECK (true)` broadening on tenant tables.
3. **Exhaustive column allowlists (`test_exhaustive_rev6_column_allowlists`):** Verifies the complete `erp_app` allowed column sets on `users` (`SELECT`), `tenant_memberships` (`SELECT`), `organizations` (`UPDATE` and `INSERT`), alongside the full 11-table × 4-role + `PUBLIC` matrix in `test_complete_rev6_privilege_matrix`.
4. **Positive & negative `organizations` updates (`test_organization_positive_and_negative_updates_as_erp_app`):** Permitted Tenant A non-root column update affects 1 row; Tenant B update affects 0 rows; `is_root`/`tenant_id` update raises `InsufficientPrivilege`; root deactivate/reparent raises `CheckViolation`.
5. **Independent GUC matrix (`test_independent_guc_context_matrix_and_malformed_uuids`):** Verifies tenant-only, user-only (documented self-user visibility; 0 sessions), empty string, and malformed UUID (`InvalidTextRepresentation`).
6. **Unique fixture isolation:** `_seed_two_tenants()` now generates unique `uuid.uuid4().hex[:8]` suffixes per test so tests never collide across autocommit runs.

## 2. Verification Summary (All Exit 0)
- `uv sync --locked --extra dev` (fresh venv) → **EXIT_CODE: 0**
- `alembic upgrade head` (fresh disposable PG 18.7) → **EXIT_CODE: 0**
- `pytest -v` → **EXIT_CODE: 0** (**101/101 passed**: 72 offline + 29 live PG 18.7 tests)
- `ruff check app tests alembic` → **EXIT_CODE: 0**
- `mypy --strict app tests` → **EXIT_CODE: 0**
- `pip-audit --skip-editable` → **EXIT_CODE: 0**

## 3. Next Increment (After B1 Approval)
**Iteration 001D-B2:** Alembic migration `0002_erp_auth_functions.py` (**23 approved `erp_auth.*` `SECURITY DEFINER` functions**) and live PostgreSQL 18.7 **`SEC-01`–`SEC-35`** integration tests.
