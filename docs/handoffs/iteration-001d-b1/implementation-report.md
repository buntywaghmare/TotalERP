# Iteration 001D-B1 Implementation Report — Rev 6 Schema, Triggers, Privileges & RLS

**Date:** 2026-12-13  
**Branch:** `feat/iter-001d-b-auth-rls-foundation`  
**Parent Commit:** `b364ae1` (`docs(review): archive ChatGPT review for iteration 001d-a9`)  
**Design Source of Truth:** `docs/specs/m1-auth-rls/database-design.md` (Rev 6)

## 1. Implemented Deliverables
1. **Dependencies pinned (`backend/pyproject.toml`, `backend/uv.lock`):** Added `sqlalchemy==2.1.10` and `alembic==1.20.1`. Added `per-file-ignores = {"alembic/versions/*.py" = ["E501"]}` to preserve readable SQL policies.
2. **Alembic scaffold (`backend/alembic.ini`, `backend/alembic/env.py`, `backend/alembic/script.py.mako`):** Uses `ERP_DATABASE_URL` env var strictly (zero hardcoded credentials).
3. **Migration `backend/alembic/versions/0001_auth_rls_foundation.py`:**
   - **11 approved tables** with PostgreSQL 18 native `pg_catalog.uuidv7()`, composite FKs, `CHECK` constraints, partial unique indexes (`uq_org_single_root`, `uq_memberships_invited_email`, `uq_roles_system_code`, `uq_roles_tenant_code`), and `UNIQUE NULLS NOT DISTINCT` on `membership_roles`.
   - **5 integrity triggers:** `trg_auth_audit_immutable`, `trg_membership_roles_scope`, `trg_roles_immutable_scope`, `trg_org_root_immutable`, and concurrency-safe `trg_org_no_cycle` (`pg_advisory_xact_lock`).
   - **Global seed:** 8 permissions (including all 6 sensitive permission codes) + system roles `tenant_owner` and `org_viewer`.
   - **Exact Rev 6 §2 privilege matrix:** `erp_app` column-level `SELECT` excludes `invite_token_hash`, `invite_expires_at`, and `users.password_hash`; zero access to `refresh_tokens`; `SELECT`-only on `tenant_memberships`, `roles`, `role_permissions`, `membership_roles`, `user_sessions`, `auth_audit_logs`; `erp_provisioner` has zero direct table privileges.
   - **`ENABLE` + `FORCE ROW LEVEL SECURITY` on all 11 tables** + all exact Rev 6 §4 policies.
4. **Live PG18.7 integration test suite (`backend/tests/test_pg_schema_rls.py`):** 8 live database tests verifying RLS enablement/force, seeded system roles/sensitive perms, clean `user_sessions` schema, root org integrity + cycle prevention, cross-tenant role & refresh-family FKs, audit immutability, fail-closed cross-tenant RLS, and column/table privilege matrix.

## 2. Verification Summary
- Fresh venv `uv sync --locked --extra dev` → **EXIT_CODE: 0**
- `alembic upgrade head` (against disposable PG 18.7) → **EXIT_CODE: 0**
- `pytest -v` → **EXIT_CODE: 0** (**95 passed in 6.19s**)
- `ruff check app tests alembic` → **EXIT_CODE: 0** (after wrapping 2 lines in `test_pg_schema_rls.py` + `per-file-ignores` for SQL migration `E501`)
- `mypy --strict app tests` → **EXIT_CODE: 0** (`18 source files`)
- `pip-audit --skip-editable` → **EXIT_CODE: 0**

## 3. Next Increment (001D-B2)
Implement Alembic migration `0002_erp_auth_functions.py` containing all **23 approved `erp_auth.*` `SECURITY DEFINER` functions** (exact Rev 6 §5 contracts) and the live PostgreSQL 18.7 **`SEC-01`–`SEC-35`** integration test suite.
