# Iteration 001D-B1-R3 Implementation Report — Exact Predicates & 220-Cell Privilege Matrix

**Date:** 2026-12-13  
**Branch:** `feat/iter-001d-b1-r3-exact-contracts`  
**Parent Commit:** `04dab61` (`docs(review): archive ChatGPT review for iteration 001d-b1-r2`)  
**Migration Changes:** **NONE** (`0001_auth_rls_foundation.py` passed every exact contract test unchanged!)

## 1. Test Coverage Breakdown (Honest Classification)
- **Exact policy name / command / role / predicate verification (`test_pg_policies_catalog_matches_rev6_contract`):** Verifies all **36** installed `pg_catalog.pg_policies` rows against the Rev 6 §4 contract — exact table, policy name, command, sorted target roles, exact normalized `USING` (`qual`) and `WITH CHECK` expressions, plus explicit clause verification on the 4 subquery-bearing policies (`users_app_read`, `rp_app_read`, `rp_definer_write`, `mr_prov_insert`).
- **Table privilege matrix (`test_exhaustive_5role_11table_privilege_matrix`):** **220-cell** data-driven matrix (`public`, `erp_provisioner`, `erp_app`, `erp_auth_definer`, `erp_provision_definer` × 11 tables × `SELECT`/`INSERT`/`UPDATE`/`DELETE`) using `has_any_column_privilege` for `S`/`I`/`U` and `has_table_privilege` for table-only `DELETE`.
- **Column privilege verification (`test_exhaustive_rev6_column_allowlists`):** Exact `erp_app` column allowlists on `users` (`SELECT`), `tenant_memberships` (`SELECT`), `organizations` (`UPDATE` and `INSERT`).
- **Real SQL operation tests:**
  - `role_permissions` direct RLS `SELECT` isolation + `INSERT`/`UPDATE`/`DELETE` denials as `erp_app`.
  - Independent GUC matrix (`app.tenant_id` / `app.user_id`): both unset, both empty, tenant-only, user-only (documented self-user visibility; 0 sessions), Tenant A + User B (0 sessions), malformed `app.tenant_id`, and malformed `app.user_id` (`InvalidTextRepresentation`).
  - Positive & negative `organizations` updates as `erp_app`.
- **Offline vs. live test counts:** **103 total passed** (`72` offline unit/guard/lifecycle tests + `31` live PostgreSQL 18.7 tests: `15` role/bootstrap/guard + `16` schema/trigger/policy/privilege/RLS tests).

## 2. Fresh Verification Results (All Exit 0)
- `uv sync --locked --extra dev` → **EXIT_CODE: 0**
- `alembic upgrade head` (fresh disposable PG 18.7) → **EXIT_CODE: 0**
- `pytest -v` → **EXIT_CODE: 0** (**103/103 passed**)
- `ruff check app tests alembic` → **EXIT_CODE: 0**
- `mypy --strict app tests` → **EXIT_CODE: 0**
- `pip-audit --skip-editable` → **EXIT_CODE: 0**

## 3. Next Increment (After B1 Approval)
**Iteration 001D-B2:** Alembic migration `0002_erp_auth_functions.py` (**23 approved `erp_auth.*` `SECURITY DEFINER` functions**) and live PostgreSQL 18.7 **`SEC-01`–`SEC-35`** integration tests.
