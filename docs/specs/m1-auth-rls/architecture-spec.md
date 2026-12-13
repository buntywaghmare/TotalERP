# Milestone 1 Specification: Multi-Tenant Authentication & PostgreSQL 18 RLS Foundation

**Status:** FINAL DRAFT (Rev 5) — Pending Independent Review & Product Owner Gates 1–3 Approval  
**Author:** EGM Elephant (`solution-architect`)  
**Scope:** Phase 1 Design Only (no implementation code, no migrations, no PostgreSQL 18 or Python 3.14 installs)

---

## 1. Goals & Problem Statement

Establish the secure, multi-tenant identity, authorization, and database isolation foundation for the Global ERP SaaS modular monolith before any financial, inventory, or operational ERP modules are built.

**Core Objectives:**
1. Enforce fail-closed multi-tenant isolation at **both** the FastAPI application layer and PostgreSQL 18 Row-Level Security (RLS).
2. Establish clear boundaries across **Tenant**, **Organization**, **User**, **Membership**, and **Role/Permission**.
3. Provide standards-aligned authentication (asymmetric short-lived JWT access tokens + opaque rotating refresh tokens) and default-deny RBAC.
4. Guarantee append-only security/authentication auditability mapped to OWASP ASVS 5.0.

## 2. Scope & Non-Scope

### In Scope (M1)
- Domain boundaries for `identity`, `tenancy`, `authorization`, and `audit`.
- Local/credential authentication (**invite-only provisioning** — no public self-service tenant signup!), invite acceptance, login, logout, token refresh with reuse detection, password change, and tenant switch.
- Tenant provisioning via operator/bootstrap command (creates `tenant` + root `organization` + initial `tenant_owner` invite) — never exposed as an unauthenticated public endpoint.
- Organization hierarchy for structural reporting/grouping (single root org created with each tenant; sub-orgs via `parent_org_id`), with **flat explicit RBAC assignments** (no parent→child permission inheritance in M1).
- Memberships connecting global `users` to `tenants` (and optionally scoped to `organizations`).
- Default-deny RBAC with system roles and extensible tenant-custom roles.
- PostgreSQL 18 RLS policies, database role separation (`erp_app`, `erp_migrator`, `erp_provisioner`, `erp_auth_definer`), and transaction-local tenant context management.
- Append-only `auth_audit_logs` table.
- Security threat model, cross-tenant test suite specification, and TDD implementation plan.

### Non-Scope (Explicitly Deferred)
- Public self-service tenant registration (`POST /api/v1/auth/register` is **disabled/removed** in M1).
- Automatic parent→child organization permission inheritance (**flat explicit** assignments only in M1).
- Double-entry General Ledger, Chart of Accounts, Inventory, Procurement, Sales, HR/Payroll modules.
- External SSO / SAML 2.0 / OIDC federation, SCIM provisioning, and MFA/WebAuthn enrollment UI *(schema hooks noted where cheap, full flows deferred to M2+)*.
- Billing, subscription metering, and regional cell sharding.
- Production AWS infrastructure (ECS, RDS, Secrets Manager, SES/SQS) and Terraform.
- Python 3.14 and PostgreSQL 18 installation (deferred pending approval).
- Frontend UI pages (minimal auth API contract only; UI screens belong to a later UI slice).

## 3. Domain Boundaries & Entity Model

| Boundary | Owns | Key Concepts |
| :--- | :--- | :--- |
| **`tenancy`** | Tenant lifecycle & org structure | `Tenant`, `Organization` (legal entity / branch tree under tenant) |
| **`identity`** | Global authentication identity | `User`, password credential hash, `UserSession`, `RefreshToken` |
| **`authorization`** | Access control policy | `Role`, `Permission`, `RolePermission`, `TenantMembership`, `MembershipRole` |
| **`audit`** | Immutable security event stream | `AuthAuditLog` |

**Entity Relationships & Boundaries:**
- **Tenant:** Hard security & billing isolation boundary (`tenant_id`). Every business table in future ERP modules belongs to exactly one `tenant_id`.
- **Organization:** Operational/legal-entity subdivision *inside* a single Tenant (e.g., subsidiary, branch, warehouse group). Supports hierarchy via nullable `parent_org_id` with composite FK `(tenant_id, parent_org_id) -> organizations(tenant_id, id)` preventing cross-tenant parents.
- **User:** Global human/service authentication identity (email normalized lowercase + trimmed, unique globally). Holding global `users` allows one user to belong to multiple tenants without duplicate credentials.
- **TenantMembership:** Links one `User` to one `Tenant` with status (`invited`, `active`, `suspended`, `revoked`). **A user has zero access to a tenant without an `active` membership.**
- **Role & Permission:** Permissions use `<domain>:<resource>:<action>` (e.g., `tenancy:org:create`, `auth:role:assign`, `audit:log:read`). System roles (`tenant_owner`, `tenant_admin`, `org_admin`, `member`, `auditor`) are seeded with `tenant_id IS NULL`; tenant-custom roles set `tenant_id`.
- **MembershipRole:** Assigns a `Role` to a `TenantMembership`, optionally narrowed to a specific `organization_id` (NULL = tenant-wide).

## 4. Authentication Architecture

### 4.1 Credentials
- Password hashing: **Argon2id** (`argon2-cffi`) with OWASP-aligned parameters in production (e.g., `memory_cost=65536 KiB`, `time_cost=3`, `parallelism=2` — tunable for ECS Fargate CPU/RAM). Fast reduced parameters permitted *only* in unit tests via explicit test config.
- Minimum password policy: length >= 12 chars (max 128 chars to avoid DoS hashing), reject breached/common check hook, allow password managers and paste.
- Email normalized with Unicode NFKC + `.strip().lower()`; login error responses are generic (no email/tenant enumeration).

### 4.2 Tokens & Sessions
- **Access Token (JWT):** Short-lived (**10–15 minutes**), signed with **Ed25519 (`EdDSA`)** asymmetric keys (public key verification, key ID `kid` header for rotation). Never accept `alg: none` or symmetric `HS*` fallback.
  - Required claims: `iss`, `aud`, `sub` (user UUID), `sid` (session UUID), `tid` (active tenant UUID), `oid` (optional active org UUID), `jti` (unique token ID), `iat`, `nbf`, `exp`, `ver` (membership/token version integer for instant revocation).
- **Refresh Token (Opaque):** 256-bit CSPRNG token (`secrets.token_urlsafe(32)`), stored **only** as SHA-256 hash in `refresh_tokens`. Lifetime: 7–14 days sliding (max absolute session TTL 30 days).
  - **Rotation & Reuse Detection:** Every refresh executes `SELECT ... FOR UPDATE` on `refresh_tokens` inside `erp_auth.rotate_refresh_token(...)` (preventing concurrent double-refresh races), marks the presented token `rotated_at`, and issues a new token in the same `family_id`. Presenting an already-rotated token triggers **family revocation** (all tokens in `family_id` + linked `user_sessions` revoked immediately) and emits a `HIGH`-severity `auth.refresh_reuse_detected` audit event.
- **Browser Authentication, CORS & CSRF Contract (Locked by PO Decision #1):**
  - **Access JWT storage:** Held **in memory only** in the React SPA (never `localStorage` or `sessionStorage`).
  - **Refresh token cookie:** `HttpOnly; Secure; SameSite=Lax; Path=/api/v1/auth` (in local non-TLS dev only, `Secure=False` behind explicit `ENV=local` guard; production config asserts `Secure=True`).
  - **CSRF protection:** Double-submit CSRF cookie (`csrf_token`, `SameSite=Lax`, `Secure=True`, readable by JS) paired with required `X-CSRF-Token` header (constant-time `hmac.compare_digest` check) **plus** strict `Origin`/`Referer` allowlist verification on every cookie-authenticated state-changing endpoint (`POST /api/v1/auth/refresh`, `POST /api/v1/auth/logout`, and `POST /api/v1/auth/switch-tenant` when consuming the refresh cookie).
  - **CORS:** Explicit origin allowlist configured via environment (`ALLOWED_ORIGINS`); `allow_credentials=True`; **never** wildcard `*` origins or reflected arbitrary `Origin` headers; explicit `allow_headers` (`Authorization`, `Content-Type`, `X-CSRF-Token`, `X-Request-ID`, `X-Tenant-ID`).

### 4.3 Tenant Switching
- `POST /api/v1/auth/switch-tenant` verifies the target `tenant_id` has an `active` membership for `sub` and target tenant status is `active`, calls `erp_auth.switch_session_tenant(...)`, rotates the refresh token, issues a new scoped JWT, and writes an `auth.tenant_switched` audit log via `erp_auth.write_internal_audit(...)`.
- **CSRF requirement:** When `POST /api/v1/auth/switch-tenant` consumes or rotates the refresh cookie, it MUST enforce the same CSRF controls as `refresh`/`logout` (`X-CSRF-Token` double-submit header + strict `Origin`/`Referer` allowlist).
- Client-supplied `X-Tenant-ID` headers are **never trusted** as authority; if accepted for UX validation, they must exactly match the verified JWT `tid` claim or fail `403`.

## 5. Authorization Architecture

- **Default Deny:** Every protected FastAPI endpoint declares required permission(s) via a central `require_permission("domain:resource:action")` dependency.
- **Evaluation Order:**
  1. Verify JWT signature, `alg=EdDSA`, `iss`, `aud`, `exp`, `nbf`.
  2. Verify session is active (`revoked_at IS NULL`, `expires_at > now()`), **`session.active_tenant_id == jwt.tid`**, **`session.active_org_id IS NOT DISTINCT FROM jwt.oid`**, and `membership.auth_version == jwt.ver` (instant revocation on role/membership downgrade, suspension, or tenant switch).
  3. Resolve effective permissions for `(membership_id, active_org_id)` using **flat explicit role assignments** (union of tenant-wide roles where `organization_id IS NULL` + roles explicitly assigned to `active_org_id`; **no** automatic parent→child inheritance in M1 per PO Decision #2).
  4. Require explicit permission match (no implicit wildcard except explicit `tenant_owner` system grant catalog).
  5. Record denied privileged actions via `erp_auth.record_auth_audit(...)` (deriving `tenant_id` strictly from the validated session row and checking event allowlist) in a **separate short transaction** so raising `401`/`403` never rolls back the audit log.
- **Platform Operator Separation:** Future platform/support admins use a separate audience/role realm and **cannot** read tenant rows through `erp_app` without explicit, time-bound, audited break-glass procedures (outside M1).

## 6. API Contract Summary (`/api/v1/auth`, `/api/v1/tenancy`, `/api/v1/audit`)

| Method & Path | Auth Required | Permission | Purpose |
| :--- | :--- | :--- | :--- |
| `POST /api/v1/auth/accept-invite/new-user` | Public (token + rate-limited) | — | Calls `erp_auth.accept_invite_new_user(...)`; enforces normalized `p_email == invited_email`; fails if email already exists; creates user + activates membership |
| `POST /api/v1/auth/accept-invite/existing-user` | Access JWT + active session + token | Authenticated | Calls `erp_auth.accept_invite_existing_user(token_hash, session_id, user_id)`; requires validated active session & matching normalized email; **never** modifies `password_hash` |
| `POST /api/v1/auth/change-password` | Access JWT + active session | Authenticated | Verifies current password via Argon2id in FastAPI; calls `erp_auth.change_password(session_id, new_password_hash, ...)` (**no caller `p_user_id`**) deriving identity from session & revoking all other active sessions |
| `POST /api/v1/auth/login` | Public (rate-limited) | — | FastAPI verifies Argon2id password; calls `record_failed_login` or `create_session` (validating `users.status='active'`, not locked, active tenant/membership/org); returns in-memory access JWT + sets `HttpOnly` refresh & CSRF cookies |
| `POST /api/v1/auth/refresh` | Refresh cookie + CSRF | — | Calls `erp_auth.rotate_refresh_token(...)` (`FOR UPDATE`); detects reuse & logs via internal `erp_auth.write_internal_audit`; returns new access JWT |
| `POST /api/v1/auth/logout` | Access JWT or refresh cookie + CSRF | — | Calls `erp_auth.revoke_session(...)` / `revoke_session_by_refresh(...)`; clears refresh & CSRF cookies |
| `POST /api/v1/auth/switch-tenant` | Access JWT + refresh cookie + CSRF | Active membership | Calls `erp_auth.switch_session_tenant(...)` and rotates tokens (CSRF enforced if refresh cookie consumed) |
| `GET /api/v1/auth/me` | Access JWT | Authenticated | Returns user profile, active tenant/org, membership list, effective permissions |
| `GET /api/v1/tenancy/organizations` | Access JWT | `tenancy:org:read` | Lists organizations inside active tenant (RLS-enforced) |
| `POST /api/v1/tenancy/organizations` | Access JWT | `tenancy:org:create` | Creates non-root sub-organization (`is_root = false`) inside active tenant |
| `POST /api/v1/tenancy/memberships/invite` | Access JWT | `auth:membership:invite` | Calls `erp_auth.create_invitation(...)` (protects `tenant_owner` assignment) |
| `DELETE /api/v1/tenancy/memberships/invite/{id}` | Access JWT | `auth:membership:manage` | Calls `erp_auth.revoke_invitation(...)` |
| `PATCH /api/v1/tenancy/memberships/{id}` | Access JWT | `auth:membership:manage` | Calls `erp_auth.update_membership_status(...)` (blocks last-owner removal; increments `auth_version` & revokes sessions) |
| `POST /api/v1/tenancy/memberships/{id}/roles` | Access JWT | `auth:role:assign` | Calls `erp_auth.assign_membership_role(...)` (only `tenant_owner` may assign `tenant_owner`) |
| `DELETE /api/v1/tenancy/memberships/{id}/roles/{role_assignment_id}` | Access JWT | `auth:role:assign` | Calls `erp_auth.revoke_membership_role(...)` (blocks removing last active `tenant_owner`) |
| `POST /api/v1/tenancy/roles` | Access JWT | `auth:role:create` | Calls `erp_auth.create_custom_role(...)` (subset/sensitive-perm `tenant_owner` guard) |
| `PUT /api/v1/tenancy/roles/{id}/permissions` | Access JWT | `auth:role:manage` | Calls `erp_auth.set_custom_role_permissions(...)` (subset/sensitive-perm guard; increments `auth_version`) |
| `GET /api/v1/audit/auth-events` | Access JWT | `audit:log:read` | Paginated read-only view of active tenant's auth audit events |

*Note: `POST /api/v1/auth/register` is **not exposed** in M1 (invite-only provisioning per PO Decision #3). Initial tenant + `tenant_owner` invite is created via privileged operator/bootstrap CLI only.*

## 7. PostgreSQL 18 RLS & Tenant Context Management

- **DB Role Separation (5 Roles):**
  - `erp_migrator`: Owns schema `erp_auth` and tables in `public`; runs Alembic DDL and seeds system roles/permissions via explicit `*_migrator_seed` policies under `FORCE RLS`.
  - `erp_provisioner`: Operator/CLI-only role with **zero direct table grants** — only `EXECUTE` on `erp_auth.provision_tenant(...)`.
  - `erp_provision_definer`: `NOLOGIN`, `NOSUPERUSER`, `NOBYPASSRLS` owner of `erp_auth.provision_tenant(...)` (sole atomic provisioning interface creating 1 tenant + 1 root org + initial `tenant_owner` invite + audit event).
  - `erp_auth_definer`: `NOLOGIN`, `NOSUPERUSER`, `NOBYPASSRLS` owner of `erp_auth.*` `SECURITY DEFINER` functions (`SET search_path = pg_catalog, pg_temp`, all objects schema-qualified, explicit table/column privileges + narrow RLS policies `TO erp_auth_definer`).
  - `erp_app`: Runtime API/worker role. **NO `SUPERUSER`, NO `BYPASSRLS`, NO `CREATEDB`, NO `CREATEROLE`, NO DDL, NO `CREATE` on schemas**. Zero direct writes to `tenant_memberships`, `roles`, `role_permissions`, `membership_roles`, `user_sessions`, `refresh_tokens`, or `auth_audit_logs`.
- **Transaction-Local Context Binding:**
  - Every tenant-scoped request opens a DB transaction and executes **before any query**:
    ```sql
    SELECT
      set_config('app.tenant_id', :tenant_id, true),
      set_config('app.user_id',   :user_id,   true),
      set_config('app.org_id',    :org_id,    true);
    ```
  - Third argument `true` = `SET LOCAL` (automatically cleared at `COMMIT` or `ROLLBACK`, preventing connection-pool bleed across tenants).
  - SQLAlchemy session dependency forbids executing tenant queries outside the context helper; additionally, PgBouncer transaction-pooling compatibility is preserved because `SET LOCAL` is transaction-scoped.
- **Fail-Closed Policy Expression:**
  ```sql
  tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
  ```
  If `app.tenant_id` is unset or `''`, `NULLIF` returns `NULL`, comparison evaluates to `NULL` (falsy) — **0 rows returned on SELECT, rejected on INSERT/UPDATE/DELETE**.

## 8. Custom GUC Trust Limitation (Explicit Security Boundary)

PostgreSQL RLS using custom session GUCs (`app.tenant_id`, `app.user_id`, `app.org_id`) is **not** a sandbox against arbitrary SQL execution inside `erp_app`. If an attacker achieves SQL injection or remote code execution with `erp_app` credentials, they can execute `SELECT set_config('app.tenant_id', '<victim-tenant>', true)` and read/write that tenant's rows.

**Therefore, RLS is strictly a defense-in-depth guardrail against application logic bugs (e.g., forgotten `WHERE tenant_id = ...`), and MUST be paired with:**
- 100% parameterized SQL (SQLAlchemy ORM / bound parameters — zero string interpolation).
- Strict request validation, centralized tenant-context middleware, and default-deny RBAC.
- Semgrep SAST + code review checks banning unparameterized SQL and raw `set_config(...)` outside `tenant_context.py`.
- Minimal `erp_app` privileges (`NOSUPERUSER`, `NOBYPASSRLS`, no DDL, no direct `refresh_tokens` access, no `password_hash` SELECT).

## 9. Confirmed Product Owner Decisions (Locked 2026-12-13)

1. **Refresh token transport:** `HttpOnly`, `Secure`, `SameSite=Lax` cookie with CSRF protection (double-submit `X-CSRF-Token` + `Origin`/`Referer` allowlist).
2. **Organization permissions:** Flat explicit role assignments only; no automatic parent→child inheritance in M1.
3. **Tenant registration:** Invite-only provisioning (no public `POST /api/v1/auth/register`).
4. **PostgreSQL 18 installation:** Deferred until Gates 1, 2, and 3 are approved.
