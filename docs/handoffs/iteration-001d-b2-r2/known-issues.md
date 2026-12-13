# Iteration 001D-B2-R2 — Known Issues & Limitations

1. **Semgrep not executed on native Windows 10:** `semgrep` is unavailable without WSL or Docker (neither approved for installation). `AC-16` Semgrep gate remains **pending** Linux CI / approved environment; NOT claimed as passed.
2. **B3 Trust Boundary (`AC-19`):** PostgreSQL `erp_auth.create_session` does not verify Argon2id passwords; FastAPI verification + static-analysis enforcement is deferred to `001D-B3`.
3. **Test-harness debt from 001D-A:** Closed with documented launcher-only limitations per PO decision.
4. **Shared dev DB (`global_erp_dev` on `5432`):** Untouched until `001D-B2-R2` is approved.
