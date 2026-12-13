# Iteration 001A — Security Review

- **Timing/cost parity (A1):** Unknown-email `dummy_verify_password` now runs against the exact production Argon2id cost (`m=65536, t=3, p=2`) encoded in `DUMMY_PASSWORD_HASH`.
- **Safe failure (A5):** Malformed Argon2 hashes return `False` without crashing; `NaN`/`Infinity`/`-Infinity` rejected in audit metadata.
- **Role escalation & tenant isolation (A2/A3):** Actual target-role permissions are inspected for both role assignment and invitations; cross-tenant membership, foreign role, foreign org, inactive org, and org-scoped `tenant_owner` are all rejected.
- **Supply chain / reproducibility (A4):** Dependencies pinned in `backend/pyproject.toml` and locked in `backend/uv.lock`; verified fresh venv install.
- **Browser automation safety (Part B):** Did not fabricate URLs, access cookies/tokens, start a new ChatGPT conversation, or claim unverified upload success.
