# Iteration 001 — Implementation Report

## Modules Implemented (TDD: Red → Green → Clean)
1. `backend/app/core/config.py` — Immutable `SecuritySettings` dataclass enforcing `cookie_secure=True` outside `local`, non-empty non-wildcard `allowed_origins`, non-empty `jwt_issuer`/`jwt_audience`, and `60 <= jwt_access_ttl_seconds <= 900`.
2. `backend/app/modules/audit/validation.py` — `validate_audit_metadata(...)` (container depth `<= 2`, UTF-8 JSON size `<= 4096` bytes, recursive forbidden secret-key regex), `validate_auth_audit_event(...)`, `validate_preauth_audit_event(...)`.
3. `backend/app/modules/identity/security.py` — `validate_password_policy` (12..128 chars), Argon2id `hash_password`/`verify_password`/`dummy_verify_password`, `generate_opaque_token` (256-bit CSPRNG), `hash_opaque_token` (32-byte SHA-256), and `encode_access_token`/`decode_access_token` (`EdDSA` only, required claims enforced).
4. `backend/app/modules/authorization/policy.py` — `SENSITIVE_PERMISSIONS`, `validate_tenant_header`, and `check_custom_role_permissions`.

## Minimal Dependencies Added (`backend/.venv` only)
- `argon2-cffi==25.1.0` (with `argon2-cffi-bindings==26.2.0`)
- `pyjwt==2.15.1` (with `cryptography==51.0.1`)

## Contract Update
- `docs/specs/m1-auth-rls/database-design.md`: tightened `tenant_memberships` column-level `SELECT`, expanded sensitive custom-role permission list, and added audit metadata size/depth/secret-key bounds to `record_auth_audit` / `record_preauth_audit`.

## Not Implemented (Honest Boundary)
- No PostgreSQL 18 migrations, `erp_auth.*` SQL functions, or live DB RLS integration tests (`psql`, `pg_isready`, and `docker` are not installed on this machine).
- No FastAPI routers/HTTP endpoints yet.
