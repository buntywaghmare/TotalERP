# Global ERP SaaS — Development Status

**Last Updated:** 2026-12-13  
**Design Revision:** **Rev 6** (`database-design.md`, `acceptance-criteria.md`, `ADR-0001`)  
**Active Branch:** `feat/iter-001d-a9-wrapper-closure`  
**Parent Commit:** `9a42c93` (`docs(review): archive ChatGPT review for iteration 001d-a8`)

## Completed / In-Review Iterations
- **Iterations 001 → 001C-R2 (`b50d0b4`):** Pure-Python security foundation (**61/61 unit tests APPROVED & independently reproduced**).
- **Iterations 001D-A (`fd0a856`) → A8 (`9a42c93`):** Native PG 18.7, 5-role bootstrap (**SQL APPROVED**), exact manifest-to-live dir binding (**accepted**), same-root/different-dir test (**accepted**).
- **Iteration 001D-A9 (Final A-stage closure, pending ChatGPT review):**
  - Removed `-FaultInjectMode`; replaced with real isolated `.cmd` executable wrappers (`initdb`, `pg_ctl`, `pg_isready`, `psql`, `uv`) + ownership-safe `Remove-OwnedArtifact` cleanup.
  - Wrapper suite: **6/6 PASS** (`97` invocations recorded, `exit 0`).
  - Live PG 18.7 suite: `uv sync --locked --extra dev` (0), `pytest -v` (**87/87 passed**), `ruff` (0), `mypy --strict` (0), `pip-audit --skip-editable` (0), `STOPPED=True DELETED=True MANIFEST_DELETED=True VENV_DELETED=True SHARED_COMPARISON=UNCHANGED OVERALL_OK=True`.

## Next Stage: Iteration 001D-B
- 11 application tables, Alembic migration `0001_auth_rls_foundation.py`, 23 `erp_auth.*` `SECURITY DEFINER` functions, RLS policies, integrity triggers, live `SEC-01`–`SEC-35` integration tests.
