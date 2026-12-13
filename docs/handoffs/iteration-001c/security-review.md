# Iteration 001C — Security Review

- **JWT TTL bypass closed:** `encode_access_token` refuses any TTL outside `[60, 900]`, booleans, and non-integers (no silent clamping).
- **Mandatory `oid` claim enforced:** Missing `oid` rejected; explicit `oid: null` allowed; non-null `oid` validated as UUID.
- **Preserved controls:** `EdDSA`-only signing/verification, `iss`/`aud`/`exp`/`nbf`/`kid` checks, Argon2id fixed production params, `None`-returning dummy verify, diagnostic-only audit allowlist, cycle/NaN/Inf metadata validation.
- **Honest status:** Python unit suite passes; PostgreSQL 18 RLS (`SEC-01`–`SEC-35`) remains untested pending PG18 installation approval.
