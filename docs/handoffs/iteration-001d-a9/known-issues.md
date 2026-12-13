# Known Issues & Scope Boundaries — Iteration 001D-A9 (Final A-Stage)

1. **OS-user trust boundary:** Disposable cluster guard protects against accidental misconfiguration, caller env overrides, symlink redirection, mismatched manifest paths, and unverified cleanup — not arbitrary local code execution as the OS user.
2. **Wrapper vs. live failure boundary:** Wrapper tests validate the real PowerShell launcher's native process invocation, exit-code propagation, and manifest/directory preservation. Live PostgreSQL 18.7 tests validate the real server lifecycle and 5-role security boundaries.
3. **Independent live PG18 reproduction:** Reviewer environment cannot connect to the developer's local Windows PG 18.7; `source-package.zip` enables full offline reproduction of the 72 offline tests.
4. **Host firewall rules:** SQL listener checks verify `localhost`/`127.0.0.1` binding, not Windows Firewall rules directly.
5. **Windows collation (`English_United States.1252`):** UTF8 encoding active; Linux/RDS collation parity (`C.UTF-8`/ICU) checked in 001D-B/CI.
6. **`pip-audit --skip-editable`:** Dependency audit only; excludes editable `global-erp-saas-backend`.
7. **Deferred to 001D-B (Next Stage):** 11 application tables, Alembic migration `0001_auth_rls_foundation.py`, 23 `erp_auth.*` functions, RLS policies, integrity triggers, live `SEC-01`–`SEC-35` integration tests.
