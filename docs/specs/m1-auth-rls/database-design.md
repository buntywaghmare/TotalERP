# Milestone 1 Database Design (PostgreSQL 18 + RLS) — Rev 6

**Status:** FINAL DRAFT (Rev 6 — Updated in Iteration 001B; **SQL contracts specified, not yet implemented or executed against PostgreSQL 18**)  
**Target Engine:** PostgreSQL 18 (native `uuidv7()`; installation deferred until Gate 1–3 approval)  
**ORM / Migrations:** SQLAlchemy 2.x (`AsyncSession` runtime) + Alembic (sync URL)

---

## 1. Schemas, Bootstrap Ownership & 5-Role Separation

### 1.1 Schema & Function Ownership Bootstrap
In PostgreSQL, `ALTER FUNCTION ... OWNER TO <role>` executed by a non-superuser requires membership in `<role>` and `CREATE` privilege on the schema for `<role>`. To keep all runtime, operator, and definer roles **permanently free of `CREATE` privileges**:
- A **deploy-time DBA/bootstrap superuser** (never the runtime API) runs `backend/scripts/bootstrap_db.sql` once per environment to create:
  - Roles: `erp_migrator`, `erp_provisioner`, `erp_provision_definer`, `erp_auth_definer`, `erp_app`.
  - Schema `erp_auth` owned by `erp_migrator` (`REVOKE ALL ON SCHEMA erp_auth FROM PUBLIC; GRANT USAGE ON SCHEMA erp_auth TO erp_app, erp_auth_definer, erp_provisioner, erp_provision_definer;`).
  - `REVOKE CREATE ON SCHEMA public FROM PUBLIC;`
- During migrations defining/updating `erp_auth.*` `SECURITY DEFINER` functions, the **deploy-time bootstrap superuser** (never `erp_migrator` directly as a non-superuser) executes `CREATE OR REPLACE FUNCTION erp_auth.<fn>(...)` followed by `ALTER FUNCTION erp_auth.<fn>(...) OWNER TO erp_auth_definer;` (or `OWNER TO erp_provision_definer;` for `erp_auth.provision_tenant`).
- **Post-bootstrap invariant:** Neither `PUBLIC`, `erp_app`, `erp_auth_definer`, `erp_provisioner`, nor `erp_provision_definer` holds `CREATE` on `erp_auth` or `public`.

### 1.2 Role Matrix (5 Distinct Roles)
| Role | Login | Purpose | Key Attributes |
| :--- | :--- | :--- | :--- |
| `erp_migrator` | Deploy-time only | Alembic schema DDL & global system-role/permission seeding | `NOSUPERUSER`, `NOBYPASSRLS`, `NOCREATEDB`, `NOCREATEROLE` in prod |
| `erp_provisioner` | Operator/CLI only | **Sole interface:** `EXECUTE` on `erp_auth.provision_tenant(...)` (**zero direct table grants**) | `NOSUPERUSER`, `NOBYPASSRLS`, `NOCREATEDB`, `NOCREATEROLE`; **never** used by runtime API |
| `erp_provision_definer` | `NOLOGIN` | Owner of `erp_auth.provision_tenant(...)` | `NOLOGIN`, `NOSUPERUSER`, `NOBYPASSRLS`; narrow `INSERT`/`SELECT` grants + RLS policies only for atomic tenant provisioning |
| `erp_auth_definer` | `NOLOGIN` | Owner of `erp_auth.*` auth, membership, role, session & audit `SECURITY DEFINER` functions | `NOLOGIN`, `NOSUPERUSER`, `NOBYPASSRLS`; narrow table/column grants + explicit RLS policies |
| `erp_app` | Runtime API/worker | FastAPI request & worker execution | `LOGIN`, `NOSUPERUSER`, `NOBYPASSRLS`, `NOCREATEDB`, `NOCREATEROLE`; zero DDL; zero direct writes to `tenant_memberships`, `roles`, `role_permissions`, `membership_roles`, `user_sessions`, `refresh_tokens`, `auth_audit_logs` |

---

## 2. Explicit Table & Column Privilege Matrix

| Table (`public.*`) | `erp_app` | `erp_auth_definer` | `erp_provision_definer` | `erp_provisioner` |
| :--- | :--- | :--- | :--- | :--- |
| `tenants` | `SELECT` | `SELECT` (`id`, `slug`, `status`) | `INSERT`, `SELECT` | **NONE** |
| `organizations` | `SELECT`, `INSERT` (`is_root = false`), `UPDATE` (`name`, `code`, `parent_org_id`, `status`, `updated_at`) | `SELECT` (`id`, `tenant_id`, `status`) | `INSERT` (`is_root = true` only), `SELECT` | **NONE** |
| `users` | `SELECT` (`id`, `email`, `full_name`, `is_email_verified`, `status`, `created_at`, `updated_at`) | `SELECT` (all auth cols), `INSERT`, `UPDATE` (`password_hash`, `failed_login_count`, `locked_until`, `status`, `updated_at`) | **NONE** | **NONE** |
| `tenant_memberships` | **`SELECT` (`id`, `tenant_id`, `user_id`, `invited_email`, `status`, `auth_version`, `invited_by_user_id`, `created_at`, `updated_at`)** — **NO `invite_token_hash` / `invite_expires_at`** *(mutations via `erp_auth.*`)* | `SELECT`, `INSERT`, `UPDATE` (`user_id`, `status`, `invite_token_hash`, `invite_expires_at`, `auth_version`, `updated_at`) | `INSERT` (initial `tenant_owner` invite), `SELECT` | **NONE** |
| `permissions` | `SELECT` | `SELECT` | `SELECT` | **NONE** |
| `roles` | **`SELECT` only** *(custom role mutations via `erp_auth.*`)* | `SELECT`, `INSERT`, `UPDATE`, `DELETE` (`is_system = false` only) | `SELECT` (`is_system = true` only) | **NONE** |
| `role_permissions` | **`SELECT` only** *(custom role perms via `erp_auth.*`)* | `SELECT`, `INSERT`, `DELETE` (custom roles only) | **NONE** | **NONE** |
| `membership_roles` | **`SELECT` only** *(via `erp_auth.*`)* | `SELECT`, `INSERT`, `DELETE` | `INSERT` (initial `tenant_owner` role) | **NONE** |
| `user_sessions` | **`SELECT` only** *(via `erp_auth.*`)* | `SELECT`, `INSERT`, `UPDATE` (`active_tenant_id`, `active_org_id`, `last_seen_at`, `revoked_at`, `revoked_reason`) | **NONE** | **NONE** |
| `refresh_tokens` | **NONE** (`REVOKE ALL`) | `SELECT`, `INSERT`, `UPDATE` (`rotated_at`, `replaced_by_id`, `revoked_at`) | **NONE** | **NONE** |
| `auth_audit_logs` | **`SELECT` only** *(via split `erp_auth.*` audit fns)* | `INSERT` only | `INSERT` (`tenant_id IS NOT NULL`) | **NONE** |

---

## 3. Schema Tables (`public.*`)

### 3.1 `tenants`
- `id UUID PK DEFAULT uuidv7()`, `slug TEXT NOT NULL UNIQUE` (`^[a-z0-9][a-z0-9-]{2,62}$`), `name TEXT NOT NULL`, `status TEXT NOT NULL CHECK (status IN ('active','suspended','closed')) DEFAULT 'active'`, `created_at`, `updated_at`.

### 3.2 `organizations` *(Root org protected by constraints + trigger)*
- `id UUID PK DEFAULT uuidv7()`, `tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE RESTRICT`, `parent_org_id UUID NULL`, `code TEXT NOT NULL`, `name TEXT NOT NULL`, `is_root BOOLEAN NOT NULL DEFAULT false`, `status TEXT NOT NULL CHECK (status IN ('active','inactive')) DEFAULT 'active'`, `created_at`, `updated_at`.
- Constraints:
  - `UNIQUE (tenant_id, id)`, `UNIQUE (tenant_id, code)`
  - Composite FK `(tenant_id, parent_org_id) REFERENCES public.organizations(tenant_id, id) ON DELETE RESTRICT`
  - `CHECK (parent_org_id IS NULL OR parent_org_id <> id)`
  - `CHECK (NOT is_root OR parent_org_id IS NULL)` *(root can never have a parent)*
  - `CREATE UNIQUE INDEX uq_org_single_root ON public.organizations (tenant_id) WHERE is_root = true;`

### 3.3 `users` *(Global identity)*
- `id UUID PK DEFAULT uuidv7()`, `email TEXT NOT NULL UNIQUE CHECK (email = lower(btrim(normalize(email, NFKC))))`, `password_hash TEXT NOT NULL`, `full_name TEXT NOT NULL`, `is_email_verified BOOLEAN NOT NULL DEFAULT false`, `status TEXT NOT NULL CHECK (status IN ('active','locked','disabled')) DEFAULT 'active'`, `failed_login_count INTEGER NOT NULL DEFAULT 0`, `locked_until TIMESTAMPTZ NULL`, `created_at`, `updated_at`.

### 3.4 `tenant_memberships` *(Exclusive owner of invitation lifecycle)*
- `id UUID PK DEFAULT uuidv7()`, `tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE RESTRICT`.
- `user_id UUID NULL REFERENCES public.users(id) ON DELETE RESTRICT` *(nullable only while `status = 'invited'`)*.
- `invited_email TEXT NULL CHECK (invited_email IS NULL OR invited_email = lower(btrim(normalize(invited_email, NFKC))))`.
- `invite_token_hash BYTEA NULL UNIQUE`, `invite_expires_at TIMESTAMPTZ NULL`.
- `status TEXT NOT NULL CHECK (status IN ('invited','active','suspended','revoked'))`.
- `auth_version INTEGER NOT NULL DEFAULT 1`, `invited_by_user_id UUID NULL REFERENCES public.users(id) ON DELETE RESTRICT`, `created_at`, `updated_at`.
- Constraints:
  - `CHECK (status IN ('invited','revoked') OR user_id IS NOT NULL)` *(allows revoking an unaccepted invite cleanly)*
  - `CHECK (status <> 'invited' OR (invited_email IS NOT NULL AND invite_token_hash IS NOT NULL AND invite_expires_at IS NOT NULL))`
  - `UNIQUE (tenant_id, id)`, `UNIQUE (tenant_id, user_id)`
  - `CREATE UNIQUE INDEX uq_memberships_invited_email ON public.tenant_memberships (tenant_id, invited_email) WHERE status = 'invited';`
  - `CREATE INDEX idx_memberships_user ON public.tenant_memberships (user_id, tenant_id);`

### 3.5 `permissions`, `roles`, `role_permissions`, `membership_roles`
- `permissions`: `id UUID PK DEFAULT uuidv7()`, `code TEXT NOT NULL UNIQUE`, `description TEXT NOT NULL`.
- `roles`: `id UUID PK DEFAULT uuidv7()`, `tenant_id UUID NULL REFERENCES public.tenants(id) ON DELETE RESTRICT`, `code TEXT NOT NULL`, `name TEXT NOT NULL`, `is_system BOOLEAN NOT NULL DEFAULT false`, `created_at`. `CHECK ((is_system AND tenant_id IS NULL) OR (NOT is_system AND tenant_id IS NOT NULL))`, `UNIQUE (tenant_id, id)`, partial unique indexes `uq_roles_system_code` and `uq_roles_tenant_code`.
- `role_permissions`: `role_id UUID NOT NULL REFERENCES public.roles(id) ON DELETE CASCADE`, `permission_id UUID NOT NULL REFERENCES public.permissions(id) ON DELETE RESTRICT`, `PRIMARY KEY (role_id, permission_id)`.
- `membership_roles`: `id UUID PK DEFAULT uuidv7()`, `tenant_id UUID NOT NULL`, `membership_id UUID NOT NULL`, `role_id UUID NOT NULL REFERENCES public.roles(id) ON DELETE RESTRICT`, `organization_id UUID NULL`, `created_at`. Composite FKs `(tenant_id, membership_id)` & `(tenant_id, organization_id)`, `UNIQUE NULLS NOT DISTINCT (tenant_id, membership_id, role_id, organization_id)`.

### 3.6 `user_sessions` *(Clean — `user_id NOT NULL`, zero invite columns)*
- `id UUID PK DEFAULT uuidv7()`, `user_id UUID NOT NULL REFERENCES public.users(id) ON DELETE RESTRICT`, `active_tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE RESTRICT`, `active_org_id UUID NULL` (composite FK `(active_tenant_id, active_org_id)`), `refresh_family_id UUID NOT NULL UNIQUE`, `ip_address INET NULL`, `user_agent TEXT NULL CHECK (user_agent IS NULL OR char_length(user_agent) <= 512)`, `created_at`, `last_seen_at`, `expires_at`, `revoked_at`, `revoked_reason`.
- Constraints: `UNIQUE (id, refresh_family_id)`.

### 3.7 `refresh_tokens` *(Same-family replacement FK enforced)*
- `id UUID PK DEFAULT uuidv7()`, `session_id UUID NOT NULL`, `family_id UUID NOT NULL`, `token_hash BYTEA NOT NULL UNIQUE`, `issued_at`, `expires_at`, `rotated_at`, `replaced_by_id UUID NULL`, `revoked_at`.
- Constraints: `UNIQUE (family_id, id)`, composite FK `(session_id, family_id) REFERENCES public.user_sessions(id, refresh_family_id) ON DELETE CASCADE`, `FOREIGN KEY (family_id, replaced_by_id) REFERENCES public.refresh_tokens(family_id, id) ON DELETE RESTRICT`.

### 3.8 `auth_audit_logs` *(Append-only)*
- `id UUID PK DEFAULT uuidv7()`, `tenant_id UUID NULL REFERENCES public.tenants(id) ON DELETE RESTRICT`, `actor_user_id UUID NULL REFERENCES public.users(id) ON DELETE RESTRICT`, `event_type TEXT NOT NULL`, `severity TEXT NOT NULL CHECK (severity IN ('INFO','WARN','HIGH','CRITICAL'))`, `target_type TEXT NULL`, `target_id UUID NULL`, `request_id TEXT NULL`, `ip_address INET NULL`, `metadata JSONB NOT NULL DEFAULT '{}'::jsonb`, `created_at`.
- Index: `CREATE INDEX idx_auth_audit_tenant_created ON public.auth_audit_logs (tenant_id, created_at DESC);`.

---

## 4. Exact RLS Policies & Integrity Triggers

Every table executes `ENABLE ROW LEVEL SECURITY;` and `FORCE ROW LEVEL SECURITY;`.

```sql
-- 1) tenants (erp_provisioner has ZERO direct table access — uses erp_auth.provision_tenant)
CREATE POLICY tenants_app_read ON public.tenants FOR SELECT TO erp_app
    USING (id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
CREATE POLICY tenants_definer_read ON public.tenants FOR SELECT TO erp_auth_definer USING (true);
CREATE POLICY tenants_prov_insert ON public.tenants FOR INSERT TO erp_provision_definer WITH CHECK (true);
CREATE POLICY tenants_prov_select ON public.tenants FOR SELECT TO erp_provision_definer USING (true);

-- 2) organizations (erp_app CANNOT insert is_root = true)
CREATE POLICY org_app_read ON public.organizations FOR SELECT TO erp_app
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
CREATE POLICY org_app_insert ON public.organizations FOR INSERT TO erp_app
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid AND is_root = false);
CREATE POLICY org_app_update ON public.organizations FOR UPDATE TO erp_app
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
CREATE POLICY org_definer_read ON public.organizations FOR SELECT TO erp_auth_definer USING (true);
CREATE POLICY org_prov_root ON public.organizations FOR INSERT TO erp_provision_definer
    WITH CHECK (is_root = true AND parent_org_id IS NULL);
CREATE POLICY org_prov_read ON public.organizations FOR SELECT TO erp_provision_definer USING (true);

-- 3) users (column-level SELECT grant excludes password_hash/lockout cols)
CREATE POLICY users_app_read ON public.users FOR SELECT TO erp_app
    USING (id = NULLIF(current_setting('app.user_id', true), '')::uuid
           OR EXISTS (SELECT 1 FROM public.tenant_memberships tm
                      WHERE tm.user_id = public.users.id
                        AND tm.tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid));
CREATE POLICY users_definer_all ON public.users FOR ALL TO erp_auth_definer USING (true) WITH CHECK (true);

-- 4) tenant_memberships (erp_app column-level SELECT ONLY — invite_token_hash NEVER readable by erp_app)
CREATE POLICY tm_app_read ON public.tenant_memberships FOR SELECT TO erp_app
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
CREATE POLICY tm_definer_all ON public.tenant_memberships FOR ALL TO erp_auth_definer USING (true) WITH CHECK (true);
CREATE POLICY tm_prov_invite ON public.tenant_memberships FOR INSERT TO erp_provision_definer
    WITH CHECK (status = 'invited' AND user_id IS NULL);
CREATE POLICY tm_prov_read ON public.tenant_memberships FOR SELECT TO erp_provision_definer USING (true);
REVOKE ALL ON public.tenant_memberships FROM erp_app;
GRANT SELECT (id, tenant_id, user_id, invited_email, status, auth_version, invited_by_user_id, created_at, updated_at)
    ON public.tenant_memberships TO erp_app;

-- 5) permissions
CREATE POLICY perms_read_all ON public.permissions FOR SELECT TO erp_app, erp_auth_definer, erp_provision_definer USING (true);
CREATE POLICY perms_migrator_seed ON public.permissions FOR ALL TO erp_migrator USING (true) WITH CHECK (true);

-- 6) roles (erp_app SELECT ONLY — custom role mutations strictly via erp_auth.*)
CREATE POLICY roles_app_read ON public.roles FOR SELECT TO erp_app
    USING (tenant_id IS NULL OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
CREATE POLICY roles_definer_read ON public.roles FOR SELECT TO erp_auth_definer USING (true);
CREATE POLICY roles_definer_write ON public.roles FOR ALL TO erp_auth_definer
    USING (is_system = false) WITH CHECK (is_system = false);
CREATE POLICY roles_prov_read_sys ON public.roles FOR SELECT TO erp_provision_definer USING (is_system = true AND tenant_id IS NULL);
CREATE POLICY roles_migrator_seed ON public.roles FOR ALL TO erp_migrator
    USING (is_system = true AND tenant_id IS NULL) WITH CHECK (is_system = true AND tenant_id IS NULL);
REVOKE INSERT, UPDATE, DELETE ON public.roles FROM erp_app;

-- 7) role_permissions (erp_app SELECT ONLY — mutations strictly via erp_auth.*)
CREATE POLICY rp_app_read ON public.role_permissions FOR SELECT TO erp_app
    USING (EXISTS (SELECT 1 FROM public.roles r WHERE r.id = role_permissions.role_id
                   AND (r.tenant_id IS NULL OR r.tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)));
CREATE POLICY rp_definer_read ON public.role_permissions FOR SELECT TO erp_auth_definer USING (true);
CREATE POLICY rp_definer_write ON public.role_permissions FOR ALL TO erp_auth_definer
    USING (EXISTS (SELECT 1 FROM public.roles r WHERE r.id = role_permissions.role_id AND r.is_system = false))
    WITH CHECK (EXISTS (SELECT 1 FROM public.roles r WHERE r.id = role_permissions.role_id AND r.is_system = false));
CREATE POLICY rp_migrator_seed ON public.role_permissions FOR ALL TO erp_migrator USING (true) WITH CHECK (true);
REVOKE INSERT, UPDATE, DELETE ON public.role_permissions FROM erp_app;

-- 8) membership_roles (erp_app SELECT ONLY — mutations strictly via erp_auth.*)
CREATE POLICY mr_app_read ON public.membership_roles FOR SELECT TO erp_app
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
CREATE POLICY mr_definer_all ON public.membership_roles FOR ALL TO erp_auth_definer USING (true) WITH CHECK (true);
CREATE POLICY mr_prov_insert ON public.membership_roles FOR INSERT TO erp_provision_definer
    WITH CHECK (
        organization_id IS NULL
        AND EXISTS (SELECT 1 FROM public.roles r
                    WHERE r.id = role_id AND r.is_system = true AND r.tenant_id IS NULL AND r.code = 'tenant_owner')
    );
REVOKE INSERT, UPDATE, DELETE ON public.membership_roles FROM erp_app;

-- 9) user_sessions (erp_app SELECT ONLY)
CREATE POLICY sessions_app_read ON public.user_sessions FOR SELECT TO erp_app
    USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
           AND active_tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
CREATE POLICY sessions_definer_all ON public.user_sessions FOR ALL TO erp_auth_definer USING (true) WITH CHECK (true);
REVOKE INSERT, UPDATE, DELETE ON public.user_sessions FROM erp_app;

-- 10) refresh_tokens (zero access for erp_app)
CREATE POLICY rt_definer_all ON public.refresh_tokens FOR ALL TO erp_auth_definer USING (true) WITH CHECK (true);
REVOKE ALL ON public.refresh_tokens FROM erp_app;

-- 11) auth_audit_logs (append-only; erp_app SELECT ONLY)
CREATE POLICY audit_app_read ON public.auth_audit_logs FOR SELECT TO erp_app
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
CREATE POLICY audit_definer_insert ON public.auth_audit_logs FOR INSERT TO erp_auth_definer WITH CHECK (true);
CREATE POLICY audit_prov_insert ON public.auth_audit_logs FOR INSERT TO erp_provision_definer WITH CHECK (tenant_id IS NOT NULL);
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON public.auth_audit_logs FROM erp_app;
```

### Integrity Triggers
1. **`trg_auth_audit_immutable`:** `BEFORE UPDATE OR DELETE ON public.auth_audit_logs` raises exception.
2. **`trg_membership_roles_scope`:** `BEFORE INSERT OR UPDATE ON public.membership_roles` asserts referenced `public.roles.tenant_id IS NULL OR = NEW.tenant_id`.
3. **`trg_roles_immutable_scope`:** `BEFORE UPDATE ON public.roles` forbids changing `tenant_id` or `is_system`.
4. **`trg_org_root_immutable`:** `BEFORE UPDATE OR DELETE ON public.organizations` forbids deleting a row where `OLD.is_root = true`, forbids changing `is_root` (`true <-> false`), forbids setting `status = 'inactive'` on a root org, forbids changing `tenant_id`, and forbids assigning a non-null `parent_org_id` to a root org.
5. **`trg_org_no_cycle` (concurrency-safe):** `BEFORE INSERT OR UPDATE OF parent_org_id ON public.organizations` acquires `pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(NEW.tenant_id::text, 0))` before recursive-CTE cycle check.

---

## 5. Complete `erp_auth.*` Security Function Contracts

All functions live in schema `erp_auth`, declare `SECURITY DEFINER SET search_path = pg_catalog, pg_temp`, use fully schema-qualified identifiers (`public.*`, `erp_auth.*`), and execute `REVOKE ALL ON FUNCTION ... FROM PUBLIC;`.

**Trust Boundary Note (FastAPI Argon2id vs. PostgreSQL):** Password verification (`argon2-cffi`) runs in FastAPI compute, **not** inside PostgreSQL. Therefore, `erp_auth.create_session` and `erp_auth.change_password` require FastAPI to complete constant-time Argon2id verification immediately prior to invocation (enforced via code review, Semgrep, and tests). PostgreSQL enforces **all** identity/session/status/lockout/authorization/integrity checks independently inside the database.

| Function Signature & Return Type | Owner / `EXECUTE` Grant | Preconditions & Identity Checks | Locks | Postconditions & Audit Event | Failure Behaviour |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `erp_auth.lookup_user_for_login(p_email text) RETURNS TABLE(id uuid, password_hash text, status text, failed_login_count int, locked_until timestamptz)` | `erp_auth_definer` / `erp_app` | Email normalized lowercase NFKC | None | Returns minimal auth row (or 0 rows) | Empty set on unknown email (app runs dummy Argon2id) |
| `erp_auth.record_failed_login(p_user_id uuid, p_ip inet, p_request_id text) RETURNS void` | `erp_auth_definer` / `erp_app` | User exists | Row lock (`UPDATE`) | `failed_login_count += 1`; sets `locked_until` on threshold; internal audit `auth.login.failed` / `auth.account.locked` | No-op / exception if invalid user |
| `erp_auth.reset_login_failures(p_user_id uuid) RETURNS void` | `erp_auth_definer` / **NONE (internal-only; revoked from `erp_app` in Rev 6.1 / 001D-B2-R1)** | User exists | Row lock (`UPDATE`) | Sets `failed_login_count = 0`, `locked_until = NULL`; runtime lockout reset occurs atomically inside `erp_auth.create_session` after FastAPI Argon2id verification | Exception if invalid user |
| `erp_auth.list_user_memberships(p_user_id uuid) RETURNS TABLE(tenant_id uuid, tenant_slug text, membership_id uuid, auth_version int)` | `erp_auth_definer` / `erp_app` | Verified `p_user_id` | None | Returns active memberships in active tenants only | Empty set |
| `erp_auth.create_session(p_user_id uuid, p_tenant_id uuid, p_org_id uuid, p_token_hash bytea, p_expires_at timestamptz, p_ip inet, p_user_agent text) RETURNS TABLE(session_id uuid, family_id uuid)` | `erp_auth_definer` / `erp_app` | FastAPI verified Argon2id password immediately before call; SQL verifies **`users.status = 'active'`**, **`locked_until IS NULL OR locked_until <= now()`**, **`tenants.status = 'active'`**, **`tenant_memberships.status = 'active'`**, and `p_org_id` (if non-null) active & same-tenant | Row check (`FOR KEY SHARE` on user/membership) | Atomically inserts `user_sessions` + initial `refresh_tokens`; resets login failures if >0; internal audit `auth.login.succeeded` | Raises exception (`P0001`); zero rows created |
| `erp_auth.rotate_refresh_token(p_token_hash bytea, p_new_token_hash bytea, p_new_expires_at timestamptz, p_ip inet, p_request_id text) RETURNS TABLE(session_id uuid, user_id uuid, tenant_id uuid, org_id uuid, auth_version int, reused bool)` | `erp_auth_definer` / `erp_app` | Token exists, not expired, session unrevoked | `SELECT ... FOR UPDATE` on `refresh_tokens` | Marks old token `rotated_at` + `replaced_by_id`; inserts new token in same `family_id`. On reuse: revokes entire `family_id` + session; internal audit `auth.refresh_reuse_detected` (`HIGH`) | Returns `reused=true` or raises `P0001` |
| `erp_auth.revoke_session(p_session_id uuid, p_user_id uuid, p_reason text) RETURNS void` | `erp_auth_definer` / `erp_app` | Active session where `session.user_id = p_user_id` | Row lock (`UPDATE`) | Sets `revoked_at`, `revoked_reason`; revokes family tokens; internal audit `auth.logout` | Raises `P0001` on mismatch |
| `erp_auth.revoke_session_by_refresh(p_token_hash bytea, p_reason text) RETURNS void` | `erp_auth_definer` / `erp_app` | Valid refresh token hash (cookie-only logout) | `SELECT ... FOR UPDATE` | Revokes session & token family; internal audit `auth.logout` | No-op / exception if unknown |
| `erp_auth.switch_session_tenant(p_session_id uuid, p_user_id uuid, p_target_tenant_id uuid, p_target_org_id uuid) RETURNS TABLE(auth_version int)` | `erp_auth_definer` / `erp_app` | Active session (`user_id = p_user_id`), target tenant & membership `active`, target org active & same-tenant | Row lock on session | Updates `active_tenant_id`/`active_org_id`; internal audit `auth.tenant_switched` | Raises `P0001`; session unchanged |
| **`erp_auth.change_password(p_session_id uuid, p_new_password_hash text, p_request_id text, p_ip inet) RETURNS void`** | `erp_auth_definer` / `erp_app` | **No caller `p_user_id` accepted.** FastAPI verified current password; SQL validates active, unrevoked, unexpired `user_sessions` (`id = p_session_id`), **derives `v_user_id` from session**, checks `users.status = 'active'` | Row lock on `users` | Updates `password_hash`; revokes **all other** active sessions + refresh tokens (`id <> p_session_id`); internal audit `auth.password.changed` | Raises `P0001` if session invalid/expired/revoked or user disabled |
| **`erp_auth.create_custom_role(p_session_id uuid, p_code text, p_name text, p_permission_codes text[]) RETURNS uuid`** | `erp_auth_definer` / `erp_app` | Active session; actor holds `auth:role:create`; `p_permission_codes` subset of actor's own perms; **sensitive perms (`auth:role:create`, `auth:role:manage`, `auth:role:assign`, `auth:membership:manage`, `auth:membership:invite`, `audit:log:read`) require tenant-wide `tenant_owner` (`organization_id IS NULL`)** | None | Inserts `roles` (`is_system = false`, `tenant_id = session.active_tenant_id`) + `role_permissions`; internal audit `auth.role.created` | Raises `P0001` / `42501` |
| **`erp_auth.set_custom_role_permissions(p_session_id uuid, p_role_id uuid, p_permission_codes text[]) RETURNS void`** | `erp_auth_definer` / `erp_app` | Active session; actor holds `auth:role:manage`; target role has `is_system = false` & `tenant_id = session.active_tenant_id`; same subset & tenant-wide `tenant_owner` sensitive-perm guard | Row lock on `roles` | Replaces `role_permissions`; increments `auth_version` on memberships holding role; internal audit `auth.role.permissions_updated` | Raises `P0001` / `42501` |
| `erp_auth.create_invitation(p_session_id uuid, p_actor_user_id uuid, p_invited_email text, p_role_id uuid, p_org_id uuid, p_invite_token_hash bytea, p_invite_expires_at timestamptz) RETURNS uuid` | `erp_auth_definer` / `erp_app` | Active session (`session.user_id = p_actor_user_id`), perm `auth:membership:invite` in `session.active_tenant_id`; target role is system (`tenant_id IS NULL`) or belongs to `session.active_tenant_id`; **inspects target role's actual `public.role_permissions` (not just role ID/code)** — if any sensitive perm (`auth:role:create`, `auth:role:manage`, `auth:role:assign`, `auth:membership:invite`, `auth:membership:manage`, `audit:log:read`) or `tenant_owner`, actor **must** be tenant-wide `tenant_owner` (`p_org_id IS NULL` for `tenant_owner`); `p_org_id` (if non-null) active & belongs to `session.active_tenant_id` | None | Inserts `tenant_memberships` (`status='invited'`, `tenant_id = session.active_tenant_id`) + `membership_roles`; internal audit `auth.invite.created` | Raises `P0001` / `42501` |
| `erp_auth.revoke_invitation(p_session_id uuid, p_actor_user_id uuid, p_membership_id uuid) RETURNS void` | `erp_auth_definer` / `erp_app` | Active session (`session.user_id = p_actor_user_id`), perm `auth:membership:manage` in `session.active_tenant_id`, **`target.tenant_id = session.active_tenant_id`**, `status='invited'` | Row lock | Sets `status='revoked'`, clears `invite_token_hash`/`invite_expires_at`; internal audit `auth.invite.revoked` | Raises `P0001` / `42501` |
| `erp_auth.update_membership_status(p_session_id uuid, p_actor_user_id uuid, p_membership_id uuid, p_new_status text) RETURNS void` | `erp_auth_definer` / `erp_app` | Active session (`session.user_id = p_actor_user_id`), perm `auth:membership:manage` in `session.active_tenant_id`, **`target.tenant_id = session.active_tenant_id`**; blocks last active tenant-wide `tenant_owner` removal | `pg_advisory_xact_lock(..., 1)` | Updates status, increments `auth_version`, revokes sessions; internal audit `auth.membership.status_changed` | Raises `P0001` / `42501` |
| `erp_auth.assign_membership_role(p_session_id uuid, p_actor_user_id uuid, p_membership_id uuid, p_role_id uuid, p_org_id uuid) RETURNS uuid` | `erp_auth_definer` / `erp_app` | Active session (`session.user_id = p_actor_user_id`), perm `auth:role:assign` in `session.active_tenant_id`, **`target_membership.tenant_id = session.active_tenant_id`**, target role is system or `tenant_id = session.active_tenant_id`, `p_org_id` (if non-null) active & `tenant_id = session.active_tenant_id`; **inspects target role's actual `public.role_permissions`** — sensitive perms or `tenant_owner` require tenant-wide `tenant_owner` actor (`p_org_id IS NULL` for `tenant_owner`) | None | Inserts `membership_roles` (`tenant_id = session.active_tenant_id`); increments `auth_version`; internal audit `auth.role.assigned` | Raises `P0001` / `42501` |
| `erp_auth.revoke_membership_role(p_session_id uuid, p_actor_user_id uuid, p_membership_role_id uuid) RETURNS void` | `erp_auth_definer` / `erp_app` | Active session (`session.user_id = p_actor_user_id`), perm `auth:role:assign` in `session.active_tenant_id`, **`target_assignment.tenant_id = session.active_tenant_id`**; blocks last active tenant-wide `tenant_owner` removal | `pg_advisory_xact_lock(..., 1)` | Deletes `membership_roles`; increments `auth_version`; internal audit `auth.role.revoked` | Raises `P0001` / `42501` |
| `erp_auth.accept_invite_new_user(p_token_hash bytea, p_email text, p_password_hash text, p_full_name text) RETURNS uuid` | `erp_auth_definer` / `erp_app` | `status='invited'`, `invite_expires_at > now()`, `tenant.status='active'`, normalized `p_email == invited_email`, email not in `users` | `SELECT ... FOR UPDATE` | Creates `users` row, activates membership, clears invite hash/expiry; internal audit `auth.invite.accepted` | Raises `P0001` |
| `erp_auth.accept_invite_existing_user(p_token_hash bytea, p_session_id uuid, p_authenticated_user_id uuid) RETURNS uuid` | `erp_auth_definer` / `erp_app` | Same invite checks + active unrevoked unexpired `user_sessions` (`session.user_id = p_authenticated_user_id`), normalized email match; **never** touches `password_hash` | `SELECT ... FOR UPDATE` | Links `user_id`, activates membership, clears invite hash/expiry; internal audit `auth.invite.accepted` | Raises `P0001` |
| `erp_auth.write_internal_audit(...) RETURNS void` | `erp_auth_definer` / **NONE** | Called strictly by sibling `erp_auth.*` fns (`REVOKE ALL FROM PUBLIC, erp_app;`) | None | Inserts immutable `auth_audit_logs` row | Exception if invalid severity |
| `erp_auth.record_auth_audit(p_session_id uuid, p_user_id uuid, p_event_type text, p_target_type text, p_target_id uuid, p_request_id text, p_ip inet, p_metadata jsonb) RETURNS void` | `erp_auth_definer` / `erp_app` | Active session (`session.user_id = p_user_id`); **diagnostic allowlist ONLY (`auth.access_denied`)** — successful org/auth mutations **must** be emitted internally by `erp_auth.write_internal_audit` in the same transaction; `tenant_id` from session, `severity` from allowlist; validated `p_metadata` (max 4 KB, depth <= 2, no cyclic/NaN/Inf, zero forbidden secret keys) | None | Inserts `auth_audit_logs` row | Raises `P0001` on invalid event/session/metadata |
| `erp_auth.record_preauth_audit(p_event_type text, p_request_id text, p_ip inet, p_metadata jsonb) RETURNS void` | `erp_auth_definer` / `erp_app` | **Allowlisted pre-auth `p_event_type`** (`auth.login.unknown_email`, `auth.invite.invalid_token`, `auth.refresh.invalid_token`, `auth.rate_limited`); **validated `p_metadata` (max 4 KB, depth <= 2, zero forbidden secret keys)** | None | Inserts `auth_audit_logs` row with `tenant_id = NULL` | Raises `P0001` on invalid event/metadata |
| **`erp_auth.provision_tenant(p_slug text, p_name text, p_root_org_code text, p_root_org_name text, p_owner_email text, p_invite_token_hash bytea, p_invite_expires_at timestamptz) RETURNS TABLE(tenant_id uuid, root_org_id uuid, owner_membership_id uuid)`** | **`erp_provision_definer` / `erp_provisioner` only** | Operator CLI only (`REVOKE ALL FROM PUBLIC, erp_app;`); non-empty validated slug/name/email | Unique constraints | Atomically creates 1 tenant + 1 root org (`is_root=true, parent_org_id IS NULL`) + initial `tenant_owner` invite + `membership_roles` (`organization_id IS NULL`) + provisioning audit event | Atomic rollback; zero partial state |

---

## 6. Custom GUC Trust Limitation

Custom GUCs (`app.tenant_id`, `app.user_id`, `app.org_id`) are set by `erp_app`. PostgreSQL RLS protects against missing-predicate and application logic bugs — **not** against arbitrary SQL injection or RCE inside `erp_app`. Mandatory companions: 100% parameterized SQLAlchemy queries, zero raw SQL interpolation, Semgrep SAST banning `set_config(...)` outside `backend/app/core/tenant_context.py`, strict RBAC, and the `erp_auth.*` least-privilege functions above.
