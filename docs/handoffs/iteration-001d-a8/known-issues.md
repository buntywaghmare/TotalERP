# Known Issues & Scope Boundaries — Iteration 001D-A8

1. **OS-user trust boundary:** Protects against misconfiguration, env overrides, symlink redirection, mismatched manifest paths, startup-timeout leaks, and unverified cleanup — not arbitrary local code execution as the OS user.
2. **Fault-injection scope:** `-FaultInjectMode` exercises real PowerShell state transitions, `finally` isolation, manifest retention, exit codes, and report writing without launching a real failing `postgres.exe` binary.
3. **Independent live PG18 reproduction:** Reviewer environment cannot access local Windows PG 18.7; `source-package.zip` enables full offline reproduction of the 73 offline tests (61 unit + 11 lifecycle-logic + 1 same-root dir test).
4. **Host firewall rules:** SQL listener checks verify PostgreSQL `localhost`/`127.0.0.1` binding, not Windows Firewall rules directly.
5. **Windows collation (`English_United States.1252`):** UTF8 active; Linux/RDS collation parity (`C.UTF-8`/ICU) checked in 001D-B/CI.
6. **`pip-audit --skip-editable`:** Dependency audit only; excludes editable `global-erp-saas-backend`.
7. **Deferred to 001D-B:** 11 application tables, Alembic migration `0001_auth_rls_foundation.py`, 23 `erp_auth.*` functions, RLS policies, integrity triggers, and live `SEC-01`–`SEC-35` tests.
