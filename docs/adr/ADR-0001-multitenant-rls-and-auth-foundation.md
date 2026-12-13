# ADR-0001: Multi-Tenant Auth & PostgreSQL 18 RLS Foundation

**Status:** Proposed — Rev 6 (Synchronized with `database-design.md`, `acceptance-criteria.md`, and `development-status.md`; pending independent review & Product Owner Gate 2 sign-off)  
**Date:** 2026-12-13

## Context
The Global ERP SaaS requires strong tenant isolation across hundreds to thousands of enterprise tenants while remaining operationally lean during initial modular-monolith delivery on AWS ECS Fargate + PostgreSQL 18.

## Decision
1. **Shared database & shared schema with PostgreSQL 18 RLS** enforced on every tenant-owned table (`ENABLE` + `FORCE ROW LEVEL SECURITY`).
2. **Transaction-local tenant context** via `set_config('app.tenant_id', :tid, true)` (`SET LOCAL`) inside explicit transaction boundaries, with fail-closed `NULLIF(current_setting('app.tenant_id', true), '')::uuid` policies.
3. **Composite tenant foreign keys** `(tenant_id, id)` on all tenant-owned relationships to make cross-tenant FKs physically impossible.
4. **5-Role Separation, Bootstrap Ownership & Trusted `erp_auth` Schema:** Deploy-time DBA/bootstrap superuser creates schema `erp_auth` and assigns `SECURITY DEFINER` function ownership (`erp_auth_definer` / `erp_provision_definer`) so zero runtime, operator, or definer roles hold `CREATE` on schemas. `erp_provisioner` has **zero direct table privileges** (`EXECUTE` on `erp_auth.provision_tenant` only). `erp_app` has `SELECT`-only access on `tenant_memberships`, `roles`, `role_permissions`, `membership_roles`, `user_sessions`, and `auth_audit_logs`, and **zero** access to `refresh_tokens`. Audit writes are split into `write_internal_audit` (no `erp_app` `EXECUTE`), `record_auth_audit` (session-derived `tenant_id` + allowlist + server severity), and `record_preauth_audit` (`tenant_id = NULL` + allowlist).
5. **Global `users` identity + tenant-scoped `tenant_memberships`** so one user can belong to multiple tenants without duplicate credentials.
6. **Asymmetric short-lived JWTs (`EdDSA`, 10–15 min, in-memory only on client) + opaque CSPRNG rotating refresh tokens (`HttpOnly; Secure; SameSite=Lax` cookie, SHA-256 hashed in DB)** with `SELECT ... FOR UPDATE` reuse detection, same-family `replaced_by_id` FK, double-submit CSRF + `Origin`/`Referer` allowlist (including `switch-tenant` when consuming refresh cookie), session `active_tenant_id`/`active_org_id` check against JWT `tid`/`oid`, and `auth_version` instant revocation.
7. **Flat explicit organization permissions** (no automatic parent→child inheritance in M1), **invite-only tenant provisioning** (split `accept_invite_new_user` with normalized email match vs. `accept_invite_existing_user` requiring validated active session, never overwriting existing `password_hash`), **protected root orgs** (`CHECK` + `trg_org_root_immutable`), **`tenant_owner` escalation guards**, and **dedicated `erp_provisioner` role** (no public `/register`).
8. **PostgreSQL 18 installation deferred** until Gates 1–3 are formally approved.

## Alternatives Rejected
- **Database-per-tenant:** High operational/migration/connection-pool cost for early-stage modular monolith (can revisit for regulated enterprise tiers later).
- **Application-only `WHERE tenant_id = ?` filtering:** Single missed predicate leaks cross-tenant data; violates defense-in-depth.
- **HS256 symmetric JWTs:** Shared secret distribution risk across services and weaker key rotation story.
- **Long-lived stateless JWTs:** Cannot immediately revoke compromised sessions or downgraded roles.

## Consequences
- **Positive:** Defense-in-depth isolation, safe PgBouncer transaction pooling, instant role/membership revocation via `auth_version`, clear future migration path to cell/regional sharding.
- **Trade-offs & Custom GUC Trust Limitation:** Custom GUCs (`app.tenant_id`, `app.user_id`, `app.org_id`) are set by `erp_app`; RLS defends against query/logic bugs, **not** against arbitrary SQL injection or RCE inside `erp_app`. Parameterized SQL, Semgrep SAST, strict RBAC, and narrow `TO erp_auth_definer` RLS policies remain mandatory companion controls.

## Rev 6.1 Addendum (001D-B2-R2 — `reset_login_failures` Execution Boundary)
- **Decision:** Explicitly **revoke `EXECUTE` on `erp_auth.reset_login_failures(UUID)` from `erp_app`** (retaining `erp_auth_definer` ownership; `erp_app` now executes **20** of 23 `erp_auth.*` functions).
- **Rationale:** Exposing `reset_login_failures(user_id)` to `erp_app` allowed arbitrary lockout clearing without authentication proof. `erp_auth.create_session` already clears `failed_login_count` and `locked_until` atomically on successful login.
- **Trust Boundary Caveat:** PostgreSQL still does not verify Argon2id inside `create_session`; enforcing that every `create_session` call follows Argon2id verification (with dummy-hash path for unknown users) is a **mandatory `001D-B3` FastAPI integration + static-analysis gate** (not a DB-enforced guarantee in `B2`).
