# Iteration 001B — Security Review

- **Audit forgery blocked (001A-01):** `tenancy.org.created` and `tenancy.org.updated` removed from `record_auth_audit`; app callers can emit strictly diagnostic `auth.access_denied`.
- **Weak-hash downgrade blocked (001A-02):** `hash_password(password)` no longer accepts caller-supplied Argon2 parameters; always uses `m=65536, t=3, p=2`.
- **Dummy verify misuse blocked (001A-04):** Returns `None` (enforced by both runtime test and `mypy --strict`).
- **DoS/malformed metadata blocked (001A-05):** Cyclic dicts/lists and non-JSON types convert cleanly into `AuditValidationError`.
- **Dependency audit:** `pip-audit` reported 0 known vulnerabilities.
- **Honest status:** Self-check only; `SEC-01`–`SEC-35` PostgreSQL RLS tests are untested until PG18 is installed.
