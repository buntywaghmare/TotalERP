# Global ERP SaaS — Development Status

**Last Updated:** 2026-12-13  
**Design Revision:** **Rev 6** (`database-design.md`, `acceptance-criteria.md`, `ADR-0001`)  
**Active Branch:** `feat/iter-001d-b2-r2-contract-and-scans`  
**Parent Commit:** `996b5ed` (`docs(review): archive ChatGPT review for iteration 001d-b2-r1`)

## Completed / In-Review Iterations
- **Iterations 001 → 001C-R2 (`b50d0b4`):** Pure-Python security foundation (**61/61 unit tests APPROVED & independently reproduced**).
- **Iteration 001D-A (`A` → `A9`, closed with documented harness limitations):** Native PG 18.7, 5-role bootstrap (`bootstrap_db.sql`), disposable cluster (`5433`).
- **Iteration 001D-B1 → B1-R6 (`92f8f40`, APPROVED by ChatGPT):** 11 Rev 6 tables, 5 triggers, grants, `ENABLE` + `FORCE RLS`, global seed, 36/36 policy predicates, 220-cell `has_table_privilege` matrix (**103/103 passed**).
- **Iteration 001D-B2 → B2-R1 (`23a5e40` / `996b5ed`, Partially Accepted):** Org-scope authorization (`Passed`), permission-subset checks (`Passed`), source completeness (`Passed`), 72 offline tests independently reproduced.
- **Iteration 001D-B2-R2 (`feat/iter-001d-b2-r2-contract-and-scans`, ready for independent ChatGPT review):**
  - **Rev 6.1 Contract Addendum** in `database-design.md`, `acceptance-criteria.md` (**AC-18**, **AC-19**), and `ADR-0001` reconciling `reset_login_failures` as internal-only and documenting the mandatory B3 credential-verification gate.
  - **Deterministic `pg_locks` / `pg_stat_activity` lock-contention proofs** for mutual owner revocation and simultaneous refresh replay.
  - **Trivy `0.77.0` (`vuln,secret`, `HIGH,CRITICAL`)** exited `0` (`0` vulnerabilities, `0` secrets); **Semgrep** honestly documented as NOT EXECUTED on native Windows (pending Linux CI/WSL/Docker).
  - All 8 PG/quality checks exited `0`: **115/115 pytest passed**, clean `0002` upgrade/downgrade/upgrade round-trip, `ruff`, `mypy --strict`, `pip-audit`.

## Next Increment: Iteration 001D-B3 (after B2 approval)
- Full `SEC-01`–`SEC-35` concurrency/traceability closure and FastAPI auth/RLS integration layer (`SET LOCAL` middleware, JWT `tid`/`oid` binding, HttpOnly refresh cookie + CSRF).
