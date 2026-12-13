"""Milestone 1 Rev 6 — 23 approved `erp_auth.*` SECURITY DEFINER functions.

Revision ID: 0002_erp_auth_functions
Revises: 0001_auth_rls_foundation
Create Date: 2026-12-13

Executed by the deploy-time bootstrap superuser per Rev 6 §1.1 so runtime,
operator, and definer roles remain permanently free of CREATE privileges.
All 23 functions declare:
  - `SECURITY DEFINER`
  - `SET search_path = pg_catalog, pg_temp`
  - Fully schema-qualified object references (`public.*`, `erp_auth.*`)
  - `REVOKE ALL ON FUNCTION ... FROM PUBLIC;`
  - Exact owner (`erp_auth_definer` or `erp_provision_definer`)
  - Exact least-privilege `EXECUTE` grants per Rev 6 §5
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0002_erp_auth_functions"
down_revision: str | None = "0001_auth_rls_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UPGRADE_SQL = r"""
-- ============================================================================
-- 1. erp_auth.write_internal_audit (internal only — NO EXECUTE to erp_app)
-- ============================================================================
CREATE OR REPLACE FUNCTION erp_auth.write_internal_audit(
    p_tenant_id     UUID,
    p_actor_user_id UUID,
    p_event_type    TEXT,
    p_severity      TEXT,
    p_target_type   TEXT,
    p_target_id     UUID,
    p_request_id    TEXT,
    p_ip            INET,
    p_metadata      JSONB
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    IF p_severity NOT IN ('INFO', 'WARN', 'HIGH', 'CRITICAL') THEN
        RAISE EXCEPTION 'Invalid audit severity: %', p_severity USING ERRCODE = 'P0001';
    END IF;
    IF p_event_type IS NULL OR pg_catalog.btrim(p_event_type) = '' THEN
        RAISE EXCEPTION 'Audit event_type must be non-empty' USING ERRCODE = 'P0001';
    END IF;

    INSERT INTO public.auth_audit_logs (
        tenant_id, actor_user_id, event_type, severity,
        target_type, target_id, request_id, ip_address, metadata
    ) VALUES (
        p_tenant_id, p_actor_user_id, p_event_type, p_severity,
        p_target_type, p_target_id, p_request_id, p_ip, COALESCE(p_metadata, '{}'::jsonb)
    );
END;
$$;
ALTER FUNCTION erp_auth.write_internal_audit(UUID, UUID, TEXT, TEXT, TEXT, UUID, TEXT, INET, JSONB)
    OWNER TO erp_auth_definer;
REVOKE ALL ON FUNCTION erp_auth.write_internal_audit(UUID, UUID, TEXT, TEXT, TEXT, UUID, TEXT, INET, JSONB)
    FROM PUBLIC, erp_app, erp_provisioner, erp_provision_definer;

-- ============================================================================
-- 2. erp_auth.record_auth_audit (diagnostic allowlist ONLY: auth.access_denied)
-- ============================================================================
CREATE OR REPLACE FUNCTION erp_auth.record_auth_audit(
    p_session_id  UUID,
    p_user_id     UUID,
    p_event_type  TEXT,
    p_target_type TEXT,
    p_target_id   UUID,
    p_request_id  TEXT,
    p_ip          INET,
    p_metadata    JSONB
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_tenant_id UUID;
    v_meta      JSONB := COALESCE(p_metadata, '{}'::jsonb);
BEGIN
    IF p_event_type IS DISTINCT FROM 'auth.access_denied' THEN
        RAISE EXCEPTION 'Event type % is not permitted via record_auth_audit', p_event_type
            USING ERRCODE = 'P0001';
    END IF;
    IF pg_catalog.octet_length(v_meta::text) > 4096 THEN
        RAISE EXCEPTION 'Audit metadata exceeds 4096 bytes' USING ERRCODE = 'P0001';
    END IF;
    IF pg_catalog.lower(v_meta::text) ~ '(password|refresh_token|invite_token|secret|cookie|authorization|api_key|private_key)' THEN
        RAISE EXCEPTION 'Audit metadata contains forbidden secret key' USING ERRCODE = 'P0001';
    END IF;

    SELECT s.active_tenant_id INTO v_tenant_id
    FROM public.user_sessions s
    WHERE s.id = p_session_id
      AND s.user_id = p_user_id
      AND s.revoked_at IS NULL
      AND s.expires_at > pg_catalog.now();
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Invalid or expired session for record_auth_audit'
            USING ERRCODE = 'P0001';
    END IF;

    PERFORM erp_auth.write_internal_audit(
        v_tenant_id, p_user_id, 'auth.access_denied', 'WARN',
        p_target_type, p_target_id, p_request_id, p_ip, v_meta
    );
END;
$$;
ALTER FUNCTION erp_auth.record_auth_audit(UUID, UUID, TEXT, TEXT, UUID, TEXT, INET, JSONB)
    OWNER TO erp_auth_definer;
REVOKE ALL ON FUNCTION erp_auth.record_auth_audit(UUID, UUID, TEXT, TEXT, UUID, TEXT, INET, JSONB)
    FROM PUBLIC, erp_provisioner, erp_provision_definer;
GRANT EXECUTE ON FUNCTION erp_auth.record_auth_audit(UUID, UUID, TEXT, TEXT, UUID, TEXT, INET, JSONB)
    TO erp_app;

-- ============================================================================
-- 3. erp_auth.record_preauth_audit (allowlisted pre-auth events, tenant_id=NULL)
-- ============================================================================
CREATE OR REPLACE FUNCTION erp_auth.record_preauth_audit(
    p_event_type TEXT,
    p_request_id TEXT,
    p_ip         INET,
    p_metadata   JSONB
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_meta JSONB := COALESCE(p_metadata, '{}'::jsonb);
BEGIN
    IF p_event_type NOT IN (
        'auth.login.unknown_email',
        'auth.invite.invalid_token',
        'auth.refresh.invalid_token',
        'auth.rate_limited'
    ) THEN
        RAISE EXCEPTION 'Event type % is not permitted via record_preauth_audit', p_event_type
            USING ERRCODE = 'P0001';
    END IF;
    IF pg_catalog.octet_length(v_meta::text) > 4096 THEN
        RAISE EXCEPTION 'Audit metadata exceeds 4096 bytes' USING ERRCODE = 'P0001';
    END IF;
    IF pg_catalog.lower(v_meta::text) ~ '(password|refresh_token|invite_token|secret|cookie|authorization|api_key|private_key)' THEN
        RAISE EXCEPTION 'Audit metadata contains forbidden secret key' USING ERRCODE = 'P0001';
    END IF;

    PERFORM erp_auth.write_internal_audit(
        NULL, NULL, p_event_type, 'WARN', NULL, NULL, p_request_id, p_ip, v_meta
    );
END;
$$;
ALTER FUNCTION erp_auth.record_preauth_audit(TEXT, TEXT, INET, JSONB) OWNER TO erp_auth_definer;
REVOKE ALL ON FUNCTION erp_auth.record_preauth_audit(TEXT, TEXT, INET, JSONB)
    FROM PUBLIC, erp_provisioner, erp_provision_definer;
GRANT EXECUTE ON FUNCTION erp_auth.record_preauth_audit(TEXT, TEXT, INET, JSONB) TO erp_app;

-- ============================================================================
-- 4. erp_auth.lookup_user_for_login
-- ============================================================================
CREATE OR REPLACE FUNCTION erp_auth.lookup_user_for_login(p_email TEXT)
RETURNS TABLE(id UUID, password_hash TEXT, status TEXT, failed_login_count INT, locked_until TIMESTAMPTZ)
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
    SELECT u.id, u.password_hash, u.status, u.failed_login_count, u.locked_until
    FROM public.users u
    WHERE u.email = pg_catalog.lower(pg_catalog.btrim(normalize(p_email, NFKC)));
$$;
ALTER FUNCTION erp_auth.lookup_user_for_login(TEXT) OWNER TO erp_auth_definer;
REVOKE ALL ON FUNCTION erp_auth.lookup_user_for_login(TEXT)
    FROM PUBLIC, erp_provisioner, erp_provision_definer;
GRANT EXECUTE ON FUNCTION erp_auth.lookup_user_for_login(TEXT) TO erp_app;

-- ============================================================================
-- 5. erp_auth.record_failed_login
-- ============================================================================
CREATE OR REPLACE FUNCTION erp_auth.record_failed_login(
    p_user_id    UUID,
    p_ip         INET,
    p_request_id TEXT
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_count INT;
    v_locked BOOLEAN := false;
BEGIN
    UPDATE public.users u
    SET failed_login_count = u.failed_login_count + 1,
        locked_until = CASE
            WHEN u.failed_login_count + 1 >= 5 THEN pg_catalog.now() + INTERVAL '15 minutes'
            ELSE u.locked_until
        END,
        updated_at = pg_catalog.now()
    WHERE u.id = p_user_id
    RETURNING u.failed_login_count INTO v_count;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'User % not found', p_user_id USING ERRCODE = 'P0001';
    END IF;
    v_locked := (v_count >= 5);

    PERFORM erp_auth.write_internal_audit(
        NULL, p_user_id, 'auth.login.failed', 'WARN', 'user', p_user_id, p_request_id, p_ip,
        pg_catalog.jsonb_build_object('failed_login_count', v_count)
    );
    IF v_locked THEN
        PERFORM erp_auth.write_internal_audit(
            NULL, p_user_id, 'auth.account.locked', 'HIGH', 'user', p_user_id, p_request_id, p_ip,
            pg_catalog.jsonb_build_object('failed_login_count', v_count)
        );
    END IF;
END;
$$;
ALTER FUNCTION erp_auth.record_failed_login(UUID, INET, TEXT) OWNER TO erp_auth_definer;
REVOKE ALL ON FUNCTION erp_auth.record_failed_login(UUID, INET, TEXT)
    FROM PUBLIC, erp_provisioner, erp_provision_definer;
GRANT EXECUTE ON FUNCTION erp_auth.record_failed_login(UUID, INET, TEXT) TO erp_app;

-- ============================================================================
-- 6. erp_auth.reset_login_failures
-- ============================================================================
CREATE OR REPLACE FUNCTION erp_auth.reset_login_failures(p_user_id UUID)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    UPDATE public.users u
    SET failed_login_count = 0, locked_until = NULL, updated_at = pg_catalog.now()
    WHERE u.id = p_user_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'User % not found', p_user_id USING ERRCODE = 'P0001';
    END IF;
END;
$$;
ALTER FUNCTION erp_auth.reset_login_failures(UUID) OWNER TO erp_auth_definer;
REVOKE ALL ON FUNCTION erp_auth.reset_login_failures(UUID)
    FROM PUBLIC, erp_app, erp_provisioner, erp_provision_definer;

-- ============================================================================
-- 7. erp_auth.list_user_memberships
-- ============================================================================
CREATE OR REPLACE FUNCTION erp_auth.list_user_memberships(p_user_id UUID)
RETURNS TABLE(tenant_id UUID, tenant_slug TEXT, membership_id UUID, auth_version INT)
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
    SELECT t.id, t.slug, tm.id, tm.auth_version
    FROM public.tenant_memberships tm
    JOIN public.tenants t ON t.id = tm.tenant_id
    WHERE tm.user_id = p_user_id
      AND tm.status = 'active'
      AND t.status = 'active'
    ORDER BY t.slug;
$$;
ALTER FUNCTION erp_auth.list_user_memberships(UUID) OWNER TO erp_auth_definer;
REVOKE ALL ON FUNCTION erp_auth.list_user_memberships(UUID)
    FROM PUBLIC, erp_provisioner, erp_provision_definer;
GRANT EXECUTE ON FUNCTION erp_auth.list_user_memberships(UUID) TO erp_app;

-- ============================================================================
-- 8. erp_auth.create_session
-- ============================================================================
CREATE OR REPLACE FUNCTION erp_auth.create_session(
    p_user_id    UUID,
    p_tenant_id  UUID,
    p_org_id     UUID,
    p_token_hash BYTEA,
    p_expires_at TIMESTAMPTZ,
    p_ip         INET,
    p_user_agent TEXT
)
RETURNS TABLE(session_id UUID, family_id UUID)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_user_status  TEXT;
    v_locked_until TIMESTAMPTZ;
    v_fail_count   INT;
    v_tenant_stat  TEXT;
    v_mem_status   TEXT;
    v_org_stat     TEXT;
    v_sid          UUID;
    v_fid          UUID := pg_catalog.uuidv7();
BEGIN
    SELECT u.status, u.locked_until, u.failed_login_count
    INTO v_user_status, v_locked_until, v_fail_count
    FROM public.users u
    WHERE u.id = p_user_id
    FOR KEY SHARE;
    IF NOT FOUND OR v_user_status <> 'active' THEN
        RAISE EXCEPTION 'User % is missing or not active', p_user_id USING ERRCODE = 'P0001';
    END IF;
    IF v_locked_until IS NOT NULL AND v_locked_until > pg_catalog.now() THEN
        RAISE EXCEPTION 'User % is temporarily locked', p_user_id USING ERRCODE = 'P0001';
    END IF;

    SELECT t.status INTO v_tenant_stat FROM public.tenants t WHERE t.id = p_tenant_id;
    IF NOT FOUND OR v_tenant_stat <> 'active' THEN
        RAISE EXCEPTION 'Tenant % is missing or not active', p_tenant_id USING ERRCODE = 'P0001';
    END IF;

    SELECT tm.status INTO v_mem_status
    FROM public.tenant_memberships tm
    WHERE tm.tenant_id = p_tenant_id AND tm.user_id = p_user_id
    FOR KEY SHARE;
    IF NOT FOUND OR v_mem_status <> 'active' THEN
        RAISE EXCEPTION 'Active membership required for tenant %', p_tenant_id USING ERRCODE = 'P0001';
    END IF;

    IF p_org_id IS NOT NULL THEN
        SELECT o.status INTO v_org_stat
        FROM public.organizations o
        WHERE o.id = p_org_id AND o.tenant_id = p_tenant_id;
        IF NOT FOUND OR v_org_stat <> 'active' THEN
            RAISE EXCEPTION 'Organization % is missing, cross-tenant, or inactive', p_org_id
                USING ERRCODE = 'P0001';
        END IF;
    END IF;

    INSERT INTO public.user_sessions (
        user_id, active_tenant_id, active_org_id, refresh_family_id,
        ip_address, user_agent, expires_at
    ) VALUES (
        p_user_id, p_tenant_id, p_org_id, v_fid,
        p_ip, p_user_agent, p_expires_at
    ) RETURNING id INTO v_sid;

    INSERT INTO public.refresh_tokens (session_id, family_id, token_hash, expires_at)
    VALUES (v_sid, v_fid, p_token_hash, p_expires_at);

    IF v_fail_count > 0 THEN
        UPDATE public.users u
        SET failed_login_count = 0, locked_until = NULL, updated_at = pg_catalog.now()
        WHERE u.id = p_user_id;
    END IF;

    PERFORM erp_auth.write_internal_audit(
        p_tenant_id, p_user_id, 'auth.login.succeeded', 'INFO', 'session', v_sid, NULL, p_ip,
        '{}'::jsonb
    );

    RETURN QUERY SELECT v_sid, v_fid;
END;
$$;
ALTER FUNCTION erp_auth.create_session(UUID, UUID, UUID, BYTEA, TIMESTAMPTZ, INET, TEXT)
    OWNER TO erp_auth_definer;
REVOKE ALL ON FUNCTION erp_auth.create_session(UUID, UUID, UUID, BYTEA, TIMESTAMPTZ, INET, TEXT)
    FROM PUBLIC, erp_provisioner, erp_provision_definer;
GRANT EXECUTE ON FUNCTION erp_auth.create_session(UUID, UUID, UUID, BYTEA, TIMESTAMPTZ, INET, TEXT)
    TO erp_app;

-- ============================================================================
-- 9. erp_auth.rotate_refresh_token (reuse detection revokes family + session)
-- ============================================================================
CREATE OR REPLACE FUNCTION erp_auth.rotate_refresh_token(
    p_token_hash     BYTEA,
    p_new_token_hash BYTEA,
    p_new_expires_at TIMESTAMPTZ,
    p_ip             INET,
    p_request_id     TEXT
)
RETURNS TABLE(session_id UUID, user_id UUID, tenant_id UUID, org_id uuid, auth_version INT, reused BOOLEAN)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_rt  RECORD;
    v_ses RECORD;
    v_new_id UUID;
    v_av INT;
BEGIN
    SELECT rt.id, rt.session_id, rt.family_id, rt.expires_at, rt.rotated_at, rt.revoked_at
    INTO v_rt
    FROM public.refresh_tokens rt
    WHERE rt.token_hash = p_token_hash
    FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Invalid refresh token' USING ERRCODE = 'P0001';
    END IF;

    SELECT s.id, s.user_id, s.active_tenant_id, s.active_org_id, s.revoked_at, s.expires_at
    INTO v_ses
    FROM public.user_sessions s
    WHERE s.id = v_rt.session_id;

    -- Reuse / replay detection: already rotated or revoked token!
    IF v_rt.rotated_at IS NOT NULL OR v_rt.revoked_at IS NOT NULL THEN
        UPDATE public.refresh_tokens rt
        SET revoked_at = COALESCE(rt.revoked_at, pg_catalog.now())
        WHERE rt.family_id = v_rt.family_id;

        UPDATE public.user_sessions s
        SET revoked_at = COALESCE(s.revoked_at, pg_catalog.now()),
            revoked_reason = COALESCE(s.revoked_reason, 'refresh_reuse_detected')
        WHERE s.id = v_rt.session_id;

        PERFORM erp_auth.write_internal_audit(
            v_ses.active_tenant_id, v_ses.user_id, 'auth.refresh_reuse_detected', 'HIGH',
            'session', v_ses.id, p_request_id, p_ip,
            pg_catalog.jsonb_build_object('family_id', v_rt.family_id)
        );
        RETURN QUERY SELECT v_ses.id, v_ses.user_id, v_ses.active_tenant_id, v_ses.active_org_id, 0, true;
        RETURN;
    END IF;

    IF v_rt.expires_at <= pg_catalog.now() OR v_ses.revoked_at IS NOT NULL OR v_ses.expires_at <= pg_catalog.now() THEN
        RAISE EXCEPTION 'Refresh token or session expired/revoked' USING ERRCODE = 'P0001';
    END IF;

    SELECT tm.auth_version INTO v_av
    FROM public.tenant_memberships tm
    WHERE tm.tenant_id = v_ses.active_tenant_id AND tm.user_id = v_ses.user_id AND tm.status = 'active';
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Active membership not found during token rotation' USING ERRCODE = 'P0001';
    END IF;

    INSERT INTO public.refresh_tokens (session_id, family_id, token_hash, expires_at)
    VALUES (v_rt.session_id, v_rt.family_id, p_new_token_hash, p_new_expires_at)
    RETURNING id INTO v_new_id;

    UPDATE public.refresh_tokens rt
    SET rotated_at = pg_catalog.now(), replaced_by_id = v_new_id
    WHERE rt.id = v_rt.id;

    UPDATE public.user_sessions s
    SET last_seen_at = pg_catalog.now()
    WHERE s.id = v_rt.session_id;

    RETURN QUERY SELECT v_ses.id, v_ses.user_id, v_ses.active_tenant_id, v_ses.active_org_id, v_av, false;
END;
$$;
ALTER FUNCTION erp_auth.rotate_refresh_token(BYTEA, BYTEA, TIMESTAMPTZ, INET, TEXT)
    OWNER TO erp_auth_definer;
REVOKE ALL ON FUNCTION erp_auth.rotate_refresh_token(BYTEA, BYTEA, TIMESTAMPTZ, INET, TEXT)
    FROM PUBLIC, erp_provisioner, erp_provision_definer;
GRANT EXECUTE ON FUNCTION erp_auth.rotate_refresh_token(BYTEA, BYTEA, TIMESTAMPTZ, INET, TEXT)
    TO erp_app;

-- ============================================================================
-- 10. erp_auth.revoke_session
-- ============================================================================
CREATE OR REPLACE FUNCTION erp_auth.revoke_session(
    p_session_id UUID,
    p_user_id    UUID,
    p_reason     TEXT
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_tenant_id UUID;
    v_family_id UUID;
BEGIN
    UPDATE public.user_sessions s
    SET revoked_at = pg_catalog.now(), revoked_reason = COALESCE(p_reason, 'logout')
    WHERE s.id = p_session_id AND s.user_id = p_user_id AND s.revoked_at IS NULL
    RETURNING s.active_tenant_id, s.refresh_family_id INTO v_tenant_id, v_family_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Active session % not found for user %', p_session_id, p_user_id
            USING ERRCODE = 'P0001';
    END IF;

    UPDATE public.refresh_tokens rt
    SET revoked_at = COALESCE(rt.revoked_at, pg_catalog.now())
    WHERE rt.family_id = v_family_id;

    PERFORM erp_auth.write_internal_audit(
        v_tenant_id, p_user_id, 'auth.logout', 'INFO', 'session', p_session_id, NULL, NULL,
        '{}'::jsonb
    );
END;
$$;
ALTER FUNCTION erp_auth.revoke_session(UUID, UUID, TEXT) OWNER TO erp_auth_definer;
REVOKE ALL ON FUNCTION erp_auth.revoke_session(UUID, UUID, TEXT)
    FROM PUBLIC, erp_provisioner, erp_provision_definer;
GRANT EXECUTE ON FUNCTION erp_auth.revoke_session(UUID, UUID, TEXT) TO erp_app;

-- ============================================================================
-- 11. erp_auth.revoke_session_by_refresh
-- ============================================================================
CREATE OR REPLACE FUNCTION erp_auth.revoke_session_by_refresh(
    p_token_hash BYTEA,
    p_reason     TEXT
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_sid UUID;
    v_fid UUID;
    v_uid UUID;
    v_tid UUID;
BEGIN
    SELECT rt.session_id, rt.family_id INTO v_sid, v_fid
    FROM public.refresh_tokens rt
    WHERE rt.token_hash = p_token_hash
    FOR UPDATE;
    IF NOT FOUND THEN
        RETURN;
    END IF;

    UPDATE public.user_sessions s
    SET revoked_at = COALESCE(s.revoked_at, pg_catalog.now()),
        revoked_reason = COALESCE(s.revoked_reason, COALESCE(p_reason, 'logout'))
    WHERE s.id = v_sid
    RETURNING s.user_id, s.active_tenant_id INTO v_uid, v_tid;

    UPDATE public.refresh_tokens rt
    SET revoked_at = COALESCE(rt.revoked_at, pg_catalog.now())
    WHERE rt.family_id = v_fid;

    PERFORM erp_auth.write_internal_audit(
        v_tid, v_uid, 'auth.logout', 'INFO', 'session', v_sid, NULL, NULL, '{}'::jsonb
    );
END;
$$;
ALTER FUNCTION erp_auth.revoke_session_by_refresh(BYTEA, TEXT) OWNER TO erp_auth_definer;
REVOKE ALL ON FUNCTION erp_auth.revoke_session_by_refresh(BYTEA, TEXT)
    FROM PUBLIC, erp_provisioner, erp_provision_definer;
GRANT EXECUTE ON FUNCTION erp_auth.revoke_session_by_refresh(BYTEA, TEXT) TO erp_app;

-- ============================================================================
-- 12. erp_auth.switch_session_tenant
-- ============================================================================
CREATE OR REPLACE FUNCTION erp_auth.switch_session_tenant(
    p_session_id       UUID,
    p_user_id          UUID,
    p_target_tenant_id UUID,
    p_target_org_id    UUID
)
RETURNS TABLE(auth_version INT)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_av INT;
    v_tenant_stat TEXT;
    v_org_stat TEXT;
BEGIN
    PERFORM 1 FROM public.user_sessions s
    WHERE s.id = p_session_id AND s.user_id = p_user_id
      AND s.revoked_at IS NULL AND s.expires_at > pg_catalog.now()
    FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Invalid or expired session' USING ERRCODE = 'P0001';
    END IF;

    SELECT t.status INTO v_tenant_stat FROM public.tenants t WHERE t.id = p_target_tenant_id;
    IF NOT FOUND OR v_tenant_stat <> 'active' THEN
        RAISE EXCEPTION 'Target tenant is missing or inactive' USING ERRCODE = 'P0001';
    END IF;

    SELECT tm.auth_version INTO v_av
    FROM public.tenant_memberships tm
    WHERE tm.tenant_id = p_target_tenant_id AND tm.user_id = p_user_id AND tm.status = 'active';
    IF NOT FOUND THEN
        RAISE EXCEPTION 'User lacks active membership in target tenant' USING ERRCODE = 'P0001';
    END IF;

    IF p_target_org_id IS NOT NULL THEN
        SELECT o.status INTO v_org_stat
        FROM public.organizations o
        WHERE o.id = p_target_org_id AND o.tenant_id = p_target_tenant_id;
        IF NOT FOUND OR v_org_stat <> 'active' THEN
            RAISE EXCEPTION 'Target organization invalid or inactive' USING ERRCODE = 'P0001';
        END IF;
    END IF;

    UPDATE public.user_sessions s
    SET active_tenant_id = p_target_tenant_id, active_org_id = p_target_org_id,
        last_seen_at = pg_catalog.now()
    WHERE s.id = p_session_id;

    PERFORM erp_auth.write_internal_audit(
        p_target_tenant_id, p_user_id, 'auth.tenant_switched', 'INFO',
        'session', p_session_id, NULL, NULL, '{}'::jsonb
    );

    RETURN QUERY SELECT v_av;
END;
$$;
ALTER FUNCTION erp_auth.switch_session_tenant(UUID, UUID, UUID, UUID) OWNER TO erp_auth_definer;
REVOKE ALL ON FUNCTION erp_auth.switch_session_tenant(UUID, UUID, UUID, UUID)
    FROM PUBLIC, erp_provisioner, erp_provision_definer;
GRANT EXECUTE ON FUNCTION erp_auth.switch_session_tenant(UUID, UUID, UUID, UUID) TO erp_app;

-- ============================================================================
-- 13. erp_auth.change_password (NO caller p_user_id — derives from session!)
-- ============================================================================
CREATE OR REPLACE FUNCTION erp_auth.change_password(
    p_session_id        UUID,
    p_new_password_hash TEXT,
    p_request_id        TEXT,
    p_ip                INET
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_user_id   UUID;
    v_tenant_id UUID;
    v_status    TEXT;
BEGIN
    SELECT s.user_id, s.active_tenant_id INTO v_user_id, v_tenant_id
    FROM public.user_sessions s
    WHERE s.id = p_session_id AND s.revoked_at IS NULL AND s.expires_at > pg_catalog.now();
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Invalid or expired session for password change' USING ERRCODE = 'P0001';
    END IF;

    SELECT u.status INTO v_status FROM public.users u WHERE u.id = v_user_id FOR UPDATE;
    IF NOT FOUND OR v_status <> 'active' THEN
        RAISE EXCEPTION 'User % is not active', v_user_id USING ERRCODE = 'P0001';
    END IF;

    UPDATE public.users u
    SET password_hash = p_new_password_hash, updated_at = pg_catalog.now()
    WHERE u.id = v_user_id;

    UPDATE public.refresh_tokens rt
    SET revoked_at = COALESCE(rt.revoked_at, pg_catalog.now())
    WHERE rt.session_id IN (
        SELECT s2.id FROM public.user_sessions s2
        WHERE s2.user_id = v_user_id AND s2.id <> p_session_id AND s2.revoked_at IS NULL
    );

    UPDATE public.user_sessions s
    SET revoked_at = pg_catalog.now(), revoked_reason = 'password_changed'
    WHERE s.user_id = v_user_id AND s.id <> p_session_id AND s.revoked_at IS NULL;

    PERFORM erp_auth.write_internal_audit(
        v_tenant_id, v_user_id, 'auth.password.changed', 'INFO',
        'user', v_user_id, p_request_id, p_ip, '{}'::jsonb
    );
END;
$$;
ALTER FUNCTION erp_auth.change_password(UUID, TEXT, TEXT, INET) OWNER TO erp_auth_definer;
REVOKE ALL ON FUNCTION erp_auth.change_password(UUID, TEXT, TEXT, INET)
    FROM PUBLIC, erp_provisioner, erp_provision_definer;
GRANT EXECUTE ON FUNCTION erp_auth.change_password(UUID, TEXT, TEXT, INET) TO erp_app;

-- ============================================================================
-- 14. erp_auth.create_custom_role
-- ============================================================================
CREATE OR REPLACE FUNCTION erp_auth.create_custom_role(
    p_session_id       UUID,
    p_code             TEXT,
    p_name             TEXT,
    p_permission_codes TEXT[]
)
RETURNS UUID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_user_id   UUID;
    v_tenant_id UUID;
    v_is_owner  BOOLEAN;
    v_has_perm  BOOLEAN;
    v_has_sens  BOOLEAN;
    v_missing   TEXT;
    v_role_id   UUID;
BEGIN
    SELECT s.user_id, s.active_tenant_id INTO v_user_id, v_tenant_id
    FROM public.user_sessions s
    WHERE s.id = p_session_id AND s.revoked_at IS NULL AND s.expires_at > pg_catalog.now();
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Invalid or expired session' USING ERRCODE = 'P0001';
    END IF;

    SELECT EXISTS (
        SELECT 1 FROM public.tenant_memberships tm
        JOIN public.membership_roles mr ON mr.membership_id = tm.id AND mr.tenant_id = tm.tenant_id
        JOIN public.roles r ON r.id = mr.role_id
        JOIN public.role_permissions rp ON rp.role_id = r.id
        JOIN public.permissions p ON p.id = rp.permission_id
        WHERE tm.tenant_id = v_tenant_id AND tm.user_id = v_user_id AND tm.status = 'active'
          AND mr.organization_id IS NULL
          AND p.code = 'auth:role:create'
    ) INTO v_has_perm;
    IF NOT v_has_perm THEN
        RAISE EXCEPTION 'Missing tenant-wide permission auth:role:create' USING ERRCODE = '42501';
    END IF;

    SELECT EXISTS (
        SELECT 1 FROM public.tenant_memberships tm
        JOIN public.membership_roles mr ON mr.membership_id = tm.id AND mr.tenant_id = tm.tenant_id
        JOIN public.roles r ON r.id = mr.role_id
        WHERE tm.tenant_id = v_tenant_id AND tm.user_id = v_user_id AND tm.status = 'active'
          AND mr.organization_id IS NULL AND r.is_system = true AND r.code = 'tenant_owner'
    ) INTO v_is_owner;

    SELECT EXISTS (
        SELECT 1 FROM pg_catalog.unnest(COALESCE(p_permission_codes, ARRAY[]::TEXT[])) AS pc
        WHERE pc IN (
            'auth:role:create', 'auth:role:manage', 'auth:role:assign',
            'auth:membership:manage', 'auth:membership:invite', 'audit:log:read'
        )
    ) INTO v_has_sens;
    IF v_has_sens AND NOT v_is_owner THEN
        RAISE EXCEPTION 'Only tenant-wide tenant_owner may grant sensitive permissions'
            USING ERRCODE = '42501';
    END IF;

    -- Subset check: actor must hold every requested permission.
    SELECT pc INTO v_missing
    FROM pg_catalog.unnest(COALESCE(p_permission_codes, ARRAY[]::TEXT[])) AS pc
    WHERE NOT EXISTS (
        SELECT 1 FROM public.tenant_memberships tm
        JOIN public.membership_roles mr ON mr.membership_id = tm.id AND mr.tenant_id = tm.tenant_id
        JOIN public.roles r ON r.id = mr.role_id
        JOIN public.role_permissions rp ON rp.role_id = r.id
        JOIN public.permissions p ON p.id = rp.permission_id
        WHERE tm.tenant_id = v_tenant_id AND tm.user_id = v_user_id AND tm.status = 'active'
          AND mr.organization_id IS NULL
          AND p.code = pc
    )
    LIMIT 1;
    IF v_missing IS NOT NULL THEN
        RAISE EXCEPTION 'Actor cannot grant unheld permission: %', v_missing USING ERRCODE = '42501';
    END IF;

    INSERT INTO public.roles (tenant_id, code, name, is_system)
    VALUES (v_tenant_id, p_code, p_name, false)
    RETURNING id INTO v_role_id;

    INSERT INTO public.role_permissions (role_id, permission_id)
    SELECT v_role_id, p.id
    FROM public.permissions p
    WHERE p.code = ANY(COALESCE(p_permission_codes, ARRAY[]::TEXT[]));

    PERFORM erp_auth.write_internal_audit(
        v_tenant_id, v_user_id, 'auth.role.created', 'INFO', 'role', v_role_id, NULL, NULL,
        pg_catalog.jsonb_build_object('code', p_code)
    );
    RETURN v_role_id;
END;
$$;
ALTER FUNCTION erp_auth.create_custom_role(UUID, TEXT, TEXT, TEXT[]) OWNER TO erp_auth_definer;
REVOKE ALL ON FUNCTION erp_auth.create_custom_role(UUID, TEXT, TEXT, TEXT[])
    FROM PUBLIC, erp_provisioner, erp_provision_definer;
GRANT EXECUTE ON FUNCTION erp_auth.create_custom_role(UUID, TEXT, TEXT, TEXT[]) TO erp_app;

-- ============================================================================
-- 15. erp_auth.set_custom_role_permissions
-- ============================================================================
CREATE OR REPLACE FUNCTION erp_auth.set_custom_role_permissions(
    p_session_id       UUID,
    p_role_id          UUID,
    p_permission_codes TEXT[]
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_user_id    UUID;
    v_tenant_id  UUID;
    v_role_tid   UUID;
    v_is_system  BOOLEAN;
    v_has_perm   BOOLEAN;
    v_is_owner   BOOLEAN;
    v_has_sens   BOOLEAN;
    v_missing    TEXT;
BEGIN
    SELECT s.user_id, s.active_tenant_id INTO v_user_id, v_tenant_id
    FROM public.user_sessions s
    WHERE s.id = p_session_id AND s.revoked_at IS NULL AND s.expires_at > pg_catalog.now();
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Invalid or expired session' USING ERRCODE = 'P0001';
    END IF;

    SELECT EXISTS (
        SELECT 1 FROM public.tenant_memberships tm
        JOIN public.membership_roles mr ON mr.membership_id = tm.id AND mr.tenant_id = tm.tenant_id
        JOIN public.roles r ON r.id = mr.role_id
        JOIN public.role_permissions rp ON rp.role_id = r.id
        JOIN public.permissions p ON p.id = rp.permission_id
        WHERE tm.tenant_id = v_tenant_id AND tm.user_id = v_user_id AND tm.status = 'active'
          AND mr.organization_id IS NULL
          AND p.code = 'auth:role:manage'
    ) INTO v_has_perm;
    IF NOT v_has_perm THEN
        RAISE EXCEPTION 'Missing tenant-wide permission auth:role:manage' USING ERRCODE = '42501';
    END IF;

    SELECT r.tenant_id, r.is_system INTO v_role_tid, v_is_system
    FROM public.roles r WHERE r.id = p_role_id FOR UPDATE;
    IF NOT FOUND OR v_is_system OR v_role_tid IS DISTINCT FROM v_tenant_id THEN
        RAISE EXCEPTION 'Target role must be a custom role in the active tenant'
            USING ERRCODE = 'P0001';
    END IF;

    SELECT EXISTS (
        SELECT 1 FROM public.tenant_memberships tm
        JOIN public.membership_roles mr ON mr.membership_id = tm.id AND mr.tenant_id = tm.tenant_id
        JOIN public.roles r ON r.id = mr.role_id
        WHERE tm.tenant_id = v_tenant_id AND tm.user_id = v_user_id AND tm.status = 'active'
          AND mr.organization_id IS NULL AND r.is_system = true AND r.code = 'tenant_owner'
    ) INTO v_is_owner;

    SELECT EXISTS (
        SELECT 1 FROM pg_catalog.unnest(COALESCE(p_permission_codes, ARRAY[]::TEXT[])) AS pc
        WHERE pc IN (
            'auth:role:create', 'auth:role:manage', 'auth:role:assign',
            'auth:membership:manage', 'auth:membership:invite', 'audit:log:read'
        )
    ) INTO v_has_sens;
    IF v_has_sens AND NOT v_is_owner THEN
        RAISE EXCEPTION 'Only tenant-wide tenant_owner may assign sensitive permissions'
            USING ERRCODE = '42501';
    END IF;

    SELECT pc INTO v_missing
    FROM pg_catalog.unnest(COALESCE(p_permission_codes, ARRAY[]::TEXT[])) AS pc
    WHERE NOT EXISTS (
        SELECT 1 FROM public.tenant_memberships tm
        JOIN public.membership_roles mr ON mr.membership_id = tm.id AND mr.tenant_id = tm.tenant_id
        JOIN public.roles r ON r.id = mr.role_id
        JOIN public.role_permissions rp ON rp.role_id = r.id
        JOIN public.permissions p ON p.id = rp.permission_id
        WHERE tm.tenant_id = v_tenant_id AND tm.user_id = v_user_id AND tm.status = 'active'
          AND mr.organization_id IS NULL
          AND p.code = pc
    )
    LIMIT 1;
    IF v_missing IS NOT NULL THEN
        RAISE EXCEPTION 'Actor cannot grant unheld permission: %', v_missing USING ERRCODE = '42501';
    END IF;

    DELETE FROM public.role_permissions rp WHERE rp.role_id = p_role_id;
    INSERT INTO public.role_permissions (role_id, permission_id)
    SELECT p_role_id, p.id
    FROM public.permissions p
    WHERE p.code = ANY(COALESCE(p_permission_codes, ARRAY[]::TEXT[]));

    UPDATE public.tenant_memberships tm
    SET auth_version = tm.auth_version + 1, updated_at = pg_catalog.now()
    WHERE tm.tenant_id = v_tenant_id
      AND tm.id IN (
          SELECT mr.membership_id FROM public.membership_roles mr
          WHERE mr.tenant_id = v_tenant_id AND mr.role_id = p_role_id
      );

    PERFORM erp_auth.write_internal_audit(
        v_tenant_id, v_user_id, 'auth.role.permissions_updated', 'INFO',
        'role', p_role_id, NULL, NULL, '{}'::jsonb
    );
END;
$$;
ALTER FUNCTION erp_auth.set_custom_role_permissions(UUID, UUID, TEXT[]) OWNER TO erp_auth_definer;
REVOKE ALL ON FUNCTION erp_auth.set_custom_role_permissions(UUID, UUID, TEXT[])
    FROM PUBLIC, erp_provisioner, erp_provision_definer;
GRANT EXECUTE ON FUNCTION erp_auth.set_custom_role_permissions(UUID, UUID, TEXT[]) TO erp_app;

-- ============================================================================
-- 16. erp_auth.create_invitation (inspects actual target role_permissions)
-- ============================================================================
CREATE OR REPLACE FUNCTION erp_auth.create_invitation(
    p_session_id        UUID,
    p_actor_user_id     UUID,
    p_invited_email     TEXT,
    p_role_id           UUID,
    p_org_id            UUID,
    p_invite_token_hash BYTEA,
    p_invite_expires_at TIMESTAMPTZ
)
RETURNS UUID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_tenant_id     UUID;
    v_active_org_id UUID;
    v_norm_email    TEXT := pg_catalog.lower(pg_catalog.btrim(normalize(p_invited_email, NFKC)));
    v_has_perm      BOOLEAN;
    v_is_owner      BOOLEAN;
    v_role_tid      UUID;
    v_role_code     TEXT;
    v_role_sys      BOOLEAN;
    v_role_sens     BOOLEAN;
    v_missing       TEXT;
    v_org_stat      TEXT;
    v_mem_id        UUID;
BEGIN
    SELECT s.active_tenant_id, s.active_org_id INTO v_tenant_id, v_active_org_id
    FROM public.user_sessions s
    WHERE s.id = p_session_id AND s.user_id = p_actor_user_id
      AND s.revoked_at IS NULL AND s.expires_at > pg_catalog.now();
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Invalid or expired session' USING ERRCODE = 'P0001';
    END IF;

    SELECT EXISTS (
        SELECT 1 FROM public.tenant_memberships tm
        JOIN public.membership_roles mr ON mr.membership_id = tm.id AND mr.tenant_id = tm.tenant_id
        JOIN public.roles r ON r.id = mr.role_id
        JOIN public.role_permissions rp ON rp.role_id = r.id
        JOIN public.permissions p ON p.id = rp.permission_id
        WHERE tm.tenant_id = v_tenant_id AND tm.user_id = p_actor_user_id AND tm.status = 'active'
          AND p.code = 'auth:membership:invite'
          AND (
              mr.organization_id IS NULL
              OR (p_org_id IS NOT NULL AND mr.organization_id = p_org_id AND v_active_org_id = p_org_id)
          )
    ) INTO v_has_perm;
    IF NOT v_has_perm THEN
        RAISE EXCEPTION 'Missing scoped permission auth:membership:invite' USING ERRCODE = '42501';
    END IF;

    SELECT r.tenant_id, r.code, r.is_system INTO v_role_tid, v_role_code, v_role_sys
    FROM public.roles r WHERE r.id = p_role_id;
    IF NOT FOUND OR (v_role_tid IS NOT NULL AND v_role_tid <> v_tenant_id) THEN
        RAISE EXCEPTION 'Target role missing or cross-tenant' USING ERRCODE = 'P0001';
    END IF;

    SELECT EXISTS (
        SELECT 1 FROM public.role_permissions rp
        JOIN public.permissions p ON p.id = rp.permission_id
        WHERE rp.role_id = p_role_id
          AND p.code IN (
              'auth:role:create', 'auth:role:manage', 'auth:role:assign',
              'auth:membership:invite', 'auth:membership:manage', 'audit:log:read'
          )
    ) INTO v_role_sens;

    SELECT EXISTS (
        SELECT 1 FROM public.tenant_memberships tm
        JOIN public.membership_roles mr ON mr.membership_id = tm.id AND mr.tenant_id = tm.tenant_id
        JOIN public.roles r ON r.id = mr.role_id
        WHERE tm.tenant_id = v_tenant_id AND tm.user_id = p_actor_user_id AND tm.status = 'active'
          AND mr.organization_id IS NULL AND r.is_system = true AND r.code = 'tenant_owner'
    ) INTO v_is_owner;

    IF (v_role_sens OR (v_role_sys AND v_role_code = 'tenant_owner')) AND NOT v_is_owner THEN
        RAISE EXCEPTION 'Only tenant-wide tenant_owner may invite sensitive roles'
            USING ERRCODE = '42501';
    END IF;
    IF v_role_sys AND v_role_code = 'tenant_owner' AND p_org_id IS NOT NULL THEN
        RAISE EXCEPTION 'tenant_owner role must be tenant-wide (organization_id IS NULL)'
            USING ERRCODE = 'P0001';
    END IF;

    -- Complete permission-inheritance subset check within authorized scope.
    SELECT tp.code INTO v_missing
    FROM public.role_permissions trp
    JOIN public.permissions tp ON tp.id = trp.permission_id
    WHERE trp.role_id = p_role_id
      AND NOT EXISTS (
          SELECT 1 FROM public.tenant_memberships tm
          JOIN public.membership_roles mr ON mr.membership_id = tm.id AND mr.tenant_id = tm.tenant_id
          JOIN public.roles r ON r.id = mr.role_id
          JOIN public.role_permissions rp ON rp.role_id = r.id
          JOIN public.permissions p ON p.id = rp.permission_id
          WHERE tm.tenant_id = v_tenant_id AND tm.user_id = p_actor_user_id AND tm.status = 'active'
            AND p.code = tp.code
            AND (
                mr.organization_id IS NULL
                OR (p_org_id IS NOT NULL AND mr.organization_id = p_org_id AND v_active_org_id = p_org_id)
            )
      )
    LIMIT 1;
    IF v_missing IS NOT NULL THEN
        RAISE EXCEPTION 'Actor cannot invite role containing unheld permission: %', v_missing
            USING ERRCODE = '42501';
    END IF;

    IF p_org_id IS NOT NULL THEN
        SELECT o.status INTO v_org_stat
        FROM public.organizations o
        WHERE o.id = p_org_id AND o.tenant_id = v_tenant_id;
        IF NOT FOUND OR v_org_stat <> 'active' THEN
            RAISE EXCEPTION 'Target organization invalid, cross-tenant, or inactive'
                USING ERRCODE = 'P0001';
        END IF;
    END IF;

    INSERT INTO public.tenant_memberships (
        tenant_id, user_id, invited_email, invite_token_hash, invite_expires_at,
        status, invited_by_user_id
    ) VALUES (
        v_tenant_id, NULL, v_norm_email, p_invite_token_hash, p_invite_expires_at,
        'invited', p_actor_user_id
    ) RETURNING id INTO v_mem_id;

    INSERT INTO public.membership_roles (tenant_id, membership_id, role_id, organization_id)
    VALUES (v_tenant_id, v_mem_id, p_role_id, p_org_id);

    PERFORM erp_auth.write_internal_audit(
        v_tenant_id, p_actor_user_id, 'auth.invite.created', 'INFO',
        'membership', v_mem_id, NULL, NULL, '{}'::jsonb
    );
    RETURN v_mem_id;
END;
$$;
ALTER FUNCTION erp_auth.create_invitation(UUID, UUID, TEXT, UUID, UUID, BYTEA, TIMESTAMPTZ)
    OWNER TO erp_auth_definer;
REVOKE ALL ON FUNCTION erp_auth.create_invitation(UUID, UUID, TEXT, UUID, UUID, BYTEA, TIMESTAMPTZ)
    FROM PUBLIC, erp_provisioner, erp_provision_definer;
GRANT EXECUTE ON FUNCTION erp_auth.create_invitation(UUID, UUID, TEXT, UUID, UUID, BYTEA, TIMESTAMPTZ)
    TO erp_app;

-- ============================================================================
-- 17. erp_auth.revoke_invitation (cross-tenant enforced)
-- ============================================================================
CREATE OR REPLACE FUNCTION erp_auth.revoke_invitation(
    p_session_id    UUID,
    p_actor_user_id UUID,
    p_membership_id UUID
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_tenant_id     UUID;
    v_active_org_id UUID;
    v_has_tenant    BOOLEAN;
    v_has_org       BOOLEAN;
    v_target_tid    UUID;
    v_target_stat   TEXT;
    v_all_in_org    BOOLEAN;
BEGIN
    SELECT s.active_tenant_id, s.active_org_id INTO v_tenant_id, v_active_org_id
    FROM public.user_sessions s
    WHERE s.id = p_session_id AND s.user_id = p_actor_user_id
      AND s.revoked_at IS NULL AND s.expires_at > pg_catalog.now();
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Invalid or expired session' USING ERRCODE = 'P0001';
    END IF;

    SELECT EXISTS (
        SELECT 1 FROM public.tenant_memberships tm
        JOIN public.membership_roles mr ON mr.membership_id = tm.id AND mr.tenant_id = tm.tenant_id
        JOIN public.roles r ON r.id = mr.role_id
        JOIN public.role_permissions rp ON rp.role_id = r.id
        JOIN public.permissions p ON p.id = rp.permission_id
        WHERE tm.tenant_id = v_tenant_id AND tm.user_id = p_actor_user_id AND tm.status = 'active'
          AND mr.organization_id IS NULL
          AND p.code = 'auth:membership:manage'
    ) INTO v_has_tenant;

    SELECT (v_active_org_id IS NOT NULL) AND EXISTS (
        SELECT 1 FROM public.tenant_memberships tm
        JOIN public.membership_roles mr ON mr.membership_id = tm.id AND mr.tenant_id = tm.tenant_id
        JOIN public.roles r ON r.id = mr.role_id
        JOIN public.role_permissions rp ON rp.role_id = r.id
        JOIN public.permissions p ON p.id = rp.permission_id
        WHERE tm.tenant_id = v_tenant_id AND tm.user_id = p_actor_user_id AND tm.status = 'active'
          AND mr.organization_id = v_active_org_id
          AND p.code = 'auth:membership:manage'
    ) INTO v_has_org;

    IF NOT v_has_tenant AND NOT v_has_org THEN
        RAISE EXCEPTION 'Missing scoped permission auth:membership:manage' USING ERRCODE = '42501';
    END IF;

    SELECT tm.tenant_id, tm.status INTO v_target_tid, v_target_stat
    FROM public.tenant_memberships tm WHERE tm.id = p_membership_id FOR UPDATE;
    IF NOT FOUND OR v_target_tid <> v_tenant_id OR v_target_stat <> 'invited' THEN
        RAISE EXCEPTION 'Invitation not found in active tenant or not in invited status'
            USING ERRCODE = 'P0001';
    END IF;

    IF NOT v_has_tenant THEN
        SELECT EXISTS (
            SELECT 1 FROM public.membership_roles mr
            WHERE mr.tenant_id = v_tenant_id AND mr.membership_id = p_membership_id
        ) AND NOT EXISTS (
            SELECT 1 FROM public.membership_roles mr
            WHERE mr.tenant_id = v_tenant_id AND mr.membership_id = p_membership_id
              AND (mr.organization_id IS NULL OR mr.organization_id <> v_active_org_id)
        ) INTO v_all_in_org;
        IF NOT v_all_in_org THEN
            RAISE EXCEPTION 'Org-scoped actor cannot revoke invitation outside active organization'
                USING ERRCODE = '42501';
        END IF;
    END IF;

    UPDATE public.tenant_memberships tm
    SET status = 'revoked', invite_token_hash = NULL, invite_expires_at = NULL,
        updated_at = pg_catalog.now()
    WHERE tm.id = p_membership_id;

    PERFORM erp_auth.write_internal_audit(
        v_tenant_id, p_actor_user_id, 'auth.invite.revoked', 'INFO',
        'membership', p_membership_id, NULL, NULL, '{}'::jsonb
    );
END;
$$;
ALTER FUNCTION erp_auth.revoke_invitation(UUID, UUID, UUID) OWNER TO erp_auth_definer;
REVOKE ALL ON FUNCTION erp_auth.revoke_invitation(UUID, UUID, UUID)
    FROM PUBLIC, erp_provisioner, erp_provision_definer;
GRANT EXECUTE ON FUNCTION erp_auth.revoke_invitation(UUID, UUID, UUID) TO erp_app;

-- ============================================================================
-- 18. erp_auth.update_membership_status (blocks last tenant_owner removal)
-- ============================================================================
CREATE OR REPLACE FUNCTION erp_auth.update_membership_status(
    p_session_id    UUID,
    p_actor_user_id UUID,
    p_membership_id UUID,
    p_new_status    TEXT
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_tenant_id    UUID;
    v_has_perm     BOOLEAN;
    v_target_tid   UUID;
    v_target_uid   UUID;
    v_is_target_ow BOOLEAN;
    v_owner_count  INT;
BEGIN
    IF p_new_status NOT IN ('active', 'suspended', 'revoked') THEN
        RAISE EXCEPTION 'Invalid target membership status: %', p_new_status USING ERRCODE = 'P0001';
    END IF;

    SELECT s.active_tenant_id INTO v_tenant_id
    FROM public.user_sessions s
    WHERE s.id = p_session_id AND s.user_id = p_actor_user_id
      AND s.revoked_at IS NULL AND s.expires_at > pg_catalog.now();
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Invalid or expired session' USING ERRCODE = 'P0001';
    END IF;

    SELECT EXISTS (
        SELECT 1 FROM public.tenant_memberships tm
        JOIN public.membership_roles mr ON mr.membership_id = tm.id AND mr.tenant_id = tm.tenant_id
        JOIN public.roles r ON r.id = mr.role_id
        JOIN public.role_permissions rp ON rp.role_id = r.id
        JOIN public.permissions p ON p.id = rp.permission_id
        WHERE tm.tenant_id = v_tenant_id AND tm.user_id = p_actor_user_id AND tm.status = 'active'
          AND mr.organization_id IS NULL
          AND p.code = 'auth:membership:manage'
    ) INTO v_has_perm;
    IF NOT v_has_perm THEN
        RAISE EXCEPTION 'Missing tenant-wide permission auth:membership:manage' USING ERRCODE = '42501';
    END IF;

    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended(v_tenant_id::text, 1)
    );

    SELECT tm.tenant_id, tm.user_id INTO v_target_tid, v_target_uid
    FROM public.tenant_memberships tm WHERE tm.id = p_membership_id FOR UPDATE;
    IF NOT FOUND OR v_target_tid <> v_tenant_id THEN
        RAISE EXCEPTION 'Membership not found in active tenant' USING ERRCODE = 'P0001';
    END IF;

    IF p_new_status <> 'active' THEN
        SELECT EXISTS (
            SELECT 1 FROM public.membership_roles mr
            JOIN public.roles r ON r.id = mr.role_id
            WHERE mr.tenant_id = v_tenant_id AND mr.membership_id = p_membership_id
              AND mr.organization_id IS NULL AND r.is_system = true AND r.code = 'tenant_owner'
        ) INTO v_is_target_ow;
        IF v_is_target_ow THEN
            SELECT pg_catalog.count(DISTINCT tm.id) INTO v_owner_count
            FROM public.tenant_memberships tm
            JOIN public.membership_roles mr ON mr.membership_id = tm.id AND mr.tenant_id = tm.tenant_id
            JOIN public.roles r ON r.id = mr.role_id
            WHERE tm.tenant_id = v_tenant_id AND tm.status = 'active'
              AND mr.organization_id IS NULL AND r.is_system = true AND r.code = 'tenant_owner';
            IF v_owner_count <= 1 THEN
                RAISE EXCEPTION 'Cannot suspend or revoke the last active tenant_owner'
                    USING ERRCODE = 'P0001';
            END IF;
        END IF;
    END IF;

    UPDATE public.tenant_memberships tm
    SET status = p_new_status, auth_version = tm.auth_version + 1, updated_at = pg_catalog.now()
    WHERE tm.id = p_membership_id;

    IF p_new_status <> 'active' AND v_target_uid IS NOT NULL THEN
        UPDATE public.refresh_tokens rt
        SET revoked_at = COALESCE(rt.revoked_at, pg_catalog.now())
        WHERE rt.session_id IN (
            SELECT s.id FROM public.user_sessions s
            WHERE s.user_id = v_target_uid AND s.active_tenant_id = v_tenant_id
              AND s.revoked_at IS NULL
        );
        UPDATE public.user_sessions s
        SET revoked_at = pg_catalog.now(), revoked_reason = 'membership_' || p_new_status
        WHERE s.user_id = v_target_uid AND s.active_tenant_id = v_tenant_id
          AND s.revoked_at IS NULL;
    END IF;

    PERFORM erp_auth.write_internal_audit(
        v_tenant_id, p_actor_user_id, 'auth.membership.status_changed', 'INFO',
        'membership', p_membership_id, NULL, NULL,
        pg_catalog.jsonb_build_object('new_status', p_new_status)
    );
END;
$$;
ALTER FUNCTION erp_auth.update_membership_status(UUID, UUID, UUID, TEXT) OWNER TO erp_auth_definer;
REVOKE ALL ON FUNCTION erp_auth.update_membership_status(UUID, UUID, UUID, TEXT)
    FROM PUBLIC, erp_provisioner, erp_provision_definer;
GRANT EXECUTE ON FUNCTION erp_auth.update_membership_status(UUID, UUID, UUID, TEXT) TO erp_app;

-- ============================================================================
-- 19. erp_auth.assign_membership_role (cross-tenant + sensitive perm guard)
-- ============================================================================
CREATE OR REPLACE FUNCTION erp_auth.assign_membership_role(
    p_session_id    UUID,
    p_actor_user_id UUID,
    p_membership_id UUID,
    p_role_id       UUID,
    p_org_id        UUID
)
RETURNS UUID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_tenant_id     UUID;
    v_active_org_id UUID;
    v_has_perm      BOOLEAN;
    v_is_owner      BOOLEAN;
    v_mem_tid       UUID;
    v_role_tid      UUID;
    v_role_code     TEXT;
    v_role_sys      BOOLEAN;
    v_role_sens     BOOLEAN;
    v_missing       TEXT;
    v_org_stat      TEXT;
    v_mr_id         UUID;
BEGIN
    SELECT s.active_tenant_id, s.active_org_id INTO v_tenant_id, v_active_org_id
    FROM public.user_sessions s
    WHERE s.id = p_session_id AND s.user_id = p_actor_user_id
      AND s.revoked_at IS NULL AND s.expires_at > pg_catalog.now();
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Invalid or expired session' USING ERRCODE = 'P0001';
    END IF;

    SELECT EXISTS (
        SELECT 1 FROM public.tenant_memberships tm
        JOIN public.membership_roles mr ON mr.membership_id = tm.id AND mr.tenant_id = tm.tenant_id
        JOIN public.roles r ON r.id = mr.role_id
        JOIN public.role_permissions rp ON rp.role_id = r.id
        JOIN public.permissions p ON p.id = rp.permission_id
        WHERE tm.tenant_id = v_tenant_id AND tm.user_id = p_actor_user_id AND tm.status = 'active'
          AND p.code = 'auth:role:assign'
          AND (
              mr.organization_id IS NULL
              OR (p_org_id IS NOT NULL AND mr.organization_id = p_org_id AND v_active_org_id = p_org_id)
          )
    ) INTO v_has_perm;
    IF NOT v_has_perm THEN
        RAISE EXCEPTION 'Missing scoped permission auth:role:assign' USING ERRCODE = '42501';
    END IF;

    SELECT tm.tenant_id INTO v_mem_tid FROM public.tenant_memberships tm WHERE tm.id = p_membership_id;
    IF NOT FOUND OR v_mem_tid <> v_tenant_id THEN
        RAISE EXCEPTION 'Target membership missing or cross-tenant' USING ERRCODE = 'P0001';
    END IF;

    SELECT r.tenant_id, r.code, r.is_system INTO v_role_tid, v_role_code, v_role_sys
    FROM public.roles r WHERE r.id = p_role_id;
    IF NOT FOUND OR (v_role_tid IS NOT NULL AND v_role_tid <> v_tenant_id) THEN
        RAISE EXCEPTION 'Target role missing or cross-tenant' USING ERRCODE = 'P0001';
    END IF;

    SELECT EXISTS (
        SELECT 1 FROM public.role_permissions rp
        JOIN public.permissions p ON p.id = rp.permission_id
        WHERE rp.role_id = p_role_id
          AND p.code IN (
              'auth:role:create', 'auth:role:manage', 'auth:role:assign',
              'auth:membership:invite', 'auth:membership:manage', 'audit:log:read'
          )
    ) INTO v_role_sens;

    SELECT EXISTS (
        SELECT 1 FROM public.tenant_memberships tm
        JOIN public.membership_roles mr ON mr.membership_id = tm.id AND mr.tenant_id = tm.tenant_id
        JOIN public.roles r ON r.id = mr.role_id
        WHERE tm.tenant_id = v_tenant_id AND tm.user_id = p_actor_user_id AND tm.status = 'active'
          AND mr.organization_id IS NULL AND r.is_system = true AND r.code = 'tenant_owner'
    ) INTO v_is_owner;

    IF (v_role_sens OR (v_role_sys AND v_role_code = 'tenant_owner')) AND NOT v_is_owner THEN
        RAISE EXCEPTION 'Only tenant-wide tenant_owner may assign sensitive roles'
            USING ERRCODE = '42501';
    END IF;
    IF v_role_sys AND v_role_code = 'tenant_owner' AND p_org_id IS NOT NULL THEN
        RAISE EXCEPTION 'tenant_owner role must be tenant-wide' USING ERRCODE = 'P0001';
    END IF;

    -- Complete permission-inheritance subset check within authorized scope.
    SELECT tp.code INTO v_missing
    FROM public.role_permissions trp
    JOIN public.permissions tp ON tp.id = trp.permission_id
    WHERE trp.role_id = p_role_id
      AND NOT EXISTS (
          SELECT 1 FROM public.tenant_memberships tm
          JOIN public.membership_roles mr ON mr.membership_id = tm.id AND mr.tenant_id = tm.tenant_id
          JOIN public.roles r ON r.id = mr.role_id
          JOIN public.role_permissions rp ON rp.role_id = r.id
          JOIN public.permissions p ON p.id = rp.permission_id
          WHERE tm.tenant_id = v_tenant_id AND tm.user_id = p_actor_user_id AND tm.status = 'active'
            AND p.code = tp.code
            AND (
                mr.organization_id IS NULL
                OR (p_org_id IS NOT NULL AND mr.organization_id = p_org_id AND v_active_org_id = p_org_id)
            )
      )
    LIMIT 1;
    IF v_missing IS NOT NULL THEN
        RAISE EXCEPTION 'Actor cannot assign role containing unheld permission: %', v_missing
            USING ERRCODE = '42501';
    END IF;

    IF p_org_id IS NOT NULL THEN
        SELECT o.status INTO v_org_stat
        FROM public.organizations o
        WHERE o.id = p_org_id AND o.tenant_id = v_tenant_id;
        IF NOT FOUND OR v_org_stat <> 'active' THEN
            RAISE EXCEPTION 'Target organization invalid, cross-tenant, or inactive'
                USING ERRCODE = 'P0001';
        END IF;
    END IF;

    INSERT INTO public.membership_roles (tenant_id, membership_id, role_id, organization_id)
    VALUES (v_tenant_id, p_membership_id, p_role_id, p_org_id)
    RETURNING id INTO v_mr_id;

    UPDATE public.tenant_memberships tm
    SET auth_version = tm.auth_version + 1, updated_at = pg_catalog.now()
    WHERE tm.id = p_membership_id;

    PERFORM erp_auth.write_internal_audit(
        v_tenant_id, p_actor_user_id, 'auth.role.assigned', 'INFO',
        'membership_role', v_mr_id, NULL, NULL, '{}'::jsonb
    );
    RETURN v_mr_id;
END;
$$;
ALTER FUNCTION erp_auth.assign_membership_role(UUID, UUID, UUID, UUID, UUID) OWNER TO erp_auth_definer;
REVOKE ALL ON FUNCTION erp_auth.assign_membership_role(UUID, UUID, UUID, UUID, UUID)
    FROM PUBLIC, erp_provisioner, erp_provision_definer;
GRANT EXECUTE ON FUNCTION erp_auth.assign_membership_role(UUID, UUID, UUID, UUID, UUID) TO erp_app;

-- ============================================================================
-- 20. erp_auth.revoke_membership_role (blocks last active tenant_owner removal)
-- ============================================================================
CREATE OR REPLACE FUNCTION erp_auth.revoke_membership_role(
    p_session_id         UUID,
    p_actor_user_id      UUID,
    p_membership_role_id UUID
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_tenant_id     UUID;
    v_active_org_id UUID;
    v_has_perm      BOOLEAN;
    v_mr            RECORD;
    v_owner_count   INT;
BEGIN
    SELECT s.active_tenant_id, s.active_org_id INTO v_tenant_id, v_active_org_id
    FROM public.user_sessions s
    WHERE s.id = p_session_id AND s.user_id = p_actor_user_id
      AND s.revoked_at IS NULL AND s.expires_at > pg_catalog.now();
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Invalid or expired session' USING ERRCODE = 'P0001';
    END IF;

    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended(v_tenant_id::text, 1)
    );

    SELECT mr.id, mr.tenant_id, mr.membership_id, mr.organization_id, r.is_system, r.code
    INTO v_mr
    FROM public.membership_roles mr
    JOIN public.roles r ON r.id = mr.role_id
    WHERE mr.id = p_membership_role_id;
    IF NOT FOUND OR v_mr.tenant_id <> v_tenant_id THEN
        RAISE EXCEPTION 'Role assignment not found in active tenant' USING ERRCODE = 'P0001';
    END IF;

    SELECT EXISTS (
        SELECT 1 FROM public.tenant_memberships tm
        JOIN public.membership_roles mr ON mr.membership_id = tm.id AND mr.tenant_id = tm.tenant_id
        JOIN public.roles r ON r.id = mr.role_id
        JOIN public.role_permissions rp ON rp.role_id = r.id
        JOIN public.permissions p ON p.id = rp.permission_id
        WHERE tm.tenant_id = v_tenant_id AND tm.user_id = p_actor_user_id AND tm.status = 'active'
          AND p.code = 'auth:role:assign'
          AND (
              mr.organization_id IS NULL
              OR (v_mr.organization_id IS NOT NULL AND mr.organization_id = v_mr.organization_id AND v_active_org_id = v_mr.organization_id)
          )
    ) INTO v_has_perm;
    IF NOT v_has_perm THEN
        RAISE EXCEPTION 'Missing scoped permission auth:role:assign' USING ERRCODE = '42501';
    END IF;

    IF v_mr.organization_id IS NULL AND v_mr.is_system AND v_mr.code = 'tenant_owner' THEN
        SELECT pg_catalog.count(DISTINCT tm.id) INTO v_owner_count
        FROM public.tenant_memberships tm
        JOIN public.membership_roles mr2 ON mr2.membership_id = tm.id AND mr2.tenant_id = tm.tenant_id
        JOIN public.roles r2 ON r2.id = mr2.role_id
        WHERE tm.tenant_id = v_tenant_id AND tm.status = 'active'
          AND mr2.organization_id IS NULL AND r2.is_system = true AND r2.code = 'tenant_owner';
        IF v_owner_count <= 1 THEN
            RAISE EXCEPTION 'Cannot revoke the last active tenant_owner role'
                USING ERRCODE = 'P0001';
        END IF;
    END IF;

    DELETE FROM public.membership_roles mr WHERE mr.id = p_membership_role_id;

    UPDATE public.tenant_memberships tm
    SET auth_version = tm.auth_version + 1, updated_at = pg_catalog.now()
    WHERE tm.id = v_mr.membership_id;

    PERFORM erp_auth.write_internal_audit(
        v_tenant_id, p_actor_user_id, 'auth.role.revoked', 'INFO',
        'membership_role', p_membership_role_id, NULL, NULL, '{}'::jsonb
    );
END;
$$;
ALTER FUNCTION erp_auth.revoke_membership_role(UUID, UUID, UUID) OWNER TO erp_auth_definer;
REVOKE ALL ON FUNCTION erp_auth.revoke_membership_role(UUID, UUID, UUID)
    FROM PUBLIC, erp_provisioner, erp_provision_definer;
GRANT EXECUTE ON FUNCTION erp_auth.revoke_membership_role(UUID, UUID, UUID) TO erp_app;

-- ============================================================================
-- 21. erp_auth.accept_invite_new_user
-- ============================================================================
CREATE OR REPLACE FUNCTION erp_auth.accept_invite_new_user(
    p_token_hash    BYTEA,
    p_email         TEXT,
    p_password_hash TEXT,
    p_full_name     TEXT
)
RETURNS UUID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_norm_email TEXT := pg_catalog.lower(pg_catalog.btrim(normalize(p_email, NFKC)));
    v_mem        RECORD;
    v_tstat      TEXT;
    v_user_id    UUID;
BEGIN
    SELECT tm.id, tm.tenant_id, tm.invited_email, tm.invite_expires_at, tm.status
    INTO v_mem
    FROM public.tenant_memberships tm
    WHERE tm.invite_token_hash = p_token_hash
    FOR UPDATE;
    IF NOT FOUND OR v_mem.status <> 'invited' OR v_mem.invite_expires_at <= pg_catalog.now() THEN
        RAISE EXCEPTION 'Invalid or expired invitation token' USING ERRCODE = 'P0001';
    END IF;

    SELECT t.status INTO v_tstat FROM public.tenants t WHERE t.id = v_mem.tenant_id;
    IF v_tstat <> 'active' THEN
        RAISE EXCEPTION 'Tenant is not active' USING ERRCODE = 'P0001';
    END IF;
    IF v_norm_email IS DISTINCT FROM v_mem.invited_email THEN
        RAISE EXCEPTION 'Email does not match invitation' USING ERRCODE = 'P0001';
    END IF;
    IF EXISTS (SELECT 1 FROM public.users u WHERE u.email = v_norm_email) THEN
        RAISE EXCEPTION 'Email already registered; use accept_invite_existing_user'
            USING ERRCODE = 'P0001';
    END IF;

    INSERT INTO public.users (email, password_hash, full_name, is_email_verified, status)
    VALUES (v_norm_email, p_password_hash, p_full_name, true, 'active')
    RETURNING id INTO v_user_id;

    UPDATE public.tenant_memberships tm
    SET user_id = v_user_id, status = 'active',
        invite_token_hash = NULL, invite_expires_at = NULL, updated_at = pg_catalog.now()
    WHERE tm.id = v_mem.id;

    PERFORM erp_auth.write_internal_audit(
        v_mem.tenant_id, v_user_id, 'auth.invite.accepted', 'INFO',
        'membership', v_mem.id, NULL, NULL, '{}'::jsonb
    );
    RETURN v_user_id;
END;
$$;
ALTER FUNCTION erp_auth.accept_invite_new_user(BYTEA, TEXT, TEXT, TEXT) OWNER TO erp_auth_definer;
REVOKE ALL ON FUNCTION erp_auth.accept_invite_new_user(BYTEA, TEXT, TEXT, TEXT)
    FROM PUBLIC, erp_provisioner, erp_provision_definer;
GRANT EXECUTE ON FUNCTION erp_auth.accept_invite_new_user(BYTEA, TEXT, TEXT, TEXT) TO erp_app;

-- ============================================================================
-- 22. erp_auth.accept_invite_existing_user (NEVER touches password_hash)
-- ============================================================================
CREATE OR REPLACE FUNCTION erp_auth.accept_invite_existing_user(
    p_token_hash            BYTEA,
    p_session_id            UUID,
    p_authenticated_user_id UUID
)
RETURNS UUID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_mem        RECORD;
    v_tstat      TEXT;
    v_user_email TEXT;
BEGIN
    PERFORM 1 FROM public.user_sessions s
    WHERE s.id = p_session_id AND s.user_id = p_authenticated_user_id
      AND s.revoked_at IS NULL AND s.expires_at > pg_catalog.now();
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Validated active session required for existing-user invite acceptance'
            USING ERRCODE = 'P0001';
    END IF;

    SELECT tm.id, tm.tenant_id, tm.invited_email, tm.invite_expires_at, tm.status
    INTO v_mem
    FROM public.tenant_memberships tm
    WHERE tm.invite_token_hash = p_token_hash
    FOR UPDATE;
    IF NOT FOUND OR v_mem.status <> 'invited' OR v_mem.invite_expires_at <= pg_catalog.now() THEN
        RAISE EXCEPTION 'Invalid or expired invitation token' USING ERRCODE = 'P0001';
    END IF;

    SELECT t.status INTO v_tstat FROM public.tenants t WHERE t.id = v_mem.tenant_id;
    IF v_tstat <> 'active' THEN
        RAISE EXCEPTION 'Tenant is not active' USING ERRCODE = 'P0001';
    END IF;

    SELECT u.email INTO v_user_email FROM public.users u WHERE u.id = p_authenticated_user_id;
    IF NOT FOUND OR v_user_email IS DISTINCT FROM v_mem.invited_email THEN
        RAISE EXCEPTION 'Authenticated user email does not match invitation'
            USING ERRCODE = 'P0001';
    END IF;

    UPDATE public.tenant_memberships tm
    SET user_id = p_authenticated_user_id, status = 'active',
        invite_token_hash = NULL, invite_expires_at = NULL, updated_at = pg_catalog.now()
    WHERE tm.id = v_mem.id;

    PERFORM erp_auth.write_internal_audit(
        v_mem.tenant_id, p_authenticated_user_id, 'auth.invite.accepted', 'INFO',
        'membership', v_mem.id, NULL, NULL, '{}'::jsonb
    );
    RETURN v_mem.id;
END;
$$;
ALTER FUNCTION erp_auth.accept_invite_existing_user(BYTEA, UUID, UUID) OWNER TO erp_auth_definer;
REVOKE ALL ON FUNCTION erp_auth.accept_invite_existing_user(BYTEA, UUID, UUID)
    FROM PUBLIC, erp_provisioner, erp_provision_definer;
GRANT EXECUTE ON FUNCTION erp_auth.accept_invite_existing_user(BYTEA, UUID, UUID) TO erp_app;

-- ============================================================================
-- 23. erp_auth.provision_tenant (owner: erp_provision_definer, EXECUTE: erp_provisioner ONLY)
-- ============================================================================
CREATE OR REPLACE FUNCTION erp_auth.provision_tenant(
    p_slug              TEXT,
    p_name              TEXT,
    p_root_org_code     TEXT,
    p_root_org_name     TEXT,
    p_owner_email       TEXT,
    p_invite_token_hash BYTEA,
    p_invite_expires_at TIMESTAMPTZ
)
RETURNS TABLE(tenant_id UUID, root_org_id UUID, owner_membership_id UUID)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_norm_email TEXT := pg_catalog.lower(pg_catalog.btrim(normalize(p_owner_email, NFKC)));
    v_owner_role UUID;
    v_tid        UUID;
    v_oid        UUID;
    v_mid        UUID;
BEGIN
    SELECT r.id INTO v_owner_role
    FROM public.roles r
    WHERE r.is_system = true AND r.tenant_id IS NULL AND r.code = 'tenant_owner';
    IF NOT FOUND THEN
        RAISE EXCEPTION 'System role tenant_owner is not seeded' USING ERRCODE = 'P0001';
    END IF;

    INSERT INTO public.tenants (slug, name, status)
    VALUES (p_slug, p_name, 'active')
    RETURNING id INTO v_tid;

    INSERT INTO public.organizations (tenant_id, parent_org_id, code, name, is_root, status)
    VALUES (v_tid, NULL, p_root_org_code, p_root_org_name, true, 'active')
    RETURNING id INTO v_oid;

    INSERT INTO public.tenant_memberships (
        tenant_id, user_id, invited_email, invite_token_hash, invite_expires_at, status
    ) VALUES (
        v_tid, NULL, v_norm_email, p_invite_token_hash, p_invite_expires_at, 'invited'
    ) RETURNING id INTO v_mid;

    INSERT INTO public.membership_roles (tenant_id, membership_id, role_id, organization_id)
    VALUES (v_tid, v_mid, v_owner_role, NULL);

    INSERT INTO public.auth_audit_logs (
        tenant_id, actor_user_id, event_type, severity, target_type, target_id, metadata
    ) VALUES (
        v_tid, NULL, 'tenant.provisioned', 'INFO', 'tenant', v_tid,
        pg_catalog.jsonb_build_object('slug', p_slug)
    );

    RETURN QUERY SELECT v_tid, v_oid, v_mid;
END;
$$;
ALTER FUNCTION erp_auth.provision_tenant(TEXT, TEXT, TEXT, TEXT, TEXT, BYTEA, TIMESTAMPTZ)
    OWNER TO erp_provision_definer;
REVOKE ALL ON FUNCTION erp_auth.provision_tenant(TEXT, TEXT, TEXT, TEXT, TEXT, BYTEA, TIMESTAMPTZ)
    FROM PUBLIC, erp_app, erp_auth_definer;
GRANT EXECUTE ON FUNCTION erp_auth.provision_tenant(TEXT, TEXT, TEXT, TEXT, TEXT, BYTEA, TIMESTAMPTZ)
    TO erp_provisioner;
"""

DOWNGRADE_SQL = r"""
DROP FUNCTION IF EXISTS erp_auth.provision_tenant(TEXT, TEXT, TEXT, TEXT, TEXT, BYTEA, TIMESTAMPTZ);
DROP FUNCTION IF EXISTS erp_auth.accept_invite_existing_user(BYTEA, UUID, UUID);
DROP FUNCTION IF EXISTS erp_auth.accept_invite_new_user(BYTEA, TEXT, TEXT, TEXT);
DROP FUNCTION IF EXISTS erp_auth.revoke_membership_role(UUID, UUID, UUID);
DROP FUNCTION IF EXISTS erp_auth.assign_membership_role(UUID, UUID, UUID, UUID, UUID);
DROP FUNCTION IF EXISTS erp_auth.update_membership_status(UUID, UUID, UUID, TEXT);
DROP FUNCTION IF EXISTS erp_auth.revoke_invitation(UUID, UUID, UUID);
DROP FUNCTION IF EXISTS erp_auth.create_invitation(UUID, UUID, TEXT, UUID, UUID, BYTEA, TIMESTAMPTZ);
DROP FUNCTION IF EXISTS erp_auth.set_custom_role_permissions(UUID, UUID, TEXT[]);
DROP FUNCTION IF EXISTS erp_auth.create_custom_role(UUID, TEXT, TEXT, TEXT[]);
DROP FUNCTION IF EXISTS erp_auth.change_password(UUID, TEXT, TEXT, INET);
DROP FUNCTION IF EXISTS erp_auth.switch_session_tenant(UUID, UUID, UUID, UUID);
DROP FUNCTION IF EXISTS erp_auth.revoke_session_by_refresh(BYTEA, TEXT);
DROP FUNCTION IF EXISTS erp_auth.revoke_session(UUID, UUID, TEXT);
DROP FUNCTION IF EXISTS erp_auth.rotate_refresh_token(BYTEA, BYTEA, TIMESTAMPTZ, INET, TEXT);
DROP FUNCTION IF EXISTS erp_auth.create_session(UUID, UUID, UUID, BYTEA, TIMESTAMPTZ, INET, TEXT);
DROP FUNCTION IF EXISTS erp_auth.list_user_memberships(UUID);
DROP FUNCTION IF EXISTS erp_auth.reset_login_failures(UUID);
DROP FUNCTION IF EXISTS erp_auth.record_failed_login(UUID, INET, TEXT);
DROP FUNCTION IF EXISTS erp_auth.lookup_user_for_login(TEXT);
DROP FUNCTION IF EXISTS erp_auth.record_preauth_audit(TEXT, TEXT, INET, JSONB);
DROP FUNCTION IF EXISTS erp_auth.record_auth_audit(UUID, UUID, TEXT, TEXT, UUID, TEXT, INET, JSONB);
DROP FUNCTION IF EXISTS erp_auth.write_internal_audit(UUID, UUID, TEXT, TEXT, TEXT, UUID, TEXT, INET, JSONB);
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)


def downgrade() -> None:
    op.execute(DOWNGRADE_SQL)
