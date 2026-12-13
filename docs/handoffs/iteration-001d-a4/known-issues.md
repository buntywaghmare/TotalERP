# Known Issues & Scope Boundaries — Iteration 001D-A4

1. **OS-user trust boundary:** If an attacker has arbitrary local code execution as the OS user running the tests, they can edit both the launcher and test code. This guard protects against accidental misconfiguration, caller env-var overrides, and unapproved PostgreSQL clusters.
2. **Independent live PG18 reproduction:** Reviewer environment cannot access local Windows PostgreSQL 18.7; `source-package.zip` enables full offline inspection (including `run_disposable_pg18_tests.ps1`) and offline reproduction of the 61 unit + 3 guard tests.
3. **Host firewall rules:** SQL listener checks verify `localhost`/`127.0.0.1` binding, not Windows Firewall rules directly.
4. **Windows collation (`English_United States.1252`):** UTF8 server encoding active; Linux/RDS collation parity (`C.UTF-8`/ICU) to be verified in 001D-B/CI.
5. **`pip-audit --skip-editable`:** Dependency audit only; excludes editable `global-erp-saas-backend`.
6. **Deferred to 001D-B:** 11 application tables, Alembic migration `0001_auth_rls_foundation.py`, 23 `erp_auth.*` functions, RLS policies, triggers, and `SEC-01`–`SEC-35` tests.
7. **Python runtime:** Local dev stays on Python `3.12.10` pending separate approval for Python `3.14`.
