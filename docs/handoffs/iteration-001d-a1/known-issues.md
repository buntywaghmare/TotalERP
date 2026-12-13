# Known Issues & Scope Boundaries — Iteration 001D-A1

1. **Cluster-wide role test isolation:** PostgreSQL roles are cluster-scoped, so `test_bootstrap_fails_closed_on_unintended_membership` temporarily grants `erp_auth_definer` to `erp_app` and revokes it in `finally` (and verifies `SET ROLE` is denied afterward). For `test_bootstrap_ignores_unrelated_role_memberships`, two disposable roles (`_erp_test_unrel_a`, `_erp_test_unrel_b`) are created and dropped in `finally`.
2. **Independent live PG18 reproduction:** Reviewer environment cannot directly connect to the developer's local Windows PostgreSQL 18.7 instance; submitted `pg18-verification.txt` and `verification-output.txt` provide verbatim execution logs.
3. **Host firewall / network layer:** `test_database_is_postgresql_18_localhost_only` verifies PostgreSQL `listen_addresses = 'localhost'` and `port = 5432` via SQL, not Windows Firewall rules directly.
4. **Windows collation (`English_United States.1252`):** UTF8 server encoding is active; Linux/RDS production collation parity (`C.UTF-8`/ICU) should be checked in 001D-B/CI.
5. **`pip-audit` scope:** `--skip-editable` excludes the editable `global-erp-saas-backend` package; it is a dependency audit, not a source-code security scan.
6. **Deferred to 001D-B:** 11 application tables, Alembic migration `0001_auth_rls_foundation.py`, 23 `erp_auth.*` functions, RLS policies, integrity triggers, and live `SEC-01`–`SEC-35` tests.
7. **Python runtime:** Local dev stays on Python `3.12.10` pending separate approval for Python `3.14`.
