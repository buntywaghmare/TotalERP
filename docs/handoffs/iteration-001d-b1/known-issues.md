# Known Issues & Scope Boundaries — Iteration 001D-B1

1. **001D-A closure note:** Closed after final planned launcher iteration `001D-A9` (zero defects in `bootstrap_db.sql` or `backend/app/`, 87/87 live PG18.7 tests passed, 6/6 native `.cmd` wrapper tests passed, 72/72 offline tests independently reproduced). Deferred launcher-only perfection items from A9 review (`start_fail`/`psql_fail` wrapper scenarios, exact run-ID match inside `Remove-OwnedArtifact`, `icacls` exit check) remain tracked as non-blocking test-harness debt.
2. **Deferred to 001D-B2 (next increment):** All 23 `erp_auth.*` `SECURITY DEFINER` functions (`0002_erp_auth_functions.py`) and live `SEC-01`–`SEC-35` integration tests.
3. **Note on `ruff` run in `verification-output.txt`:** Initial automated run captured 5 `E501` line-length notices in SQL strings plus 2 in `test_pg_schema_rls.py`; both were resolved and re-verified (`RUFF_EXIT: 0`, `MYPY_EXIT: 0`).
4. **Custom GUC trust limitation (Rev 6 §6):** RLS protects against missing-predicate/logic bugs, not arbitrary SQL injection/RCE inside `erp_app`.
5. **Windows collation (`English_United States.1252`):** UTF8 encoding active; Linux/RDS collation parity (`C.UTF-8`/ICU) to be verified in CI.
6. **`pip-audit --skip-editable`:** Dependency vulnerability audit only; excludes editable `global-erp-saas-backend`.
