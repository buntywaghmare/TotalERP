# Iteration 001 — Architecture Decisions

- **No silent changes to `ADR-0001`.** All Iteration 001 code strictly follows `ADR-0001` (Rev 5) and `database-design.md`.
- **Minor contract hardening applied (documented in `database-design.md`):**
  1. Excluded `invite_token_hash` and `invite_expires_at` from `erp_app` column-level `SELECT` on `tenant_memberships`.
  2. Expanded `SENSITIVE_PERMISSIONS` to include `auth:role:create` and `audit:log:read` (in addition to `auth:role:manage`, `auth:role:assign`, `auth:membership:invite`, `auth:membership:manage`).
  3. Formalized audit metadata bounds (`<= 4096` bytes, container depth `<= 2`, forbidden secret-key regex).
- **Implementation choice:** Used Python stdlib `dataclasses` for `SecuritySettings` rather than pulling in `pydantic-settings` before FastAPI endpoints exist (Ponytail minimal-dependency rule).
