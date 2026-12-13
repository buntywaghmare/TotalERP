# Iteration 001D-B2 — Implementation Report

- **Branch:** `feat/iter-001d-b2-erp-auth-functions`
- **Base Commit:** `92f8f40` (`001D-B1-R6` approved)
- **Scope:** Implement and verify all **23 approved `erp_auth.*` `SECURITY DEFINER` functions** per Rev 6 §5 against live disposable PostgreSQL 18.7 (`127.0.0.1:5433`, DB `erp_role_test_disposable`).
- **Safety:** Shared local dev DB `global_erp_dev` on port `5432` was NOT touched. No AWS, Docker, Python 3.14, or production actions.

## Deliverables

1. **`backend/alembic/versions/0002_erp_auth_functions.py`**
   - Implements all 23 approved `erp_auth.*` functions (`SECURITY DEFINER`, `SET search_path = pg_catalog, pg_temp`, fully schema-qualified `public.*`/`erp_auth.*`, `REVOKE ALL FROM PUBLIC`, exact owners `erp_provision_definer` for `provision_tenant` and `erp_auth_definer` for the other 22, exact least-privilege `EXECUTE` grants).
   - Fixed PostgreSQL special grammar defect caught on live PG 18.7: `pg_catalog.normalize(..., NFKC)` → `normalize(..., NFKC)` (4 occurrences).
   - Clean `downgrade()` drops all 23 functions back to `0001_auth_rls_foundation`.
2. **`backend/tests/test_pg_erp_auth_functions.py`**
   - 8 live PostgreSQL 18.7 integration test functions covering:
     - Full catalog audit (23 functions, `prosecdef = true`, safe `search_path`, exact owners, `PUBLIC` has zero `EXECUTE`, `erp_app` has exactly 21, `erp_provisioner` has `provision_tenant` only, `erp_provision_definer` has zero on the other 22).
     - Atomic `provision_tenant` (denied to `erp_app`).
     - Invitation lifecycle (`accept_invite_new_user` normalized match/expiry/reuse/existing-email, `accept_invite_existing_user` active session + email match + never overwrites `password_hash`, `create_invitation` inspects target `role_permissions` and blocks non-owner sensitive/owner invites, `revoke_invitation` cross-tenant guard).
     - Auth/lockout/session/refresh lifecycle (`lookup_user_for_login`, `list_user_memberships`, 5-strike lockout + `auth.account.locked`, `reset_login_failures`, `create_session` rejects locked user, `rotate_refresh_token` same-family rotation + replay/reuse revokes family & session with `auth.refresh_reuse_detected` `HIGH`, `switch_session_tenant` non-member block, `change_password` session-derived user revokes all other sessions, `revoke_session`, `revoke_session_by_refresh`).
     - Custom roles & membership RBAC (`create_custom_role`, `set_custom_role_permissions`, system/cross-tenant role blocks, cross-tenant `assign_membership_role`/`update_membership_status`/`revoke_membership_role` blocks, last active `tenant_owner` protection).
     - Split audit functions (`write_internal_audit` denied to `erp_app`, `record_auth_audit` allows only `auth.access_denied` + secret denylist, `record_preauth_audit` allowlist + `tenant_id = NULL`).

## Verification Results (Fresh Temp Venv + Disposable PG 18.7)

Verbatim log: `docs/handoffs/iteration-001d-b2/verification-output.txt`

| Command | Exit Code | Result |
|---|---|---|
| `uv sync --locked --extra dev` | `0` | 53 packages installed cleanly into fresh temp venv |
| `alembic upgrade head` | `0` | Applied `0001_auth_rls_foundation` + `0002_erp_auth_functions` |
| `alembic downgrade 0001_auth_rls_foundation` | `0` | Dropped all 23 functions cleanly |
| `alembic upgrade head` (re-apply) | `0` | Re-applied `0002_erp_auth_functions` cleanly |
| `pytest -v` | `0` | **111 passed in 13.39s** (8 new function tests + 31 schema/RLS + 15 role bootstrap + 57 offline/unit) |
| `ruff check app tests alembic` | `0` | `All checks passed!` |
| `mypy --strict app tests` | `0` | `Success: no issues found in 19 source files` |
| `pip-audit --skip-editable` | `0` | `No known vulnerabilities found` |

Cleanup confirmed: `Disposable cluster stopped: True (pg_ctl exit=0)`, `Disposable cluster deleted: True`, `Manifest deleted: True`.
