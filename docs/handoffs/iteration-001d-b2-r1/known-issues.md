# Iteration 001D-B2-R1 — Known Issues & Deferred Scope

1. **Test-harness debt carried from 001D-A (non-blocking):** `001D-A` closed with documented launcher-only limitations (per PO decision).
2. **Next stage (`001D-B3`, NOT started yet):**
   - FastAPI HTTP authentication/authorization integration (`SET LOCAL` per-request GUC middleware, JWT `tid`/`oid` binding, HttpOnly/Secure/SameSite=Lax refresh cookie + CSRF protection).
   - Full `SEC-01`–`SEC-35` end-to-end traceability closure (including HTTP-level + concurrent org-cycle/suspension tests).
   - Shared local dev DB `global_erp_dev` (`5432`) remains untouched until `001D-B2-R1` is approved.
