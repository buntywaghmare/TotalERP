-- Global ERP SaaS — Iteration 001D-A: Five-Role PostgreSQL 18 Bootstrap
-- Reference: docs/specs/m1-auth-rls/database-design.md (Rev 6, §1.1–§1.2)
--
-- Scope (001D-A ONLY):
--   - Creates/enforces the 5 approved roles with least-privilege attributes.
--   - Creates schema `erp_auth` owned by `erp_migrator`.
--   - Locks down `CREATE` and `PUBLIC` privileges on `erp_auth`, `public`, and current DB.
--   - Idempotent: safe to re-run multiple times as the bootstrap superuser.
--   - Zero hardcoded passwords (set passwords separately outside Git / logs).
--   - NO application tables, NO Alembic migrations, NO `erp_auth.*` functions,
--     NO RLS policies, NO triggers (those belong to 001D-B).
--
-- Usage (run as deploy-time DBA/bootstrap superuser connected to target dev DB):
--   psql -v ON_ERROR_STOP=1 -h 127.0.0.1 -p 5432 -U postgres -d global_erp_dev -f backend/scripts/bootstrap_db.sql

\set ON_ERROR_STOP on

BEGIN;

-- 0. Fail-closed pre-flight role-membership check (Rev 6 §1.2 permits ZERO memberships
--    involving any of the 5 managed roles). Checked BEFORE altering roles or privileges.
--    Never silently revokes unexpected memberships and ignores unrelated external roles.
DO $$
DECLARE
    v_unexpected text;
BEGIN
    SELECT pg_catalog.string_agg(
        pg_catalog.format(
            '%I -> %I (set=%s, inherit=%s, admin=%s)',
            m_role.rolname,
            g_role.rolname,
            am.set_option,
            am.inherit_option,
            am.admin_option
        ),
        '; '
        ORDER BY m_role.rolname, g_role.rolname
    )
    INTO v_unexpected
    FROM pg_catalog.pg_auth_members am
    JOIN pg_catalog.pg_roles m_role ON m_role.oid = am.member
    JOIN pg_catalog.pg_roles g_role ON g_role.oid = am.roleid
    WHERE m_role.rolname IN ('erp_migrator', 'erp_provisioner', 'erp_provision_definer', 'erp_auth_definer', 'erp_app')
       OR g_role.rolname IN ('erp_migrator', 'erp_provisioner', 'erp_provision_definer', 'erp_auth_definer', 'erp_app');

    IF v_unexpected IS NOT NULL THEN
        RAISE EXCEPTION 'Bootstrap aborted: unintended role membership(s) involving managed roles: %', v_unexpected;
    END IF;
END
$$;

-- 1. Create roles if absent (without passwords) and enforce exact Rev 6 attributes.
DO $$
BEGIN
    -- Deploy-time migration owner (Alembic DDL & global system-role/permission seeding)
    IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'erp_migrator') THEN
        CREATE ROLE erp_migrator;
    END IF;
    ALTER ROLE erp_migrator WITH
        LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION NOINHERIT;

    -- Operator/CLI provisioning role (future sole EXECUTE on erp_auth.provision_tenant)
    IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'erp_provisioner') THEN
        CREATE ROLE erp_provisioner;
    END IF;
    ALTER ROLE erp_provisioner WITH
        LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION NOINHERIT;

    -- NOLOGIN owner of future erp_auth.provision_tenant(...)
    IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'erp_provision_definer') THEN
        CREATE ROLE erp_provision_definer;
    END IF;
    ALTER ROLE erp_provision_definer WITH
        NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION NOINHERIT;

    -- NOLOGIN owner of future erp_auth.* auth/membership/role/session/audit functions
    IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'erp_auth_definer') THEN
        CREATE ROLE erp_auth_definer;
    END IF;
    ALTER ROLE erp_auth_definer WITH
        NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION NOINHERIT;

    -- Runtime API and worker role (FastAPI / SQS workers)
    IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'erp_app') THEN
        CREATE ROLE erp_app;
    END IF;
    ALTER ROLE erp_app WITH
        LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION NOINHERIT;
END
$$;

-- 2. Lock down database-level PUBLIC access; grant CONNECT only to intended LOGIN roles.
DO $$
DECLARE
    v_db text := pg_catalog.current_database();
BEGIN
    EXECUTE pg_catalog.format('REVOKE ALL ON DATABASE %I FROM PUBLIC', v_db);
    EXECUTE pg_catalog.format('REVOKE ALL ON DATABASE %I FROM erp_migrator, erp_provisioner, erp_provision_definer, erp_auth_definer, erp_app', v_db);
    EXECUTE pg_catalog.format('GRANT CONNECT ON DATABASE %I TO erp_migrator, erp_provisioner, erp_app', v_db);
END
$$;

-- 3. Create/enforce `erp_auth` schema owned by `erp_migrator` with zero CREATE for others.
CREATE SCHEMA IF NOT EXISTS erp_auth AUTHORIZATION erp_migrator;
ALTER SCHEMA erp_auth OWNER TO erp_migrator;

REVOKE ALL ON SCHEMA erp_auth FROM PUBLIC;
REVOKE ALL ON SCHEMA erp_auth FROM erp_app, erp_auth_definer, erp_provisioner, erp_provision_definer;
GRANT USAGE ON SCHEMA erp_auth TO erp_app, erp_auth_definer, erp_provisioner, erp_provision_definer;

-- 4. Lock down `public` schema: revoke CREATE from PUBLIC and all non-migrator roles.
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM erp_app, erp_auth_definer, erp_provisioner, erp_provision_definer;
GRANT USAGE ON SCHEMA public TO erp_app, erp_auth_definer, erp_provisioner, erp_provision_definer;
GRANT USAGE, CREATE ON SCHEMA public TO erp_migrator;

-- 5. Defensive post-bootstrap invariant assertions.
DO $$
DECLARE
    v_bad_role text;
BEGIN
    -- Verify none of the 5 roles gained privileged attributes.
    SELECT r.rolname INTO v_bad_role
    FROM pg_catalog.pg_roles r
    WHERE r.rolname IN ('erp_migrator', 'erp_provisioner', 'erp_provision_definer', 'erp_auth_definer', 'erp_app')
      AND (r.rolsuper OR r.rolbypassrls OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolinherit)
    LIMIT 1;
    IF v_bad_role IS NOT NULL THEN
        RAISE EXCEPTION 'Bootstrap invariant violation: role % has disallowed privilege attribute', v_bad_role;
    END IF;

    -- Verify NOLOGIN definer roles cannot log in.
    SELECT r.rolname INTO v_bad_role
    FROM pg_catalog.pg_roles r
    WHERE r.rolname IN ('erp_provision_definer', 'erp_auth_definer')
      AND r.rolcanlogin
    LIMIT 1;
    IF v_bad_role IS NOT NULL THEN
        RAISE EXCEPTION 'Bootstrap invariant violation: definer role % must be NOLOGIN', v_bad_role;
    END IF;

    -- Verify zero CREATE on `erp_auth` or `public` for PUBLIC or non-migrator roles.
    IF pg_catalog.has_schema_privilege('erp_app', 'erp_auth', 'CREATE')
       OR pg_catalog.has_schema_privilege('erp_auth_definer', 'erp_auth', 'CREATE')
       OR pg_catalog.has_schema_privilege('erp_provisioner', 'erp_auth', 'CREATE')
       OR pg_catalog.has_schema_privilege('erp_provision_definer', 'erp_auth', 'CREATE')
       OR pg_catalog.has_schema_privilege('erp_app', 'public', 'CREATE')
       OR pg_catalog.has_schema_privilege('erp_auth_definer', 'public', 'CREATE')
       OR pg_catalog.has_schema_privilege('erp_provisioner', 'public', 'CREATE')
       OR pg_catalog.has_schema_privilege('erp_provision_definer', 'public', 'CREATE') THEN
        RAISE EXCEPTION 'Bootstrap invariant violation: non-migrator role holds CREATE on erp_auth or public';
    END IF;
END
$$;

COMMIT;
