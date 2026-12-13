# Milestone 1 Security Threat Analysis (STRIDE + OWASP ASVS 5.0)

**Status:** FINAL DRAFT (Rev 5) — Pending Independent Review  
**Baseline:** OWASP ASVS 5.0

---

## 1. Threat Matrix

| ID | STRIDE | Threat Scenario | ASVS Area | Severity | Mitigation |
| :--- | :--- | :--- | :--- | :--- | :--- |
| T-01 | Information Disclosure | **Cross-tenant IDOR** via API path/query/body `tenant_id` or resource UUID | Access Control | Critical | Derive tenant strictly from verified JWT `tid`; enforce PostgreSQL RLS (`ENABLE` + `FORCE`) with composite `(tenant_id, id)` FKs; mismatching `X-Tenant-ID` returns `403`. |
| T-02 | Information Disclosure | **Connection-pool tenant bleed** (stale `app.tenant_id` reused across requests) | Session / Data | Critical | Use `set_config('app.tenant_id', :tid, true)` (`SET LOCAL`, transaction-scoped); fail-closed `NULLIF(..., '')::uuid` policies; explicit rollback on error. |
| T-03 | Elevation of Privilege | **Accidental `BYPASSRLS` or superuser runtime role** disables RLS silently | Configuration | Critical | `erp_app` created with `NOSUPERUSER NOBYPASSRLS`; CI startup self-test asserts `rolsuper = false AND rolbypassrls = false`. |
| T-04 | Spoofing | **Refresh token theft & replay** | Session Mgmt | High | 256-bit CSPRNG opaque token, SHA-256 hash stored, atomic single-use rotation, **reuse revokes entire token family + session** and logs `HIGH` audit event. |
| T-05 | Spoofing | **JWT algorithm confusion / `alg: none` / forged key** | Authentication | Critical | Pin `algorithms=["EdDSA"]`, validate `iss`, `aud`, `exp`, `nbf`, `kid` lookup from explicit JWKS/key dict; never trust header URLs (`jku`/`x5u`). |
| T-06 | Elevation of Privilege | **Privilege escalation via stale JWT after role downgrade or suspension** | Access Control | High | Check active `user_sessions` and `tenant_memberships.auth_version == jwt.ver` on every protected request. |
| T-07 | Elevation of Privilege | **Cross-tenant role assignment or org parent link** | Access Control | Critical | Composite FK `(tenant_id, membership_id)` and `(tenant_id, organization_id)`; trigger enforces `role.tenant_id IS NULL OR role.tenant_id = membership_roles.tenant_id`. |
| T-08 | Spoofing | **Credential stuffing / brute-force login / DoS via huge password** | Authentication | High | Argon2id hashing, password length cap (128 chars), rate limiting + `failed_login_count`/`locked_until` backoff, generic error responses. |
| T-09 | Tampering | **CSRF & misconfigured CORS on cookie-authenticated refresh/logout endpoints** | Session Mgmt | High | `SameSite=Lax`, `HttpOnly`, `Secure` cookie + double-submit `X-CSRF-Token` (`hmac.compare_digest`) + strict `Origin`/`Referer` allowlist (`ALLOWED_ORIGINS`, never `*` with credentials). |
| T-10 | Elevation of Privilege | **`SECURITY DEFINER` search-path hijacking or over-broad exposure** | Configuration | High | Owned by `NOLOGIN NOSUPERUSER NOBYPASSRLS erp_auth_definer` in schema `erp_auth` with explicit narrow RLS policies `TO erp_auth_definer`, pinned `SET search_path = pg_catalog, pg_temp`, schema-qualified references (`public.*`, `erp_auth.*`), `REVOKE ALL FROM PUBLIC`, minimal column returns. |
| T-11 | Repudiation | **Audit log tampering or secret leakage in logs** | Logging | High | `REVOKE UPDATE, DELETE ON auth_audit_logs FROM erp_app` + trigger; structured allowlist `metadata` forbidding passwords/tokens/cookies. |
| T-12 | Information Disclosure | **User/tenant enumeration via timing or error differences** | Authentication | Medium | Constant generic invalid-credentials message; dummy Argon2id verify when email does not exist. Invite-only provisioning eliminates public `register` email enumeration. |
| T-13 | Elevation of Privilege | **Custom GUC spoofing via SQL injection / RCE in `erp_app`** | Data Protection | Critical | Custom GUCs (`app.tenant_id`, `app.user_id`, `app.org_id`) are trusted only within `erp_app`. Mitigated by 100% parameterized SQLAlchemy queries, zero raw SQL interpolation, Semgrep banning `set_config(...)` outside `tenant_context.py`, and least-privilege DB roles. |
| T-14 | Spoofing | **Invite token theft, reuse, or brute force** | Authentication | High | 256-bit CSPRNG invite token, SHA-256 hash stored, 48–72h expiry, `SELECT ... FOR UPDATE` single-use consumption clearing `invite_token_hash`, rate-limited `accept-invite`. |

## 2. Cross-Tenant Isolation & Security Test Matrix

Every test below MUST pass against a **real PostgreSQL 18 instance using `erp_app` (non-superuser, no `BYPASSRLS`)** before Gate 4 passes:

| Test ID | Category | Test Scenario | Expected Result |
| :--- | :--- | :--- | :--- |
| SEC-01 | RLS Fail-Closed | `SELECT`/`INSERT`/`UPDATE`/`DELETE` on every tenant-owned table with `app.tenant_id` unset or `''` | 0 rows returned; writes rejected by `WITH CHECK` |
| SEC-02 | Cross-Tenant Read | Set `app.tenant_id = Tenant A`, query Tenant B's org/membership/role/audit UUIDs directly via SQL | 0 rows returned |
| SEC-03 | Cross-Tenant Write | Set `app.tenant_id = Tenant A`, attempt `INSERT` with `tenant_id = Tenant B` or `UPDATE` Tenant B row | Rejected by RLS `WITH CHECK` / 0 rows affected |
| SEC-04 | Cross-Tenant FK & Role Scope | Attempt `organizations` parent, `membership_roles.organization_id`, or custom `membership_roles.role_id` pointing across tenants; attempt `UPDATE roles SET tenant_id/is_system` | Rejected by composite FK / trigger |
| SEC-05 | Pool Reuse Hygiene | Run Tenant A transaction (commit & rollback paths), reuse same pooled connection with no context set | `current_setting('app.tenant_id', true)` is `NULL`/empty; 0 rows returned |
| SEC-06 | Role Safety Assert | Query `pg_roles` as `erp_app` | `rolsuper = false`, `rolbypassrls = false`, `rolcreatedb = false`, `rolcreaterole = false` |
| SEC-07 | API Tenant Spoofing | Send Tenant A JWT with `X-Tenant-ID: <Tenant B>` or Tenant B resource ID | HTTP `403` or `404` (zero data leaked) |
| SEC-08 | Token Replay | Present rotated refresh token a second time | Entire family & session revoked; subsequent valid-looking token fails `401`; `HIGH` audit event written |
| SEC-09 | Instant Revocation | Downgrade/suspend member (`auth_version++`), reuse previously issued non-expired JWT | Immediate HTTP `401`/`403` |
| SEC-10 | JWT Tampering | `alg: none`, `HS256` with public key, expired `exp`, wrong `aud`/`iss` | Rejected HTTP `401` |
| SEC-11 | Audit Immutability | Attempt `UPDATE`/`DELETE`/`TRUNCATE` on `auth_audit_logs` as `erp_app`; also assert denied `403` writes persist across main-transaction rollback | Permission denied / trigger error; denial audit row persists |
| SEC-12 | Pre-Tenant Audit Safety | Attempt direct `INSERT` into `auth_audit_logs` with `tenant_id IS NULL` outside `erp_auth.record_preauth_audit` | Rejected by RLS / privilege denied |
| SEC-13 | Concurrent Isolation | Run parallel Tenant A and Tenant B API requests sharing small pool (`pool_size=2, max_overflow=0`) | Zero cross-tenant leakage across 100% of responses |
| SEC-14 | CSRF & CORS Enforcement | Call `refresh`, cookie-auth `logout`, and cookie-auth `switch-tenant` with bad/missing `Origin` or `X-CSRF-Token`; send disallowed CORS preflight origin | Rejected HTTP `403`; disallowed origin receives no `Access-Control-Allow-Origin` header |
| SEC-15 | Invite Replay & Expiry | Reuse an accepted or expired invite token on `accept-invite/new-user` or `accept-invite/existing-user` | Rejected HTTP `400`/`401`; zero membership activation |
| SEC-16 | Invite Existing-User Account Takeover | Call `accept-invite/new-user` for an already-registered email, or call `accept-invite/existing-user` as a different authenticated user than `invited_email` | Rejected; existing user's `password_hash` is **never** overwritten |
| SEC-17 | Direct `user_sessions` Write Block | Attempt `INSERT`/`UPDATE`/`DELETE` directly on `user_sessions` as `erp_app` | Permission denied (must use `erp_auth.*` functions) |
| SEC-18 | `erp_auth` Schema Hardening | Attempt `CREATE FUNCTION/TABLE` in `erp_auth` or `public` as `erp_app`; inspect `pg_proc` for `proconfig` (`search_path=pg_catalog, pg_temp`) and schema-qualified bodies | `CREATE` denied; 100% of `erp_auth.*` functions pinned and owned by `erp_auth_definer`/`erp_provisioner` |
| SEC-19 | Same-Family Refresh Replacement | Attempt to set `refresh_tokens.replaced_by_id` to a token row from a different `family_id` | Rejected by composite FK `(family_id, replaced_by_id)` |
| SEC-20 | JWT vs. Session Tenant/Org Mismatch | Present valid signed JWT whose `tid` or `oid` differs from `user_sessions.active_tenant_id`/`active_org_id` | Rejected HTTP `401`/`403` |
| SEC-21 | Concurrent Org Cycle Race | Run two parallel transactions creating `A -> B` and `B -> A` under the same tenant | Advisory lock serializes both; one succeeds, second rejected as cycle |
| SEC-22 | Lockout & Reset Lifecycle | Exceed failed-login threshold via `record_failed_login`; verify login blocked while `locked_until > now()`; verify successful login after expiry calls `reset_login_failures` | Lockout enforced + audited; failures reset to `0` on success |
| SEC-23 | Password-Change Session Revocation | Call `change-password` from Session A while Session B exists; attempt to use Session B access/refresh tokens | Session A stays valid (or re-issued); Session B immediately revoked (`401`) |
| SEC-24 | Direct `tenant_memberships` Write Block | Attempt direct `INSERT`/`UPDATE`/`DELETE` on `tenant_memberships` as `erp_app` | Permission denied (must use `erp_auth.*` membership/invite functions) |
| SEC-25 | Audit Event Forgery Block | Call `erp_auth.write_internal_audit` as `erp_app`; call `erp_auth.record_auth_audit` with disallowed `event_type` (e.g., `auth.refresh_reuse_detected`) or spoofed tenant; call `erp_auth.record_preauth_audit` with non-allowlisted event | `EXECUTE` denied for internal fn; allowlist rejects spoofed events; `tenant_id` derived strictly from session |
| SEC-26 | New-User Invite Email Mismatch | Call `erp_auth.accept_invite_new_user` with a valid token issued for `alice@a.com` but supplying `bob@a.com` | Rejected; invite remains unused |
| SEC-27 | Existing-User Invite Session Check | Call `erp_auth.accept_invite_existing_user` with a revoked, expired, or mismatched-user `session_id` | Rejected; `password_hash` untouched; membership remains `invited` |
| SEC-28 | Root Organization Integrity | As `erp_app`, attempt to `INSERT is_root=true`, `UPDATE is_root=false`, set `parent_org_id` on root, change `tenant_id`, or `DELETE` root org | Rejected by RLS / `CHECK` / `trg_org_root_immutable` |
| SEC-29 | Direct `membership_roles` & `tenant_owner` Escalation | Attempt direct `INSERT`/`DELETE` on `membership_roles` as `erp_app`; have non-owner `tenant_admin` call `assign_membership_role` for `tenant_owner`; attempt removing last active `tenant_owner` | All rejected; `tenant_owner` preserved |
| SEC-30 | `provision_tenant` Privilege Boundary | Attempt to execute `erp_auth.provision_tenant` as `erp_app` or verify `erp_provisioner`/`erp_provision_definer` hold no `CREATE` on `erp_auth`/`public` | Permission denied; zero `CREATE` privileges |
| SEC-31 | Session Creation Active-Membership Guard | Call `erp_auth.create_session` for a `suspended`/`revoked`/`invited` membership, `suspended` tenant, or `inactive`/foreign org | Rejected; no session or refresh token created |
| SEC-32 | Session Creation User Status & Lockout | Call `erp_auth.create_session` for a `disabled` user, a `locked` user (`locked_until > now()`), or unauthenticated/non-existent user ID | Rejected; no session or refresh token created |
| SEC-33 | Cross-User Password-Change Block | Call `change-password` with Session A targeting User B (no `p_user_id` parameter accepted); call with revoked/expired session; submit wrong current password | All rejected; User B's `password_hash` untouched; Session B unaffected |
| SEC-34 | Custom-Role Privilege Escalation | Attempt direct `INSERT`/`UPDATE`/`DELETE` on `roles`/`role_permissions` as `erp_app`; have non-owner call `create_custom_role`/`set_custom_role_permissions` with sensitive permission (`auth:role:manage`, `auth:role:assign`, `auth:membership:manage`, `auth:membership:invite`) or permission actor lacks; attempt editing system role | All rejected; `auth_version` bumped on legitimate edits |
| SEC-35 | Provisioner Least Privilege | Attempt direct `INSERT`/`SELECT` on `tenants`, `organizations`, `tenant_memberships`, `membership_roles`, or `auth_audit_logs` as `erp_provisioner`; force failure midway in `erp_auth.provision_tenant` | Direct table access denied; failed call rolls back atomically with zero partial tenant/org/invite rows |
