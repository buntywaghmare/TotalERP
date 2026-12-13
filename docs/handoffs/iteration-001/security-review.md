# Iteration 001 — Security Review

- **Secrets:** Zero secrets, private keys, tokens, or `.env` files added to code, tests, or ZIP. Tests generate ephemeral Ed25519 keys in memory only.
- **Cryptography:** Argon2id (`argon2-cffi 25.1.0`), 256-bit CSPRNG opaque tokens (`secrets.token_urlsafe(32)`), SHA-256 token hashing, `EdDSA`-only JWTs (rejects `alg: none` & `HS256`).
- **Audit safety:** Forbidden secret keys (`password`, `token`, `secret`, `cookie`, `authorization`, `api_key`, `private_key`, `hash`) rejected recursively; payload capped at `4096` bytes and depth `<= 2`; internal event types (`auth.refresh_reuse_detected`, etc.) rejected by app-facing allowlists.
- **Dependency audit:** `pip-audit` reported **0 known vulnerabilities**.
- **Remaining gap:** PostgreSQL 18 database-layer enforcement (`erp_auth.*` SQL functions, RLS policies, column grants) awaits PG18 installation approval.
- **Self-approval notice:** This is an implementer self-check only; independent review by ChatGPT / Product Owner is required before advancing.
