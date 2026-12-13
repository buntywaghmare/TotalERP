# Known Issues & Scope Boundaries — Iteration 001D-A5

1. **OS-user trust boundary:** Protects against accidental misconfiguration, caller env overrides, symlink redirection, and unapproved clusters; not against local code execution as the OS user.
2. **Independent live PG18 reproduction:** Reviewer environment cannot access local Windows PG 18.7; `source-package.zip` enables full offline inspection and unit/guard test reproduction.
3. **Host firewall rules:** SQL checks verify PostgreSQL listener configuration (`localhost`/`127.0.0.1`), not Windows Firewall rules directly.
4. **Windows collation (`English_United States.1252`):** UTF8 encoding active; Linux/RDS collation parity (`C.UTF-8`/ICU) checked in 001D-B/CI.
5. **`pip-audit --skip-editable`:** Dependency audit only; excludes editable `global-erp-saas-backend`.
6. **Deferred to 001D-B:** 11 application tables, Alembic migration `0001_auth_rls_foundation.py`, 23 `erp_auth.*` functions, RLS policies, integrity triggers, and live `SEC-01`–`SEC-35` tests.
7. **Python runtime:** Local dev stays on Python `3.12.10` pending separate approval for Python `3.14`.
