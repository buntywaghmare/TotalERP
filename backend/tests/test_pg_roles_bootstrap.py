"""Real PostgreSQL 18 role & privilege boundary tests for Iteration 001D-A3.

Every cluster-mutating path (including `_run_bootstrap()` and direct GRANT/REVOKE/
CREATE ROLE/DROP ROLE calls) is gated behind `_assert_disposable_cluster()` with:
  - Explicit opt-in `ERP_PG_DISPOSABLE_TEST_CLUSTER=1`
  - Explicit non-shared `ERP_PG_PORT` (refuses 5432) and `ERP_PG_DB` (refuses global_erp_dev)
  - Explicit `ERP_PG_DISPOSABLE_TEST_ROOT` canonical containment check
  - Rejection of shared `Program Files/PostgreSQL/18/data`
  - PostgreSQL major version == 18 check

No unsafe default port 5432 or `global_erp_dev` fallback exists for mutation tests.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import psycopg
import pytest
from psycopg import errors

EXPECTED_ROLES = {
    "erp_migrator": True,
    "erp_provisioner": True,
    "erp_provision_definer": False,
    "erp_auth_definer": False,
    "erp_app": True,
}

BOOTSTRAP_SQL = Path(__file__).resolve().parent.parent / "scripts" / "bootstrap_db.sql"
SHARED_DEV_DATA_FRAGMENTS = ("program files/postgresql/18/data",)


def _conn_params() -> tuple[str, int, str, str]:
    host = os.environ.get("ERP_PG_HOST", "").strip()
    port_raw = os.environ.get("ERP_PG_PORT", "").strip()
    dbname = os.environ.get("ERP_PG_DB", "").strip()
    superuser = os.environ.get("ERP_PG_SUPERUSER", "postgres").strip()
    if not host or not port_raw or not dbname:
        pytest.fail(
            "Explicit ERP_PG_HOST, ERP_PG_PORT, and ERP_PG_DB must be set "
            "(no unsafe defaults allowed)."
        )
    return host, int(port_raw), dbname, superuser


def _connect(user: str, password: str) -> psycopg.Connection[tuple[object, ...]]:
    host, port, dbname, _ = _conn_params()
    return psycopg.connect(host=host, port=port, dbname=dbname, user=user, password=password)


def _require_superpass() -> str:
    pw = os.environ.get("ERP_PG_SUPERPASS", "")
    if not pw:
        pytest.fail("ERP_PG_SUPERPASS must be set to execute PostgreSQL 18 role bootstrap tests.")
    return pw


def _validate_disposable_cluster_params(
    *,
    disposable_flag: str,
    approved_test_root: str,
    expected_dbname: str,
    dbname: str,
    expected_port: str,
    port: str,
    data_directory: str,
    server_version_num: int,
) -> None:
    if disposable_flag != "1":
        raise RuntimeError(
            "Refusing cluster-wide mutation: set ERP_PG_DISPOSABLE_TEST_CLUSTER=1."
        )
    if not approved_test_root.strip():
        raise RuntimeError(
            "Refusing cluster-wide mutation: ERP_PG_DISPOSABLE_TEST_ROOT must be set."
        )
    if dbname.strip().lower() == "global_erp_dev":
        raise RuntimeError("Refusing cluster-wide mutation on shared DB 'global_erp_dev'.")
    if expected_dbname.strip() and dbname.strip() != expected_dbname.strip():
        raise RuntimeError(
            f"Refusing cluster-wide mutation: DB mismatch ({dbname!r} != {expected_dbname!r})."
        )
    if port.strip() == "5432":
        raise RuntimeError("Refusing cluster-wide mutation on shared default port 5432.")
    if expected_port.strip() and port.strip() != expected_port.strip():
        raise RuntimeError(
            f"Refusing cluster-wide mutation: port mismatch ({port!r} != {expected_port!r})."
        )
    if not (180000 <= server_version_num < 190000):
        raise RuntimeError(
            f"Refusing cluster-wide mutation: expected PG18, got {server_version_num}."
        )

    root_path = Path(approved_test_root).resolve(strict=False)
    if not root_path.is_absolute():
        raise RuntimeError(
            f"Refusing cluster-wide mutation: test root must be absolute: {approved_test_root}"
        )
    data_path = Path(data_directory).resolve(strict=False)
    norm_data = str(data_path).replace("\\", "/").lower()
    for frag in SHARED_DEV_DATA_FRAGMENTS:
        if frag in norm_data:
            raise RuntimeError(
                f"Refusing cluster-wide mutation on shared dev data_directory: {data_directory}"
            )
    if data_path == root_path or not data_path.is_relative_to(root_path):
        raise RuntimeError(
            "Refusing cluster-wide mutation: data_directory "
            f"{data_path} is not contained inside approved root {root_path}"
        )


def _assert_disposable_cluster(conn: psycopg.Connection[tuple[object, ...]]) -> None:
    _, expected_port, expected_db, _ = _conn_params()
    with conn.cursor() as cur:
        cur.execute("SELECT current_database();")
        dbname = str((cur.fetchone() or ("",))[0])
        cur.execute("SHOW port;")
        port = str((cur.fetchone() or ("",))[0])
        cur.execute("SHOW data_directory;")
        data_dir = str((cur.fetchone() or ("",))[0])
        cur.execute("SHOW server_version_num;")
        ver_num = int(str((cur.fetchone() or ("0",))[0]))
    _validate_disposable_cluster_params(
        disposable_flag=os.environ.get("ERP_PG_DISPOSABLE_TEST_CLUSTER", ""),
        approved_test_root=os.environ.get("ERP_PG_DISPOSABLE_TEST_ROOT", ""),
        expected_dbname=expected_db,
        dbname=dbname,
        expected_port=str(expected_port),
        port=port,
        data_directory=data_dir,
        server_version_num=ver_num,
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


def _run_bootstrap(superpass: str) -> subprocess.CompletedProcess[str]:
    """Execute bootstrap_db.sql ONLY after live disposable-cluster identity verification."""
    host, port, dbname, superuser = _conn_params()
    if os.environ.get("ERP_PG_DISPOSABLE_TEST_CLUSTER", "") != "1":
        raise RuntimeError(
            "Refusing cluster-wide mutation: set ERP_PG_DISPOSABLE_TEST_CLUSTER=1."
        )
    # Fail closed on live cluster identity before spawning psql subprocess.
    with _connect(superuser, superpass) as verify_conn:
        _assert_disposable_cluster(verify_conn)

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
            host,
            "-p",
            str(port),
            "-U",
            superuser,
            "-d",
            dbname,
            "-f",
            str(BOOTSTRAP_SQL),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_disposable_cluster_guard_blocks_unsafe_targets(tmp_path: Path) -> None:
    approved_root = str(tmp_path / "approved-pg-root")
    valid_dir = str(Path(approved_root) / "cluster-a")
    base: dict[str, object] = {
        "disposable_flag": "1",
        "approved_test_root": approved_root,
        "expected_dbname": "erp_role_test_disposable",
        "dbname": "erp_role_test_disposable",
        "expected_port": "5433",
        "port": "5433",
        "data_directory": valid_dir,
        "server_version_num": 180007,
    }
    # Valid target passes
    _validate_disposable_cluster_params(
        disposable_flag=str(base["disposable_flag"]),
        approved_test_root=str(base["approved_test_root"]),
        expected_dbname=str(base["expected_dbname"]),
        dbname=str(base["dbname"]),
        expected_port=str(base["expected_port"]),
        port=str(base["port"]),
        data_directory=str(base["data_directory"]),
        server_version_num=180007,
    )

    with pytest.raises(RuntimeError, match="ERP_PG_DISPOSABLE_TEST_CLUSTER=1"):
        _validate_disposable_cluster_params(
            disposable_flag="0",
            approved_test_root=approved_root,
            expected_dbname="erp_role_test_disposable",
            dbname="erp_role_test_disposable",
            expected_port="5433",
            port="5433",
            data_directory=valid_dir,
            server_version_num=180007,
        )
    with pytest.raises(RuntimeError, match="global_erp_dev"):
        _validate_disposable_cluster_params(
            disposable_flag="1",
            approved_test_root=approved_root,
            expected_dbname="global_erp_dev",
            dbname="global_erp_dev",
            expected_port="5433",
            port="5433",
            data_directory=valid_dir,
            server_version_num=180007,
        )
    with pytest.raises(RuntimeError, match="5432"):
        _validate_disposable_cluster_params(
            disposable_flag="1",
            approved_test_root=approved_root,
            expected_dbname="erp_role_test_disposable",
            dbname="erp_role_test_disposable",
            expected_port="5432",
            port="5432",
            data_directory=valid_dir,
            server_version_num=180007,
        )
    with pytest.raises(RuntimeError, match="shared dev data_directory"):
        _validate_disposable_cluster_params(
            disposable_flag="1",
            approved_test_root=approved_root,
            expected_dbname="erp_role_test_disposable",
            dbname="erp_role_test_disposable",
            expected_port="5433",
            port="5433",
            data_directory=r"C:\Program Files\PostgreSQL\18\data",
            server_version_num=180007,
        )
    with pytest.raises(RuntimeError, match="not contained inside approved root"):
        _validate_disposable_cluster_params(
            disposable_flag="1",
            approved_test_root=approved_root,
            expected_dbname="erp_role_test_disposable",
            dbname="erp_role_test_disposable",
            expected_port="5433",
            port="5433",
            data_directory="C:/tmp/not-a-real-test-cluster",
            server_version_num=180007,
        )
    with pytest.raises(RuntimeError, match="expected PG18"):
        _validate_disposable_cluster_params(
            disposable_flag="1",
            approved_test_root=approved_root,
            expected_dbname="erp_role_test_disposable",
            dbname="erp_role_test_disposable",
            expected_port="5433",
            port="5433",
            data_directory=valid_dir,
            server_version_num=170005,
        )


def test_run_bootstrap_refuses_without_flag_and_executes_zero_sql(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called = False

    def _fail_if_called(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        nonlocal called
        called = True
        raise AssertionError("subprocess.run must never be invoked when guard fails")

    monkeypatch.setenv("ERP_PG_DISPOSABLE_TEST_CLUSTER", "0")
    monkeypatch.setenv("ERP_PG_HOST", "127.0.0.1")
    monkeypatch.setenv("ERP_PG_PORT", "5433")
    monkeypatch.setenv("ERP_PG_DB", "erp_role_test_disposable")
    monkeypatch.setattr(subprocess, "run", _fail_if_called)

    with pytest.raises(RuntimeError, match="ERP_PG_DISPOSABLE_TEST_CLUSTER=1"):
        _run_bootstrap("dummy-never-used")
    assert called is False


def test_expected_roles_exist_with_exact_rev6_attributes() -> None:
    pw = _require_superpass()
    _, _, _, superuser = _conn_params()
    with _connect(superuser, pw) as conn, conn.cursor() as cur:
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
    _, _, _, superuser = _conn_params()
    with _connect(superuser, pw) as conn:
        _assert_zero_managed_memberships(conn)


def test_schema_ownership_and_create_lockdown() -> None:
    pw = _require_superpass()
    _, _, _, superuser = _conn_params()
    with _connect(superuser, pw) as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT n.nspname, pg_catalog.pg_get_userbyid(n.nspowner)
            FROM pg_catalog.pg_namespace n
            WHERE n.nspname = 'erp_auth';
            """
        )
        assert cur.fetchone() == ("erp_auth", "erp_migrator")

        for role in ("erp_app", "erp_auth_definer", "erp_provisioner", "erp_provision_definer"):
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
            assert usage_auth is True
            assert create_auth is False
            assert usage_pub is True
            assert create_pub is False

        cur.execute(
            "SELECT has_schema_privilege('erp_migrator', 'public', 'CREATE'), "
            "has_schema_privilege('erp_migrator', 'erp_auth', 'CREATE')"
        )
        assert cur.fetchone() == (True, True)

        cur.execute(
            "SELECT has_schema_privilege('public', 'erp_auth', 'USAGE'), "
            "has_schema_privilege('public', 'erp_auth', 'CREATE'), "
            "has_schema_privilege('public', 'public', 'CREATE'), "
            "has_database_privilege('public', current_database(), 'CONNECT')"
        )
        assert cur.fetchone() == (False, False, False, False)


def test_erp_app_cannot_perform_privileged_operations() -> None:
    app_pw = os.environ.get("ERP_PG_APP_PASSWORD", "")
    if not app_pw:
        pytest.fail("ERP_PG_APP_PASSWORD must be set.")

    with _connect("erp_app", app_pw) as conn:
        conn.autocommit = True
        with conn.cursor() as cur:
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute("CREATE TABLE public._should_fail (id int);")
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute("CREATE TABLE erp_auth._should_fail (id int);")
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute("CREATE ROLE _should_fail_role;")
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute("SET ROLE erp_auth_definer;")
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute("SET ROLE erp_migrator;")
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute("SET ROLE erp_provision_definer;")
            with pytest.raises(errors.InsufficientPrivilege):
                cur.execute("CREATE DATABASE _should_fail_db;")


def test_role_connectivity_login_roles_only() -> None:
    _, _, dbname, _ = _conn_params()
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
            assert cur.fetchone() == (role, dbname)


def test_bootstrap_script_is_idempotent() -> None:
    pw = _require_superpass()
    result = _run_bootstrap(pw)
    assert result.returncode == 0, f"Idempotent rerun failed:\n{result.stderr}\n{result.stdout}"


def test_bootstrap_fails_closed_on_unintended_membership() -> None:
    pw = _require_superpass()
    _, _, _, superuser = _conn_params()
    app_pw = os.environ.get("ERP_PG_APP_PASSWORD", "")
    if not app_pw:
        pytest.fail("ERP_PG_APP_PASSWORD must be set.")

    with _connect(superuser, pw) as admin_conn:
        admin_conn.autocommit = True
        _assert_disposable_cluster(admin_conn)
        with admin_conn.cursor() as admin_cur:
            try:
                admin_cur.execute("GRANT erp_auth_definer TO erp_app;")
                with _connect("erp_app", app_pw) as app_conn:
                    app_conn.autocommit = True
                    with app_conn.cursor() as app_cur:
                        app_cur.execute("SET ROLE erp_auth_definer;")
                        app_cur.execute("SELECT current_user;")
                        assert app_cur.fetchone() == ("erp_auth_definer",)
                        app_cur.execute("RESET ROLE;")

                result = _run_bootstrap(pw)
                combined = f"{result.stderr}\n{result.stdout}"
                assert result.returncode != 0
                assert "unintended role membership" in combined.lower()
                assert "erp_app -> erp_auth_definer" in combined
            finally:
                admin_cur.execute("REVOKE erp_auth_definer FROM erp_app;")
        _assert_zero_managed_memberships(admin_conn)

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
    _, _, _, superuser = _conn_params()
    with _connect(superuser, pw) as admin_conn:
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
    _, _, _, superuser = _conn_params()
    role_a = "_erp_test_unrel_a"
    role_b = "_erp_test_unrel_b"
    with _connect(superuser, pw) as admin_conn:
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
    _, expected_port, _, superuser = _conn_params()
    with _connect(superuser, pw) as conn, conn.cursor() as cur:
        cur.execute("SHOW server_version_num;")
        ver_num = int(str((cur.fetchone() or ("0",))[0]))
        assert 180000 <= ver_num < 190000

        cur.execute("SHOW listen_addresses;")
        listen = str((cur.fetchone() or ("",))[0]).strip().lower()
        assert listen in {"localhost", "127.0.0.1"}

        cur.execute("SHOW port;")
        assert str((cur.fetchone() or ("",))[0]).strip() == str(expected_port)
