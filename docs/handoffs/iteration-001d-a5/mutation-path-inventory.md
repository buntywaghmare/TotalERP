# Mutation-Path Inventory — `backend/tests/test_pg_roles_bootstrap.py` (001D-A5)

| Function | Can Mutate Cluster? | Guard |
| :--- | :---: | :--- |
| `_run_bootstrap(superpass)` | **YES** | `ERP_PG_DISPOSABLE_TEST_CLUSTER=1` + anchored host/port/DB + live `_assert_disposable_cluster(verify_conn)` (loads manifest + live server identity) **before** spawning `psql` |
| `test_bootstrap_script_is_idempotent` | **YES** | Calls `_run_bootstrap(pw)` |
| `test_bootstrap_fails_closed_on_unintended_membership` | **YES** | Calls `_assert_disposable_cluster(admin_conn)` before `GRANT` + calls `_run_bootstrap(pw)` |
| `test_cleanup_after_assertion_failure_leaves_zero_residuals` | **YES** | Calls `_assert_disposable_cluster(admin_conn)` before `GRANT` |
| `test_bootstrap_ignores_unrelated_role_memberships` | **YES** | Calls `_assert_disposable_cluster(admin_conn)` before DDL + calls `_run_bootstrap(pw)` |
| `test_disposable_cluster_guard_anchored_matrix` | NO | Pure unit test |
| `test_caller_cannot_override_anchored_root_via_env` | NO | Pure unit test |
| `test_manifest_validation_rejects_missing_and_mismatched` | NO | Pure unit test |
| `test_run_bootstrap_refuses_without_flag_and_executes_zero_sql` | NO | Pure unit test (`monkeypatch` blocks `subprocess.run`) |
| `test_expected_roles_exist_with_exact_rev6_attributes` | NO | Read-only catalog query |
| `test_zero_cross_role_memberships` | NO | Read-only catalog query |
| `test_schema_ownership_and_create_lockdown` | NO | Read-only privilege checks |
| `test_erp_app_cannot_perform_privileged_operations` | NO | Negative tests (`InsufficientPrivilege`) |
| `test_role_connectivity_login_roles_only` | NO | Read-only `SELECT current_user, current_database()` |
| `test_database_is_postgresql_18_localhost_only` | NO | Read-only `SHOW` queries |
