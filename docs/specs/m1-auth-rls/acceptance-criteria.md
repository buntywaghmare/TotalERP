# Milestone 1 Acceptance Criteria

**Status:** FINAL DRAFT (Rev 6 — Updated in Iteration 001B; pending independent review & Gate 1–3 approval)

## 1. Identity & Authentication
- **AC-01 (Password Security, Invite-Only & Password Change):** Public `/register` does not exist. Invite acceptance uses separate `new-user` (enforcing normalized email == `invited_email`) and `existing-user` (requiring validated active session + email match; `password_hash` never overwritten) flows. Passwords `<12` or `>128` chars fail `422`. Changing password verifies current password, derives identity strictly from validated `session_id` (no caller `p_user_id`), and revokes all other active sessions (`SEC-23`, `SEC-26`, `SEC-27`, `SEC-33`).
- **AC-02 (Generic Auth Errors):** Given a wrong password or unknown email at login, API returns identical `401` payload and executes a dummy hash check for unknown email.
- **AC-03 (Token, Cookie, CSRF & CORS Format):** Access JWT uses `EdDSA` (`<=15 min`, in-memory only) with `iss`, `aud`, `sub`, `sid`, `tid`, `oid`, `jti`, `iat`, `nbf`, `exp`, `ver`. Refresh token uses `HttpOnly; Secure; SameSite=Lax; Path=/api/v1/auth` cookie (SHA-256 hashed in DB). Cookie-authenticated `refresh`, `logout`, and `switch-tenant` (when consuming the refresh cookie) enforce `X-CSRF-Token` + `Origin`/`Referer` allowlist; CORS never uses `*` with credentials.
- **AC-04 (Refresh Rotation & Reuse):** Rotating a refresh token invalidates the prior token atomically. Reusing an already-rotated token revokes the entire token family and linked session and writes an `auth.refresh_reuse_detected` (`HIGH`) audit event.
- **AC-05 (Logout):** Calling logout revokes the session and refresh family; subsequent access/refresh calls fail `401`.
- **AC-06 (Lockout / Rate Limit):** Repeated failed logins trigger temporary lockout/backoff and emit audit events.

## 2. Tenancy, Organizations, Memberships & RBAC
- **AC-07 (Tenant Isolation on Switch):** `POST /api/v1/auth/switch-tenant` succeeds only when the target tenant is `active` and the user has an `active` membership; otherwise returns `403`.
- **AC-08 (Default-Deny Flat RBAC & Sensitive Role Protection):** Any endpoint lacking explicit permission for `(membership_id, active_org_id)` (no parent→child inheritance) returns `403`. Custom roles (`auth:role:create`/`auth:role:manage`), role assignments (`assign_membership_role`), and invitations (`create_invitation`) inspect **actual target role permissions** (not just role ID/code), disallow granting permissions the actor lacks, and require tenant-wide `tenant_owner` for sensitive permissions (`SEC-34`).
- **AC-09 (Instant Revocation & Cross-Tenant Mutation Ownership):** Suspending a membership or changing roles increments `auth_version`, immediately invalidating prior access JWTs. `revoke_invitation`, `update_membership_status`, `assign_membership_role`, and `revoke_membership_role` explicitly enforce `target.tenant_id = session.active_tenant_id`, role scope, org tenant/active status, and actor authorization inside the active session tenant.
- **AC-10 (Root & Org Hierarchy Integrity):** Root organizations cannot be inserted by `erp_app`, demoted, deleted, re-parented, or moved across tenants (`SEC-28`). Sub-organizations cannot reference cross-tenant parents or create cycles (`SEC-21`).

## 3. PostgreSQL 18 RLS & Database Safety
- **AC-11 (Fail-Closed RLS):** Every tenant-owned table has `ENABLE` + `FORCE ROW LEVEL SECURITY` and returns 0 rows / rejects writes when `app.tenant_id` is unset or `''`.
- **AC-12 (Role Separation & Provisioner Least Privilege):** Runtime `erp_app` is `NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE` with zero DDL and `SELECT`-only on `tenant_memberships`, `roles`, `role_permissions`, `membership_roles`, `user_sessions`, `auth_audit_logs`. `erp_provisioner` has zero direct table privileges (`EXECUTE` on `erp_auth.provision_tenant` only) (`SEC-06`, `SEC-30`, `SEC-35`).
- **AC-13 (Pool Hygiene):** Returning a connection after commit or rollback leaves zero stale `app.tenant_id` state on the connection.
- **AC-14 (Immutable & Unforgeable Audit Log):** `erp_app` has `SELECT`-only access on `auth_audit_logs` and zero `EXECUTE` on `erp_auth.write_internal_audit`. Successful org/auth mutations write audit rows internally in the **same transaction** as the mutation. App-callable `record_auth_audit` accepts strictly diagnostic events (`auth.access_denied` only; session-derived `tenant_id`, server-derived `severity`); `record_preauth_audit` accepts allowlisted pre-auth events (`tenant_id = NULL`). Metadata rejects forbidden secret keys, `NaN`/`Infinity`, cyclic refs, depth `> 2`, and size `> 4 KB` (`SEC-11`, `SEC-12`, `SEC-25`).
- **AC-15 (Composite Foreign Keys):** Database physically rejects cross-tenant FK references on all tenant-owned relationships.

## 4. Non-Functional & Verification Criteria
- **AC-16 (Automated Gates):** `pytest` (incl. real PG18 RLS tests `SEC-01`–`SEC-35` **once PostgreSQL 18 is installed — currently NOT executed**), `ruff`, `mypy --strict`, `pip-audit`, `semgrep`, and `trivy fs` all pass with zero unresolved `Critical`/`High` findings.
- **AC-17 (Resource Efficiency):** Local test runs remain lightweight for the 16 GB RAM / i3-5005U workstation (targeted sequential pytest runs; no idle Docker services left running after verification).
