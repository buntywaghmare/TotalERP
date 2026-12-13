# Iteration 001B — Implementation Report

## 1. Implemented & Tested Python Functionality
- `backend/app/core/config.py` — fail-closed `SecuritySettings`
- `backend/app/modules/audit/validation.py` — diagnostic-only `AUTH_AUDIT_EVENT_SEVERITY`, `PREAUTH_AUDIT_EVENT_SEVERITY`, cycle detection, `NaN`/`Infinity` rejection, JSON error normalization, depth `<= 2`, size `<= 4096` B, forbidden secret-key regex
- `backend/app/modules/identity/security.py` — production-locked `hash_password(password)`, safe `verify_password`, `None`-returning `dummy_verify_password`, CSPRNG opaque tokens + SHA-256 hash, `EdDSA`-pinned JWT encode/decode
- `backend/app/modules/authorization/policy.py` — `SENSITIVE_PERMISSIONS`, `validate_tenant_header`, `check_custom_role_permissions`, `check_tenant_mutation_ownership`, `check_role_assignment_or_invite`

## 2. Specified but Unimplemented SQL Contracts (Rev 6)
- `docs/specs/m1-auth-rls/database-design.md` — 11 tables, 5 roles, privilege matrix, exact RLS policies, triggers, and 23 `erp_auth.*` `SECURITY DEFINER` function contracts. Zero Alembic migrations implemented yet.

## 3. Untested PostgreSQL RLS Behaviour
- **`SEC-01` through `SEC-35` have NOT been executed against PostgreSQL 18** (PG18 / Docker not installed). Do **not** treat them as passed.

## 4. Pending API Integration
- FastAPI HTTP routers, auth middleware, cookie/CSRF transport, and frontend auth UI are pending later iterations.
