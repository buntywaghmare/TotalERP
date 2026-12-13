"""Live PostgreSQL 18.7 schema, trigger, privilege & RLS tests (Iteration 001D-B1-R1).

Exercises Alembic migration `0001_auth_rls_foundation` against a fresh disposable
PostgreSQL 18.7 database (ERP_PG_HOST / ERP_PG_PORT / ERP_PG_DB supplied by runner).
"""

from __future__ import annotations

import hashlib
import os
import uuid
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
    """Create isolated Tenant A + Tenant B fixtures with unique slugs/emails."""
    sfx = uuid.uuid4().hex[:8]
    cur.execute(
        "INSERT INTO public.tenants (slug, name) VALUES (%s, 'Tenant Alpha') RETURNING id;",
        (f"tenant-a-{sfx}",),
    )
    ta_row = cur.fetchone()
    assert ta_row is not None
    ta_id = ta_row[0]

    cur.execute(
        "INSERT INTO public.tenants (slug, name) VALUES (%s, 'Tenant Beta') RETURNING id;",
        (f"tenant-b-{sfx}",),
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
        "VALUES (%s, '$argon2id$v=19$m=65536,t=3,p=2$dummy$hash', 'Alice') RETURNING id;",
        (f"alice-{sfx}@example.com",),
    )
    ua = cur.fetchone()
    assert ua is not None
    user_a = ua[0]

    cur.execute(
        "INSERT INTO public.users (email, password_hash, full_name) "
        "VALUES (%s, '$argon2id$v=19$m=65536,t=3,p=2$dummy$hash', 'Bob') RETURNING id;",
        (f"bob-{sfx}@example.com",),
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


def _norm_expr(expr: object) -> str | None:
    if expr is None:
        return None
    s = " ".join(str(expr).lower().split())
    return s.replace(" ", "")


def test_pg_policies_catalog_matches_rev6_contract() -> None:
    # Expected contract derived directly from database-design.md Rev 6 §4.
    # Each entry: (cmd, sorted_roles, normalized_using, normalized_with_check)
    tenant_eq = "(nullif(current_setting('app.tenant_id'::text,true),''::text))::uuid"
    user_eq = "(nullif(current_setting('app.user_id'::text,true),''::text))::uuid"

    expected: dict[tuple[str, str], tuple[str, tuple[str, ...], str | None, str | None]] = {
        ("tenants", "tenants_app_read"): ("SELECT", ("erp_app",), f"(id={tenant_eq})", None),
        ("tenants", "tenants_definer_read"): ("SELECT", ("erp_auth_definer",), "true", None),
        ("tenants", "tenants_prov_insert"): ("INSERT", ("erp_provision_definer",), None, "true"),
        ("tenants", "tenants_prov_select"): ("SELECT", ("erp_provision_definer",), "true", None),
        ("organizations", "org_app_read"): (
            "SELECT",
            ("erp_app",),
            f"(tenant_id={tenant_eq})",
            None,
        ),
        ("organizations", "org_app_insert"): (
            "INSERT",
            ("erp_app",),
            None,
            f"((tenant_id={tenant_eq})and(is_root=false))",
        ),
        ("organizations", "org_app_update"): (
            "UPDATE",
            ("erp_app",),
            f"(tenant_id={tenant_eq})",
            f"(tenant_id={tenant_eq})",
        ),
        ("organizations", "org_definer_read"): ("SELECT", ("erp_auth_definer",), "true", None),
        ("organizations", "org_prov_root"): (
            "INSERT",
            ("erp_provision_definer",),
            None,
            "((is_root=true)and(parent_org_idisnull))",
        ),
        ("organizations", "org_prov_read"): ("SELECT", ("erp_provision_definer",), "true", None),
        ("users", "users_app_read"): (
            "SELECT",
            ("erp_app",),
            (
                f"((id={user_eq})or(exists(select1fromtenant_membershipstm"
                f"where((tm.user_id=users.id)and(tm.tenant_id={tenant_eq})))))"
            ),
            None,
        ),
        ("users", "users_definer_all"): ("ALL", ("erp_auth_definer",), "true", "true"),
        ("tenant_memberships", "tm_app_read"): (
            "SELECT",
            ("erp_app",),
            f"(tenant_id={tenant_eq})",
            None,
        ),
        ("tenant_memberships", "tm_definer_all"): ("ALL", ("erp_auth_definer",), "true", "true"),
        ("tenant_memberships", "tm_prov_invite"): (
            "INSERT",
            ("erp_provision_definer",),
            None,
            "((status='invited'::text)and(user_idisnull))",
        ),
        ("tenant_memberships", "tm_prov_read"): (
            "SELECT",
            ("erp_provision_definer",),
            "true",
            None,
        ),
        ("permissions", "perms_read_all"): (
            "SELECT",
            ("erp_app", "erp_auth_definer", "erp_provision_definer"),
            "true",
            None,
        ),
        ("permissions", "perms_migrator_seed"): ("ALL", ("erp_migrator",), "true", "true"),
        ("roles", "roles_app_read"): (
            "SELECT",
            ("erp_app",),
            f"((tenant_idisnull)or(tenant_id={tenant_eq}))",
            None,
        ),
        ("roles", "roles_definer_read"): ("SELECT", ("erp_auth_definer",), "true", None),
        ("roles", "roles_definer_write"): (
            "ALL",
            ("erp_auth_definer",),
            "(is_system=false)",
            "(is_system=false)",
        ),
        ("roles", "roles_prov_read_sys"): (
            "SELECT",
            ("erp_provision_definer",),
            "((is_system=true)and(tenant_idisnull))",
            None,
        ),
        ("roles", "roles_migrator_seed"): (
            "ALL",
            ("erp_migrator",),
            "((is_system=true)and(tenant_idisnull))",
            "((is_system=true)and(tenant_idisnull))",
        ),
        ("role_permissions", "rp_app_read"): (
            "SELECT",
            ("erp_app",),
            (
                "(exists(select1fromrolesrwhere((r.id=role_permissions.role_id)"
                f"and((r.tenant_idisnull)or(r.tenant_id={tenant_eq})))))"
            ),
            None,
        ),
        ("role_permissions", "rp_definer_read"): ("SELECT", ("erp_auth_definer",), "true", None),
        ("role_permissions", "rp_definer_write"): (
            "ALL",
            ("erp_auth_definer",),
            (
                "(exists(select1fromrolesrwhere((r.id=role_permissions.role_id)"
                "and(r.is_system=false))))"
            ),
            (
                "(exists(select1fromrolesrwhere((r.id=role_permissions.role_id)"
                "and(r.is_system=false))))"
            ),
        ),
        ("role_permissions", "rp_migrator_seed"): ("ALL", ("erp_migrator",), "true", "true"),
        ("membership_roles", "mr_app_read"): (
            "SELECT",
            ("erp_app",),
            f"(tenant_id={tenant_eq})",
            None,
        ),
        ("membership_roles", "mr_definer_all"): ("ALL", ("erp_auth_definer",), "true", "true"),
        ("membership_roles", "mr_prov_insert"): (
            "INSERT",
            ("erp_provision_definer",),
            None,
            (
                "((organization_idisnull)and(exists(select1fromrolesrwhere"
                "((r.id=membership_roles.role_id)and(r.is_system=true)"
                "and(r.tenant_idisnull)and(r.code='tenant_owner'::text)))))"
            ),
        ),
        ("user_sessions", "sessions_app_read"): (
            "SELECT",
            ("erp_app",),
            f"((user_id={user_eq})and(active_tenant_id={tenant_eq}))",
            None,
        ),
        ("user_sessions", "sessions_definer_all"): ("ALL", ("erp_auth_definer",), "true", "true"),
        ("refresh_tokens", "rt_definer_all"): ("ALL", ("erp_auth_definer",), "true", "true"),
        ("auth_audit_logs", "audit_app_read"): (
            "SELECT",
            ("erp_app",),
            f"(tenant_id={tenant_eq})",
            None,
        ),
        ("auth_audit_logs", "audit_definer_insert"): (
            "INSERT",
            ("erp_auth_definer",),
            None,
            "true",
        ),
        ("auth_audit_logs", "audit_prov_insert"): (
            "INSERT",
            ("erp_provision_definer",),
            None,
            "(tenant_idisnotnull)",
        ),
    }

    with _conn("postgres", "ERP_PG_SUPERPASS") as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT tablename, policyname, cmd, roles::text[], qual, with_check
            FROM pg_catalog.pg_policies
            WHERE schemaname = 'public'
            ORDER BY tablename, policyname;
            """
        )
        rows = cur.fetchall()

    assert {(str(r[0]), str(r[1])) for r in rows} == set(expected.keys())
    for tablename, policyname, cmd, roles, qual, with_check in rows:
        key = (str(tablename), str(policyname))
        exp_cmd, exp_roles, exp_qual, exp_wc = expected[key]
        assert isinstance(roles, list)
        assert str(cmd) == exp_cmd, f"{key} cmd mismatch"
        assert tuple(sorted(str(r) for r in roles)) == exp_roles, f"{key} roles mismatch"
        norm_q = _norm_expr(qual)
        norm_w = _norm_expr(with_check)
        if exp_qual is not None:
            assert norm_q == exp_qual, f"{key} USING mismatch: {norm_q!r} != {exp_qual!r}"
        if exp_wc is not None:
            assert norm_w == exp_wc, f"{key} WITH CHECK mismatch: {norm_w!r} != {exp_wc!r}"

        # Subquery-bearing policies verified explicitly for every security clause.
        if key == ("users", "users_app_read"):
            assert norm_q is not None and user_eq in norm_q and tenant_eq in norm_q
            assert "tenant_memberships" in norm_q and norm_w is None
        elif key == ("role_permissions", "rp_app_read"):
            assert norm_q is not None and "roles" in norm_q and tenant_eq in norm_q
            assert "tenant_idisnull" in norm_q and norm_w is None
        elif key == ("role_permissions", "rp_definer_write"):
            assert norm_q is not None and "is_system=false" in norm_q
            assert norm_w is not None and "is_system=false" in norm_w
        elif key == ("membership_roles", "mr_prov_insert"):
            assert norm_q is None and norm_w is not None
            assert "organization_idisnull" in norm_w and "tenant_owner" in norm_w
            assert "is_system=true" in norm_w and "tenant_idisnull" in norm_w


def test_role_permissions_rls_isolation_direct_queries() -> None:
    with _conn("postgres", "ERP_PG_SUPERPASS") as admin_conn:
        admin_conn.autocommit = True
        with admin_conn.cursor() as acur:
            fx = _seed_two_tenants(acur)
            acur.execute(
                "INSERT INTO public.roles (tenant_id, code, name, is_system) "
                "VALUES (%s, 'rp_alpha', 'Alpha RP', false) RETURNING id;",
                (fx["ta"],),
            )
            ra = acur.fetchone()
            assert ra is not None
            role_a = ra[0]

            acur.execute(
                "INSERT INTO public.roles (tenant_id, code, name, is_system) "
                "VALUES (%s, 'rp_beta', 'Beta RP', false) RETURNING id;",
                (fx["tb"],),
            )
            rb = acur.fetchone()
            assert rb is not None
            role_b = rb[0]

            acur.execute("SELECT id FROM public.permissions WHERE code = 'org:read';")
            p_read = (acur.fetchone() or (None,))[0]
            acur.execute("SELECT id FROM public.permissions WHERE code = 'org:manage';")
            p_mgr = (acur.fetchone() or (None,))[0]
            assert p_read is not None and p_mgr is not None

            acur.execute(
                "INSERT INTO public.role_permissions (role_id, permission_id) "
                "VALUES (%s, %s), (%s, %s);",
                (role_a, p_mgr, role_b, p_mgr),
            )
            acur.execute(
                "SELECT id FROM public.roles WHERE is_system = true ORDER BY code;"
            )
            sys_role_ids = {r[0] for r in acur.fetchall()}

        with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app_conn, app_conn.cursor() as cur:
            # Unset / empty tenant context: sees ONLY system role_permissions rows.
            cur.execute("SELECT DISTINCT role_id FROM public.role_permissions;")
            assert {r[0] for r in cur.fetchall()} == sys_role_ids

            cur.execute("SELECT set_config('app.tenant_id', '', true);")
            cur.execute("SELECT DISTINCT role_id FROM public.role_permissions;")
            assert {r[0] for r in cur.fetchall()} == sys_role_ids

            # Tenant A sees system roles + role_a, NOT role_b.
            cur.execute("SELECT set_config('app.tenant_id', %s, true);", (str(fx["ta"]),))
            cur.execute("SELECT DISTINCT role_id FROM public.role_permissions;")
            seen_a = {r[0] for r in cur.fetchall()}
            assert role_a in seen_a and role_b not in seen_a and sys_role_ids.issubset(seen_a)

            # Tenant B sees system roles + role_b, NOT role_a.
            cur.execute("SELECT set_config('app.tenant_id', %s, true);", (str(fx["tb"]),))
            cur.execute("SELECT DISTINCT role_id FROM public.role_permissions;")
            seen_b = {r[0] for r in cur.fetchall()}
            assert role_b in seen_b and role_a not in seen_b and sys_role_ids.issubset(seen_b)


def test_organization_positive_and_negative_updates_as_erp_app() -> None:
    with _conn("postgres", "ERP_PG_SUPERPASS") as admin_conn:
        admin_conn.autocommit = True
        with admin_conn.cursor() as acur:
            fx = _seed_two_tenants(acur)

        with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app_conn:
            with app_conn.cursor() as cur:
                cur.execute("SELECT set_config('app.tenant_id', %s, true);", (str(fx["ta"]),))
                # Positive update on permitted columns of Tenant A non-root org.
                cur.execute(
                    "UPDATE public.organizations SET name = 'Alpha Sub Renamed', code = 'SUB1R', "
                    "status = 'inactive', updated_at = now() WHERE id = %s;",
                    (fx["org_a_sub"],),
                )
                assert cur.rowcount == 1

                # Updating Tenant B org affects 0 rows (hidden by RLS).
                cur.execute(
                    "UPDATE public.organizations SET name = 'Hacked' WHERE id = %s;",
                    (fx["org_b_root"],),
                )
                assert cur.rowcount == 0

                # Updating protected columns (tenant_id, is_root) denied by column privileges.
                with pytest.raises(errors.InsufficientPrivilege):
                    with app_conn.transaction():
                        cur.execute(
                            "UPDATE public.organizations SET is_root = true WHERE id = %s;",
                            (fx["org_a_sub"],),
                        )
                with pytest.raises(errors.InsufficientPrivilege):
                    with app_conn.transaction():
                        cur.execute(
                            "UPDATE public.organizations SET tenant_id = %s WHERE id = %s;",
                            (fx["tb"], fx["org_a_sub"]),
                        )

                # Deactivating or reparenting root org denied by trg_org_root_immutable.
                with pytest.raises(errors.CheckViolation):
                    with app_conn.transaction():
                        cur.execute(
                            "UPDATE public.organizations SET status = 'inactive' WHERE id = %s;",
                            (fx["org_a_root"],),
                        )
                with pytest.raises(errors.CheckViolation):
                    with app_conn.transaction():
                        cur.execute(
                            "UPDATE public.organizations SET parent_org_id = %s WHERE id = %s;",
                            (fx["org_a_sub"], fx["org_a_root"]),
                        )
            app_conn.rollback()


def test_independent_guc_context_matrix_and_malformed_uuids() -> None:
    with _conn("postgres", "ERP_PG_SUPERPASS") as admin_conn:
        admin_conn.autocommit = True
        with admin_conn.cursor() as acur:
            fx = _seed_two_tenants(acur)
            exp = datetime.now(UTC) + timedelta(days=7)
            acur.execute(
                "INSERT INTO public.user_sessions "
                "(user_id, active_tenant_id, refresh_family_id, expires_at) "
                "VALUES (%s, %s, pg_catalog.uuidv7(), %s);",
                (fx["user_a"], fx["ta"], exp),
            )

        with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app_conn:
            with app_conn.cursor() as cur:
                # Tenant set, user unset: sees Tenant A users via membership, 0 sessions.
                cur.execute("SELECT set_config('app.tenant_id', %s, true);", (str(fx["ta"]),))
                cur.execute("SELECT id FROM public.users;")
                assert [r[0] for r in cur.fetchall()] == [fx["user_a"]]
                cur.execute("SELECT count(*) FROM public.user_sessions;")
                assert cur.fetchone() == (0,)

                # User set, tenant unset: documented self-user visibility; 0 sessions.
                cur.execute("SELECT set_config('app.tenant_id', '', true);")
                cur.execute("SELECT set_config('app.user_id', %s, true);", (str(fx["user_a"]),))
                cur.execute("SELECT id FROM public.users;")
                assert [r[0] for r in cur.fetchall()] == [fx["user_a"]]
                cur.execute("SELECT count(*) FROM public.user_sessions;")
                assert cur.fetchone() == (0,)

                # Malformed UUID fails closed with InvalidTextRepresentation (no rows returned).
                cur.execute("SELECT set_config('app.tenant_id', 'not-a-uuid', true);")
                with pytest.raises(errors.InvalidTextRepresentation):
                    with app_conn.transaction():
                        cur.execute("SELECT count(*) FROM public.tenants;")
            app_conn.rollback()


def test_exhaustive_rev6_column_allowlists() -> None:
    expected_app_users_select = {
        "id",
        "email",
        "full_name",
        "is_email_verified",
        "status",
        "created_at",
        "updated_at",
    }
    expected_app_tm_select = {
        "id",
        "tenant_id",
        "user_id",
        "invited_email",
        "status",
        "auth_version",
        "invited_by_user_id",
        "created_at",
        "updated_at",
    }
    expected_app_org_update = {"name", "code", "parent_org_id", "status", "updated_at"}
    expected_app_org_insert = {"tenant_id", "parent_org_id", "code", "name", "is_root", "status"}

    with _conn("postgres", "ERP_PG_SUPERPASS") as conn, conn.cursor() as cur:
        def _cols_with_priv(role: str, table: str, priv: str) -> set[str]:
            cur.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = %s;",
                (table,),
            )
            cols = [str(r[0]) for r in cur.fetchall()]
            allowed: set[str] = set()
            for col in cols:
                cur.execute(
                    "SELECT has_column_privilege(%s, %s, %s, %s);",
                    (role, f"public.{table}", col, priv),
                )
                if cur.fetchone() == (True,):
                    allowed.add(col)
            return allowed

        assert _cols_with_priv("erp_app", "users", "SELECT") == expected_app_users_select
        assert _cols_with_priv("erp_app", "tenant_memberships", "SELECT") == expected_app_tm_select
        assert _cols_with_priv("erp_app", "organizations", "UPDATE") == expected_app_org_update
        assert _cols_with_priv("erp_app", "organizations", "INSERT") == expected_app_org_insert

        # Complete column-scoped allowlists for erp_auth_definer (Rev 6 §2).
        assert _cols_with_priv("erp_auth_definer", "tenants", "SELECT") == {
            "id",
            "slug",
            "status",
        }
        assert _cols_with_priv("erp_auth_definer", "organizations", "SELECT") == {
            "id",
            "tenant_id",
            "status",
        }
        assert _cols_with_priv("erp_auth_definer", "users", "UPDATE") == {
            "password_hash",
            "failed_login_count",
            "locked_until",
            "status",
            "updated_at",
        }
        assert _cols_with_priv("erp_auth_definer", "tenant_memberships", "UPDATE") == {
            "user_id",
            "status",
            "invite_token_hash",
            "invite_expires_at",
            "auth_version",
            "updated_at",
        }
        assert _cols_with_priv("erp_auth_definer", "user_sessions", "UPDATE") == {
            "active_tenant_id",
            "active_org_id",
            "last_seen_at",
            "revoked_at",
            "revoked_reason",
        }
        assert _cols_with_priv("erp_auth_definer", "refresh_tokens", "UPDATE") == {
            "rotated_at",
            "replaced_by_id",
            "revoked_at",
        }


def test_exhaustive_5role_11table_privilege_matrix() -> None:
    """Explicit 220-cell (5 roles x 11 tables x 4 ops) matrix from Rev 6 §2."""
    s, i, u, d = "SELECT", "INSERT", "UPDATE", "DELETE"
    empty: frozenset[str] = frozenset()
    expected: dict[str, dict[str, frozenset[str]]] = {
        "public": {t: empty for t in ALL_TABLES},
        "erp_provisioner": {t: empty for t in ALL_TABLES},
        "erp_app": {
            "tenants": frozenset({s}),
            "organizations": frozenset({s, i, u}),  # column-scoped I/U verified separately
            "users": frozenset({s}),  # column-scoped S verified separately
            "tenant_memberships": frozenset({s}),  # column-scoped S verified separately
            "permissions": frozenset({s}),
            "roles": frozenset({s}),
            "role_permissions": frozenset({s}),
            "membership_roles": frozenset({s}),
            "user_sessions": frozenset({s}),
            "refresh_tokens": empty,
            "auth_audit_logs": frozenset({s}),
        },
        "erp_auth_definer": {
            "tenants": frozenset({s}),
            "organizations": frozenset({s}),
            "users": frozenset({s, i, u}),
            "tenant_memberships": frozenset({s, i, u}),
            "permissions": frozenset({s}),
            "roles": frozenset({s, i, u, d}),
            "role_permissions": frozenset({s, i, d}),
            "membership_roles": frozenset({s, i, d}),
            "user_sessions": frozenset({s, i, u}),
            "refresh_tokens": frozenset({s, i, u}),
            "auth_audit_logs": frozenset({i}),
        },
        "erp_provision_definer": {
            "tenants": frozenset({s, i}),
            "organizations": frozenset({s, i}),
            "users": empty,
            "tenant_memberships": frozenset({s, i}),
            "permissions": frozenset({s}),
            "roles": frozenset({s}),
            "role_permissions": empty,
            "membership_roles": frozenset({i}),
            "user_sessions": empty,
            "refresh_tokens": empty,
            "auth_audit_logs": frozenset({i}),
        },
    }

    with _conn("postgres", "ERP_PG_SUPERPASS") as conn, conn.cursor() as cur:
        for role, table_map in expected.items():
            for tbl, allowed_ops in table_map.items():
                for op in (s, i, u, d):
                    # DELETE is table-only in PostgreSQL; S/I/U include column-scoped grants.
                    fn = (
                        "has_table_privilege"
                        if op == "DELETE"
                        else "has_any_column_privilege"
                    )
                    cur.execute(
                        f"SELECT {fn}(%s, %s, %s);",
                        (role, f"public.{tbl}", op),
                    )
                    actual_has = cur.fetchone() == (True,)
                    expected_has = op in allowed_ops
                    assert actual_has is expected_has, (
                        f"Privilege mismatch: role={role} table={tbl} op={op} "
                        f"actual={actual_has} expected={expected_has}"
                    )


def test_role_permissions_writes_denied_and_malformed_user_uuid() -> None:
    with _conn("postgres", "ERP_PG_SUPERPASS") as admin_conn:
        admin_conn.autocommit = True
        with admin_conn.cursor() as acur:
            fx = _seed_two_tenants(acur)
            exp = datetime.now(UTC) + timedelta(days=7)
            acur.execute(
                "INSERT INTO public.user_sessions "
                "(user_id, active_tenant_id, refresh_family_id, expires_at) "
                "VALUES (%s, %s, pg_catalog.uuidv7(), %s);",
                (fx["user_a"], fx["ta"], exp),
            )

        with _conn("erp_app", "ERP_PG_APP_PASSWORD") as app_conn:
            with app_conn.cursor() as cur:
                # role_permissions writes denied under Tenant A context.
                cur.execute("SELECT set_config('app.tenant_id', %s, true);", (str(fx["ta"]),))
                for stmt in (
                    "INSERT INTO public.role_permissions (role_id, permission_id) "
                    "VALUES (pg_catalog.uuidv7(), pg_catalog.uuidv7());",
                    "UPDATE public.role_permissions SET permission_id = pg_catalog.uuidv7();",
                    "DELETE FROM public.role_permissions;",
                ):
                    with pytest.raises(errors.InsufficientPrivilege):
                        with app_conn.transaction():
                            cur.execute(stmt)

                # Tenant A + User B -> User B sees 0 sessions in Tenant A.
                cur.execute("SELECT set_config('app.user_id', %s, true);", (str(fx["user_b"]),))
                cur.execute("SELECT count(*) FROM public.user_sessions;")
                assert cur.fetchone() == (0,)

                # Malformed app.user_id fails closed with InvalidTextRepresentation.
                cur.execute("SELECT set_config('app.user_id', 'not-a-user-uuid', true);")
                with pytest.raises(errors.InvalidTextRepresentation):
                    with app_conn.transaction():
                        cur.execute("SELECT count(*) FROM public.user_sessions;")
            app_conn.rollback()
