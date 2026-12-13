# Global ERP SaaS — Development Status

**Last Updated:** 2026-12-13  
**Design Revision:** **Rev 6** (`database-design.md`, `acceptance-criteria.md`, `ADR-0001`)  
**Active Branch:** `feat/iter-001d-a4-anchored-cluster`  
**Parent Commit:** `56d8248` (`docs(review): archive ChatGPT review for iteration 001d-a3`)

## Completed / In-Review Iterations
- **Iterations 001 → 001C-R2 (`b50d0b4`):** Pure-Python security foundation (**61/61 unit tests APPROVED & independently reproduced**).
- **Iteration 001D-A (`fd0a856`) → A1 (`762e8dc`) → A2 (`67a230f`) → A3 (`56d8248`):** Native PG 18.7, 5-role bootstrap with fail-closed membership check (**SQL APPROVED**), reproducible source package (**61/61 reproduced**), full mutation-path guard (**accepted**).
- **Iteration 001D-A4 (`feat/iter-001d-a4-anchored-cluster`, pending independent ChatGPT review):**
  - Independently anchored disposable cluster identity (`5433`, `erp_role_test_disposable`, fixed OS-user root, loopback `inet_server_addr()` CIDR check, live `pg_database` UUID identity marker).
  - Controlled repo-tracked launcher `backend/scripts/run_disposable_pg18_tests.ps1` (included in `source-package.zip`).
  - Fresh venv `uv sync --locked --extra dev` (0), `pytest -v` (**74/74 passed**), `ruff` (0), `mypy --strict` (0), `pip-audit --skip-editable` (0).
  - Disposable `5433` residuals: `0` roles / `0` memberships; stopped & deleted. Shared `5432` before/after: **`SHARED_5432_UNCHANGED: True`**.

## Deferred to 001D-B (Next Stage)
- 11 application tables, Alembic migration `0001_auth_rls_foundation.py`, 23 `erp_auth.*` `SECURITY DEFINER` functions, RLS policies, integrity triggers, live `SEC-01`–`SEC-35` integration tests.
