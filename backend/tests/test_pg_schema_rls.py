"""Live PostgreSQL 18.7 schema, trigger, privilege & RLS tests (Iteration 001D-B1-R1).

Exercises Alembic migration `0001_auth_rls_foundation` against a fresh disposable
PostgreSQL 18.7 database (ERP_PG_HOST / ERP_PG_PORT / ERP_PG_DB supplied by runner).
"""

from __future__ import annotations

import hashlib
import os
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from psycopg import errors

ALL_TABLES = (
    "tenants",
    "organizations",
    "users",
    "tenant_memberships",
    "permissions",
    "roles",
    "role_permissions",
    "membership_roles",
    "user_sessions",
    "refresh_tokens",
    "auth_audit_logs",
)

TENANT_SCOPED_TABLES_FOR_APP = (
    "tenants",
    "organizations",
    "tenant_memberships",
    "membership_roles",
    "auth_audit_logs",
)


def _conn(user: str, pw_env: str) -> psycopg.Connection[tuple[object, ...]]:
    host = os.environ.get("ERP_PG_HOST", "").strip()
    port = os.environ.get("ERP_PG_PORT", "").strip()
    dbname = os.environ.get("ERP_PG_DB", "").strip()
    pw = os.environ.get(pw_env, "")
    if not host or not port or not dbname or not pw:
        pytest.fail(f"Missing required PG env vars for {user} ({pw_env}).")
    return psycopg.connect(host=host, port=int(port), dbname=dbname, user=user, password=pw)


def _seed_two_tenants(cur: psycopg.Cursor[tuple[object, ...]]) -> dict[str, object]:
    """Create Tenant A + Tenant B fixtures cleanly as bootstrap superuser."""
    cur.execute(
        "INSERT INTO public.tenants (slug, name) VALUES ('tenant-alpha-r1', 'Tenant Alpha') "
        "RETURNING id;"
    )
    ta_row = cur.fetchone()
    assert ta_row is not None
    ta_id = ta_row[0]

    cur.execute(
        "INSERT INTO public.tenants (slug, name) VALUES ('tenant-beta-r1', 'Tenant Beta') "
        "RETURNING id;"
    )
    tb_row = cur.fetchone()
    assert tb_row is not None
    tb_id = tb_row[0]

    cur.execute(
        "INSERT INTO public.organizations (tenant_id, code, name, is_root) "
        "VALUES (%s, 'ROOT', 'Alpha Root', true) RETURNING id;",
        (ta_id,),
    )
    ra = cur.fetchone()
    assert ra is not None
    org_a_root = ra[0]

    cur.execute(
        "INSERT INTO public.organizations (tenant_id, parent_org_id, code, name, is_root) "
        "VALUES (%s, %s, 'SUB1', 'Alpha Sub 1', false) RETURNING id;",
        (ta_id, org_a_root),
    )
    sa = cur.fetchone()
    assert sa is not None
    org_a_sub = sa[0]

    cur.execute(
        "INSERT INTO public.organizations (tenant_id, code, name, is_root) "
        "VALUES (%s, 'ROOT', 'Beta Root', true) RETURNING id;",
        (tb_id,),
    )
    rb = cur.fetchone()
    assert rb is not None
    org_b_root = rb[0]

    cur.execute(
        "INSERT INTO public.users (email, password_hash, full_name) "
        "VALUES ('alice-r1@example.com', '$argon2id$v=19$m=65536,t=3,p=2$dummy$hash', 'Alice') "
        "RETURNING id;"
    )
    ua = cur.fetchone()
    assert ua is not None
    user_a = ua[0]

    cur.execute(
        "INSERT INTO public.users (email, password_hash, full_name) "
        "VALUES ('bob-r1@example.com', '$argon2id$v=19$m=65536,t=3,p=2$dummy$hash', 'Bob') "
        "RETURNING id;"
    )
    ub = cur.fetchone()
    assert ub is not None
    user_b = ub[0]

    cur.execute(
        "INSERT INTO public.tenant_memberships (tenant_id, user_id, status) "
        "VALUES (%s, %s, 'active') RETURNING id;",
        (ta_id, user_a),
    )
    ma = cur.fetchone()
    assert ma is not None
    mem_a = ma[0]

    cur.execute(
        "INSERT INTO public.tenant_memberships (tenant_id, user_id, status) "
        "VALUES (%s, %s, 'active') RETURNING id;",
        (tb_id, user_b),
    )
    mb = cur.fetchone()
    assert mb is not None
    mem_b = mb[0]

    return {
        "ta": ta_id,
        "tb": tb_id,
        "org_a_root": org_a_root,
        "org_a_sub": org_a_sub,
        "org_b_root": org_b_root,
        "user_a": user_a,
        "user_b": user_b,
        "mem_a": mem_a,
        "mem_b": mem_b,
    }


def test_all_11_tables_have_enable_and_force_rls() -> None:
    with _conn("postgres", "ERP_PG_SUPERPASS") as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT relname, relrowsecurity, relforcerowsecurity
            FROM pg_catalog.pg_class c
            JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND c.relname = ANY(%s)
            ORDER BY relname;
            """,
            (list(ALL_TABLES),),
        )
        rows = cur.fetchall()

    assert len(rows) == 11
    for relname, rls_on, rls_force in rows:
        assert rls_on is True, f"{relname} missing ENABLE ROW LEVEL SECURITY"
        assert rls_force is True, f"{relname} missing FORCE ROW LEVEL SECURITY"


def test_all_5_integrity_triggers_installed() -> None:
    expected = {
        ("auth_audit_logs", "trg_auth_audit_immutable"),
        ("membership_roles", "trg_membership_roles_scope"),
        ("roles", "trg_roles_immutable_scope"),
        ("organizations", "trg_org_root_immutable"),
        ("organizations", "trg_org_no_cycle"),
    }
    with _conn("postgres", "ERP_PG_SUPERPASS") as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT c.relname, t.tgname
            FROM pg_catalog.pg_trigger t
            JOIN pg_catalog.pg_class c ON c.oid = t.tgrelid
            JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND NOT t.tgisinternal;
            """
        )
        found = {(str(r[0]), str(r[1])) for r in cur.fetchall()}
    assert expected.issubset(found)


def test_system_roles_and_sensitive_permissions_seeded() -> None:
    with _conn("postgres", "ERP_PG_SUPERPASS") as conn, conn.cursor() as cur:
        cur.execute("SELECT code FROM public.roles WHERE is_system = true ORDER BY code;")
        assert [r[0] for r in cur.fetchall()] == ["org_viewer", "tenant_owner"]

        cur.execute(
            """
            SELECT p.code
            FROM public.role_permissions rp
            JOIN public.roles r ON r.id = rp.role_id
            JOIN public.permissions p ON p.id = rp.permission_id
            WHERE r.is_system = true AND r.code = 'tenant_owner'
            ORDER BY p.code;
            """
        )
        perms = {r[0] for r in cur.fetchall()}
        assert {
            "auth:role:create",
            "auth:role:manage",
            "auth:role:assign",
            "auth:membership:invite",
            "auth:membership:manage",
            "audit:log:read",
        }.issubset(perms)


def test_user_sessions_has_no_invite_columns_and_not_null_user_id() -> None:
    with _conn("postgres", "ERP_PG_SUPERPASS") as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT column_name, is_nullable
            FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = 'user_sessions';
            """
        )
        cols = {str(name): str(nullable) for name, nullable in cur.fetchall()}
    assert cols["user_id"] == "NO"
    assert "invited_email" not in cols
    assert "invite_token_hash" not in cols


def test_root_org_integrity_and_cycle_prevention() -> None:
    with _conn("postgres", "ERP_PG_SUPERPASS") as conn:
        with conn.cursor() as cur:
            fx = _seed_two_tenants(cur)
            ta = fx["ta"]
            ra = fx["org_a_root"]
            sa = fx["org_a_sub"]

            with pytest.raises(errors.UniqueViolation):
                with conn.transaction():
                    cur.execute(
                        "INSERT INTO public.organizations (tenant_id, code, name, is_root) "
                        "VALUES (%s, 'ROOT2', 'Dup Root', true);",
                        (ta,),
                    )

            with pytest.raises(errors.CheckViolation):
                with conn.transaction():
                    cur.execute("DELETE FROM public.organizations WHERE id = %s;", (ra,))
            with pytest.raises(errors.CheckViolation):
                with conn.transaction():
                    cur.execute(
                        "UPDATE public.organizations SET is_root = false WHERE id = %s;",
                        (ra,),
                    )
            with pytest.raises(errors.CheckViolation):
                with conn.transaction():
                    cur.execute(
                        "UPDATE public.organizations SET status = 'inactive' WHERE id = %s;",
                        (ra,),
                    )
            with pytest.raises(errors.CheckViolation):
                with conn.transaction():
                    cur.execute(
                        "UPDATE public.organizations SET parent_org_id = %s WHERE id = %s;",
                        (sa, ra),
                    )

            with pytest.raises(errors.ForeignKeyViolation):
                with conn.transaction():
                    cur.execute(
                        "INSERT INTO public.organizations "
                        "(tenant_id, parent_org_id, code, name, is_root) "
                        "VALUES (%s, %s, 'XORG', 'Bad Cross', false);",
                        (ta, fx["org_b_root"]),
                    )

            cur.execute(
                "INSERT INTO public.organizations "
                "(tenant_id, parent_org_id, code, name, is_root) "
                "VALUES (%s, %s, 'SUB2', 'Alpha Sub 2', false) RETURNING id;",
                (ta, sa),
            )
            sub2_row = cur.fetchone()
            assert sub2_row is not None
            with pytest.raises(errors.CheckViolation):
                with conn.transaction():
                    cur.execute(
                        "UPDATE public.organizations SET parent_org_id = %s WHERE id = %s;",
                        (sub2_row[0], sa),
                    )
        conn.rollback()


def test_cross_tenant_role_and_refresh_family_integrity() -> None:
    with _conn("postgres", "ERP_PG_SUPERPASS") as conn:
        with conn.cursor() as cur:
            fx = _seed_two_tenants(cur)
            cur.execute(
                "INSERT INTO public.roles (tenant_id, code, name, is_system) "
                "VALUES (%s, 'beta_role', 'Beta Custom', false) RETURNING id;",
                (fx["tb"],),
            )
            rb_row = cur.fetchone()
            assert rb_row is not None
            role_b = rb_row[0]

            with pytest.raises(errors.CheckViolation):
                with conn.transaction():
                    cur.execute(
                        "INSERT INTO public.membership_roles (tenant_id, membership_id, role_id) "
                        "VALUES (%s, %s, %s);",
                        (fx["ta"], fx["mem_a"], role_b),
                    )

            with pytest.raises(errors.CheckViolation):
                with conn.transaction():
                    cur.execute(
                        "UPDATE public.roles SET tenant_id = %s WHERE id = %s;",
                        (fx["ta"], role_b),
                    )
            with pytest.raises(errors.CheckViolation):
                with conn.transaction():
                    cur.execute(
                        "UPDATE public.roles SET is_system = true WHERE id = %s;",
                        (role_b,),
                    )

            cur.execute(
                "INSERT INTO public.tenant_memberships "
                "(tenant_id, invited_email, invite_token_hash, invite_expires_at, status) "
                "VALUES (%s, 'new-r1@example.com', %s, %s, 'invited') RETURNING id;",
                (
                    fx["ta"],
                    hashlib.sha256(b"tok1-r1").digest(),
                    datetime.now(UTC) + timedelta(hours=24),
                ),
            )
            inv_row = cur.fetchone()
            assert inv_row is not None
            cur.execute(
                "UPDATE public.tenant_memberships "
                "SET status = 'revoked', invite_token_hash = NULL, invite_expires_at = NULL "
                "WHERE id = %s;",
                (inv_row[0],),
            )

            exp = datetime.now(UTC) + timedelta(days=7)
            cur.execute(
                "INSERT INTO public.user_sessions "
                "(user_id, active_tenant_id, refresh_family_id, expires_at) "
                "VALUES (%s, %s, pg_catalog.uuidv7(), %s) RETURNING id, refresh_family_id;",
                (fx["user_a"], fx["ta"], exp),
            )
            s1 = cur.fetchone()
            assert s1 is not None
            cur.execute(
                "INSERT INTO public.user_sessions "
                "(user_id, active_tenant_id, refresh_family_id, expires_at) "
                "VALUES (%s, %s, pg_catalog.uuidv7(), %s) RETURNING id, refresh_family_id;",
                (fx["user_b"], fx["tb"], exp),
            )
            s2 = cur.fetchone()
            assert s2 is not None
            cur.execute(
                "INSERT INTO public.refresh_tokens (session_id, family_id, token_hash, expires_at) "
                "VALUES (%s, %s, %s, %s) RETURNING id;",
                (s2[0], s2[1], hashlib.sha256(b"rt2-r1").digest(), exp),
            )
            rt2_row = cur.fetchone()
            assert rt2_row is not None
            with pytest.raises(errors.ForeignKeyViolation):
                with conn.transaction():
                    cur.execute(
                        "INSERT INTO public.refresh_tokens "
                        "(session_id, family_id, token_hash, expires_at, replaced_by_id) "
                        "VALUES (%s, %s, %s, %s, %s);",
                        (s1[0], s1[1], hashlib.sha256(b"rt1-r1").digest(), exp, rt2_row[0]),
                    )
        conn.rollback()


def test_audit_log_is_immutable() -> None:
    with _conn("postgres", "ERP_PG_SUPERPASS") as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO public.auth_audit_logs (event_type, severity) "
                "VALUES ('auth.login.succeeded', 'INFO') RETURNING id;"
            )
            row = cur.fetchone()
            assert row is not None
            audit_id = row[0]
            with pytest.raises(errors.ObjectNotInPrerequisiteState):
                with conn.transaction():
                    cur.execute(
                        "UPDATE public.auth_audit_logs SET event_type = 'tampered' WHERE id = %s;",
                        (audit_id,),
                    )
            with pytest.raises(errors.ObjectNotInPrerequisiteState):
                with conn.transaction():
                    cur.execute("DELETE FROM public.auth_audit_logs WHERE id = %s;", (audit_id,))
        conn.rollback()


def test_fail_closed_rls_and_cross_tenant_isolation_all_tables() -> None:
    with _conn("postgres", "ERP_PG_SUPERPASS") as admin_conn:
        admin_conn.autocommit = True
        with admin_conn.cursor() as acur:
            fx = _seed_two_tenants(acur)
            exp = datetime.now(UTC) + timedelta(days=7)
            acur.execute(
                "INSERT INTO public.roles (tenant_id, code, name, is_system) "
                "VALUES (%s, 'alpha_custom', 'Alpha Custom', false), "
                "(%s, 'beta_custom', 'Beta Custom', false);",
                (fx["ta"], fx["tb"]),
            )
            acur.execute(
                "INSERT INTO public.user_sessions "
                "(user_id, active_tenant_id, refresh_family_id, expires_at) "
                "VALUES (%s, %s, pg_catalog.uuidv7(), %s), (%s, %s, pg_catalog.uuidv7(), %s);",
                (fx["user_a"], fx["ta"], exp, fx["user_b"], fx["tb"], exp),
            )
            acur.execute(
                "INSERT INTO public.auth_audit_logs (tenant_id, event_type, severity) "
                "VALUES (%s, 'auth.login.succeeded', 'INFO'), "
                "(%s, 'auth.login.succeeded', 'INFO');",
                (fx["ta"], fx["tb"]),
            )
            acur.execute(
                "SELECT id FROM public.roles WHERE is_system = true AND code = 'org_viewer';"
            )
            viewer_row = acur.fetchone()
            assert viewer_row is not None
            acur.execute(
                "INSERT INTO public.membership_roles (tenant_id, membership_id, role_id) "
                "VALUES (%s, %s, %s), (%s, %s, %s);",
                (fx["ta"], fx["mem_a"], viewer_row[0], fx["tb"], fx["mem_b"], viewer_row[0]),
            )

        with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app_conn:
            with app_conn.cursor() as cur:
                # 1. Unset app.tenant_id / app.user_id fails closed on tenant & session tables.
                for tbl in (*TENANT_SCOPED_TABLES_FOR_APP, "users", "user_sessions"):
                    cur.execute(f"SELECT count(*) FROM public.{tbl};")
                    assert cur.fetchone() == (0,), f"{tbl} leaked rows with unset context"

                # 2. Global system roles & permissions remain intentionally visible.
                cur.execute("SELECT count(*) FROM public.permissions;")
                assert int(str((cur.fetchone() or (0,))[0])) >= 8
                cur.execute("SELECT code FROM public.roles ORDER BY code;")
                assert [r[0] for r in cur.fetchall()] == ["org_viewer", "tenant_owner"]

                # 3. Empty string context also fails closed.
                cur.execute("SELECT set_config('app.tenant_id', '', true);")
                cur.execute("SELECT set_config('app.user_id', '', true);")
                for tbl in (*TENANT_SCOPED_TABLES_FOR_APP, "users", "user_sessions"):
                    cur.execute(f"SELECT count(*) FROM public.{tbl};")
                    assert cur.fetchone() == (0,), f"{tbl} leaked rows with empty context"

                # 4. Scoped to Tenant A + User A: sees ONLY Tenant A / User A rows.
                cur.execute("SELECT set_config('app.tenant_id', %s, true);", (str(fx["ta"]),))
                cur.execute("SELECT set_config('app.user_id', %s, true);", (str(fx["user_a"]),))

                cur.execute("SELECT id FROM public.tenants;")
                assert [r[0] for r in cur.fetchall()] == [fx["ta"]]

                cur.execute("SELECT tenant_id FROM public.organizations;")
                orgs = cur.fetchall()
                assert len(orgs) >= 1 and all(r[0] == fx["ta"] for r in orgs)

                cur.execute("SELECT id FROM public.users;")
                assert [r[0] for r in cur.fetchall()] == [fx["user_a"]]

                cur.execute("SELECT tenant_id FROM public.tenant_memberships;")
                assert [r[0] for r in cur.fetchall()] == [fx["ta"]]

                cur.execute("SELECT tenant_id FROM public.membership_roles;")
                assert [r[0] for r in cur.fetchall()] == [fx["ta"]]

                cur.execute("SELECT active_tenant_id, user_id FROM public.user_sessions;")
                assert cur.fetchall() == [(fx["ta"], fx["user_a"])]

                cur.execute("SELECT code FROM public.roles WHERE is_system = false;")
                assert [r[0] for r in cur.fetchall()] == ["alpha_custom"]

                cur.execute("SELECT tenant_id FROM public.auth_audit_logs;")
                assert [r[0] for r in cur.fetchall()] == [fx["ta"]]

                # 5. User A in Tenant B sees 0 sessions (active tenant mismatch).
                cur.execute("SELECT set_config('app.tenant_id', %s, true);", (str(fx["tb"]),))
                cur.execute("SELECT count(*) FROM public.user_sessions;")
                assert cur.fetchone() == (0,)

                # 6. Restore Tenant A: permitted non-root org INSERT works; root/cross-tenant fail.
                cur.execute("SELECT set_config('app.tenant_id', %s, true);", (str(fx["ta"]),))
                cur.execute(
                    "INSERT INTO public.organizations "
                    "(tenant_id, parent_org_id, code, name, is_root) "
                    "VALUES (%s, %s, 'OKSUB', 'Valid Sub', false);",
                    (fx["ta"], fx["org_a_root"]),
                )
                with pytest.raises(errors.InsufficientPrivilege):
                    with app_conn.transaction():
                        cur.execute(
                            "INSERT INTO public.organizations (tenant_id, code, name, is_root) "
                            "VALUES (%s, 'BADROOT', 'Bad', true);",
                            (fx["ta"],),
                        )
                with pytest.raises(errors.InsufficientPrivilege):
                    with app_conn.transaction():
                        cur.execute(
                            "INSERT INTO public.organizations (tenant_id, code, name, is_root) "
                            "VALUES (%s, 'XBAD', 'Cross', false);",
                            (fx["tb"],),
                        )


def test_complete_rev6_privilege_matrix() -> None:
    with _conn("postgres", "ERP_PG_SUPERPASS") as conn, conn.cursor() as cur:
        # 1. PUBLIC holds ZERO privileges on all 11 tables.
        for tbl in ALL_TABLES:
            for priv in ("SELECT", "INSERT", "UPDATE", "DELETE"):
                cur.execute(
                    "SELECT has_table_privilege('public', %s, %s);",
                    (f"public.{tbl}", priv),
                )
                assert cur.fetchone() == (False,), f"PUBLIC unexpectedly has {priv} on {tbl}"

        # 2. erp_provisioner holds ZERO direct privileges on all 11 tables.
        for tbl in ALL_TABLES:
            for priv in ("SELECT", "INSERT", "UPDATE", "DELETE"):
                cur.execute(
                    "SELECT has_table_privilege('erp_provisioner', %s, %s);",
                    (f"public.{tbl}", priv),
                )
                assert cur.fetchone() == (False,), (
                    f"erp_provisioner unexpectedly has {priv} on {tbl}"
                )

        # 3. erp_app sensitive column exclusions & zero access on refresh_tokens.
        for col in ("invite_token_hash", "invite_expires_at"):
            cur.execute(
                "SELECT has_column_privilege("
                "'erp_app', 'public.tenant_memberships', %s, 'SELECT');",
                (col,),
            )
            assert cur.fetchone() == (False,)
        for col in ("password_hash", "failed_login_count", "locked_until"):
            cur.execute(
                "SELECT has_column_privilege('erp_app', 'public.users', %s, 'SELECT');",
                (col,),
            )
            assert cur.fetchone() == (False,)
        for priv in ("SELECT", "INSERT", "UPDATE", "DELETE"):
            cur.execute(
                "SELECT has_table_privilege('erp_app', 'public.refresh_tokens', %s);",
                (priv,),
            )
            assert cur.fetchone() == (False,)

        # 4. erp_app cannot write to restricted tables.
        for tbl in (
            "tenants",
            "users",
            "tenant_memberships",
            "permissions",
            "roles",
            "role_permissions",
            "membership_roles",
            "user_sessions",
            "refresh_tokens",
            "auth_audit_logs",
        ):
            for priv in ("INSERT", "UPDATE", "DELETE"):
                cur.execute(
                    "SELECT has_table_privilege('erp_app', %s, %s);",
                    (f"public.{tbl}", priv),
                )
                assert cur.fetchone() == (False,), f"erp_app unexpectedly has {priv} on {tbl}"

        # 5. erp_auth_definer narrow grants per Rev 6 §2.
        cur.execute(
            "SELECT has_column_privilege("
            "'erp_auth_definer', 'public.users', 'password_hash', 'SELECT'), "
            "has_column_privilege('erp_auth_definer', 'public.users', 'password_hash', 'UPDATE'), "
            "has_table_privilege('erp_auth_definer', 'public.users', 'DELETE'), "
            "has_table_privilege('erp_auth_definer', 'public.auth_audit_logs', 'INSERT'), "
            "has_table_privilege('erp_auth_definer', 'public.auth_audit_logs', 'SELECT'), "
            "has_table_privilege('erp_auth_definer', 'public.refresh_tokens', 'DELETE');"
        )
        assert cur.fetchone() == (True, True, False, True, False, False)

        # 6. erp_provision_definer narrow grants per Rev 6 §2.
        for tbl, expected_ins in (
            ("tenants", True),
            ("organizations", True),
            ("tenant_memberships", True),
            ("membership_roles", True),
            ("auth_audit_logs", True),
            ("users", False),
            ("roles", False),
            ("role_permissions", False),
            ("user_sessions", False),
            ("refresh_tokens", False),
        ):
            cur.execute(
                "SELECT has_table_privilege('erp_provision_definer', %s, 'INSERT');",
                (f"public.{tbl}",),
            )
            assert cur.fetchone() == (expected_ins,), (
                f"erp_provision_definer INSERT mismatch on {tbl}"
            )

        cur.execute(
            "SELECT has_table_privilege("
            "'erp_provision_definer', 'public.auth_audit_logs', 'SELECT'), "
            "has_table_privilege('erp_provision_definer', 'public.users', 'SELECT');"
        )
        assert cur.fetchone() == (False, False)

    # 7. Real runtime denial checks as erp_app.
    with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app_conn:
        app_conn.autocommit = True
        with app_conn.cursor() as cur:
            for stmt in (
                "SELECT invite_token_hash FROM public.tenant_memberships LIMIT 1;",
                "SELECT password_hash FROM public.users LIMIT 1;",
                "SELECT 1 FROM public.refresh_tokens LIMIT 1;",
                "INSERT INTO public.roles (code, name, is_system) VALUES ('x', 'X', false);",
                "INSERT INTO public.auth_audit_logs (event_type, severity) VALUES ('x', 'INFO');",
            ):
                with pytest.raises(errors.InsufficientPrivilege):
                    cur.execute(stmt)
