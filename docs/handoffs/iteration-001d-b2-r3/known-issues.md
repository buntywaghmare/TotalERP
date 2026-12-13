# Iteration 001D-B2-R3 — Known Issues & Deferred Scope

1. **AC-19 (`001D-B3` gate):** PostgreSQL `erp_auth.create_session` does not verify Argon2id passwords; enforcing that every call follows Argon2id verification (with dummy hash for unknown users) is deferred to `001D-B3` FastAPI integration + static analysis.
2. **Test-harness debt from `001D-A`:** Closed with documented launcher-only limitations per PO decision.
3. **Semgrep artifact access:** GitHub Actions artifacts (`semgrep-ac16-evidence`, ID `16672888695`, Run `49107494718` on `30694db896bc08c168e45c6676c2d3e2ab190520`) require GitHub sign-in to download even on public repos; the passing run URL and API-verified step conclusions are included in `security-scans.txt`.
4. **Shared dev DB (`global_erp_dev` on `5432`):** Untouched until `001D-B2-R3` is formally approved.
5. **No frontend/backend HTTP preview yet:** Repository has no React/Vite app or FastAPI server yet (scheduled for `001D-B3`).
