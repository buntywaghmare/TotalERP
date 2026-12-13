# Known Issues & Scope Boundaries — Iteration 001D-A2

1. **Listener check vs. host firewall:** `test_database_is_postgresql_18_localhost_only` verifies PostgreSQL `listen_addresses = 'localhost'` and port via SQL, not Windows Firewall rules directly.
2. **Independent live PG18 reproduction:** Reviewer environment cannot directly access the local Windows PostgreSQL 18.7 binaries; however, `source-package.zip` contains the **complete** tested source tree so all 61 unit tests + guard test + static checks can be independently reproduced offline, and `verification-output.txt` records the verbatim live disposable-cluster run.
3. **Windows collation (`English_United States.1252`):** UTF8 server encoding is active; Linux/RDS production collation parity (`C.UTF-8`/ICU) should be checked in 001D-B/CI.
4. **`pip-audit --skip-editable` scope:** Dependency vulnerability audit only; excludes editable `global-erp-saas-backend`.
5. **Deferred to 001D-B:** 11 application tables, Alembic migration `0001_auth_rls_foundation.py`, 23 `erp_auth.*` functions, RLS policies, integrity triggers, and live `SEC-01`–`SEC-35` tests.
6. **Python runtime:** Local dev stays on Python `3.12.10` pending separate approval for Python `3.14`.
