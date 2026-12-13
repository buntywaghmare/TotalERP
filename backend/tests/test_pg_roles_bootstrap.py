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


def _run_bootstrap(superpass: str) -> subprocess.CompletedProcess[str]:
    psql_exe = os.environ.get("ERP_PSQL_EXE", r"C:\Program Files\PostgreSQL\18\bin\psql.exe")
    assert BOOTSTRAP_SQL.is_file(), f"Missing {BOOTSTRAP_SQL}"
    assert Path(psql_exe).is_file(), f"Missing {psql_exe}"

    env = os.environ.copy()
    env["PGPASSWORD"] = superpass
    return subprocess.run(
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


def test_bootstrap_script_is_idempotent() -> None:
    pw = _require_superpass()
    result = _run_bootstrap(pw)
    assert result.returncode == 0, f"Idempotent rerun failed:\n{result.stderr}\n{result.stdout}"


def _validate_disposable_cluster_params(
    *,
    disposable_flag: str,
    dbname: str,
    port: str,
    data_directory: str,
) -> None:
    if disposable_flag != "1":
        raise RuntimeError(
            "Refusing cluster-wide role mutation: set ERP_PG_DISPOSABLE_TEST_CLUSTER=1."
        )
    if dbname.strip().lower() == "global_erp_dev":
        raise RuntimeError("Refusing cluster-wide role mutation on shared DB 'global_erp_dev'.")
    if port.strip() == "5432":
        raise RuntimeError("Refusing cluster-wide role mutation on shared default port 5432.")
    norm_dir = data_directory.replace("\\", "/").lower()
    if "program files/postgresql/18/data" in norm_dir or "test-cluster" not in norm_dir:
        raise RuntimeError(
            "Refusing cluster-wide role mutation on non-disposable data_directory: "
            f"{data_directory}"
        )


def _assert_disposable_cluster(conn: psycopg.Connection[tuple[object, ...]]) -> None:
    with conn.cursor() as cur:
        cur.execute("SELECT current_database();")
        dbname = str((cur.fetchone() or ("",))[0])
        cur.execute("SHOW port;")
        port = str((cur.fetchone() or ("",))[0])
        cur.execute("SHOW data_directory;")
        data_dir = str((cur.fetchone() or ("",))[0])
    _validate_disposable_cluster_params(
        disposable_flag=os.environ.get("ERP_PG_DISPOSABLE_TEST_CLUSTER", ""),
        dbname=dbname,
        port=port,
        data_directory=data_dir,
    )


def _assert_zero_managed_memberships(conn: psycopg.Connection[tuple[object, ...]]) -> None:
    with conn.cursor() as cur:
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
        residual = cur.fetchall()
    assert residual == [], f"Residual role memberships found: {residual}"


def test_disposable_cluster_guard_blocks_shared_dev_settings() -> None:
    with pytest.raises(RuntimeError, match="ERP_PG_DISPOSABLE_TEST_CLUSTER=1"):
        _validate_disposable_cluster_params(
            disposable_flag="0",
            dbname="erp_role_test_disposable",
            port="5433",
            data_directory="C:/tmp/pg18-test-cluster",
        )
    with pytest.raises(RuntimeError, match="global_erp_dev"):
        _validate_disposable_cluster_params(
            disposable_flag="1",
            dbname="global_erp_dev",
            port="5433",
            data_directory="C:/tmp/pg18-test-cluster",
        )
    with pytest.raises(RuntimeError, match="5432"):
        _validate_disposable_cluster_params(
            disposable_flag="1",
            dbname="erp_role_test_disposable",
            port="5432",
            data_directory="C:/tmp/pg18-test-cluster",
        )
    with pytest.raises(RuntimeError, match="non-disposable data_directory"):
        _validate_disposable_cluster_params(
            disposable_flag="1",
            dbname="erp_role_test_disposable",
            port="5433",
            data_directory=r"C:\Program Files\PostgreSQL\18\data",
        )


def test_bootstrap_fails_closed_on_unintended_membership() -> None:
    pw = _require_superpass()
    app_pw = os.environ.get("ERP_PG_APP_PASSWORD", "")
    if not app_pw:
        pytest.fail("ERP_PG_APP_PASSWORD must be set.")

    with _connect(SUPERUSER, pw) as admin_conn:
        admin_conn.autocommit = True
        _assert_disposable_cluster(admin_conn)
        with admin_conn.cursor() as admin_cur:
            try:
                # Seed an unintended privileged membership onto erp_app.
                admin_cur.execute("GRANT erp_auth_definer TO erp_app;")

                # Confirm NOINHERIT alone does NOT block SET ROLE while membership exists.
                with _connect("erp_app", app_pw) as app_conn:
                    app_conn.autocommit = True
                    with app_conn.cursor() as app_cur:
                        app_cur.execute("SET ROLE erp_auth_definer;")
                        app_cur.execute("SELECT current_user;")
                        assert app_cur.fetchone() == ("erp_auth_definer",)
                        app_cur.execute("RESET ROLE;")

                # Bootstrap must FAIL CLOSED with a clear diagnostic and make zero partial edits.
                result = _run_bootstrap(pw)
                combined = f"{result.stderr}\n{result.stdout}"
                assert result.returncode != 0, "Bootstrap must fail on unintended membership"
                assert "unintended role membership" in combined.lower()
                assert "erp_app -> erp_auth_definer" in combined
            finally:
                admin_cur.execute("REVOKE erp_auth_definer FROM erp_app;")
        _assert_zero_managed_memberships(admin_conn)

    # After explicit cleanup, SET ROLE must fail again and bootstrap succeeds cleanly.
    with _connect("erp_app", app_pw) as app_conn:
        app_conn.autocommit = True
        with app_conn.cursor() as app_cur:
            with pytest.raises(errors.InsufficientPrivilege):
                app_cur.execute("SET ROLE erp_auth_definer;")

    clean_result = _run_bootstrap(pw)
    assert clean_result.returncode == 0, (
        f"Clean rerun failed:\n{clean_result.stderr}\n{clean_result.stdout}"
    )


def test_cleanup_after_assertion_failure_leaves_zero_residuals() -> None:
    pw = _require_superpass()
    with _connect(SUPERUSER, pw) as admin_conn:
        admin_conn.autocommit = True
        _assert_disposable_cluster(admin_conn)
        with pytest.raises(AssertionError, match="simulated mid-test failure"):
            with admin_conn.cursor() as admin_cur:
                try:
                    admin_cur.execute("GRANT erp_provision_definer TO erp_app;")
                    raise AssertionError("simulated mid-test failure")
                finally:
                    admin_cur.execute("REVOKE erp_provision_definer FROM erp_app;")
        _assert_zero_managed_memberships(admin_conn)


def test_bootstrap_ignores_unrelated_role_memberships() -> None:
    pw = _require_superpass()
    role_a = "_erp_test_unrel_a"
    role_b = "_erp_test_unrel_b"
    with _connect(SUPERUSER, pw) as admin_conn:
        admin_conn.autocommit = True
        _assert_disposable_cluster(admin_conn)
        with admin_conn.cursor() as cur:
            try:
                cur.execute(f"DROP ROLE IF EXISTS {role_a};")
                cur.execute(f"DROP ROLE IF EXISTS {role_b};")
                cur.execute(f"CREATE ROLE {role_a} NOLOGIN;")
                cur.execute(f"CREATE ROLE {role_b} NOLOGIN;")
                cur.execute(f"GRANT {role_b} TO {role_a};")

                result = _run_bootstrap(pw)
                assert result.returncode == 0, (
                    f"Bootstrap must ignore unrelated roles:\n{result.stderr}\n{result.stdout}"
                )

                # Confirm unrelated membership was NOT silently revoked.
                cur.execute(
                    """
                    SELECT COUNT(*)
                    FROM pg_catalog.pg_auth_members am
                    JOIN pg_catalog.pg_roles m ON m.oid = am.member
                    JOIN pg_catalog.pg_roles g ON g.oid = am.roleid
                    WHERE m.rolname = %s AND g.rolname = %s;
                    """,
                    (role_a, role_b),
                )
                assert cur.fetchone() == (1,)
            finally:
                cur.execute(f"DROP ROLE IF EXISTS {role_a};")
                cur.execute(f"DROP ROLE IF EXISTS {role_b};")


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
