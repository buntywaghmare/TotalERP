"""Live PostgreSQL 18.7 tests for all 23 `erp_auth.*` SECURITY DEFINER functions.

Covers Iteration 001D-B2:
- Catalog audit (count, owners, prosecdef, search_path, EXECUTE grants)
- Tenant provisioning (`provision_tenant`)
- Invitation lifecycle (`create_invitation`, `revoke_invitation`,
  `accept_invite_new_user`, `accept_invite_existing_user`)
- Auth / session / refresh / lockout / password lifecycle
- Custom roles & membership RBAC (cross-tenant, sensitive perms, last owner)
- Split audit functions (`write_internal_audit`, `record_auth_audit`,
  `record_preauth_audit`)
"""

from __future__ import annotations

import hashlib
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from psycopg import errors

ALL_23_FUNCTIONS = frozenset(
    {
        "write_internal_audit",
        "record_auth_audit",
        "record_preauth_audit",
        "lookup_user_for_login",
        "record_failed_login",
        "reset_login_failures",
        "list_user_memberships",
        "create_session",
        "rotate_refresh_token",
        "revoke_session",
        "revoke_session_by_refresh",
        "switch_session_tenant",
        "change_password",
        "create_custom_role",
        "set_custom_role_permissions",
        "create_invitation",
        "revoke_invitation",
        "update_membership_status",
        "assign_membership_role",
        "revoke_membership_role",
        "accept_invite_new_user",
        "accept_invite_existing_user",
        "provision_tenant",
    }
)

APP_EXECUTABLE_20 = ALL_23_FUNCTIONS - {
    "write_internal_audit",
    "provision_tenant",
    "reset_login_failures",
}

DUMMY_ARGON2 = "$argon2id$v=19$m=65536,t=3,p=2$c2FsdHNhbHQ$aGFzaGhhc2hoYXNo"


def _conn(user: str, pw_env: str) -> psycopg.Connection[tuple[object, ...]]:
    host = os.environ.get("ERP_PG_HOST", "").strip()
    port = os.environ.get("ERP_PG_PORT", "").strip()
    dbname = os.environ.get("ERP_PG_DB", "").strip()
    pw = os.environ.get(pw_env, "")
    if not host or not port or not dbname or not pw:
        pytest.fail(f"Missing required PG env vars for {user} ({pw_env}).")
    return psycopg.connect(host=host, port=int(port), dbname=dbname, user=user, password=pw)


def _sha256(tag: str) -> bytes:
    return hashlib.sha256(tag.encode("utf-8")).digest()


def _future(hours: int = 24) -> datetime:
    return datetime.now(UTC) + timedelta(hours=hours)


def _past(hours: int = 1) -> datetime:
    return datetime.now(UTC) - timedelta(hours=hours)


def _provision_and_activate_owner(
    *,
    tag: str,
) -> dict[str, object]:
    """Provision a fresh tenant via erp_provisioner and activate its owner via erp_app."""
    sfx = f"{tag}-{uuid.uuid4().hex[:8]}"
    slug = f"t-{sfx}"
    email = f"owner-{sfx}@example.com"
    invite_hash = _sha256(f"inv-{sfx}")
    refresh_hash = _sha256(f"rt-{sfx}")

    with _conn("erp_provisioner", "ERP_PG_PROVISIONER_PASSWORD") as prov:
        with prov.cursor() as cur:
            cur.execute(
                "SELECT tenant_id, root_org_id, owner_membership_id "
                "FROM erp_auth.provision_tenant(%s, %s, 'ROOT', 'Root Org', %s, %s, %s);",
                (slug, f"Tenant {sfx}", email, invite_hash, _future()),
            )
            row = cur.fetchone()
            assert row is not None
            tenant_id, root_org_id, owner_mem_id = row
        prov.commit()

    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            cur.execute(
                "SELECT erp_auth.accept_invite_new_user(%s, %s, %s, %s);",
                (invite_hash, f"  {email.upper()}  ", DUMMY_ARGON2, f"Owner {sfx}"),
            )
            u_row = cur.fetchone()
            assert u_row is not None
            owner_user_id = u_row[0]

            cur.execute(
                "SELECT session_id, family_id "
                "FROM erp_auth.create_session(%s, %s, %s, %s, %s, '127.0.0.1'::inet, 'pytest');",
                (owner_user_id, tenant_id, root_org_id, refresh_hash, _future()),
            )
            s_row = cur.fetchone()
            assert s_row is not None
            session_id, family_id = s_row
        app.commit()

    return {
        "sfx": sfx,
        "slug": slug,
        "email": email,
        "tenant_id": tenant_id,
        "root_org_id": root_org_id,
        "owner_mem_id": owner_mem_id,
        "owner_user_id": owner_user_id,
        "session_id": session_id,
        "family_id": family_id,
        "refresh_hash": refresh_hash,
    }


def _get_role_id(code: str) -> object:
    with _conn("postgres", "ERP_PG_SUPERPASS") as su:
        with su.cursor() as cur:
            cur.execute(
                "SELECT id FROM public.roles "
                "WHERE is_system = true AND tenant_id IS NULL AND code = %s;",
                (code,),
            )
            row = cur.fetchone()
            assert row is not None
            return row[0]


# ============================================================================
# 1. Catalog Audit — all 23 functions
# ============================================================================


def test_erp_auth_catalog_23_functions_owners_security_definer_and_grants() -> None:
    with _conn("postgres", "ERP_PG_SUPERPASS") as su:
        with su.cursor() as cur:
            cur.execute(
                """
                SELECT
                    p.proname,
                    pg_catalog.pg_get_userbyid(p.proowner) AS owner_name,
                    p.prosecdef,
                    COALESCE(p.proconfig, ARRAY[]::text[]) AS proconfig,
                    p.oid
                FROM pg_catalog.pg_proc p
                JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                WHERE n.nspname = 'erp_auth'
                ORDER BY p.proname;
                """
            )
            rows = cur.fetchall()

            names = {str(r[0]) for r in rows}
            assert len(rows) == 23, (
                f"Expected 23 erp_auth functions, got {len(rows)}: {sorted(names)}"
            )
            assert names == ALL_23_FUNCTIONS

            for name, owner, prosecdef, proconfig, oid in rows:
                assert prosecdef is True, f"{name} must be SECURITY DEFINER"
                assert isinstance(proconfig, list), f"{name} proconfig must be list"
                assert "search_path=pg_catalog, pg_temp" in proconfig, (
                    f"{name} missing safe search_path, got {proconfig!r}"
                )
                if name == "provision_tenant":
                    assert owner == "erp_provision_definer"
                else:
                    assert owner == "erp_auth_definer", f"{name} owner={owner!r}"

                # PUBLIC must NEVER hold EXECUTE on any erp_auth function.
                cur.execute(
                    """
                    SELECT bool_or(acl.privilege_type = 'EXECUTE')
                    FROM pg_catalog.pg_proc p
                    CROSS JOIN LATERAL pg_catalog.aclexplode(
                        COALESCE(p.proacl, pg_catalog.acldefault('f', p.proowner))
                    ) acl
                    WHERE p.oid = %s AND acl.grantee = 0;
                    """,
                    (oid,),
                )
                pub_exec = cur.fetchone()
                assert not (pub_exec and pub_exec[0]), f"PUBLIC must not have EXECUTE on {name}"

                cur.execute(
                    "SELECT pg_catalog.has_function_privilege('erp_app', %s, 'EXECUTE');",
                    (oid,),
                )
                app_exec = cur.fetchone()
                assert app_exec is not None
                if name in APP_EXECUTABLE_20:
                    assert app_exec[0] is True, f"erp_app must have EXECUTE on {name}"
                else:
                    assert app_exec[0] is False, f"erp_app must NOT have EXECUTE on {name}"

                cur.execute(
                    "SELECT pg_catalog.has_function_privilege('erp_provisioner', %s, 'EXECUTE');",
                    (oid,),
                )
                prov_exec = cur.fetchone()
                assert prov_exec is not None
                if name == "provision_tenant":
                    assert prov_exec[0] is True
                else:
                    assert prov_exec[0] is False, f"erp_provisioner must NOT have EXECUTE on {name}"

                if name != "provision_tenant":
                    cur.execute(
                        "SELECT pg_catalog.has_function_privilege("
                        "'erp_provision_definer', %s, 'EXECUTE');",
                        (oid,),
                    )
                    pd_exec = cur.fetchone()
                    assert pd_exec is not None and pd_exec[0] is False, (
                        f"erp_provision_definer must NOT have EXECUTE on {name}"
                    )


# ============================================================================
# 2. Provisioning
# ============================================================================


def test_provision_tenant_atomic_and_denied_to_erp_app() -> None:
    sfx = uuid.uuid4().hex[:8]
    slug = f"prov-{sfx}"
    email = f"first-{sfx}@example.com"
    inv_hash = _sha256(f"prov-inv-{sfx}")

    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute(
                    "SELECT * FROM erp_auth.provision_tenant("
                    "%s, 'Bad', 'ROOT', 'Root', %s, %s, %s);",
                    (slug, email, inv_hash, _future()),
                )
        app.rollback()

    with _conn("erp_provisioner", "ERP_PG_PROVISIONER_PASSWORD") as prov:
        with prov.cursor() as cur:
            cur.execute(
                "SELECT tenant_id, root_org_id, owner_membership_id "
                "FROM erp_auth.provision_tenant("
                "%s, 'Good Corp', 'ROOT', 'Headquarters', %s, %s, %s);",
                (slug, email, inv_hash, _future()),
            )
            row = cur.fetchone()
            assert row is not None
            tid, oid, mid = row
        prov.commit()

    with _conn("postgres", "ERP_PG_SUPERPASS") as su:
        with su.cursor() as cur:
            cur.execute(
                "SELECT is_root, parent_org_id FROM public.organizations WHERE id = %s;",
                (oid,),
            )
            org_row = cur.fetchone()
            assert org_row == (True, None)

            cur.execute(
                "SELECT status, user_id, invited_email FROM public.tenant_memberships "
                "WHERE id = %s;",
                (mid,),
            )
            mem_row = cur.fetchone()
            assert mem_row == ("invited", None, email)

            cur.execute(
                "SELECT r.code, mr.organization_id FROM public.membership_roles mr "
                "JOIN public.roles r ON r.id = mr.role_id WHERE mr.membership_id = %s;",
                (mid,),
            )
            role_row = cur.fetchone()
            assert role_row == ("tenant_owner", None)

            cur.execute(
                "SELECT event_type, severity FROM public.auth_audit_logs "
                "WHERE tenant_id = %s AND event_type = 'tenant.provisioned';",
                (tid,),
            )
            assert cur.fetchone() == ("tenant.provisioned", "INFO")


# ============================================================================
# 3. Invitation lifecycle
# ============================================================================


def test_invite_new_user_validations_and_existing_user_no_password_overwrite() -> None:
    ta = _provision_and_activate_owner(tag="inva")
    tb = _provision_and_activate_owner(tag="invb")
    viewer_role = _get_role_id("org_viewer")

    # Wrong email / expired / reused checks on new-user invite.
    inv_ok_email = f"new-{uuid.uuid4().hex[:8]}@example.com"
    inv_ok_hash = _sha256(f"ok-{inv_ok_email}")
    inv_exp_hash = _sha256(f"exp-{inv_ok_email}")

    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            cur.execute(
                "SELECT erp_auth.create_invitation(%s, %s, %s, %s, %s, %s, %s);",
                (
                    ta["session_id"],
                    ta["owner_user_id"],
                    inv_ok_email,
                    viewer_role,
                    ta["root_org_id"],
                    inv_ok_hash,
                    _future(),
                ),
            )
            cur.execute(
                "SELECT erp_auth.create_invitation(%s, %s, %s, %s, %s, %s, %s);",
                (
                    ta["session_id"],
                    ta["owner_user_id"],
                    f"exp-{inv_ok_email}",
                    viewer_role,
                    ta["root_org_id"],
                    inv_exp_hash,
                    _past(),
                ),
            )
        app.commit()

    # Wrong email rejected.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.RaiseException, match="Email does not match"):
                cur.execute(
                    "SELECT erp_auth.accept_invite_new_user(%s, 'wrong@example.com', %s, 'Wrong');",
                    (inv_ok_hash, DUMMY_ARGON2),
                )
        app.rollback()

    # Expired token rejected.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.RaiseException, match="Invalid or expired"):
                cur.execute(
                    "SELECT erp_auth.accept_invite_new_user(%s, %s, %s, 'Exp');",
                    (inv_exp_hash, f"exp-{inv_ok_email}", DUMMY_ARGON2),
                )
        app.rollback()

    # Valid acceptance clears hash & expiry; reuse fails.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            cur.execute(
                "SELECT erp_auth.accept_invite_new_user(%s, %s, %s, 'New User');",
                (inv_ok_hash, inv_ok_email, DUMMY_ARGON2),
            )
            new_uid = cur.fetchone()
            assert new_uid is not None
        app.commit()

    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.RaiseException, match="Invalid or expired"):
                cur.execute(
                    "SELECT erp_auth.accept_invite_new_user(%s, %s, %s, 'New User');",
                    (inv_ok_hash, inv_ok_email, DUMMY_ARGON2),
                )
        app.rollback()

    # Existing user (owner of Tenant B) invited to Tenant A: new_user must reject,
    # existing_user must require matching session and MUST NOT overwrite password_hash.
    existing_inv_hash = _sha256(f"existing-{uuid.uuid4().hex[:8]}")
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            cur.execute(
                "SELECT erp_auth.create_invitation(%s, %s, %s, %s, %s, %s, %s);",
                (
                    ta["session_id"],
                    ta["owner_user_id"],
                    tb["email"],
                    viewer_role,
                    ta["root_org_id"],
                    existing_inv_hash,
                    _future(),
                ),
            )
        app.commit()

    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.RaiseException, match="already registered"):
                cur.execute(
                    "SELECT erp_auth.accept_invite_new_user(%s, %s, %s, 'Overwrite Attempt');",
                    (
                        existing_inv_hash,
                        tb["email"],
                        "$argon2id$v=19$m=65536,t=3,p=2$overwrite$overwrite",
                    ),
                )
        app.rollback()

    # Mismatched session rejected.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.RaiseException, match="does not match invitation"):
                cur.execute(
                    "SELECT erp_auth.accept_invite_existing_user(%s, %s, %s);",
                    (existing_inv_hash, ta["session_id"], ta["owner_user_id"]),
                )
        app.rollback()

    # Valid existing-user accept preserves original password hash.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            cur.execute(
                "SELECT erp_auth.accept_invite_existing_user(%s, %s, %s);",
                (existing_inv_hash, tb["session_id"], tb["owner_user_id"]),
            )
            assert cur.fetchone() is not None
        app.commit()

    with _conn("postgres", "ERP_PG_SUPERPASS") as su:
        with su.cursor() as cur:
            cur.execute(
                "SELECT password_hash FROM public.users WHERE id = %s;",
                (tb["owner_user_id"],),
            )
            assert cur.fetchone() == (DUMMY_ARGON2,)


def test_create_invitation_blocks_non_owner_sensitive_role_and_revoke_cross_tenant() -> None:
    ta = _provision_and_activate_owner(tag="sensa")
    tb = _provision_and_activate_owner(tag="sensb")
    owner_role = _get_role_id("tenant_owner")
    viewer_role = _get_role_id("org_viewer")

    sfx = uuid.uuid4().hex[:8]
    inviter_email = f"inviter-{sfx}@example.com"
    inviter_hash = _sha256(f"inviter-{sfx}")
    tb_inv_hash = _sha256(f"tbinv-{sfx}")

    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            # Owner creates a custom role holding invite + org:read + audit:log:read.
            cur.execute(
                "SELECT erp_auth.create_custom_role(%s, %s, 'Sensitive Inviter', %s);",
                (
                    ta["session_id"],
                    f"sens_inv_{sfx}",
                    ["auth:membership:invite", "org:read", "audit:log:read"],
                ),
            )
            sens_row = cur.fetchone()
            assert sens_row is not None
            sens_role_id = sens_row[0]

            # Invite & activate non-owner user with that custom role.
            cur.execute(
                "SELECT erp_auth.create_invitation(%s, %s, %s, %s, NULL, %s, %s);",
                (
                    ta["session_id"],
                    ta["owner_user_id"],
                    inviter_email,
                    sens_role_id,
                    inviter_hash,
                    _future(),
                ),
            )
            cur.execute(
                "SELECT erp_auth.accept_invite_new_user(%s, %s, %s, 'Inviter');",
                (inviter_hash, inviter_email, DUMMY_ARGON2),
            )
            iu_row = cur.fetchone()
            assert iu_row is not None
            inviter_uid = iu_row[0]

            cur.execute(
                "SELECT session_id FROM erp_auth.create_session("
                "%s, %s, %s, %s, %s, '127.0.0.1'::inet, 'pytest');",
                (
                    inviter_uid,
                    ta["tenant_id"],
                    ta["root_org_id"],
                    _sha256(f"inv-rt-{sfx}"),
                    _future(),
                ),
            )
            is_row = cur.fetchone()
            assert is_row is not None
            inviter_sid = is_row[0]

            # Tenant B owner creates an invitation in Tenant B.
            cur.execute(
                "SELECT erp_auth.create_invitation(%s, %s, %s, %s, %s, %s, %s);",
                (
                    tb["session_id"],
                    tb["owner_user_id"],
                    f"btarget-{sfx}@example.com",
                    viewer_role,
                    tb["root_org_id"],
                    tb_inv_hash,
                    _future(),
                ),
            )
            tbi_row = cur.fetchone()
            assert tbi_row is not None
            tb_invite_id = tbi_row[0]
        app.commit()

    # Non-owner CAN invite org_viewer.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            cur.execute(
                "SELECT erp_auth.create_invitation(%s, %s, %s, %s, %s, %s, %s);",
                (
                    inviter_sid,
                    inviter_uid,
                    f"v-{sfx}@example.com",
                    viewer_role,
                    ta["root_org_id"],
                    _sha256(f"v-{sfx}"),
                    _future(),
                ),
            )
            assert cur.fetchone() is not None
        app.commit()

    # Non-owner CANNOT invite sensitive custom role.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.InsufficientPrivilege, match="tenant_owner"):
                cur.execute(
                    "SELECT erp_auth.create_invitation(%s, %s, %s, %s, NULL, %s, %s);",
                    (
                        inviter_sid,
                        inviter_uid,
                        f"bad1-{sfx}@example.com",
                        sens_role_id,
                        _sha256(f"b1-{sfx}"),
                        _future(),
                    ),
                )
        app.rollback()

    # Non-owner CANNOT invite tenant_owner.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.InsufficientPrivilege, match="tenant_owner"):
                cur.execute(
                    "SELECT erp_auth.create_invitation(%s, %s, %s, %s, NULL, %s, %s);",
                    (
                        inviter_sid,
                        inviter_uid,
                        f"bad2-{sfx}@example.com",
                        owner_role,
                        _sha256(f"b2-{sfx}"),
                        _future(),
                    ),
                )
        app.rollback()

    # Tenant A owner CANNOT revoke Tenant B's invitation.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.RaiseException, match="active tenant"):
                cur.execute(
                    "SELECT erp_auth.revoke_invitation(%s, %s, %s);",
                    (ta["session_id"], ta["owner_user_id"], tb_invite_id),
                )
        app.rollback()

    # Tenant B owner CAN revoke Tenant B's invitation.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            cur.execute(
                "SELECT erp_auth.revoke_invitation(%s, %s, %s);",
                (tb["session_id"], tb["owner_user_id"], tb_invite_id),
            )
        app.commit()


# ============================================================================
# 4. Auth / lockout / session / refresh / tenant switch / change_password
# ============================================================================


def test_lockout_create_session_and_refresh_reuse_detection() -> None:
    ta = _provision_and_activate_owner(tag="auth")
    tb = _provision_and_activate_owner(tag="authb")

    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            cur.execute(
                "SELECT id, status, failed_login_count FROM erp_auth.lookup_user_for_login(%s);",
                (f"  {str(ta['email']).upper()}  ",),
            )
            assert cur.fetchone() == (ta["owner_user_id"], "active", 0)

            cur.execute(
                "SELECT tenant_id FROM erp_auth.list_user_memberships(%s);",
                (ta["owner_user_id"],),
            )
            assert cur.fetchall() == [(ta["tenant_id"],)]

            for _ in range(5):
                cur.execute(
                    "SELECT erp_auth.record_failed_login(%s, '127.0.0.1'::inet, 'req-lock');",
                    (ta["owner_user_id"],),
                )
        app.commit()

    # Locked user cannot create session.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.RaiseException, match="temporarily locked"):
                cur.execute(
                    "SELECT * FROM erp_auth.create_session("
                    "%s, %s, %s, %s, %s, '127.0.0.1'::inet, 'pytest');",
                    (
                        ta["owner_user_id"],
                        ta["tenant_id"],
                        ta["root_org_id"],
                        _sha256("lock-rt"),
                        _future(),
                    ),
                )
        app.rollback()

    # erp_app CANNOT call reset_login_failures directly (internal-only!).
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute("SELECT erp_auth.reset_login_failures(%s);", (ta["owner_user_id"],))
        app.rollback()

    # Rotate refresh token using Tenant B's unlocked active session.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            rt1 = _sha256(f"rot1-{uuid.uuid4().hex[:8]}")
            rt2 = _sha256(f"rot2-{uuid.uuid4().hex[:8]}")
            rt3 = _sha256(f"rot3-{uuid.uuid4().hex[:8]}")
            cur.execute(
                "SELECT session_id, family_id FROM erp_auth.create_session("
                "%s, %s, %s, %s, %s, '127.0.0.1'::inet, 'pytest');",
                (tb["owner_user_id"], tb["tenant_id"], tb["root_org_id"], rt1, _future()),
            )
            rot_row = cur.fetchone()
            assert rot_row is not None
            rot_sid = rot_row[0]

            # Valid rotation.
            cur.execute(
                "SELECT session_id, reused FROM erp_auth.rotate_refresh_token("
                "%s, %s, %s, '127.0.0.1'::inet, 'r1');",
                (rt1, rt2, _future()),
            )
            assert cur.fetchone() == (rot_sid, False)
        app.commit()

    # Replay of rt1 detects reuse and revokes session + family.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            cur.execute(
                "SELECT session_id, reused FROM erp_auth.rotate_refresh_token("
                "%s, %s, %s, '127.0.0.1'::inet, 'replay');",
                (rt1, rt3, _future()),
            )
            assert cur.fetchone() == (rot_sid, True)
        app.commit()

    with _conn("postgres", "ERP_PG_SUPERPASS") as su:
        with su.cursor() as cur:
            cur.execute(
                "SELECT revoked_reason FROM public.user_sessions WHERE id = %s;",
                (rot_sid,),
            )
            assert cur.fetchone() == ("refresh_reuse_detected",)
            cur.execute(
                "SELECT severity FROM public.auth_audit_logs "
                "WHERE tenant_id = %s AND event_type = 'auth.refresh_reuse_detected';",
                (tb["tenant_id"],),
            )
            assert cur.fetchone() == ("HIGH",)

    # Non-member cannot switch into Tenant A.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.RaiseException, match="active membership"):
                cur.execute(
                    "SELECT * FROM erp_auth.switch_session_tenant(%s, %s, %s, %s);",
                    (tb["session_id"], tb["owner_user_id"], ta["tenant_id"], ta["root_org_id"]),
                )
        app.rollback()


def test_change_password_and_revoke_session_variants() -> None:
    ta = _provision_and_activate_owner(tag="pwd")
    rt_other = _sha256(f"other-{uuid.uuid4().hex[:8]}")
    rt_logout = _sha256(f"logout-{uuid.uuid4().hex[:8]}")
    new_hash = "$argon2id$v=19$m=65536,t=3,p=2$bmV3c2FsdA$bmV3aGFzaA"

    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            cur.execute(
                "SELECT session_id FROM erp_auth.create_session("
                "%s, %s, %s, %s, %s, '127.0.0.1'::inet, 'other');",
                (ta["owner_user_id"], ta["tenant_id"], ta["root_org_id"], rt_other, _future()),
            )
            other_row = cur.fetchone()
            assert other_row is not None
            other_sid = other_row[0]

            cur.execute(
                "SELECT session_id FROM erp_auth.create_session("
                "%s, %s, %s, %s, %s, '127.0.0.1'::inet, 'logout');",
                (ta["owner_user_id"], ta["tenant_id"], ta["root_org_id"], rt_logout, _future()),
            )
            logout_row = cur.fetchone()
            assert logout_row is not None
            logout_sid = logout_row[0]

            cur.execute(
                "SELECT erp_auth.change_password(%s, %s, 'req-pwd', '127.0.0.1'::inet);",
                (ta["session_id"], new_hash),
            )
        app.commit()

    with _conn("postgres", "ERP_PG_SUPERPASS") as su:
        with su.cursor() as cur:
            cur.execute(
                "SELECT password_hash FROM public.users WHERE id = %s;",
                (ta["owner_user_id"],),
            )
            assert cur.fetchone() == (new_hash,)
            cur.execute(
                "SELECT revoked_at IS NULL FROM public.user_sessions WHERE id = %s;",
                (ta["session_id"],),
            )
            assert cur.fetchone() == (True,)
            cur.execute(
                "SELECT revoked_reason FROM public.user_sessions WHERE id = %s;",
                (other_sid,),
            )
            assert cur.fetchone() == ("password_changed",)
            cur.execute(
                "SELECT revoked_reason FROM public.user_sessions WHERE id = %s;",
                (logout_sid,),
            )
            assert cur.fetchone() == ("password_changed",)

    # Direct revoke_session & revoke_session_by_refresh.
    rt_a = _sha256(f"reva-{uuid.uuid4().hex[:8]}")
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            cur.execute(
                "SELECT erp_auth.revoke_session(%s, %s, 'user_logout');",
                (ta["session_id"], ta["owner_user_id"]),
            )
            cur.execute(
                "SELECT session_id FROM erp_auth.create_session("
                "%s, %s, %s, %s, %s, '127.0.0.1'::inet, 'reva');",
                (ta["owner_user_id"], ta["tenant_id"], ta["root_org_id"], rt_a, _future()),
            )
            cur.execute("SELECT erp_auth.revoke_session_by_refresh(%s, 'cookie_logout');", (rt_a,))
        app.commit()


# ============================================================================
# 5. Custom roles & membership RBAC
# ============================================================================


def test_custom_roles_and_last_owner_protection() -> None:
    ta = _provision_and_activate_owner(tag="rbaca")
    tb = _provision_and_activate_owner(tag="rbacb")
    owner_role = _get_role_id("tenant_owner")
    viewer_role = _get_role_id("org_viewer")

    sfx = uuid.uuid4().hex[:8]
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            # Create custom role with non-sensitive permission, then update it.
            cur.execute(
                "SELECT erp_auth.create_custom_role(%s, %s, 'Auditor', %s);",
                (ta["session_id"], f"aud_{sfx}", ["org:read"]),
            )
            role_row = cur.fetchone()
            assert role_row is not None
            custom_role_id = role_row[0]

            cur.execute(
                "SELECT erp_auth.set_custom_role_permissions(%s, %s, %s);",
                (ta["session_id"], custom_role_id, ["org:read", "audit:log:read"]),
            )
        app.commit()

    # Cannot modify system role or cross-tenant role.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.RaiseException, match="custom role"):
                cur.execute(
                    "SELECT erp_auth.set_custom_role_permissions(%s, %s, %s);",
                    (ta["session_id"], viewer_role, ["org:read"]),
                )
        app.rollback()

    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.RaiseException, match="custom role"):
                cur.execute(
                    "SELECT erp_auth.set_custom_role_permissions(%s, %s, %s);",
                    (tb["session_id"], custom_role_id, ["org:read"]),
                )
        app.rollback()

    # Cross-tenant assign_membership_role and update_membership_status blocked.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.RaiseException, match="cross-tenant"):
                cur.execute(
                    "SELECT erp_auth.assign_membership_role(%s, %s, %s, %s, NULL);",
                    (ta["session_id"], ta["owner_user_id"], tb["owner_mem_id"], viewer_role),
                )
        app.rollback()

    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.RaiseException, match="active tenant"):
                cur.execute(
                    "SELECT erp_auth.update_membership_status(%s, %s, %s, 'suspended');",
                    (ta["session_id"], ta["owner_user_id"], tb["owner_mem_id"]),
                )
        app.rollback()

    # Cannot suspend last active tenant_owner.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.RaiseException, match="last active tenant_owner"):
                cur.execute(
                    "SELECT erp_auth.update_membership_status(%s, %s, %s, 'suspended');",
                    (ta["session_id"], ta["owner_user_id"], ta["owner_mem_id"]),
                )
        app.rollback()

    # Cannot revoke last active tenant_owner role assignment.
    with _conn("postgres", "ERP_PG_SUPERPASS") as su:
        with su.cursor() as cur:
            cur.execute(
                "SELECT id FROM public.membership_roles WHERE membership_id = %s AND role_id = %s;",
                (ta["owner_mem_id"], owner_role),
            )
            mr_row = cur.fetchone()
            assert mr_row is not None
            owner_mr_id = mr_row[0]

    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.RaiseException, match="last active tenant_owner"):
                cur.execute(
                    "SELECT erp_auth.revoke_membership_role(%s, %s, %s);",
                    (ta["session_id"], ta["owner_user_id"], owner_mr_id),
                )
        app.rollback()

    # Cross-tenant revoke_membership_role blocked.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.RaiseException, match="active tenant"):
                cur.execute(
                    "SELECT erp_auth.revoke_membership_role(%s, %s, %s);",
                    (tb["session_id"], tb["owner_user_id"], owner_mr_id),
                )
        app.rollback()


# ============================================================================
# 6. Split audit functions
# ============================================================================


def test_split_audit_functions_enforce_allowlists_and_secret_denylist() -> None:
    ta = _provision_and_activate_owner(tag="audit")

    # write_internal_audit is NOT executable by erp_app.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute(
                    "SELECT erp_auth.write_internal_audit("
                    "%s, %s, 'auth.login.succeeded', 'INFO', NULL, NULL, NULL, NULL, '{}'::jsonb);",
                    (ta["tenant_id"], ta["owner_user_id"]),
                )
        app.rollback()

    # record_auth_audit allows ONLY auth.access_denied and blocks secrets.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            cur.execute(
                "SELECT erp_auth.record_auth_audit("
                "%s, %s, 'auth.access_denied', 'org', %s, 'req-1', "
                "'127.0.0.1'::inet, '{\"reason\":\"forbidden\"}'::jsonb);",
                (ta["session_id"], ta["owner_user_id"], ta["root_org_id"]),
            )
        app.commit()

    for forged in ("auth.login.succeeded", "tenancy.org.created"):
        with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
            with app.cursor() as cur:
                with pytest.raises(errors.RaiseException, match="not permitted"):
                    cur.execute(
                        "SELECT erp_auth.record_auth_audit("
                        "%s, %s, %s, 'org', %s, 'req-x', '127.0.0.1'::inet, '{}'::jsonb);",
                        (ta["session_id"], ta["owner_user_id"], forged, ta["root_org_id"]),
                    )
            app.rollback()

    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.RaiseException, match="forbidden secret key"):
                cur.execute(
                    "SELECT erp_auth.record_auth_audit("
                    "%s, %s, 'auth.access_denied', 'org', %s, 'req-s', "
                    "'127.0.0.1'::inet, '{\"password\":\"nope\"}'::jsonb);",
                    (ta["session_id"], ta["owner_user_id"], ta["root_org_id"]),
                )
        app.rollback()

    # record_preauth_audit allows allowlisted events (tenant_id = NULL) and blocks others/secrets.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            cur.execute(
                "SELECT erp_auth.record_preauth_audit("
                "'auth.login.unknown_email', 'req-pa', '127.0.0.1'::inet, "
                "'{\"attempt\":1}'::jsonb);",
            )
        app.commit()

    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.RaiseException, match="not permitted"):
                cur.execute(
                    "SELECT erp_auth.record_preauth_audit("
                    "'auth.login.succeeded', 'req-pa2', '127.0.0.1'::inet, '{}'::jsonb);",
                )
        app.rollback()


# ============================================================================
# 7. Finding A — Organization-Scoped Authorization Boundaries
# ============================================================================


def test_org_scoped_permissions_cannot_act_tenant_wide_or_cross_org() -> None:
    ta = _provision_and_activate_owner(tag="orga")
    tb = _provision_and_activate_owner(tag="orgb")
    viewer_role = _get_role_id("org_viewer")
    sfx = uuid.uuid4().hex[:8]

    # Create org A2 inside Tenant A.
    with _conn("postgres", "ERP_PG_SUPERPASS") as su:
        with su.cursor() as cur:
            cur.execute(
                "INSERT INTO public.organizations (tenant_id, parent_org_id, code, name) "
                "VALUES (%s, %s, %s, 'Org A2') RETURNING id;",
                (ta["tenant_id"], ta["root_org_id"], f"A2-{sfx}"),
            )
            a2_row = cur.fetchone()
            assert a2_row is not None
            org_a2 = a2_row[0]
        su.commit()

    org_a1 = ta["root_org_id"]
    a1_email = f"a1admin-{sfx}@example.com"
    a1_hash = _sha256(f"a1-{sfx}")
    target_email = f"target-{sfx}@example.com"
    target_hash = _sha256(f"tgt-{sfx}")

    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            # Owner creates an org-admin custom role (non-sensitive subset? No, owner grants
            # management perms SCOPED strictly to org_a1!).
            cur.execute(
                "SELECT erp_auth.create_custom_role(%s, %s, 'Org Admin', %s);",
                (
                    ta["session_id"],
                    f"org_admin_{sfx}",
                    [
                        "auth:membership:manage",
                        "auth:membership:invite",
                        "auth:role:create",
                        "auth:role:manage",
                        "auth:role:assign",
                        "org:read",
                    ],
                ),
            )
            oa_row = cur.fetchone()
            assert oa_row is not None
            oa_role = oa_row[0]

            # Assign org_admin STRICTLY to org_a1 (NOT NULL!).
            cur.execute(
                "SELECT erp_auth.create_invitation(%s, %s, %s, %s, %s, %s, %s);",
                (
                    ta["session_id"],
                    ta["owner_user_id"],
                    a1_email,
                    oa_role,
                    org_a1,
                    a1_hash,
                    _future(),
                ),
            )
            cur.execute(
                "SELECT erp_auth.accept_invite_new_user(%s, %s, %s, 'A1 Admin');",
                (a1_hash, a1_email, DUMMY_ARGON2),
            )
            u_row = cur.fetchone()
            assert u_row is not None
            a1_uid = u_row[0]

            cur.execute(
                "SELECT session_id FROM erp_auth.create_session("
                "%s, %s, %s, %s, %s, '127.0.0.1'::inet, 'pytest');",
                (a1_uid, ta["tenant_id"], org_a1, _sha256(f"a1-rt-{sfx}"), _future()),
            )
            s_row = cur.fetchone()
            assert s_row is not None
            a1_sid = s_row[0]

            # Create a target user in Tenant A and an invitation in org_a2 (owned by tenant owner).
            cur.execute(
                "SELECT erp_auth.create_invitation(%s, %s, %s, %s, %s, %s, %s);",
                (
                    ta["session_id"],
                    ta["owner_user_id"],
                    target_email,
                    viewer_role,
                    org_a2,
                    target_hash,
                    _future(),
                ),
            )
            ti_row = cur.fetchone()
            assert ti_row is not None
            inv_a2_id = ti_row[0]

            cur.execute(
                "SELECT erp_auth.create_invitation(%s, %s, %s, %s, %s, %s, %s);",
                (
                    ta["session_id"],
                    ta["owner_user_id"],
                    f"active-t-{sfx}@example.com",
                    viewer_role,
                    org_a2,
                    _sha256(f"act-t-{sfx}"),
                    _future(),
                ),
            )
            at_row = cur.fetchone()
            assert at_row is not None
            active_target_mem_id = at_row[0]
            cur.execute(
                "SELECT erp_auth.accept_invite_new_user(%s, %s, %s, 'Target');",
                (_sha256(f"act-t-{sfx}"), f"active-t-{sfx}@example.com", DUMMY_ARGON2),
            )
        app.commit()

    # 1. A1 admin CANNOT create/modify tenant-wide custom roles.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.InsufficientPrivilege, match="tenant-wide"):
                cur.execute(
                    "SELECT erp_auth.create_custom_role(%s, %s, 'Bad', %s);",
                    (a1_sid, f"bad_role_{sfx}", ["org:read"]),
                )
        app.rollback()

    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.InsufficientPrivilege, match="tenant-wide"):
                cur.execute(
                    "SELECT erp_auth.set_custom_role_permissions(%s, %s, %s);",
                    (a1_sid, oa_role, ["org:read"]),
                )
        app.rollback()

    # 2. A1 admin CANNOT suspend tenant-wide membership.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.InsufficientPrivilege, match="tenant-wide"):
                cur.execute(
                    "SELECT erp_auth.update_membership_status(%s, %s, %s, 'suspended');",
                    (a1_sid, a1_uid, active_target_mem_id),
                )
        app.rollback()

    # 3. A1 admin CANNOT invite or assign roles in org_a2 OR tenant-wide (NULL).
    for bad_org in (org_a2, None):
        with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
            with app.cursor() as cur:
                with pytest.raises(errors.InsufficientPrivilege, match="scoped permission"):
                    cur.execute(
                        "SELECT erp_auth.assign_membership_role(%s, %s, %s, %s, %s);",
                        (a1_sid, a1_uid, active_target_mem_id, viewer_role, bad_org),
                    )
            app.rollback()

        with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
            with app.cursor() as cur:
                with pytest.raises(errors.InsufficientPrivilege, match="scoped permission"):
                    cur.execute(
                        "SELECT erp_auth.create_invitation(%s, %s, %s, %s, %s, %s, %s);",
                        (
                            a1_sid,
                            a1_uid,
                            f"x-{uuid.uuid4().hex[:6]}@example.com",
                            viewer_role,
                            bad_org,
                            _sha256(uuid.uuid4().hex),
                            _future(),
                        ),
                    )
            app.rollback()

    # 4. A1 admin CANNOT revoke invitation in org_a2.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.InsufficientPrivilege, match="outside active organization"):
                cur.execute(
                    "SELECT erp_auth.revoke_invitation(%s, %s, %s);",
                    (a1_sid, a1_uid, inv_a2_id),
                )
        app.rollback()

    # 5. A1 admin CANNOT revoke Tenant B membership or touch Tenant B.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.RaiseException, match="active tenant"):
                cur.execute(
                    "SELECT erp_auth.revoke_invitation(%s, %s, %s);",
                    (a1_sid, a1_uid, tb["owner_mem_id"]),
                )
        app.rollback()

    # 6. A1 admin CAN invite, revoke invitation, assign & revoke org_viewer INSIDE org_a1!
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            cur.execute(
                "SELECT erp_auth.create_invitation(%s, %s, %s, %s, %s, %s, %s);",
                (
                    a1_sid,
                    a1_uid,
                    f"a1ok-{sfx}@example.com",
                    viewer_role,
                    org_a1,
                    _sha256(f"a1ok-{sfx}"),
                    _future(),
                ),
            )
            ok_inv_row = cur.fetchone()
            assert ok_inv_row is not None
            cur.execute(
                "SELECT erp_auth.revoke_invitation(%s, %s, %s);",
                (a1_sid, a1_uid, ok_inv_row[0]),
            )
            cur.execute(
                "SELECT erp_auth.assign_membership_role(%s, %s, %s, %s, %s);",
                (a1_sid, a1_uid, active_target_mem_id, viewer_role, org_a1),
            )
            mr_row = cur.fetchone()
            assert mr_row is not None
            cur.execute(
                "SELECT erp_auth.revoke_membership_role(%s, %s, %s);",
                (a1_sid, a1_uid, mr_row[0]),
            )
        app.commit()


# ============================================================================
# 8. Finding B — Complete Permission-Inheritance Subset Check
# ============================================================================


def test_role_assignment_and_invite_enforce_complete_permission_subset() -> None:
    ta = _provision_and_activate_owner(tag="sub")
    viewer_role = _get_role_id("org_viewer")  # holds org:read
    sfx = uuid.uuid4().hex[:8]
    actor_email = f"subactor-{sfx}@example.com"
    actor_hash = _sha256(f"subact-{sfx}")
    target_email = f"subtgt-{sfx}@example.com"
    target_hash = _sha256(f"subtgt-{sfx}")

    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            # Role holds assign + invite, but DOES NOT hold org:read!
            cur.execute(
                "SELECT erp_auth.create_custom_role(%s, %s, 'Delegator', %s);",
                (
                    ta["session_id"],
                    f"deleg_{sfx}",
                    ["auth:role:assign", "auth:membership:invite"],
                ),
            )
            del_row = cur.fetchone()
            assert del_row is not None
            deleg_role = del_row[0]

            cur.execute(
                "SELECT erp_auth.create_invitation(%s, %s, %s, %s, %s, %s, %s);",
                (
                    ta["session_id"],
                    ta["owner_user_id"],
                    actor_email,
                    deleg_role,
                    ta["root_org_id"],
                    actor_hash,
                    _future(),
                ),
            )
            cur.execute(
                "SELECT erp_auth.accept_invite_new_user(%s, %s, %s, 'Delegator');",
                (actor_hash, actor_email, DUMMY_ARGON2),
            )
            au_row = cur.fetchone()
            assert au_row is not None
            actor_uid = au_row[0]

            cur.execute(
                "SELECT session_id FROM erp_auth.create_session("
                "%s, %s, %s, %s, %s, '127.0.0.1'::inet, 'pytest');",
                (actor_uid, ta["tenant_id"], ta["root_org_id"], _sha256(f"drt-{sfx}"), _future()),
            )
            as_row = cur.fetchone()
            assert as_row is not None
            actor_sid = as_row[0]

            cur.execute(
                "SELECT erp_auth.create_invitation(%s, %s, %s, %s, %s, %s, %s);",
                (
                    ta["session_id"],
                    ta["owner_user_id"],
                    target_email,
                    viewer_role,
                    ta["root_org_id"],
                    target_hash,
                    _future(),
                ),
            )
            tm_row = cur.fetchone()
            assert tm_row is not None
            target_mem_id = tm_row[0]
        app.commit()

    # Delegator lacks org:read -> MUST fail on BOTH create_invitation AND assign_membership_role.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.InsufficientPrivilege, match="unheld permission: org:read"):
                cur.execute(
                    "SELECT erp_auth.create_invitation(%s, %s, %s, %s, %s, %s, %s);",
                    (
                        actor_sid,
                        actor_uid,
                        f"esc1-{sfx}@example.com",
                        viewer_role,
                        ta["root_org_id"],
                        _sha256(f"esc1-{sfx}"),
                        _future(),
                    ),
                )
        app.rollback()

    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.InsufficientPrivilege, match="unheld permission: org:read"):
                cur.execute(
                    "SELECT erp_auth.assign_membership_role(%s, %s, %s, %s, %s);",
                    (actor_sid, actor_uid, target_mem_id, viewer_role, ta["root_org_id"]),
                )
        app.rollback()


# ============================================================================
# 9. Findings D & E — Two-Connection Concurrency Tests
# ============================================================================


def test_concurrent_last_owner_and_refresh_replay() -> None:
    ta = _provision_and_activate_owner(tag="conc")
    owner_role = _get_role_id("tenant_owner")
    sfx = uuid.uuid4().hex[:8]
    o2_email = f"owner2-{sfx}@example.com"
    o2_hash = _sha256(f"o2-{sfx}")

    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            cur.execute(
                "SELECT erp_auth.create_invitation(%s, %s, %s, %s, NULL, %s, %s);",
                (ta["session_id"], ta["owner_user_id"], o2_email, owner_role, o2_hash, _future()),
            )
            m2_row = cur.fetchone()
            assert m2_row is not None
            o2_mem_id = m2_row[0]
            cur.execute(
                "SELECT erp_auth.accept_invite_new_user(%s, %s, %s, 'Owner 2');",
                (o2_hash, o2_email, DUMMY_ARGON2),
            )
            u2_row = cur.fetchone()
            assert u2_row is not None
            o2_uid = u2_row[0]
            cur.execute(
                "SELECT session_id FROM erp_auth.create_session("
                "%s, %s, %s, %s, %s, '127.0.0.1'::inet, 'pytest');",
                (o2_uid, ta["tenant_id"], ta["root_org_id"], _sha256(f"o2-rt-{sfx}"), _future()),
            )
            s2_row = cur.fetchone()
            assert s2_row is not None
            o2_sid = s2_row[0]
        app.commit()

    with _conn("postgres", "ERP_PG_SUPERPASS") as su:
        with su.cursor() as cur:
            cur.execute(
                "SELECT id FROM public.membership_roles WHERE membership_id = %s AND role_id = %s;",
                (ta["owner_mem_id"], owner_role),
            )
            mr1 = cur.fetchone()
            assert mr1 is not None
            cur.execute(
                "SELECT id FROM public.membership_roles WHERE membership_id = %s AND role_id = %s;",
                (o2_mem_id, owner_role),
            )
            mr2 = cur.fetchone()
            assert mr2 is not None
            mr1_id, mr2_id = mr1[0], mr2[0]

    # Case 1: Deterministic advisory-lock contention proof for mutual owner revocation.
    def _wait_for_blocked_locks(lock_kind: str, expected: int = 2) -> int:
        deadline = time.monotonic() + 10.0
        with _conn("postgres", "ERP_PG_SUPERPASS") as obs:
            while time.monotonic() < deadline:
                with obs.cursor() as cur:
                    if lock_kind == "advisory":
                        cur.execute(
                            "SELECT count(*) FROM pg_catalog.pg_locks "
                            "WHERE locktype = 'advisory' AND NOT granted;"
                        )
                    else:
                        cur.execute(
                            "SELECT count(*) FROM pg_catalog.pg_stat_activity "
                            "WHERE wait_event_type = 'Lock' "
                            "AND query LIKE '%%rotate_refresh_token%%';"
                        )
                    row = cur.fetchone()
                    seen = int(str(row[0])) if row else 0
                    if seen >= expected:
                        return seen
                time.sleep(0.05)
        return 0

    def _revoke_owner(sid: object, uid: object, mr_id: object) -> str:
        with _conn("erp_app", "ERP_PG_APP_PASSWORD") as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT erp_auth.revoke_membership_role(%s, %s, %s);",
                        (sid, uid, mr_id),
                    )
                conn.commit()
                return "ok"
            except (errors.RaiseException, errors.InsufficientPrivilege) as exc:
                conn.rollback()
                return str(exc)

    with _conn("postgres", "ERP_PG_SUPERPASS") as holder:
        with holder.cursor() as cur:
            cur.execute(
                "SELECT pg_catalog.pg_advisory_xact_lock("
                "pg_catalog.hashtextextended(%s::text, 1));",
                (str(ta["tenant_id"]),),
            )
        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_revoke_owner, ta["session_id"], ta["owner_user_id"], mr2_id)
            f2 = pool.submit(_revoke_owner, o2_sid, o2_uid, mr1_id)
            blocked_advisory = _wait_for_blocked_locks("advisory", expected=2)
            assert blocked_advisory >= 2, (
                f"Expected >=2 concurrent advisory lock waiters, saw {blocked_advisory}"
            )
            holder.commit()
            outcomes = [f1.result(), f2.result()]

    assert outcomes.count("ok") == 1, f"Expected exactly 1 owner revoke to succeed: {outcomes}"
    assert any(
        "last active tenant_owner" in o or "Missing scoped permission auth:role:assign" in o
        for o in outcomes
    ), outcomes

    with _conn("postgres", "ERP_PG_SUPERPASS") as su:
        with su.cursor() as cur:
            cur.execute(
                "SELECT count(DISTINCT tm.id) FROM public.tenant_memberships tm "
                "JOIN public.membership_roles mr ON mr.membership_id = tm.id "
                "AND mr.tenant_id = tm.tenant_id "
                "JOIN public.roles r ON r.id = mr.role_id "
                "WHERE tm.tenant_id = %s AND tm.status = 'active' "
                "AND mr.organization_id IS NULL "
                "AND r.is_system = true AND r.code = 'tenant_owner';",
                (ta["tenant_id"],),
            )
            assert cur.fetchone() == (1,)

    # Case 2: Deterministic row-lock contention proof for simultaneous refresh replay.
    shared_rt = _sha256(f"race-rt-{sfx}")
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            cur.execute(
                "SELECT session_id FROM erp_auth.create_session("
                "%s, %s, %s, %s, %s, '127.0.0.1'::inet, 'race');",
                (ta["owner_user_id"], ta["tenant_id"], ta["root_org_id"], shared_rt, _future()),
            )
            race_row = cur.fetchone()
            assert race_row is not None
            race_sid = race_row[0]
        app.commit()

    def _rotate(tag: str) -> bool:
        with _conn("erp_app", "ERP_PG_APP_PASSWORD") as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT reused FROM erp_auth.rotate_refresh_token("
                    "%s, %s, %s, '127.0.0.1'::inet, %s);",
                    (shared_rt, _sha256(f"new-{tag}-{sfx}"), _future(), tag),
                )
                row = cur.fetchone()
                assert row is not None
                reused = bool(row[0])
            conn.commit()
            return reused

    with _conn("postgres", "ERP_PG_SUPERPASS") as rt_holder:
        with rt_holder.cursor() as cur:
            cur.execute(
                "SELECT id FROM public.refresh_tokens WHERE token_hash = %s FOR UPDATE;",
                (shared_rt,),
            )
            assert cur.fetchone() is not None
        with ThreadPoolExecutor(max_workers=2) as pool:
            r1 = pool.submit(_rotate, "t1")
            r2 = pool.submit(_rotate, "t2")
            blocked_rt = _wait_for_blocked_locks("row", expected=2)
            assert blocked_rt >= 2, (
                f"Expected >=2 concurrent refresh row-lock waiters, saw {blocked_rt}"
            )
            rt_holder.commit()
            reused_flags = sorted([r1.result(), r2.result()])

    assert reused_flags == [False, True], f"Expected [False, True], got {reused_flags}"
    with _conn("postgres", "ERP_PG_SUPERPASS") as su:
        with su.cursor() as cur:
            cur.execute(
                "SELECT revoked_reason FROM public.user_sessions WHERE id = %s;",
                (race_sid,),
            )
            assert cur.fetchone() == ("refresh_reuse_detected",)
            cur.execute(
                "SELECT severity FROM public.auth_audit_logs "
                "WHERE tenant_id = %s AND event_type = 'auth.refresh_reuse_detected';",
                (ta["tenant_id"],),
            )
            assert cur.fetchone() == ("HIGH",)


# ============================================================================
# 10. Finding F — Invitation Email Unicode / NFKC Normalization
# ============================================================================


def test_invite_email_unicode_nfkc_normalization() -> None:
    ta = _provision_and_activate_owner(tag="nfkc")
    viewer_role = _get_role_id("org_viewer")
    sfx = uuid.uuid4().hex[:8]
    # Fullwidth 'Ａ' (U+FF21) + decomposed 'e\u0301' (e + combining acute) -> 'a...é'
    raw_invite = f"  \uff21lice.caf\u0065\u0301.{sfx}@EXAMPLE.COM  "
    canonical = f"alice.caf\u00e9.{sfx}@example.com"
    inv_hash = _sha256(f"nfkc-{sfx}")

    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            cur.execute(
                "SELECT erp_auth.create_invitation(%s, %s, %s, %s, %s, %s, %s);",
                (
                    ta["session_id"],
                    ta["owner_user_id"],
                    raw_invite,
                    viewer_role,
                    ta["root_org_id"],
                    inv_hash,
                    _future(),
                ),
            )
            inv_row = cur.fetchone()
            assert inv_row is not None
            inv_id = inv_row[0]
        app.commit()

    with _conn("postgres", "ERP_PG_SUPERPASS") as su:
        with su.cursor() as cur:
            cur.execute(
                "SELECT invited_email FROM public.tenant_memberships WHERE id = %s;",
                (inv_id,),
            )
            assert cur.fetchone() == (canonical,)

    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            cur.execute(
                "SELECT erp_auth.accept_invite_new_user(%s, %s, %s, 'Alice Cafe');",
                (inv_hash, canonical, DUMMY_ARGON2),
            )
            assert cur.fetchone() is not None
        app.commit()
