# Milestone 1 Final Design Review Report — Rev 5

**Date:** 2026-12-13  
**Revision:** Rev 5 (Final Security Contracts — Pending Independent Review & Product Owner Approval of Gates 1–3)  
**Scope:** Multi-tenant Authentication & PostgreSQL 18 RLS Foundation  
**Safety Guarantee:** **No application code, no Alembic migrations, no PostgreSQL 18 installation, no AWS provisioning, no production changes, and no deployment.**

---

## 1. Rev 5 Finding-by-Finding Resolution Matrix (5/5 Resolved)

| # | Finding | Exact Correction & Document Reference | Negative Security Test | Acceptance Criterion |
| :--- | :--- | :--- | :--- | :--- |
| 1 | **Session creation authentication** | Defined exact trust boundary: FastAPI completes constant-time Argon2id password verification before calling `erp_auth.create_session(...)`. Inside SQL, `create_session` independently validates `users.status = 'active'`, `locked_until IS NULL OR locked_until <= now()`, `tenants.status = 'active'`, `tenant_memberships.status = 'active'`, and active same-tenant `p_org_id`. Documented that Argon2id stays in FastAPI compute (enforced by review + Semgrep + tests). (`database-design.md` §5, `architecture-spec.md` §6) | `SEC-31`, `SEC-32` (`disabled`, `locked`, unauthenticated user, suspended/invited membership) | `AC-07`, `AC-16` |
| 2 | **Password-change authorization** | Removed caller-supplied `p_user_id` parameter completely. Signature is now `erp_auth.change_password(p_session_id uuid, p_new_password_hash text, p_request_id text, p_ip inet)`. SQL validates active, unrevoked, unexpired `user_sessions` row, **derives `v_user_id` strictly from session**, checks `users.status = 'active'`, updates hash, and revokes all other active sessions (`id <> p_session_id`). FastAPI verifies current password before calling. (`database-design.md` §5, `architecture-spec.md` §6) | `SEC-23`, `SEC-33` (cross-user password change blocked, revoked/expired session rejected, wrong current password rejected) | `AC-01`, `AC-16` |
| 3 | **Custom-role privilege escalation** | Revoked direct `INSERT`/`UPDATE`/`DELETE` on `roles` and `role_permissions` from `erp_app` (`SELECT` only). Added explicit permissions `auth:role:create` / `auth:role:manage` and `SECURITY DEFINER` functions `erp_auth.create_custom_role(...)` and `erp_auth.set_custom_role_permissions(...)`. Enforced subset rule (cannot grant permissions actor lacks), sensitive-permission `tenant_owner` guard (`auth:role:manage`, `auth:role:assign`, `auth:membership:manage`, `auth:membership:invite`), system-role immutability, and `auth_version` bump on role edits. (`database-design.md` §2, §4 `#6–7`, §5; `architecture-spec.md` §6) | `SEC-34` (direct DML denied, non-owner sensitive-perm escalation denied, missing-perm grant denied, system role edit denied) | `AC-08`, `AC-12`, `AC-16` |
| 4 | **Provisioner least privilege** | Introduced 5th role `erp_provision_definer` (`NOLOGIN`, `NOSUPERUSER`, `NOBYPASSRLS`) owning `erp_auth.provision_tenant(...)`. Stripped **`erp_provisioner`** of **all** direct table grants (`NONE` on all 11 tables) — `erp_auth.provision_tenant(...)` is now the **sole** provisioning interface, guaranteeing atomic tenant + single root org + `tenant_owner` invite + role + audit event creation. (`database-design.md` §1.2, §2, §4, §5; `architecture-spec.md` §7; `ADR-0001`) | `SEC-35` (direct table `INSERT`/`SELECT` denied for `erp_provisioner`; mid-call failure rolls back atomically) | `AC-12`, `AC-16` |
| 5 | **Complete security function contracts** | Replaced brief catalog with complete **`erp_auth.*` Security Function Contract Reference** covering exact SQL signatures, return types, owners, `EXECUTE` grants/revocations, preconditions, identity checks, locks, postconditions, audit events/allowlists, and failure behaviour for **all 23** security-critical functions. (`database-design.md` §5) | `SEC-01`–`SEC-35` | `AC-16` |

---

## 2. Preserved Prior Decisions & Guarantees (Rev 1–4)

- Refresh token cookie: `HttpOnly; Secure; SameSite=Lax` + double-submit `X-CSRF-Token` + `Origin`/`Referer` allowlist + strict CORS (access JWT in memory only).
- Organization permissions: Flat explicit role assignments only (no automatic parent→child inheritance).
- Tenant registration: Invite-only provisioning (split `accept_invite_new_user` / `accept_invite_existing_user`).
- Custom GUC trust limitation documented explicitly across specs and `ADR-0001`.
- Deploy-time superuser bootstrap owns schema `erp_auth` & `SECURITY DEFINER` ownership reassignment; zero `CREATE` for `PUBLIC`, `erp_app`, `erp_provisioner`, `erp_provision_definer`, or `erp_auth_definer`.
- PostgreSQL 18 and Python 3.14 installations remain deferred until separate approval.

---

## 3. Complete Security Test Suite Summary (`SEC-01`–`SEC-35`)

- `SEC-01`–`SEC-15`: RLS fail-closed, cross-tenant read/write/FK, pool reuse, role safety, tenant spoofing, refresh replay, `auth_version` revocation, JWT tampering, audit immutability, pre-tenant audit, concurrent pool isolation (`pool_size=2, max_overflow=0`), CSRF/CORS, invite replay/expiry.
- `SEC-16`–`SEC-23`: Existing-user invite takeover, `user_sessions` read-only, `erp_auth` schema hardening, same-family `replaced_by_id` FK, JWT vs. session `tid`/`oid`, concurrent org cycle race, lockout/reset lifecycle, password-change session revocation.
- `SEC-24`–`SEC-31`: `tenant_memberships` read-only, audit forgery block, new-user invite email match, existing-user invite active session, root org integrity, `membership_roles` read-only & `tenant_owner` guard, `provision_tenant` privilege boundary, `create_session` active-membership guard.
- **`SEC-32`–`SEC-35` (New in Rev 5):** `create_session` disabled/locked/unauthenticated user, cross-user password-change block, custom-role privilege escalation, and `erp_provisioner` zero-direct-table least privilege & atomic rollback.

---

## 4. Deliverables Included in `m1-auth-rls-rev5.zip`

1. `architecture-spec.md`
2. `database-design.md`
3. `ADR-0001-multitenant-rls-and-auth-foundation.md`
4. `security-threat-analysis.md`
5. `acceptance-criteria.md`
6. `implementation-plan.md`
7. `final-design-review-report.md` (this file)

---

## 5. Approval Gate Status

Stopped for **independent architecture review** and **Product Owner approval** of **Gates 1, 2, and 3**. PostgreSQL 18 installation remains deferred.
