# Known Issues & Scope Boundaries — Iteration 001D-A3

1. **Listener check vs. Windows Firewall:** SQL checks confirm `listen_addresses = 'localhost'` and port, not host firewall rules.
2. **Independent live PG18 reproduction:** Reviewer environment cannot access local Windows PostgreSQL 18.7; `source-package.zip` enables full offline reproduction of the 61 unit + 2 guard tests, while `verification-output.txt` records the live disposable `5433` run and shared `5432` before/after proof.
3. **Windows collation (`English_United States.1252`):** UTF8 encoding active; Linux/RDS collation parity (`C.UTF-8`/ICU) to be verified in 001D-B/CI.
4. **`pip-audit --skip-editable` scope:** Dependency audit only; excludes editable `global-erp-saas-backend`.
5. **Deferred to 001D-B:** 11 application tables, Alembic migration `0001_auth_rls_foundation.py`, 23 `erp_auth.*` functions, RLS policies, integrity triggers, and live `SEC-01`–`SEC-35` tests.
6. **Python runtime:** Local dev remains Python `3.12.10` pending separate approval for Python `3.14`.
