# Global ERP SaaS — Development Status

**Last Updated:** 2026-12-13  
**Design Revision:** **Rev 6** (`database-design.md`, `acceptance-criteria.md`, `ADR-0001`)  
**Active Branch:** `feat/iter-001d-b2-r1-org-scope-authz`  
**Parent Commit:** `9a92c1e` (`docs(review): archive ChatGPT review for iteration 001d-b2`)

## Completed / In-Review Iterations
- **Iterations 001 → 001C-R2 (`b50d0b4`):** Pure-Python security foundation (**61/61 unit tests APPROVED & independently reproduced**).
- **Iteration 001D-A (`A` → `A9`, closed with documented harness limitations):** Native PG 18.7, 5-role bootstrap (`bootstrap_db.sql`), disposable cluster (`5433`).
- **Iteration 001D-B1 → B1-R6 (`92f8f40`, APPROVED by ChatGPT):** 11 Rev 6 tables, 5 triggers, grants, `ENABLE` + `FORCE RLS`, global seed, 36/36 policy predicates, 220-cell `has_table_privilege` matrix (**103/103 passed**).
- **Iteration 001D-B2 (`bf4b666` / `9a92c1e`, NOT APPROVED):** Implemented 23 `erp_auth.*` functions; ChatGPT flagged org-scope authorization gap, role-assignment permission-subset gap, `reset_login_failures` exposure, concurrency & NFKC test gaps, and partial source archive.
- **Iteration 001D-B2-R1 (`feat/iter-001d-b2-r1-org-scope-authz`, ready for independent ChatGPT review):**
  - Enforced strict org-scope authorization across all 7 RBAC functions.
  - Added complete set-based permission-inheritance subset checks to `create_invitation` and `assign_membership_role`.
  - Revoked `EXECUTE` on `reset_login_failures(UUID)` from `erp_app` (internal-only).
  - Added real two-connection concurrency tests (owner revoke race + refresh replay race) and Unicode/NFKC normalization tests.
  - Full reproducible `source-package.zip` including `backend/app/`, `backend/tests/`, `backend/alembic/`, `bootstrap_db.sql`, `pyproject.toml`, `uv.lock`, and Rev 6 contract docs.
  - All 8 checks exited `0`: **115/115 pytest passed**, clean `0002` upgrade/downgrade/upgrade round-trip, `ruff`, `mypy --strict`, `pip-audit`.

## Next Increment: Iteration 001D-B3 (after B2 approval)
- Full `SEC-01`–`SEC-35` concurrency/traceability closure and FastAPI auth/RLS integration layer (`SET LOCAL` middleware, JWT `tid`/`oid` binding, HttpOnly refresh cookie + CSRF).
