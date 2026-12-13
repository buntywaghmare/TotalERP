# Known Issues & Scope Boundaries — Iteration 001D-B1-R1

1. **Dependency manifest vs. lockfile:** `backend/pyproject.toml` uses compatible ranges (`sqlalchemy>=2.0,<3.0`, `alembic>=1.14,<2.0`); `backend/uv.lock` locks exact tested versions (`sqlalchemy==2.1.10`, `alembic==1.20.1`).
2. **Destructive downgrade scope:** `alembic downgrade base` drops all 11 tables (`CASCADE`) and 5 trigger functions; executed strictly against the disposable PG 18.7 test database, never production.
3. **Deferred to 001D-B2:** All 23 `erp_auth.*` `SECURITY DEFINER` functions (`0002_erp_auth_functions.py`) and live `SEC-01`–`SEC-35` integration tests.
4. **001D-A closure note:** Closed after `001D-A9` with documented non-blocking test-harness wrapper debt.
5. **Custom GUC trust limitation (Rev 6 §6):** RLS protects against missing-predicate/logic bugs, not arbitrary SQL injection/RCE inside `erp_app`.
6. **Windows collation (`English_United States.1252`):** UTF8 encoding active; Linux/RDS collation parity (`C.UTF-8`/ICU) checked in CI.
7. **`pip-audit --skip-editable`:** Dependency vulnerability audit only; excludes editable `global-erp-saas-backend`.
