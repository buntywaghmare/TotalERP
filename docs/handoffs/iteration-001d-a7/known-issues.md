# Known Issues & Scope Boundaries — Iteration 001D-A7

1. **OS-user trust boundary:** Protects against accidental misconfiguration, env overrides, symlink redirection, mismatched manifest paths, startup-timeout leaks, and unverified cleanup — not local code execution as the OS user.
2. **Independent live PG18 reproduction:** Reviewer environment cannot access local Windows PG 18.7; `source-package.zip` enables full offline reproduction of the 72 offline tests (61 unit + 11 lifecycle-logic tests).
3. **Host firewall rules:** SQL checks verify PostgreSQL listener configuration (`localhost`/`127.0.0.1`), not Windows Firewall rules directly.
4. **Windows collation (`English_United States.1252`):** UTF8 encoding active; Linux/RDS collation parity (`C.UTF-8`/ICU) checked in 001D-B/CI.
5. **`pip-audit --skip-editable`:** Dependency audit only; excludes editable `global-erp-saas-backend`.
6. **Deferred to 001D-B:** 11 application tables, Alembic migration `0001_auth_rls_foundation.py`, 23 `erp_auth.*` functions, RLS policies, integrity triggers, and live `SEC-01`–`SEC-35` tenant-isolation tests.
