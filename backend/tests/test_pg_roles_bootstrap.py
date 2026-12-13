"""Real PostgreSQL 18 role & privilege boundary tests for Iteration 001D-A4.

Every cluster-mutating path is gated by `_assert_disposable_cluster()` against
**independently anchored** constants (NOT derived from connection env vars):
  - Approved host: loopback only (`127.0.0.1`, `::1`, `localhost`)
  - Approved port: `5433` (never `5432`)
  - Approved DB: `erp_role_test_disposable` (never `global_erp_dev`)
  - Approved canonical root: `%LOCALAPPDATA%/GlobalERP-Dev/disposable-pg-root`
    (cannot be overridden by any `ERP_PG_*` env var)
  - PostgreSQL major version: `18` (`180000 <= server_version_num < 190000`)
  - Live DB identity marker: `pg_catalog.shobj_description(oid, 'pg_database')`
    must match `global_erp_disposable_cluster:<uuid>` stamped by the launcher.

Trust boundary: if an attacker has arbitrary local code execution as the OS user
running the tests, they can modify both the launcher and test code. This guard
prevents accidental misconfiguration, caller env-var overrides, and unapproved
PostgreSQL clusters from ever receiving cluster-wide role mutations.
"""

from __future__ import annotations

import ipaddress
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import psycopg
import pytest
from psycopg import errors

# --- Independently anchored disposable cluster constants (NOT env-overridable) ---
APPROVED_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})
APPROVED_DISPOSABLE_PORT = 5433
APPROVED_DISPOSABLE_DB = "erp_role_test_disposable"
CLUSTER_MARKER_PREFIX = "global_erp_disposable_cluster:"
SHARED_DEV_DATA_FRAGMENTS = ("program files/postgresql/18/data",)

EXPECTED_ROLES = {
    "erp_migrator": True,
    "erp_provisioner": True,
    "erp_provision_definer": False,
    "erp_auth_definer": False,
    "erp_app": True,
}

BOOTSTRAP_SQL = Path(__file__).resolve().parent.parent / "scripts" / "bootstrap_db.sql"


def _anchored_disposable_root() -> Path:
    """Return the fixed OS-user disposable test root (never read from ERP_PG_*)."""
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app_data:
        return (Path(local_app_data) / "GlobalERP-Dev" / "disposable-pg-root").resolve(
            strict=False
        )
    return (Path.home() / ".local" / "share" / "global-erp-dev" / "disposable-pg-root").resolve(
        strict=False
    )


def _is_loopback_host(host: str) -> bool:
    clean = host.strip().lower()
    if clean == "localhost":
        return True
    try:
        return ipaddress.ip_interface(clean).ip.is_loopback
    except ValueError:
        return False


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


def _validate_disposable_cluster_identity(
    *,
    disposable_flag: str,
    conn_host: str,
    server_addr: str | None,
    server_port: int,
    configured_port: int,
    dbname: str,
    data_directory: str,
    server_version_num: int,
    expected_marker: str,
    live_db_comment: str | None,
    anchored_root: Path | None = None,
) -> None:
    if disposable_flag != "1":
        raise RuntimeError(
            "Refusing cluster-wide mutation: set ERP_PG_DISPOSABLE_TEST_CLUSTER=1."
        )
    if not _is_loopback_host(conn_host):
        raise RuntimeError(f"Refusing cluster-wide mutation on non-loopback host: {conn_host!r}")
    if server_addr is not None and not _is_loopback_host(server_addr):
        raise RuntimeError(
            f"Refusing cluster-wide mutation: server endpoint is non-loopback: {server_addr!r}"
        )
    if configured_port != APPROVED_DISPOSABLE_PORT or server_port != APPROVED_DISPOSABLE_PORT:
        raise RuntimeError(
            f"Refusing cluster-wide mutation: port must equal anchored "
            f"{APPROVED_DISPOSABLE_PORT} (got configured={configured_port}, server={server_port})."
        )
    if dbname.strip() != APPROVED_DISPOSABLE_DB:
        raise RuntimeError(
            f"Refusing cluster-wide mutation: DB must equal anchored "
            f"{APPROVED_DISPOSABLE_DB!r} (got {dbname!r})."
        )
    if not (180000 <= server_version_num < 190000):
        raise RuntimeError(
            f"Refusing cluster-wide mutation: expected PG18, got {server_version_num}."
        )

    root_path = (anchored_root or _anchored_disposable_root()).resolve(strict=False)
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
            f"{data_path} is not contained inside anchored root {root_path}"
        )

    if not expected_marker.startswith(CLUSTER_MARKER_PREFIX):
        raise RuntimeError(
            "Refusing cluster-wide mutation: missing or invalid cluster identity marker prefix."
        )
    if (live_db_comment or "").strip() != expected_marker.strip():
        raise RuntimeError(
            "Refusing cluster-wide mutation: live DB identity marker does not match launcher."
        )


def _load_and_validate_manifest(manifest_path: Path, expected_root: Path) -> dict[str, object]:
    if not manifest_path.is_file() or manifest_path.is_symlink():
        raise RuntimeError(f"Missing or unsafe cluster identity manifest: {manifest_path}")
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise RuntimeError("Cluster identity manifest must be a JSON object.")
    required = {
        "marker",
        "host",
        "port",
        "dbname",
        "data_directory",
        "pg_major_version",
        "created_at",
        "run_id",
    }
    missing = required - set(raw.keys())
    if missing:
        raise RuntimeError(f"Cluster identity manifest missing fields: {sorted(missing)}")
    if not _is_loopback_host(str(raw["host"])):
        raise RuntimeError("Manifest host must be loopback.")
    if int(str(raw["port"])) != APPROVED_DISPOSABLE_PORT:
        raise RuntimeError("Manifest port does not match anchored disposable port.")
    if str(raw["dbname"]) != APPROVED_DISPOSABLE_DB:
        raise RuntimeError("Manifest dbname does not match anchored disposable DB.")
    if int(str(raw["pg_major_version"])) != 18:
        raise RuntimeError("Manifest pg_major_version must be 18.")
    if not str(raw["marker"]).startswith(CLUSTER_MARKER_PREFIX):
        raise RuntimeError("Manifest marker has invalid prefix.")
    m_data = Path(str(raw["data_directory"])).resolve(strict=False)
    if m_data == expected_root or not m_data.is_relative_to(expected_root):
        raise RuntimeError("Manifest data_directory is outside anchored root.")
    return raw


def _assert_manifest_matches_live_dir(manifest_data_dir: str, live_data_dir: str) -> None:
    manifest_data_path = Path(manifest_data_dir).resolve(strict=False)
    live_data_path = Path(live_data_dir).resolve(strict=False)
    if manifest_data_path != live_data_path:
        raise RuntimeError(
            "Live data_directory does not equal manifest data_directory: "
            f"{live_data_path} != {manifest_data_path}"
        )


def _assert_disposable_cluster(conn: psycopg.Connection[tuple[object, ...]]) -> None:
    host, _, _, _ = _conn_params()
    root = _anchored_disposable_root()
    manifest_path = root / "cluster-identity.manifest"
    manifest = _load_and_validate_manifest(manifest_path, root)
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT current_database(),
                   inet_server_addr()::text,
                   inet_server_port(),
                   current_setting('port')::int,
                   current_setting('data_directory'),
                   current_setting('server_version_num')::int,
                   pg_catalog.shobj_description(d.oid, 'pg_database')
            FROM pg_catalog.pg_database d
            WHERE d.datname = current_database();
            """
        )
        row = cur.fetchone()
    if row is None:
        raise RuntimeError("Failed to query live PostgreSQL cluster identity.")
    dbname, srv_addr, srv_port, cfg_port, data_dir, ver_num, db_comment = row
    env_marker = os.environ.get("ERP_PG_DISPOSABLE_MARKER", "")
    manifest_marker = str(manifest["marker"])
    if env_marker and env_marker.strip() != manifest_marker.strip():
        raise RuntimeError("Env marker disagrees with protected cluster identity manifest.")
    _assert_manifest_matches_live_dir(str(manifest["data_directory"]), str(data_dir))
    _validate_disposable_cluster_identity(
        disposable_flag=os.environ.get("ERP_PG_DISPOSABLE_TEST_CLUSTER", ""),
        conn_host=host,
        server_addr=None if srv_addr is None else str(srv_addr),
        server_port=int(str(srv_port)) if srv_port is not None else -1,
        configured_port=int(str(cfg_port)),
        dbname=str(dbname),
        data_directory=str(data_dir),
        server_version_num=int(str(ver_num)),
        expected_marker=manifest_marker,
        live_db_comment=None if db_comment is None else str(db_comment),
        anchored_root=root,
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
    """Execute bootstrap_db.sql ONLY after live anchored disposable-cluster verification."""
    host, port, dbname, superuser = _conn_params()
    if os.environ.get("ERP_PG_DISPOSABLE_TEST_CLUSTER", "") != "1":
        raise RuntimeError(
            "Refusing cluster-wide mutation: set ERP_PG_DISPOSABLE_TEST_CLUSTER=1."
        )
    if not _is_loopback_host(host) or port != APPROVED_DISPOSABLE_PORT:
        raise RuntimeError("Refusing cluster-wide mutation: unapproved host/port.")
    if dbname != APPROVED_DISPOSABLE_DB:
        raise RuntimeError("Refusing cluster-wide mutation: unapproved database.")

    # Fail closed on live cluster identity before spawning psql subprocess.
    with _connect(superuser, superpass) as verify_conn:
        _assert_disposable_cluster(verify_conn)

    raw_psql = os.environ.get("ERP_PSQL_EXE", "").strip()
    if raw_psql:
        candidate = Path(raw_psql).resolve(strict=False)
        if not candidate.is_absolute() or candidate.name.lower() not in {"psql", "psql.exe"}:
            raise RuntimeError(f"Refusing unapproved psql executable: {raw_psql!r}")
        if not candidate.is_file():
            raise RuntimeError(f"Missing psql executable: {candidate}")
        psql_exe = str(candidate)
    else:
        default_psql = Path(r"C:\Program Files\PostgreSQL\18\bin\psql.exe")
        found_psql = str(default_psql) if default_psql.is_file() else (shutil.which("psql") or "")
        if not found_psql:
            raise RuntimeError("Could not locate PostgreSQL psql executable.")
        psql_exe = str(Path(found_psql).resolve(strict=True))

    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", superuser):
        raise RuntimeError(f"Refusing invalid PostgreSQL role name: {superuser!r}")
    if not (1 <= port <= 65535) or port != APPROVED_DISPOSABLE_PORT:
        raise RuntimeError(f"Refusing unapproved TCP port: {port}")
    norm_host = host.strip().lower()
    if norm_host not in APPROVED_LOOPBACK_HOSTS:
        raise RuntimeError(f"Refusing unapproved host: {host!r}")
    assert BOOTSTRAP_SQL.is_file(), f"Missing {BOOTSTRAP_SQL}"

    # Pass validated allowlisted/canonical values as an argument list (shell=False).
    safe_host = next(h for h in APPROVED_LOOPBACK_HOSTS if h == norm_host)
    env = os.environ.copy()
    env["PGPASSWORD"] = superpass
    return subprocess.run(
        [
            psql_exe,
            "-v",
            "ON_ERROR_STOP=1",
            "-h",
            safe_host,
            "-p",
            str(APPROVED_DISPOSABLE_PORT),
            "-U",
            superuser,
            "-d",
            APPROVED_DISPOSABLE_DB,
            "-f",
            str(BOOTSTRAP_SQL),
        ],
        env=env,
        shell=False,
        capture_output=True,
        text=True,
        check=False,
    )


def test_disposable_cluster_guard_anchored_matrix(tmp_path: Path) -> None:
    root = (tmp_path / "GlobalERP-Dev" / "disposable-pg-root").resolve(strict=False)
    valid_dir = str(root / "pg18-test-cluster")
    marker = f"{CLUSTER_MARKER_PREFIX}abc123"

    def _call(**overrides: object) -> None:
        kwargs: dict[str, object] = {
            "disposable_flag": "1",
            "conn_host": "127.0.0.1",
            "server_addr": "127.0.0.1",
            "server_port": APPROVED_DISPOSABLE_PORT,
            "configured_port": APPROVED_DISPOSABLE_PORT,
            "dbname": APPROVED_DISPOSABLE_DB,
            "data_directory": valid_dir,
            "server_version_num": 180007,
            "expected_marker": marker,
            "live_db_comment": marker,
            "anchored_root": root,
        }
        kwargs.update(overrides)
        _validate_disposable_cluster_identity(**kwargs)  # type: ignore[arg-type]

    # 1. Correct anchored identity passes.
    _call()

    # 2. Correct port, wrong DB -> rejected.
    with pytest.raises(RuntimeError, match="DB must equal anchored"):
        _call(dbname="global_erp_dev")

    # 3. Correct DB, wrong port -> rejected.
    with pytest.raises(RuntimeError, match="port must equal anchored"):
        _call(server_port=5432, configured_port=5432)

    # 4. Correct port and DB, wrong data directory -> rejected.
    with pytest.raises(RuntimeError, match="not contained inside anchored root"):
        _call(data_directory="C:/tmp/not-a-real-test-cluster")

    # 5. Remote host -> rejected.
    with pytest.raises(RuntimeError, match="non-loopback host"):
        _call(conn_host="10.0.0.5")

    # 6. Shared PostgreSQL data directory -> rejected.
    with pytest.raises(RuntimeError, match="shared dev data_directory"):
        _call(data_directory=r"C:\Program Files\PostgreSQL\18\data")

    # 7. Missing / mismatched cluster identity marker -> rejected.
    with pytest.raises(RuntimeError, match="missing or invalid cluster identity marker"):
        _call(expected_marker="")
    with pytest.raises(RuntimeError, match="does not match launcher"):
        _call(live_db_comment=f"{CLUSTER_MARKER_PREFIX}other")

    # 8. Wrong PG major version -> rejected.
    with pytest.raises(RuntimeError, match="expected PG18"):
        _call(server_version_num=170005)


def test_caller_cannot_override_anchored_root_via_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ERP_PG_DISPOSABLE_TEST_ROOT", "C:/tmp/attacker-root")
    monkeypatch.setenv("ERP_PG_PORT", "5433")
    monkeypatch.setenv("ERP_PG_DB", APPROVED_DISPOSABLE_DB)

    with pytest.raises(RuntimeError, match="not contained inside anchored root"):
        _validate_disposable_cluster_identity(
            disposable_flag="1",
            conn_host="127.0.0.1",
            server_addr="127.0.0.1",
            server_port=5433,
            configured_port=5433,
            dbname=APPROVED_DISPOSABLE_DB,
            data_directory="C:/tmp/attacker-root/pg18-test-cluster",
            server_version_num=180007,
            expected_marker=f"{CLUSTER_MARKER_PREFIX}abc",
            live_db_comment=f"{CLUSTER_MARKER_PREFIX}abc",
        )


def test_manifest_validation_rejects_missing_and_mismatched(tmp_path: Path) -> None:
    root = (tmp_path / "GlobalERP-Dev" / "disposable-pg-root").resolve(strict=False)
    root.mkdir(parents=True)
    mpath = root / "cluster-identity.manifest"

    with pytest.raises(RuntimeError, match="Missing or unsafe cluster identity manifest"):
        _load_and_validate_manifest(mpath, root)

    valid_manifest = {
        "marker": f"{CLUSTER_MARKER_PREFIX}12345",
        "host": "127.0.0.1",
        "port": 5433,
        "dbname": APPROVED_DISPOSABLE_DB,
        "data_directory": str(root / "pg18-test-cluster"),
        "pg_major_version": 18,
        "created_at": "2026-12-13T00:00:00Z",
        "run_id": "run1",
    }
    mpath.write_text(json.dumps(valid_manifest), encoding="utf-8")
    loaded = _load_and_validate_manifest(mpath, root)
    assert loaded["marker"] == valid_manifest["marker"]

    bad_port = dict(valid_manifest, port=5432)
    mpath.write_text(json.dumps(bad_port), encoding="utf-8")
    with pytest.raises(RuntimeError, match="Manifest port"):
        _load_and_validate_manifest(mpath, root)

    bad_dir = dict(valid_manifest, data_directory="C:/tmp/outside-root")
    mpath.write_text(json.dumps(bad_dir), encoding="utf-8")
    with pytest.raises(RuntimeError, match="outside anchored root"):
        _load_and_validate_manifest(mpath, root)


def test_manifest_rejects_different_directory_inside_same_approved_root(tmp_path: Path) -> None:
    root = (tmp_path / "GlobalERP-Dev" / "disposable-pg-root").resolve(strict=False)
    dir_a = str(root / "cluster-A")
    dir_b = str(root / "cluster-B")

    # Identical canonical paths pass.
    _assert_manifest_matches_live_dir(dir_a, dir_a)

    # Two distinct directories inside the same approved root MUST fail closed.
    with pytest.raises(RuntimeError, match="does not equal manifest data_directory"):
        _assert_manifest_matches_live_dir(dir_a, dir_b)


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
    monkeypatch.setenv("ERP_PG_DB", APPROVED_DISPOSABLE_DB)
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
        assert rolcanlogin is EXPECTED_ROLES[str(rolname)]
        assert rolsuper is False
        assert rolbypassrls is False
        assert rolcreatedb is False
        assert rolcreaterole is False
        assert rolreplication is False
        assert rolinherit is False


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
            "SELECT n.nspname, pg_catalog.pg_get_userbyid(n.nspowner) "
            "FROM pg_catalog.pg_namespace n WHERE n.nspname = 'erp_auth';"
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
            assert cur.fetchone() == (True, False, True, False)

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
    _, _, _, superuser = _conn_params()
    with _connect(superuser, pw) as conn, conn.cursor() as cur:
        cur.execute("SHOW server_version_num;")
        ver_num = int(str((cur.fetchone() or ("0",))[0]))
        assert 180000 <= ver_num < 190000

        cur.execute("SHOW listen_addresses;")
        listen = str((cur.fetchone() or ("",))[0]).strip().lower()
        assert listen in {"localhost", "127.0.0.1"}

        cur.execute("SHOW port;")
        assert int(str((cur.fetchone() or ("0",))[0]).strip()) == APPROVED_DISPOSABLE_PORT


def test_run_bootstrap_rejects_invalid_subprocess_inputs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ERP_PG_DISPOSABLE_TEST_CLUSTER", "1")
    monkeypatch.setenv("ERP_PG_DB", APPROVED_DISPOSABLE_DB)
    monkeypatch.setenv("ERP_PG_PORT", str(APPROVED_DISPOSABLE_PORT))
    monkeypatch.setenv("ERP_PG_HOST", "127.0.0.1")
    monkeypatch.setenv("ERP_PG_SUPERUSER", "postgres")

    # Non-loopback host rejected.
    monkeypatch.setenv("ERP_PG_HOST", "10.0.0.1")
    with pytest.raises(RuntimeError, match="unapproved host/port"):
        _run_bootstrap("dummy-not-used")

    # Out-of-range or non-disposable port rejected.
    monkeypatch.setenv("ERP_PG_HOST", "127.0.0.1")
    monkeypatch.setenv("ERP_PG_PORT", "5432")
    with pytest.raises(RuntimeError, match="unapproved host/port"):
        _run_bootstrap("dummy-not-used")

    # Invalid database rejected.
    monkeypatch.setenv("ERP_PG_PORT", str(APPROVED_DISPOSABLE_PORT))
    monkeypatch.setenv("ERP_PG_DB", "global_erp_dev")
    with pytest.raises(RuntimeError, match="unapproved database"):
        _run_bootstrap("dummy-not-used")
