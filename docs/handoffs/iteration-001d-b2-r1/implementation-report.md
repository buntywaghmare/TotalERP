# Iteration 001D-B2-R1 — Implementation & Security Correction Report

- **Branch:** `feat/iter-001d-b2-r1-org-scope-authz`
- **Base Commit:** `9a92c1e` (archived B2 review)
- **Scope:** Close all actionable findings from the independent ChatGPT review of `001D-B2`.
- **Safety:** Shared local dev DB `global_erp_dev` (`5432`) untouched. No AWS, Docker, Python 3.14, or production actions.

## Finding-to-Resolution Matrix

| Finding | Severity | Resolution | Verification |
|---|---|---|---|
| **A — Org-scoped permissions treated as tenant-wide** | High | Enforced session-derived `active_org_id` + `mr.organization_id` scope across all 7 RBAC functions (`create_custom_role`, `set_custom_role_permissions`, `update_membership_status` require `mr.organization_id IS NULL`; `create_invitation`, `assign_membership_role`, `revoke_invitation`, `revoke_membership_role` enforce `mr.organization_id IS NULL` OR exact match to `target_org_id` AND `session.active_org_id`). | `test_org_scoped_permissions_cannot_act_tenant_wide_or_cross_org` PASSED |
| **B — Role assignment / invite missing complete permission subset check** | High | Added set-based SQL subset checks to both `create_invitation` and `assign_membership_role` verifying the actor holds **every** permission on the target role within the authorized scope, while preserving the `tenant_owner` exception for sensitive permissions. | `test_role_assignment_and_invite_enforce_complete_permission_subset` PASSED |
| **C — `reset_login_failures(UUID)` callable by `erp_app`** | Medium | Revoked `EXECUTE` on `erp_auth.reset_login_failures(UUID)` from `erp_app` (internal-only to `erp_auth_definer`). `erp_app` executable count is now **20** (3 internal/provisioner-only: `write_internal_audit`, `reset_login_failures`, `provision_tenant`). Lockout reset occurs atomically only inside `erp_auth.create_session` after credential verification. | Catalog audit + `InsufficientPrivilege` check in `test_lockout_create_session_and_refresh_reuse_detection` PASSED |
| **D & E — Concurrency tests** | Medium | Added real two-connection overlapping transaction tests (`ThreadPoolExecutor(max_workers=2)` + `threading.Barrier(2)`): concurrent mutual `tenant_owner` revocations (exact remaining active owner count == `1`) and simultaneous `rotate_refresh_token` replay (`[False, True]`, session revoked with `refresh_reuse_detected`). | `test_concurrent_last_owner_and_refresh_replay` PASSED |
| **F — Unicode / NFKC email normalization** | Low | Added live PG 18.7 test covering fullwidth `Ａ` (`U+FF21`), decomposed `e\u0301`, uppercase, and leading/trailing whitespace against `invited_email` and `accept_invite_new_user`. | `test_invite_email_unicode_nfkc_normalization` PASSED |
| **Handoff reproducibility** | Process | `source-package.zip` now includes the **entire** `backend/app/`, `backend/tests/`, `backend/alembic/`, `backend/alembic.ini`, `backend/scripts/bootstrap_db.sql`, `backend/pyproject.toml`, `backend/uv.lock`, `database-design.md`, `acceptance-criteria.md`, and `ADR-0001`. | Verified in `git-traceability.md` |

## Verification Results (Fresh Temp Venv + Disposable PG 18.7)

Verbatim log: `docs/handoffs/iteration-001d-b2-r1/verification-output.txt`

| Command | Exit Code | Result |
|---|---|---|
| `uv sync --locked --extra dev` | `0` | 53 packages installed into fresh temp venv |
| `alembic upgrade head` | `0` | Applied `0001_auth_rls_foundation` + `0002_erp_auth_functions` |
| `alembic downgrade 0001_auth_rls_foundation` | `0` | Dropped all 23 functions cleanly |
| `alembic upgrade head` (re-apply) | `0` | Re-applied `0002_erp_auth_functions` cleanly |
| `pytest -v` | `0` | **115 passed** (12 B2/B2-R1 function tests + 31 schema/RLS + 15 role bootstrap + 57 offline/unit) |
| `ruff check app tests alembic` | `0` | `All checks passed!` |
| `mypy --strict app tests` | `0` | `Success: no issues found in 19 source files` |
| `pip-audit --skip-editable` | `0` | `No known vulnerabilities found` |

Cleanup confirmed: `Disposable cluster stopped: True (pg_ctl exit=0)`, `Disposable cluster deleted: True`, `Manifest deleted: True`.
