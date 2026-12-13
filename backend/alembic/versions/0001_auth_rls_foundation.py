"""Milestone 1 Rev 6 — 11 tables, integrity triggers, RLS policies, grants, system seed.

Revision ID: 0001_auth_rls_foundation
Revises: None
Create Date: 2026-12-13

Scope (Iteration 001D-B1):
  - All 11 approved tables in `public.*` using PostgreSQL 18 native `uuidv7()`.
  - Composite foreign keys, CHECK constraints, partial unique indexes, and
    `UNIQUE NULLS NOT DISTINCT` per `docs/specs/m1-auth-rls/database-design.md` (Rev 6).
  - All 5 integrity triggers (incl. concurrency-safe `pg_advisory_xact_lock` cycle guard).
  - Global permissions & system `tenant_owner` role seed.
  - `ENABLE` + `FORCE ROW LEVEL SECURITY` on every table + exact Rev 6 §4 policies.
  - Exact Rev 6 §2 table & column privilege matrix (`erp_app`, `erp_auth_definer`,
    `erp_provision_definer`, `erp_provisioner`, `erp_migrator`).

Note: The 23 `erp_auth.*` SECURITY DEFINER functions are implemented in Iteration 001D-B2
(`0002_erp_auth_functions.py`) to keep each migration increment small and reviewable.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0001_auth_rls_foundation"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UPGRADE_SQL = r"""
-- ============================================================================
-- 1. TABLES (Rev 6 §3 — PostgreSQL 18 native uuidv7())
-- ============================================================================

CREATE TABLE public.tenants (
    id          UUID PRIMARY KEY DEFAULT pg_catalog.uuidv7(),
    slug        TEXT NOT NULL UNIQUE
                CHECK (slug ~ '^[a-z0-9][a-z0-9-]{2,62}$'),
    name        TEXT NOT NULL CHECK (char_length(btrim(name)) > 0),
    status      TEXT NOT NULL DEFAULT 'active'
                CHECK (status IN ('active', 'suspended', 'closed')),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE public.organizations (
    id            UUID PRIMARY KEY DEFAULT pg_catalog.uuidv7(),
    tenant_id     UUID NOT NULL REFERENCES public.tenants(id) ON DELETE RESTRICT,
    parent_org_id UUID NULL,
    code          TEXT NOT NULL CHECK (char_length(btrim(code)) > 0),
    name          TEXT NOT NULL CHECK (char_length(btrim(name)) > 0),
    is_root       BOOLEAN NOT NULL DEFAULT false,
    status        TEXT NOT NULL DEFAULT 'active'
                  CHECK (status IN ('active', 'inactive')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, code),
    CONSTRAINT fk_org_parent_same_tenant
        FOREIGN KEY (tenant_id, parent_org_id)
        REFERENCES public.organizations(tenant_id, id) ON DELETE RESTRICT,
    CONSTRAINT chk_org_not_self_parent
        CHECK (parent_org_id IS NULL OR parent_org_id <> id),
    CONSTRAINT chk_org_root_no_parent
        CHECK (NOT is_root OR parent_org_id IS NULL)
);

CREATE UNIQUE INDEX uq_org_single_root
    ON public.organizations (tenant_id) WHERE is_root = true;

CREATE TABLE public.users (
    id                 UUID PRIMARY KEY DEFAULT pg_catalog.uuidv7(),
    email              TEXT NOT NULL UNIQUE
                       CHECK (email = lower(btrim(normalize(email, NFKC)))),
    password_hash      TEXT NOT NULL CHECK (char_length(password_hash) > 0),
    full_name          TEXT NOT NULL CHECK (char_length(btrim(full_name)) > 0),
    is_email_verified  BOOLEAN NOT NULL DEFAULT false,
    status             TEXT NOT NULL DEFAULT 'active'
                       CHECK (status IN ('active', 'locked', 'disabled')),
    failed_login_count INTEGER NOT NULL DEFAULT 0 CHECK (failed_login_count >= 0),
    locked_until       TIMESTAMPTZ NULL,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE public.tenant_memberships (
    id                 UUID PRIMARY KEY DEFAULT pg_catalog.uuidv7(),
    tenant_id          UUID NOT NULL REFERENCES public.tenants(id) ON DELETE RESTRICT,
    user_id            UUID NULL REFERENCES public.users(id) ON DELETE RESTRICT,
    invited_email      TEXT NULL
                       CHECK (
                           invited_email IS NULL
                           OR invited_email = lower(btrim(normalize(invited_email, NFKC)))
                       ),
    invite_token_hash  BYTEA NULL UNIQUE,
    invite_expires_at  TIMESTAMPTZ NULL,
    status             TEXT NOT NULL
                       CHECK (status IN ('invited', 'active', 'suspended', 'revoked')),
    auth_version       INTEGER NOT NULL DEFAULT 1 CHECK (auth_version >= 1),
    invited_by_user_id UUID NULL REFERENCES public.users(id) ON DELETE RESTRICT,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT chk_tm_user_required_unless_invited_or_revoked
        CHECK (status IN ('invited', 'revoked') OR user_id IS NOT NULL),
    CONSTRAINT chk_tm_invite_fields_when_invited
        CHECK (
            status <> 'invited'
            OR (
                invited_email IS NOT NULL
                AND invite_token_hash IS NOT NULL
                AND invite_expires_at IS NOT NULL
            )
        ),
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, user_id)
);

CREATE UNIQUE INDEX uq_memberships_invited_email
    ON public.tenant_memberships (tenant_id, invited_email) WHERE status = 'invited';
CREATE INDEX idx_memberships_user
    ON public.tenant_memberships (user_id, tenant_id);

CREATE TABLE public.permissions (
    id          UUID PRIMARY KEY DEFAULT pg_catalog.uuidv7(),
    code        TEXT NOT NULL UNIQUE CHECK (char_length(btrim(code)) > 0),
    description TEXT NOT NULL
);

CREATE TABLE public.roles (
    id         UUID PRIMARY KEY DEFAULT pg_catalog.uuidv7(),
    tenant_id  UUID NULL REFERENCES public.tenants(id) ON DELETE RESTRICT,
    code       TEXT NOT NULL CHECK (char_length(btrim(code)) > 0),
    name       TEXT NOT NULL CHECK (char_length(btrim(name)) > 0),
    is_system  BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT chk_roles_system_scope
        CHECK ((is_system AND tenant_id IS NULL) OR (NOT is_system AND tenant_id IS NOT NULL)),
    UNIQUE (tenant_id, id)
);

CREATE UNIQUE INDEX uq_roles_system_code
    ON public.roles (code) WHERE is_system = true AND tenant_id IS NULL;
CREATE UNIQUE INDEX uq_roles_tenant_code
    ON public.roles (tenant_id, code) WHERE is_system = false;

CREATE TABLE public.role_permissions (
    role_id       UUID NOT NULL REFERENCES public.roles(id) ON DELETE CASCADE,
    permission_id UUID NOT NULL REFERENCES public.permissions(id) ON DELETE RESTRICT,
    PRIMARY KEY (role_id, permission_id)
);

CREATE TABLE public.membership_roles (
    id              UUID PRIMARY KEY DEFAULT pg_catalog.uuidv7(),
    tenant_id       UUID NOT NULL,
    membership_id   UUID NOT NULL,
    role_id         UUID NOT NULL REFERENCES public.roles(id) ON DELETE RESTRICT,
    organization_id UUID NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_mr_membership_same_tenant
        FOREIGN KEY (tenant_id, membership_id)
        REFERENCES public.tenant_memberships(tenant_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_mr_org_same_tenant
        FOREIGN KEY (tenant_id, organization_id)
        REFERENCES public.organizations(tenant_id, id) ON DELETE RESTRICT,
    CONSTRAINT uq_mr_assignment
        UNIQUE NULLS NOT DISTINCT (tenant_id, membership_id, role_id, organization_id)
);

CREATE TABLE public.user_sessions (
    id                UUID PRIMARY KEY DEFAULT pg_catalog.uuidv7(),
    user_id           UUID NOT NULL REFERENCES public.users(id) ON DELETE RESTRICT,
    active_tenant_id  UUID NOT NULL REFERENCES public.tenants(id) ON DELETE RESTRICT,
    active_org_id     UUID NULL,
    refresh_family_id UUID NOT NULL UNIQUE,
    ip_address        INET NULL,
    user_agent        TEXT NULL CHECK (user_agent IS NULL OR char_length(user_agent) <= 512),
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at        TIMESTAMPTZ NOT NULL,
    revoked_at        TIMESTAMPTZ NULL,
    revoked_reason    TEXT NULL,
    CONSTRAINT fk_sessions_org_same_tenant
        FOREIGN KEY (active_tenant_id, active_org_id)
        REFERENCES public.organizations(tenant_id, id) ON DELETE RESTRICT,
    UNIQUE (id, refresh_family_id)
);

CREATE TABLE public.refresh_tokens (
    id             UUID PRIMARY KEY DEFAULT pg_catalog.uuidv7(),
    session_id     UUID NOT NULL,
    family_id      UUID NOT NULL,
    token_hash     BYTEA NOT NULL UNIQUE,
    issued_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at     TIMESTAMPTZ NOT NULL,
    rotated_at     TIMESTAMPTZ NULL,
    replaced_by_id UUID NULL,
    revoked_at     TIMESTAMPTZ NULL,
    UNIQUE (family_id, id),
    CONSTRAINT fk_rt_session_family
        FOREIGN KEY (session_id, family_id)
        REFERENCES public.user_sessions(id, refresh_family_id) ON DELETE CASCADE,
    CONSTRAINT fk_rt_replaced_same_family
        FOREIGN KEY (family_id, replaced_by_id)
        REFERENCES public.refresh_tokens(family_id, id) ON DELETE RESTRICT
);

CREATE TABLE public.auth_audit_logs (
    id            UUID PRIMARY KEY DEFAULT pg_catalog.uuidv7(),
    tenant_id     UUID NULL REFERENCES public.tenants(id) ON DELETE RESTRICT,
    actor_user_id UUID NULL REFERENCES public.users(id) ON DELETE RESTRICT,
    event_type    TEXT NOT NULL CHECK (char_length(btrim(event_type)) > 0),
    severity      TEXT NOT NULL CHECK (severity IN ('INFO', 'WARN', 'HIGH', 'CRITICAL')),
    target_type   TEXT NULL,
    target_id     UUID NULL,
    request_id    TEXT NULL,
    ip_address    INET NULL,
    metadata      JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_auth_audit_tenant_created
    ON public.auth_audit_logs (tenant_id, created_at DESC);

-- ============================================================================
-- 2. INTEGRITY TRIGGERS (Rev 6 §4)
-- ============================================================================

-- 2.1 Immutable append-only audit logs
CREATE OR REPLACE FUNCTION public.fn_auth_audit_immutable()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    RAISE EXCEPTION 'auth_audit_logs is append-only; % is prohibited', TG_OP
        USING ERRCODE = '55000';
END;
$$;

CREATE TRIGGER trg_auth_audit_immutable
    BEFORE UPDATE OR DELETE ON public.auth_audit_logs
    FOR EACH ROW EXECUTE FUNCTION public.fn_auth_audit_immutable();

-- 2.2 membership_roles scope check: referenced role must be system OR same tenant
CREATE OR REPLACE FUNCTION public.fn_membership_roles_scope()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_role_tenant UUID;
BEGIN
    SELECT r.tenant_id INTO v_role_tenant
    FROM public.roles r
    WHERE r.id = NEW.role_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Referenced role % does not exist', NEW.role_id
            USING ERRCODE = '23503';
    END IF;
    IF v_role_tenant IS NOT NULL AND v_role_tenant <> NEW.tenant_id THEN
        RAISE EXCEPTION 'Cross-tenant role assignment prohibited: role tenant % <> membership tenant %',
            v_role_tenant, NEW.tenant_id
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_membership_roles_scope
    BEFORE INSERT OR UPDATE ON public.membership_roles
    FOR EACH ROW EXECUTE FUNCTION public.fn_membership_roles_scope();

-- 2.3 roles immutable scope: tenant_id and is_system cannot change
CREATE OR REPLACE FUNCTION public.fn_roles_immutable_scope()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    IF NEW.tenant_id IS DISTINCT FROM OLD.tenant_id THEN
        RAISE EXCEPTION 'roles.tenant_id is immutable' USING ERRCODE = '23514';
    END IF;
    IF NEW.is_system IS DISTINCT FROM OLD.is_system THEN
        RAISE EXCEPTION 'roles.is_system is immutable' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_roles_immutable_scope
    BEFORE UPDATE ON public.roles
    FOR EACH ROW EXECUTE FUNCTION public.fn_roles_immutable_scope();

-- 2.4 Root organization immutability
CREATE OR REPLACE FUNCTION public.fn_org_root_immutable()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.is_root THEN
            RAISE EXCEPTION 'Root organization cannot be deleted' USING ERRCODE = '23514';
        END IF;
        RETURN OLD;
    END IF;

    IF NEW.tenant_id <> OLD.tenant_id THEN
        RAISE EXCEPTION 'organizations.tenant_id is immutable' USING ERRCODE = '23514';
    END IF;
    IF NEW.is_root IS DISTINCT FROM OLD.is_root THEN
        RAISE EXCEPTION 'organizations.is_root is immutable' USING ERRCODE = '23514';
    END IF;
    IF OLD.is_root AND NEW.status = 'inactive' THEN
        RAISE EXCEPTION 'Root organization cannot be deactivated' USING ERRCODE = '23514';
    END IF;
    IF OLD.is_root AND NEW.parent_org_id IS NOT NULL THEN
        RAISE EXCEPTION 'Root organization cannot have a parent' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_org_root_immutable
    BEFORE UPDATE OR DELETE ON public.organizations
    FOR EACH ROW EXECUTE FUNCTION public.fn_org_root_immutable();

-- 2.5 Concurrency-safe organization cycle prevention
CREATE OR REPLACE FUNCTION public.fn_org_no_cycle()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_has_cycle BOOLEAN;
BEGIN
    IF NEW.parent_org_id IS NULL THEN
        RETURN NEW;
    END IF;

    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended(NEW.tenant_id::text, 0)
    );

    WITH RECURSIVE ancestors AS (
        SELECT o.id, o.parent_org_id
        FROM public.organizations o
        WHERE o.tenant_id = NEW.tenant_id AND o.id = NEW.parent_org_id
        UNION ALL
        SELECT o2.id, o2.parent_org_id
        FROM public.organizations o2
        JOIN ancestors a ON o2.id = a.parent_org_id AND o2.tenant_id = NEW.tenant_id
    )
    SELECT EXISTS (SELECT 1 FROM ancestors WHERE id = NEW.id) INTO v_has_cycle;

    IF v_has_cycle THEN
        RAISE EXCEPTION 'Organization hierarchy cycle detected for org %', NEW.id
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_org_no_cycle
    BEFORE INSERT OR UPDATE OF parent_org_id ON public.organizations
    FOR EACH ROW EXECUTE FUNCTION public.fn_org_no_cycle();

-- ============================================================================
-- 3. TABLE & COLUMN PRIVILEGE MATRIX (Rev 6 §2)
-- ============================================================================

-- Revoke all defaults from PUBLIC and runtime/operator/definer roles first.
REVOKE ALL ON TABLE
    public.tenants,
    public.organizations,
    public.users,
    public.tenant_memberships,
    public.permissions,
    public.roles,
    public.role_permissions,
    public.membership_roles,
    public.user_sessions,
    public.refresh_tokens,
    public.auth_audit_logs
FROM PUBLIC, erp_app, erp_auth_definer, erp_provision_definer, erp_provisioner;

-- tenants
GRANT SELECT ON public.tenants TO erp_app;
GRANT SELECT (id, slug, status) ON public.tenants TO erp_auth_definer;
GRANT SELECT, INSERT ON public.tenants TO erp_provision_definer;

-- organizations
GRANT SELECT ON public.organizations TO erp_app;
GRANT INSERT (tenant_id, parent_org_id, code, name, is_root, status) ON public.organizations TO erp_app;
GRANT UPDATE (name, code, parent_org_id, status, updated_at) ON public.organizations TO erp_app;
GRANT SELECT (id, tenant_id, status) ON public.organizations TO erp_auth_definer;
GRANT SELECT, INSERT ON public.organizations TO erp_provision_definer;

-- users (column-level SELECT on erp_app excludes password_hash / lockout fields)
GRANT SELECT (id, email, full_name, is_email_verified, status, created_at, updated_at)
    ON public.users TO erp_app;
GRANT SELECT, INSERT ON public.users TO erp_auth_definer;
GRANT UPDATE (password_hash, failed_login_count, locked_until, status, updated_at)
    ON public.users TO erp_auth_definer;

-- tenant_memberships (erp_app CANNOT read invite_token_hash or invite_expires_at)
GRANT SELECT (id, tenant_id, user_id, invited_email, status, auth_version, invited_by_user_id, created_at, updated_at)
    ON public.tenant_memberships TO erp_app;
GRANT SELECT, INSERT ON public.tenant_memberships TO erp_auth_definer;
GRANT UPDATE (user_id, status, invite_token_hash, invite_expires_at, auth_version, updated_at)
    ON public.tenant_memberships TO erp_auth_definer;
GRANT SELECT, INSERT ON public.tenant_memberships TO erp_provision_definer;

-- permissions
GRANT SELECT ON public.permissions TO erp_app, erp_auth_definer, erp_provision_definer;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.permissions TO erp_migrator;

-- roles (erp_app SELECT only)
GRANT SELECT ON public.roles TO erp_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.roles TO erp_auth_definer;
GRANT SELECT ON public.roles TO erp_provision_definer;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.roles TO erp_migrator;

-- role_permissions (erp_app SELECT only)
GRANT SELECT ON public.role_permissions TO erp_app;
GRANT SELECT, INSERT, DELETE ON public.role_permissions TO erp_auth_definer;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.role_permissions TO erp_migrator;

-- membership_roles (erp_app SELECT only)
GRANT SELECT ON public.membership_roles TO erp_app;
GRANT SELECT, INSERT, DELETE ON public.membership_roles TO erp_auth_definer;
GRANT INSERT ON public.membership_roles TO erp_provision_definer;

-- user_sessions (erp_app SELECT only)
GRANT SELECT ON public.user_sessions TO erp_app;
GRANT SELECT, INSERT ON public.user_sessions TO erp_auth_definer;
GRANT UPDATE (active_tenant_id, active_org_id, last_seen_at, revoked_at, revoked_reason)
    ON public.user_sessions TO erp_auth_definer;

-- refresh_tokens (zero access for erp_app)
GRANT SELECT, INSERT ON public.refresh_tokens TO erp_auth_definer;
GRANT UPDATE (rotated_at, replaced_by_id, revoked_at) ON public.refresh_tokens TO erp_auth_definer;

-- auth_audit_logs (append-only; erp_app SELECT only)
GRANT SELECT ON public.auth_audit_logs TO erp_app;
GRANT INSERT ON public.auth_audit_logs TO erp_auth_definer;
GRANT INSERT ON public.auth_audit_logs TO erp_provision_definer;

-- ============================================================================
-- 4. ENABLE + FORCE ROW LEVEL SECURITY & EXACT POLICIES (Rev 6 §4)
-- ============================================================================

ALTER TABLE public.tenants            ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.tenants            FORCE ROW LEVEL SECURITY;
ALTER TABLE public.organizations      ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.organizations      FORCE ROW LEVEL SECURITY;
ALTER TABLE public.users              ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.users              FORCE ROW LEVEL SECURITY;
ALTER TABLE public.tenant_memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.tenant_memberships FORCE ROW LEVEL SECURITY;
ALTER TABLE public.permissions        ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.permissions        FORCE ROW LEVEL SECURITY;
ALTER TABLE public.roles              ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.roles              FORCE ROW LEVEL SECURITY;
ALTER TABLE public.role_permissions   ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.role_permissions   FORCE ROW LEVEL SECURITY;
ALTER TABLE public.membership_roles   ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.membership_roles   FORCE ROW LEVEL SECURITY;
ALTER TABLE public.user_sessions      ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_sessions      FORCE ROW LEVEL SECURITY;
ALTER TABLE public.refresh_tokens     ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.refresh_tokens     FORCE ROW LEVEL SECURITY;
ALTER TABLE public.auth_audit_logs    ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.auth_audit_logs    FORCE ROW LEVEL SECURITY;

-- 1) tenants
CREATE POLICY tenants_app_read ON public.tenants FOR SELECT TO erp_app
    USING (id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
CREATE POLICY tenants_definer_read ON public.tenants FOR SELECT TO erp_auth_definer USING (true);
CREATE POLICY tenants_prov_insert ON public.tenants FOR INSERT TO erp_provision_definer WITH CHECK (true);
CREATE POLICY tenants_prov_select ON public.tenants FOR SELECT TO erp_provision_definer USING (true);

-- 2) organizations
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

-- 3) users
CREATE POLICY users_app_read ON public.users FOR SELECT TO erp_app
    USING (
        id = NULLIF(current_setting('app.user_id', true), '')::uuid
        OR EXISTS (
            SELECT 1 FROM public.tenant_memberships tm
            WHERE tm.user_id = public.users.id
              AND tm.tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
        )
    );
CREATE POLICY users_definer_all ON public.users FOR ALL TO erp_auth_definer USING (true) WITH CHECK (true);

-- 4) tenant_memberships
CREATE POLICY tm_app_read ON public.tenant_memberships FOR SELECT TO erp_app
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
CREATE POLICY tm_definer_all ON public.tenant_memberships FOR ALL TO erp_auth_definer USING (true) WITH CHECK (true);
CREATE POLICY tm_prov_invite ON public.tenant_memberships FOR INSERT TO erp_provision_definer
    WITH CHECK (status = 'invited' AND user_id IS NULL);
CREATE POLICY tm_prov_read ON public.tenant_memberships FOR SELECT TO erp_provision_definer USING (true);

-- 5) permissions
CREATE POLICY perms_read_all ON public.permissions FOR SELECT TO erp_app, erp_auth_definer, erp_provision_definer USING (true);
CREATE POLICY perms_migrator_seed ON public.permissions FOR ALL TO erp_migrator USING (true) WITH CHECK (true);

-- 6) roles
CREATE POLICY roles_app_read ON public.roles FOR SELECT TO erp_app
    USING (tenant_id IS NULL OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
CREATE POLICY roles_definer_read ON public.roles FOR SELECT TO erp_auth_definer USING (true);
CREATE POLICY roles_definer_write ON public.roles FOR ALL TO erp_auth_definer
    USING (is_system = false) WITH CHECK (is_system = false);
CREATE POLICY roles_prov_read_sys ON public.roles FOR SELECT TO erp_provision_definer
    USING (is_system = true AND tenant_id IS NULL);
CREATE POLICY roles_migrator_seed ON public.roles FOR ALL TO erp_migrator
    USING (is_system = true AND tenant_id IS NULL) WITH CHECK (is_system = true AND tenant_id IS NULL);

-- 7) role_permissions
CREATE POLICY rp_app_read ON public.role_permissions FOR SELECT TO erp_app
    USING (
        EXISTS (
            SELECT 1 FROM public.roles r
            WHERE r.id = public.role_permissions.role_id
              AND (r.tenant_id IS NULL OR r.tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        )
    );
CREATE POLICY rp_definer_read ON public.role_permissions FOR SELECT TO erp_auth_definer USING (true);
CREATE POLICY rp_definer_write ON public.role_permissions FOR ALL TO erp_auth_definer
    USING (EXISTS (SELECT 1 FROM public.roles r WHERE r.id = public.role_permissions.role_id AND r.is_system = false))
    WITH CHECK (EXISTS (SELECT 1 FROM public.roles r WHERE r.id = public.role_permissions.role_id AND r.is_system = false));
CREATE POLICY rp_migrator_seed ON public.role_permissions FOR ALL TO erp_migrator USING (true) WITH CHECK (true);

-- 8) membership_roles
CREATE POLICY mr_app_read ON public.membership_roles FOR SELECT TO erp_app
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
CREATE POLICY mr_definer_all ON public.membership_roles FOR ALL TO erp_auth_definer USING (true) WITH CHECK (true);
CREATE POLICY mr_prov_insert ON public.membership_roles FOR INSERT TO erp_provision_definer
    WITH CHECK (
        organization_id IS NULL
        AND EXISTS (
            SELECT 1 FROM public.roles r
            WHERE r.id = role_id
              AND r.is_system = true
              AND r.tenant_id IS NULL
              AND r.code = 'tenant_owner'
        )
    );

-- 9) user_sessions
CREATE POLICY sessions_app_read ON public.user_sessions FOR SELECT TO erp_app
    USING (
        user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
        AND active_tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
    );
CREATE POLICY sessions_definer_all ON public.user_sessions FOR ALL TO erp_auth_definer USING (true) WITH CHECK (true);

-- 10) refresh_tokens
CREATE POLICY rt_definer_all ON public.refresh_tokens FOR ALL TO erp_auth_definer USING (true) WITH CHECK (true);

-- 11) auth_audit_logs
CREATE POLICY audit_app_read ON public.auth_audit_logs FOR SELECT TO erp_app
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
CREATE POLICY audit_definer_insert ON public.auth_audit_logs FOR INSERT TO erp_auth_definer WITH CHECK (true);
CREATE POLICY audit_prov_insert ON public.auth_audit_logs FOR INSERT TO erp_provision_definer WITH CHECK (tenant_id IS NOT NULL);

-- ============================================================================
-- 5. GLOBAL PERMISSIONS & SYSTEM `tenant_owner` ROLE SEED
-- ============================================================================

INSERT INTO public.permissions (code, description) VALUES
    ('auth:role:create',       'Create custom tenant roles (sensitive)'),
    ('auth:role:manage',       'Update custom tenant role permissions (sensitive)'),
    ('auth:role:assign',       'Assign or revoke membership roles (sensitive)'),
    ('auth:membership:invite', 'Invite users into tenant (sensitive)'),
    ('auth:membership:manage', 'Suspend, reactivate or revoke memberships (sensitive)'),
    ('audit:log:read',         'Read tenant authentication audit logs (sensitive)'),
    ('org:read',               'Read tenant organizations'),
    ('org:manage',             'Create and update non-root organizations')
ON CONFLICT (code) DO NOTHING;

INSERT INTO public.roles (tenant_id, code, name, is_system) VALUES
    (NULL, 'tenant_owner', 'Tenant Owner', true),
    (NULL, 'org_viewer',   'Organization Viewer', true)
ON CONFLICT DO NOTHING;

INSERT INTO public.role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM public.roles r
CROSS JOIN public.permissions p
WHERE r.is_system = true AND r.tenant_id IS NULL AND r.code = 'tenant_owner'
ON CONFLICT DO NOTHING;

INSERT INTO public.role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM public.roles r
JOIN public.permissions p ON p.code = 'org:read'
WHERE r.is_system = true AND r.tenant_id IS NULL AND r.code = 'org_viewer'
ON CONFLICT DO NOTHING;
"""

DOWNGRADE_SQL = r"""
DROP TABLE IF EXISTS public.auth_audit_logs CASCADE;
DROP TABLE IF EXISTS public.refresh_tokens CASCADE;
DROP TABLE IF EXISTS public.user_sessions CASCADE;
DROP TABLE IF EXISTS public.membership_roles CASCADE;
DROP TABLE IF EXISTS public.role_permissions CASCADE;
DROP TABLE IF EXISTS public.roles CASCADE;
DROP TABLE IF EXISTS public.permissions CASCADE;
DROP TABLE IF EXISTS public.tenant_memberships CASCADE;
DROP TABLE IF EXISTS public.users CASCADE;
DROP TABLE IF EXISTS public.organizations CASCADE;
DROP TABLE IF EXISTS public.tenants CASCADE;

DROP FUNCTION IF EXISTS public.fn_org_no_cycle();
DROP FUNCTION IF EXISTS public.fn_org_root_immutable();
DROP FUNCTION IF EXISTS public.fn_roles_immutable_scope();
DROP FUNCTION IF EXISTS public.fn_membership_roles_scope();
DROP FUNCTION IF EXISTS public.fn_auth_audit_immutable();
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
