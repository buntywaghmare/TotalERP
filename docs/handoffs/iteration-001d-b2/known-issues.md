# Iteration 001D-B2 — Known Issues & Deferred Scope

1. **Test-harness debt carried from 001D-A (non-blocking):** `001D-A` closed with documented launcher-only limitations (per PO decision that A9 was the final launcher-only iteration).
2. **Remaining Milestone 1 stages (NOT claimed complete in 001D-B2):**
   - Full `SEC-01`–`SEC-35` negative-test traceability matrix covering concurrent race conditions (two concurrent `update_membership_status`/`revoke_membership_role` calls, org cycle concurrency under two transactions, etc.).
   - FastAPI HTTP integration layer (login, refresh cookie, CSRF, tenant switching, protected route JWT `tid`/`oid` binding, `SET LOCAL` per-request GUC middleware).
   - Shared dev DB `global_erp_dev` (`5432`) still untouched; migrations will be applied to dev DB only after independent review approval.
3. **Minor test-coverage note for reviewer inspection:**
   - `test_pg_erp_auth_functions.py` verifies all 23 functions functionally and via catalog audit, including the core negative paths; dedicated concurrent two-connection race tests and explicit `accept_invite_new_user` NFKC Unicode-folding edge test can be expanded in `001D-B3` / `SEC` matrix closure if requested.
