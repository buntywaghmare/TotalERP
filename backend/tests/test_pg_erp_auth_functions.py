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
import uuid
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

APP_EXECUTABLE_21 = ALL_23_FUNCTIONS - {"write_internal_audit", "provision_tenant"}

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
                if name in APP_EXECUTABLE_21:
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
            # Owner creates a custom role holding auth:membership:invite + audit:log:read.
            cur.execute(
                "SELECT erp_auth.create_custom_role(%s, %s, 'Sensitive Inviter', %s);",
                (ta["session_id"], f"sens_inv_{sfx}", ["auth:membership:invite", "audit:log:read"]),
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

    # Reset lockout allows session creation.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            cur.execute("SELECT erp_auth.reset_login_failures(%s);", (ta["owner_user_id"],))
            rt1 = _sha256(f"rot1-{uuid.uuid4().hex[:8]}")
            rt2 = _sha256(f"rot2-{uuid.uuid4().hex[:8]}")
            rt3 = _sha256(f"rot3-{uuid.uuid4().hex[:8]}")
            cur.execute(
                "SELECT session_id, family_id FROM erp_auth.create_session("
                "%s, %s, %s, %s, %s, '127.0.0.1'::inet, 'pytest');",
                (ta["owner_user_id"], ta["tenant_id"], ta["root_org_id"], rt1, _future()),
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
                (ta["tenant_id"],),
            )
            assert cur.fetchone() == ("HIGH",)

    # Non-member cannot switch into Tenant B.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app:
        with app.cursor() as cur:
            with pytest.raises(errors.RaiseException, match="active membership"):
                cur.execute(
                    "SELECT * FROM erp_auth.switch_session_tenant(%s, %s, %s, %s);",
                    (ta["session_id"], ta["owner_user_id"], tb["tenant_id"], tb["root_org_id"]),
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
