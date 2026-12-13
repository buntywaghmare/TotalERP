# Global ERP SaaS — Development Status

**Last Updated:** 2026-12-13  
**Design Revision:** **Rev 6** (`database-design.md`, `acceptance-criteria.md`, `ADR-0001`)  
**Active Branch:** `feat/iter-001d-b2-r3-semgrep-and-commit-integrity`  
**PostgreSQL 18.7 Verified Commit:** `e6f255bde5152f2438176dc748f46f2d64be6386`  
**Digest-Pinned Semgrep CI & Final Package Commit:** `30694db896bc08c168e45c6676c2d3e2ab190520` (0 files changed in `backend/`, `docs/specs/`, `docs/adr/`)

## Completed / In-Review Iterations
- **Iterations 001 → 001C-R2 (`b50d0b4`):** Pure-Python security foundation (**61/61 unit tests APPROVED & independently reproduced**).
- **Iteration 001D-A (`A` → `A9`, closed with documented harness limitations):** Native PG 18.7, 5-role bootstrap (`bootstrap_db.sql`), disposable cluster (`5433`).
- **Iteration 001D-B1 → B1-R6 (`92f8f40`, APPROVED by ChatGPT):** 11 Rev 6 tables, 5 triggers, grants, `ENABLE` + `FORCE RLS`, global seed, 36/36 policy predicates, 220-cell `has_table_privilege` matrix (**103/103 passed**).
- **Iteration 001D-B2 → B2-R2 (`196c8f6`, Partially Accepted):** 23 `erp_auth.*` functions, org-scope authz, permission-subset checks, Rev 6.1 addendum (`reset_login_failures` internal-only), deterministic `pg_locks` contention proofs (**115/115 passed**, 72 offline independently reproduced).
- **Iteration 001D-B2-R3 (`c97377f`, **FORMALLY APPROVED by ChatGPT**):**
  - **Digest-pinned Semgrep CI (`30694db`, Run `49107494718`):** `semgrep/semgrep:1.188.0@sha256:6b9720fe4840fd9469f9189ce61a8cfa5ff6200c786e7ef5a822c3ec58f880c8` — **`success`**, **26/26 files**, **233 rules**, **0 findings**, **0 errors**, **0 ignored**, fail-closed validator (`6/6` independently passed), artifact `16672888695`.
  - **Local fresh disposable PG 18.7 (`e6f255b`):** **116/116 pytest**, clean `0002` upgrade/downgrade/upgrade, `ruff`, `mypy --strict`, `pip-audit` — ALL exit `0`.
  - **Trivy `0.77.0`:** `vulns=0 secrets=0`, **31/31** streaming targets reconciled (`18` non-cache + `13` cache) in raw `trivy-secrets-debug.log`, `trivy-evidence-sha256.txt` verified.

## Next Milestone: Iteration 001D-B3 (UNLOCKED — Ready to Start)
- FastAPI authentication & RLS integration with **`AC-19` mandatory gate** (Argon2id verification before `create_session`, dummy hash for unknown users, zero bypass routes, `SET LOCAL` tenant/org middleware, JWT `tid`/`oid`/`sid`/`auth_version` binding, HttpOnly/Secure/SameSite=Lax refresh cookies + CSRF, and local runnable server).

## Next Increment: Iteration 001D-B3 (after B2 approval)
- Full `SEC-01`–`SEC-35` concurrency/traceability closure and FastAPI auth/RLS integration layer (`SET LOCAL` middleware, JWT `tid`/`oid` binding, HttpOnly refresh cookie + CSRF).
