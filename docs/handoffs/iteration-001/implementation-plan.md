# Iteration 001 — Implementation Plan

**Branch:** `feat/iter-001-security-foundation`  
**Scope:** Close the 5 unresolved Rev 5 security findings in contracts + implement and verify the pure-Python security foundation slice (zero PG18 required for unit tests; PostgreSQL 18 DB migrations/RLS integration tests honestly deferred until PG18 is installed/approved).

## Planned Tasks (TDD)
1. **Rev 6 DB contract delta** (`docs/specs/m1-auth-rls/database-design.md`):
   - Column-level `SELECT` on `tenant_memberships` excluding `invite_token_hash` & `invite_expires_at` from `erp_app`.
   - Expand sensitive custom-role permissions (`auth:role:create`, `auth:role:manage`, `auth:role:assign`, `auth:membership:invite`, `auth:membership:manage`, `audit:log:read`) requiring tenant-wide `tenant_owner` (`organization_id IS NULL`).
   - Add audit metadata validation contract (`max 4 KB`, `depth <= 2`, zero forbidden secret keys).
2. **Fail-closed Config (`backend/app/core/config.py`)** + `test_config.py`.
3. **Audit Metadata & Event Validation (`backend/app/modules/audit/validation.py`)** + `test_audit_validation.py`.
4. **Identity Crypto & Trust-Boundary Primitives (`backend/app/modules/identity/security.py`)** + `test_identity_security.py`.
5. **Authorization Policy Guard (`backend/app/modules/authorization/policy.py`)** + `test_authorization_policy.py` — pure-Python check for sensitive custom-role permission assignment, flat explicit org-role matching (no parent→child inheritance), and `X-Tenant-ID` vs. JWT `tid` mismatch rejection!
6. **Verification:** `pytest`, `ruff`, `mypy`, `pip-audit`, `semgrep` (where applicable).
7. **Handoff:** All 8 files under `docs/handoffs/iteration-001/`, `docs/handoffs/iteration-001.zip`, and `docs/development-status.md`.

## Out of Scope in Iteration 001
- PostgreSQL 18 installation, Docker, Alembic migrations, and live PG18 RLS integration tests (`SEC-01`–`SEC-35` DB execution).
- FastAPI HTTP endpoints / routers (next iteration once DB strategy is approved).
- Frontend UI screens and any unrelated ERP business modules.
