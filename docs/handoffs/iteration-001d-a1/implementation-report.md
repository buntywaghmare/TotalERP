# Iteration 001D-A1 Implementation Report — Role Membership Reconciliation

**Date:** 2026-12-13  
**Branch:** `feat/iter-001d-a1-membership-reconcile`  
**Parent Commit:** `fd0a856` (`docs(review): archive conditional-approval ChatGPT review for iteration 001d-a`)  
**Scope:** Close Issue 1 from the independent ChatGPT review of Iteration 001D-A. Zero application tables, Alembic migrations, RLS policies, triggers, or `erp_auth.*` functions created (strictly deferred to 001D-B).

## 1. Root Cause & Rev 6 Membership Policy
- **Policy (Rev 6 §1.2):** Zero cross-role memberships involving any of the 5 managed roles (`erp_migrator`, `erp_provisioner`, `erp_provision_definer`, `erp_auth_definer`, `erp_app`).
- **Gap in 001D-A:** Setting `NOINHERIT` does **not** prevent `SET ROLE` when a pre-existing `pg_auth_members` row grants a managed role to another role. `bootstrap_db.sql` checked attributes and schema privileges, but did not reject pre-existing unintended memberships.

## 2. Correction Implemented (`backend/scripts/bootstrap_db.sql`)
- Added a **fail-closed pre-flight `DO $$` block (Step 0)** at the very start of the transaction — **before** modifying any role attributes, database grants, or schema privileges.
- Queries `pg_catalog.pg_auth_members` where either `member` or `roleid` is one of the 5 managed roles.
- **Never** silently revokes unexpected memberships (preserves operator safety & ownership semantics).
- **Never** touches memberships between unrelated roles outside the 5 managed roles.
- On any unexpected membership, aborts transactionally with `RAISE EXCEPTION` (`P0001`), listing every offending `member -> granted_role (set=..., inherit=..., admin=...)` pair.
- Remains transactional and idempotent.

## 3. Regression Tests Added (`backend/tests/test_pg_roles_bootstrap.py`)
1. `test_bootstrap_fails_closed_on_unintended_membership`:
   - Temporarily seeds `GRANT erp_auth_definer TO erp_app;` (cleaned up in `finally`).
   - Proves `NOINHERIT` alone does **not** stop `erp_app` from running `SET ROLE erp_auth_definer`.
   - Runs `bootstrap_db.sql` via `psql` and asserts non-zero exit + diagnostic naming `erp_app -> erp_auth_definer`.
   - After explicit `REVOKE` in `finally`, confirms `SET ROLE erp_auth_definer` raises `InsufficientPrivilege` and rerunning `bootstrap_db.sql` succeeds (`exit 0`).
2. `test_bootstrap_ignores_unrelated_role_memberships`:
   - Creates two disposable roles (`_erp_test_unrel_a`, `_erp_test_unrel_b`), grants `_erp_test_unrel_b` to `_erp_test_unrel_a`, runs `bootstrap_db.sql`, verifies `exit 0` and membership preserved, then drops both roles in `finally`.

## 4. Verification Summary (Live PostgreSQL 18.7)
- `uv lock --check` → **EXIT_CODE: 0**
- `pytest -v` → **EXIT_CODE: 0** (`70 passed in 3.84s` — 61 unit + 9 live PG18 tests)
- `ruff check app tests` → **EXIT_CODE: 0**
- `mypy --strict app tests` → **EXIT_CODE: 0** (`16 source files`)
- `pip-audit --skip-editable` → **EXIT_CODE: 0** (editable ERP package excluded as dependency-only audit)

Verbatim logs: `pg18-verification.txt` and `verification-output.txt`.
