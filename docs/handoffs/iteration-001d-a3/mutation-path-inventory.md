# Mutation-Path Inventory — `backend/tests/test_pg_roles_bootstrap.py` (001D-A3)

| Helper / Test Function | Can Mutate Cluster? | Mutation Type | Guard Mechanism |
| :--- | :---: | :--- | :--- |
| `_run_bootstrap(superpass)` | **YES** | Executes `bootstrap_db.sql` (roles, DB/schema privileges) | Requires `ERP_PG_DISPOSABLE_TEST_CLUSTER=1` AND live `_assert_disposable_cluster(verify_conn)` **before** spawning `psql` |
| `test_bootstrap_script_is_idempotent` | **YES** | Calls `_run_bootstrap(pw)` | Gated inside `_run_bootstrap()` (zero SQL if guard fails) |
| `test_bootstrap_fails_closed_on_unintended_membership` | **YES** | `GRANT`/`REVOKE` + `_run_bootstrap(pw)` | Calls `_assert_disposable_cluster(admin_conn)` before `GRANT` AND inside `_run_bootstrap()` |
| `test_cleanup_after_assertion_failure_leaves_zero_residuals` | **YES** | `GRANT`/`REVOKE` | Calls `_assert_disposable_cluster(admin_conn)` before `GRANT` |
| `test_bootstrap_ignores_unrelated_role_memberships` | **YES** | `CREATE ROLE`/`DROP ROLE`/`GRANT` + `_run_bootstrap(pw)` | Calls `_assert_disposable_cluster(admin_conn)` before DDL AND inside `_run_bootstrap()` |
| `test_expected_roles_exist_with_exact_rev6_attributes` | NO | Read-only `pg_roles` SELECT | Read-only |
| `test_zero_cross_role_memberships` | NO | Read-only `pg_auth_members` SELECT | Read-only |
| `test_schema_ownership_and_create_lockdown` | NO | Read-only catalog privilege checks | Read-only |
| `test_erp_app_cannot_perform_privileged_operations` | NO | Negative tests (all expected `InsufficientPrivilege`) | Read-only / denied |
| `test_role_connectivity_login_roles_only` | NO | `SELECT current_user, current_database()` | Read-only |
| `test_database_is_postgresql_18_localhost_only` | NO | `SHOW server_version_num / listen_addresses / port` | Read-only |
| `test_disposable_cluster_guard_blocks_unsafe_targets` | NO | Pure unit test | N/A |
| `test_run_bootstrap_refuses_without_flag_and_executes_zero_sql` | NO | Pure unit test (`monkeypatch` blocks `subprocess.run`) | N/A |

All 5 mutation paths share the single canonical `_assert_disposable_cluster()` / `_validate_disposable_cluster_params()` guard. Unsafe default fallbacks (`5432`, `global_erp_dev`) are completely removed.
