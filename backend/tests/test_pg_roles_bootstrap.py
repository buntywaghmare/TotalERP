"""Real PostgreSQL 18 role & privilege boundary tests for Iteration 001D-A.

Reads local connection details from environment variables (never hardcoded passwords):
  - ERP_PG_HOST (default: 127.0.0.1)
  - ERP_PG_PORT (default: 5432)
  - ERP_PG_DB   (default: global_erp_dev)
  - ERP_PG_SUPERUSER / ERP_PG_SUPERPASS (for catalog verification & idempotency test)
  - ERP_PG_APP_PASSWORD, ERP_PG_MIGRATOR_PASSWORD, ERP_PG_PROVISIONER_PASSWORD
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import psycopg
import pytest
from psycopg import errors

HOST = os.environ.get("ERP_PG_HOST", "127.0.0.1")
PORT = int(os.environ.get("ERP_PG_PORT", "5432"))
DB = os.environ.get("ERP_PG_DB", "global_erp_dev")
SUPERUSER = os.environ.get("ERP_PG_SUPERUSER", "postgres")
SUPERPASS = os.environ.get("ERP_PG_SUPERPASS", "")

EXPECTED_ROLES = {
    "erp_migrator": True,
    "erp_provisioner": True,
    "erp_provision_definer": False,
    "erp_auth_definer": False,
    "erp_app": True,
}

BOOTSTRAP_SQL = Path(__file__).resolve().parent.parent / "scripts" / "bootstrap_db.sql"


def _connect(user: str, password: str) -> psycopg.Connection[tuple[object, ...]]:
    return psycopg.connect(host=HOST, port=PORT, dbname=DB, user=user, password=password)


def _require_superpass() -> str:
    if not SUPERPASS:
        pytest.fail("ERP_PG_SUPERPASS must be set to execute PostgreSQL 18 role bootstrap tests.")
    return SUPERPASS


def test_expected_roles_exist_with_exact_rev6_attributes() -> None:
    pw = _require_superpass()
    with _connect(SUPERUSER, pw) as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT rolname, rolcanlogin, rolsuper, rolbypassrls,
                   rolcreatedb, rolcreaterole, rolreplication, rolinherit
            FROM pg_catalog.pg_roles
            WHERE rolname = ANY(%s)
            ORDER BY rolname;
            """,
            (list(EXPECTED_ROLES.keys()),),
        )
        rows = cur.fetchall()

    assert len(rows) == len(EXPECTED_ROLES)
    for (
        rolname,
        rolcanlogin,
        rolsuper,
        rolbypassrls,
        rolcreatedb,
        rolcreaterole,
        rolreplication,
        rolinherit,
    ) in rows:
        assert rolcanlogin is EXPECTED_ROLES[str(rolname)], f"{rolname} LOGIN mismatch"
        assert rolsuper is False, f"{rolname} must be NOSUPERUSER"
        assert rolbypassrls is False, f"{rolname} must be NOBYPASSRLS"
        assert rolcreatedb is False, f"{rolname} must be NOCREATEDB"
        assert rolcreaterole is False, f"{rolname} must be NOCREATEROLE"
        assert rolreplication is False, f"{rolname} must be NOREPLICATION"
        assert rolinherit is False, f"{rolname} must be NOINHERIT"


def test_zero_cross_role_memberships() -> None:
    pw = _require_superpass()
    with _connect(SUPERUSER, pw) as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT m_role.rolname AS member, g_role.rolname AS granted_role
            FROM pg_catalog.pg_auth_members am
            JOIN pg_catalog.pg_roles m_role ON m_role.oid = am.member
            JOIN pg_catalog.pg_roles g_role ON g_role.oid = am.roleid
            WHERE m_role.rolname = ANY(%s) OR g_role.rolname = ANY(%s);
            """,
            (list(EXPECTED_ROLES.keys()), list(EXPECTED_ROLES.keys())),
        )
        memberships = cur.fetchall()

    assert memberships == [], f"Unexpected role memberships found: {memberships}"


def test_schema_ownership_and_create_lockdown() -> None:
    pw = _require_superpass()
    with _connect(SUPERUSER, pw) as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT n.nspname, pg_catalog.pg_get_userbyid(n.nspowner)
            FROM pg_catalog.pg_namespace n
            WHERE n.nspname = 'erp_auth';
            """
        )
        owner_row = cur.fetchone()
        assert owner_row == ("erp_auth", "erp_migrator")

        non_migrators = [
            "erp_app",
            "erp_auth_definer",
            "erp_provisioner",
            "erp_provision_definer",
        ]
        for role in non_migrators:
            cur.execute(
                "SELECT has_schema_privilege(%s, 'erp_auth', 'USAGE'), "
                "has_schema_privilege(%s, 'erp_auth', 'CREATE'), "
                "has_schema_privilege(%s, 'public', 'USAGE'), "
                "has_schema_privilege(%s, 'public', 'CREATE')",
                (role, role, role, role),
            )
            usage_auth, create_auth, usage_pub, create_pub = cur.fetchone() or (
                False,
                True,
                False,
                True,
            )
            assert usage_auth is True, f"{role} should have USAGE on erp_auth"
            assert create_auth is False, f"{role} must NOT have CREATE on erp_auth"
            assert usage_pub is True, f"{role} should have USAGE on public"
            assert create_pub is False, f"{role} must NOT have CREATE on public"

        cur.execute(
            "SELECT has_schema_privilege('erp_migrator', 'public', 'CREATE'), "
            "has_schema_privilege('erp_migrator', 'erp_auth', 'CREATE')"
        )
        mig_pub_create, mig_auth_create = cur.fetchone() or (False, False)
        assert mig_pub_create is True
        assert mig_auth_create is True

        # PUBLIC must NOT hold CREATE on public or erp_auth, nor CONNECT on database
        cur.execute(
            "SELECT has_schema_privilege('public', 'erp_auth', 'USAGE'), "
            "has_schema_privilege('public', 'erp_auth', 'CREATE'), "
            "has_schema_privilege('public', 'public', 'CREATE'), "
            "has_database_privilege('public', current_database(), 'CONNECT')"
        )
        pub_row = cur.fetchone()
        assert pub_row == (False, False, False, False)


def test_erp_app_cannot_perform_privileged_operations() -> None:
    app_pw = os.environ.get("ERP_PG_APP_PASSWORD", "")
    if not app_pw:
        pytest.fail("ERP_PG_APP_PASSWORD must be set.")

    with _connect("erp_app", app_pw) as conn:
        conn.autocommit = True
        with conn.cursor() as cur:
            # 1. Cannot create table in public
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute("CREATE TABLE public._should_fail (id int);")

            # 2. Cannot create table in erp_auth
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute("CREATE TABLE erp_auth._should_fail (id int);")

            # 3. Cannot create a role
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute("CREATE ROLE _should_fail_role;")

            # 4. Cannot escalate via SET ROLE to erp_auth_definer or erp_migrator
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute("SET ROLE erp_auth_definer;")
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute("SET ROLE erp_migrator;")
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute("SET ROLE erp_provision_definer;")

            # 5. Cannot create a database
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute("CREATE DATABASE _should_fail_db;")


def test_role_connectivity_login_roles_only() -> None:
    for role, env_var in [
        ("erp_app", "ERP_PG_APP_PASSWORD"),
        ("erp_migrator", "ERP_PG_MIGRATOR_PASSWORD"),
        ("erp_provisioner", "ERP_PG_PROVISIONER_PASSWORD"),
    ]:
        pw = os.environ.get(env_var, "")
        if not pw:
            pytest.fail(f"{env_var} must be set.")
        with _connect(role, pw) as conn, conn.cursor() as cur:
            cur.execute("SELECT current_user, current_database()")
            row = cur.fetchone()
            assert row == (role, DB)


def test_bootstrap_script_is_idempotent() -> None:
    pw = _require_superpass()
    psql_exe = os.environ.get("ERP_PSQL_EXE", r"C:\Program Files\PostgreSQL\18\bin\psql.exe")
    assert BOOTSTRAP_SQL.is_file(), f"Missing {BOOTSTRAP_SQL}"
    assert Path(psql_exe).is_file(), f"Missing {psql_exe}"

    env = os.environ.copy()
    env["PGPASSWORD"] = pw
    result = subprocess.run(
        [
            psql_exe,
            "-v",
            "ON_ERROR_STOP=1",
            "-h",
            HOST,
            "-p",
            str(PORT),
            "-U",
            SUPERUSER,
            "-d",
            DB,
            "-f",
            str(BOOTSTRAP_SQL),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"Idempotent rerun failed:\n{result.stderr}\n{result.stdout}"


def test_database_is_postgresql_18_localhost_only() -> None:
    pw = _require_superpass()
    with _connect(SUPERUSER, pw) as conn, conn.cursor() as cur:
        cur.execute("SHOW server_version_num;")
        ver_num = int(str((cur.fetchone() or ("0",))[0]))
        assert 180000 <= ver_num < 190000, f"Expected PG18, got {ver_num}"

        cur.execute("SHOW listen_addresses;")
        listen = str((cur.fetchone() or ("",))[0]).strip().lower()
        assert listen in {"localhost", "127.0.0.1"}, f"Unsafe listen_addresses: {listen}"

        cur.execute("SHOW port;")
        port = str((cur.fetchone() or ("",))[0]).strip()
        assert port == str(PORT)
