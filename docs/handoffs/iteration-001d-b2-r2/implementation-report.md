# Iteration 001D-B2-R2 — Implementation & Contract Reconciliation Report

- **Branch:** `feat/iter-001d-b2-r2-contract-and-scans`
- **Base Commit:** `996b5ed` (archived `001D-B2-R1` review)
- **Safety:** Shared local dev DB `global_erp_dev` (`5432`) untouched. No AWS, Docker, WSL, Python 3.14, or production actions.

## Changes in R2

1. **Contract Reconciliation (Rev 6.1 Addendum):**
   - Retained the stronger least-privilege design from R1: `erp_auth.reset_login_failures(UUID)` is **internal-only** (`erp_auth_definer`), revoked from `erp_app` (`erp_app` executes exactly **20** of 23 `erp_auth.*` functions).
   - Formally updated `docs/specs/m1-auth-rls/database-design.md`, `docs/specs/m1-auth-rls/acceptance-criteria.md` (**AC-18**, **AC-19**), and `docs/adr/ADR-0001-multitenant-rls-and-auth-foundation.md`.
   - Explicitly documented that PostgreSQL does **not** verify Argon2id inside `create_session`; enforcing that every call follows Argon2id verification (with dummy hash for unknown users) is a **mandatory `001D-B3` FastAPI integration + static-analysis gate**.
2. **Deterministic Lock-Contention Concurrency Proofs:**
   - Strengthened `test_concurrent_last_owner_and_refresh_replay` in `backend/tests/test_pg_erp_auth_functions.py`:
     - **Owner revocation race:** `holder` holds exact tenant `pg_advisory_xact_lock`, observer queries `pg_catalog.pg_locks` until `>= 2` concurrent waiters are blocked (`NOT granted`), then releases; verifies exactly 1 succeeds and `active_owner_count == 1`.
     - **Refresh replay race:** `rt_holder` holds `SELECT ... FOR UPDATE` on the exact `refresh_tokens` row, observer queries `pg_catalog.pg_stat_activity` until `>= 2` concurrent waiters are blocked on `wait_event_type = 'Lock'`, then releases; verifies `[False, True]`, `revoked_reason = 'refresh_reuse_detected'`, and `HIGH` audit row.
3. **Security Scan Evidence (`security-scans.txt`):**
   - **Trivy `0.77.0` (`vuln,secret`, `HIGH,CRITICAL`):** `EXIT_CODE: 0`, `0` vulnerabilities, `0` secrets.
   - **`pip-audit --skip-editable`:** `EXIT_CODE: 0`, `No known vulnerabilities found`.
   - **Semgrep:** Honestly documented as **NOT EXECUTED** on native Windows 10 (no WSL/Docker approved); NOT claimed as passing AC-16 Semgrep gate.

## Fresh Disposable PostgreSQL 18.7 Verification

Verbatim log: `docs/handoffs/iteration-001d-b2-r2/verification-output.txt`

| Command | Exit Code | Result |
|---|---|---|
| `uv sync --locked --extra dev` | `0` | 53 packages installed into fresh temp venv |
| `alembic upgrade head` | `0` | Applied `0001` + `0002` |
| `alembic downgrade 0001_auth_rls_foundation` | `0` | Dropped all 23 functions cleanly |
| `alembic upgrade head` (re-apply) | `0` | Re-applied `0002` cleanly |
| `pytest -v` | `0` | **115 passed** (72 offline + 43 live PG 18.7: 15 role bootstrap + 16 schema/RLS + 12 B2/R1/R2 function/concurrency tests) |
| `ruff check app tests alembic` | `0` | `All checks passed!` |
| `mypy --strict app tests` | `0` | `Success: no issues found in 19 source files` |
| `pip-audit --skip-editable` | `0` | `No known vulnerabilities found` |
| `trivy fs --scanners vuln,secret --severity HIGH,CRITICAL --exit-code 1 backend` | `0` | `0` vulnerabilities, `0` secrets (`security-scans.txt`) |
| `semgrep` | N/A | **NOT EXECUTED** on native Windows (WSL/Docker not approved) |

Cleanup confirmed: `Disposable cluster stopped: True (pg_ctl exit=0)`, `Disposable cluster deleted: True`, `Manifest deleted: True`.
