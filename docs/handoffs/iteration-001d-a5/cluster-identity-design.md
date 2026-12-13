# Disposable Cluster Identity Design (Iteration 001D-A5)

## Trust Anchor Layers (All Required Before Any Cluster Mutation)
1. **Explicit opt-in:** `ERP_PG_DISPOSABLE_TEST_CLUSTER == "1"`.
2. **Independently anchored constants (in `test_pg_roles_bootstrap.py`, NOT env-overridable):**
   - Loopback hosts only (`127.0.0.1`, `::1`, `localhost`)
   - Port `5433` (never `5432`)
   - Database `erp_role_test_disposable` (never `global_erp_dev`)
   - Fixed OS-user canonical root `%LOCALAPPDATA%\GlobalERP-Dev\disposable-pg-root`
   - PostgreSQL major version `18` (`180000 <= server_version_num < 190000`)
3. **Protected local identity manifest (`cluster-identity.manifest`):**
   - Created by `run_disposable_pg18_tests.ps1` with restricted NTFS ACL (`current user RW`).
   - Contains `marker`, `host`, `port`, `dbname`, `data_directory`, `pg_major_version`, `created_at`, `run_id`.
   - Loaded and validated directly by `_load_and_validate_manifest()` inside `_assert_disposable_cluster()`.
   - Refused if missing, symlinked, missing fields, wrong port/DB/version, or `data_directory` outside anchored root.
4. **Live PostgreSQL server identity:**
   - Queries `current_database()`, `inet_server_addr()::text` (parsed as `ip_interface` for `/32`/`/128`), `inet_server_port()`, `current_setting('port')`, `current_setting('data_directory')`, `current_setting('server_version_num')`, and `pg_catalog.shobj_description(oid, 'pg_database')`.
   - Live database comment must match the manifest UUID marker verbatim.
   - If `ERP_PG_DISPOSABLE_MARKER` env var is set, it must also match the manifest marker.

## Trust Boundary Statement
This design protects against accidental misconfiguration, caller env-var overrides, unapproved clusters, symlink redirection, and pre-existing directory destruction. It does **not** defend against an attacker with arbitrary local code execution as the OS user running the tests.
