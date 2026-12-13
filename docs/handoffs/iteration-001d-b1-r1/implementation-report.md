# Iteration 001D-B1-R1 Implementation Report — Rev 6 Verification Closure

**Date:** 2026-12-13  
**Branch:** `feat/iter-001d-b1-r1-rls-matrix`  
**Parent Commit:** `3d2605f` (`docs(review): archive ChatGPT review for iteration 001d-b1`)

## 1. All Four B1 Review Findings Closed
1. **Ruff exit 0 captured verbatim:** Narrow `per-file-ignores = {"alembic/versions/*.py" = ["E501"]}` preserves readable SQL policies; test line lengths wrapped. Verbatim `ruff check app tests alembic` in `verification-output.txt` ends with **`All checks passed!` and `EXIT_CODE: 0`**.
2. **Complete Rev 6 §2 privilege matrix (`test_complete_rev6_privilege_matrix`):** Checks `PUBLIC` (zero privileges across all 11 tables), `erp_provisioner` (zero direct privileges across all 11 tables), `erp_app` (sensitive column exclusions `invite_token_hash`/`invite_expires_at`/`password_hash`/`failed_login_count`/`locked_until`, zero access to `refresh_tokens`, zero writes on all 10 restricted tables), `erp_auth_definer` (narrow positive & negative grants), and `erp_provision_definer` (exact per-table `INSERT` matrix + zero `SELECT` on `auth_audit_logs`/`users`), plus real runtime `InsufficientPrivilege` assertions as `erp_app`.
3. **Complete RLS isolation test (`test_fail_closed_rls_and_cross_tenant_isolation_all_tables`):** Verifies unset and empty `app.tenant_id`/`app.user_id` fail closed on all tenant & session tables (`tenants`, `organizations`, `tenant_memberships`, `membership_roles`, `auth_audit_logs`, `users`, `user_sessions`), confirms intentional global visibility for `permissions` and system `roles`, verifies Tenant A / User A scoping across all tables (plus cross-tenant active-session mismatch returns 0 rows), and confirms valid non-root org `INSERT` works while root and cross-tenant `INSERT` fail.
4. **Accurate dependency wording:** `backend/pyproject.toml` declares compatible version ranges (`sqlalchemy>=2.0,<3.0`, `alembic>=1.14,<2.0`); **`backend/uv.lock`** locks the exact reproducible versions (`sqlalchemy==2.1.10`, `alembic==1.20.1`), verified via fresh venv `uv sync --locked --extra dev` (`EXIT_CODE: 0`).
5. **5-trigger & round-trip migration check:** Added `test_all_5_integrity_triggers_installed` and verified `alembic upgrade head` → `alembic downgrade base` → `alembic upgrade head` on the disposable PostgreSQL 18.7 database (downgrade is destructive — drops all 11 tables and 5 trigger functions — tested strictly on disposable DB).

## 2. Test Counts & Verification Output
- **Total tests passed:** **96/96** (`72` offline unit/guard/lifecycle tests + `24` live PostgreSQL 18.7 tests: `15` role/bootstrap/guard + `9` schema/trigger/privilege/RLS tests).
- All 8 commands in `verification-output.txt` returned **`EXIT_CODE: 0`**, **`ALL_OK: True`**.

## 3. Next Increment (After B1-R1 Approval)
**Iteration 001D-B2:** Alembic migration `0002_erp_auth_functions.py` implementing all **23 approved `erp_auth.*` `SECURITY DEFINER` functions** (Rev 6 §5) and the live PostgreSQL 18.7 **`SEC-01`–`SEC-35`** security integration test suite.
