# Known Issues & Scope Boundaries — Iteration 001D-A

1. **PostgreSQL 18 `pg_hba.conf` & local password handling:** Local dev `postgres` and 3 LOGIN roles (`erp_migrator`, `erp_provisioner`, `erp_app`) use unique CSPRNG passwords stored outside Git in `%LOCALAPPDATA%\GlobalERP-Dev\` with restricted NTFS ACLs. No password is present in source, logs, Git, or ZIPs.
2. **Database collation provider (`c` / `English_United States.1252`):** Windows EDB installer defaults to OS locale `English_United States.1252` with UTF8 server encoding. Production Linux/RDS PostgreSQL 18 will use `C.UTF-8` / ICU; documented for parity check in 001D-B/CI.
3. **Custom GUC trust limitation (architectural):** RLS using `app.tenant_id`/`app.user_id`/`app.org_id` protects against missing-predicate/logic bugs, not arbitrary SQL injection/RCE inside `erp_app`. Mitigations deferred to 001D-B+ (100% parameterized SQLAlchemy, Semgrep rule, `erp_auth.*` functions).
4. **001D-A strict scope (not yet implemented):**
   - Alembic migration `0001_auth_rls_foundation.py`
   - 11 application tables
   - 23 `erp_auth.*` `SECURITY DEFINER` functions
   - RLS policies & integrity triggers
   - `SEC-01`–`SEC-35` live integration tests
   - FastAPI API routers / cookie + CSRF middleware / React UI
5. **Python runtime:** Local dev remains Python `3.12.10` (`backend/.venv`); target ERP runtime Python `3.14` upgrade remains deferred pending separate approval.
6. **Note on `backend/tests/test_pg_roles_bootstrap.py`:** Requires `ERP_PG_*` env vars to connect to local PG18; fails explicitly (never silently skips) if `ERP_PG_SUPERPASS` / role passwords are unset.
