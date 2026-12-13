# Milestone 1 Implementation Plan (TDD, Task-by-Task)

**Status:** FINAL DRAFT (Rev 5) — Pending Independent Review & Final Gate 3 Approval  
**Methodology:** Superpowers (`writing-plans`, `test-driven-development`) + Ponytail (minimal changes)  
**Prerequisite:** Product Owner approves Gates 1–3 **and** separately approves PostgreSQL 18 installation (deferred until after Gate 1–3 sign-off).

---

## Sequencing & Resource Rules (Lenovo G50-80)
- Execute **1 task at a time** (1 active agent: `lean-implementer`).
- Do **not** run full test suites and Graphify full rebuilds simultaneously.
- Use targeted `pytest` per task; stop local PostgreSQL container/service when not actively testing.

---

### Prerequisite: Bootstrap Superuser / DBA Script (`backend/scripts/bootstrap_db.sql`)
- Executed once per environment by DBA/bootstrap superuser (never runtime API): creates `erp_migrator`, `erp_provisioner` (zero direct table grants), `erp_provision_definer`, `erp_auth_definer`, `erp_app`, schema `erp_auth` owned by `erp_migrator` (`REVOKE ALL FROM PUBLIC`, `GRANT USAGE` only), and assigns `SECURITY DEFINER` function ownership (`erp_auth_definer` / `erp_provision_definer`) so zero runtime/operator/definer roles hold `CREATE` on `erp_auth` or `public`.

### Task 1: Backend Project Dependencies & Settings Skeleton
- **Depends on:** Gate 3 approval + DB approval.
- **Files:** `backend/pyproject.toml`, `backend/app/__init__.py`, `backend/app/core/config.py`, `backend/tests/test_config.py`.
- **Tests First:** Config validates required JWT keypair paths/env, Argon2id params, cookie flags (`secure=True` outside local dev), rejects missing DB URL.
- **Minimal Implementation:** Pydantic `BaseSettings` config module; add minimal deps (`fastapi`, `uvicorn`, `sqlalchemy[asyncio]`, `alembic`, `psycopg[binary]`, `argon2-cffi`, `pyjwt[crypto]`, `pydantic-settings`). Use `AsyncSession` for FastAPI runtime and sync driver URL solely for Alembic migrations.
- **Verify:** `pytest tests/test_config.py`, `ruff check`, `mypy app tests`.

### Task 2: SQLAlchemy `AsyncSession` Engine, Role Checks & Transaction-Local RLS Context Helper
- **Depends on:** Task 1 + Prerequisite DB role provisioning + local PostgreSQL 18 available.
- **Files:** `backend/app/core/db.py`, `backend/app/core/tenant_context.py`, `backend/tests/test_rls_context.py`.
- **Tests First:** `SEC-05` (pool reuse hygiene after commit/rollback) and `SEC-06` (startup assertion that `erp_app` is `NOSUPERUSER NOBYPASSRLS`).
- **Minimal Implementation:** `async def set_tenant_context(session: AsyncSession, ...)` executing `set_config(..., true)` + separate short-transaction audit writer; helper refuses empty/invalid UUIDs.
- **Verify:** `pytest tests/test_rls_context.py`.

### Task 3: Alembic Initial Migration — Roles, Tables, Composite FKs, RLS Policies & Triggers
- **Depends on:** Task 2.
- **Files:** `backend/alembic.ini`, `backend/alembic/env.py`, `backend/alembic/versions/0001_auth_rls_foundation.py`, `backend/app/models/*.py`, `backend/tests/test_rls_policies.py`.
- **Tests First:** `SEC-01`–`SEC-04`, `SEC-11`, `SEC-12`, `SEC-17`, `SEC-18`, `SEC-19`, `SEC-21`, `SEC-24`, `SEC-25`, `SEC-28`, `SEC-29`, `SEC-30`, `SEC-34` (custom-role escalation & read-only `roles`/`role_permissions`), `SEC-35` (`erp_provisioner` zero direct table grants & atomic rollback).
- **Minimal Implementation:** Alembic (`erp_migrator`) creates the 11 tables, root-org `CHECK` + triggers, `ENABLE`/`FORCE RLS` policies, full 5-role `GRANT`/`REVOKE` matrix, and system-role/permission seed data. Privileged `erp_auth.*` `SECURITY DEFINER` function creation and ownership assignment (`erp_auth_definer` / `erp_provision_definer`) run exclusively via the deploy-time superuser bootstrap step (`bootstrap_db.sql` / privileged post-migration script), never via `erp_migrator`.
- **Verify:** `alembic upgrade head`, `alembic downgrade base`, `alembic upgrade head`, `pytest tests/test_rls_policies.py`.

### Task 4: Password Hashing, EdDSA JWT & Opaque Refresh Token Primitives
- **Depends on:** Task 1.
- **Files:** `backend/app/modules/identity/security.py`, `backend/tests/test_identity_security.py`.
- **Tests First:** Argon2id verify/rehash + 12..128 char validation; `SEC-10` (`alg: none`, `HS256` confusion, wrong `iss`/`aud`, expired `exp`); SHA-256 refresh hash determinism & entropy check.
- **Minimal Implementation:** Thin wrappers over `argon2-cffi`, `PyJWT` (`EdDSA` only), and `secrets.token_urlsafe(32)` + `hashlib.sha256`.
- **Verify:** `pytest tests/test_identity_security.py`.

### Task 5: Auth Service & Endpoints (Accept-Invite/Login/Refresh/Logout/Switch-Tenant/Me)
- **Depends on:** Tasks 3, 4. *(PO Decisions #1 cookie+CSRF and #3 invite-only locked — no public `/register` endpoint.)*
- **Files:** `backend/app/modules/identity/{service.py,router.py,schemas.py}`, `backend/app/modules/audit/service.py`, `backend/tests/test_auth_flows.py`.
- **Tests First:** AC-02, AC-04 / `SEC-08`, AC-05, AC-07, `SEC-14`, `SEC-15`, `SEC-16`, `SEC-20`, `SEC-22`, `SEC-23`, `SEC-26`, `SEC-27`, `SEC-31`, `SEC-32` (`create_session` disabled/locked/unauthenticated), `SEC-33` (cross-user password-change block).
- **Minimal Implementation:** FastAPI routes delegating to `SECURITY DEFINER` bootstrap functions pre-tenant, `HttpOnly; Secure; SameSite=Lax` refresh cookies, double-submit CSRF cookie/header check, allowlisted CORS, and separate short-transaction audit writes on denials.
- **Verify:** `pytest tests/test_auth_flows.py`.

### Task 6: Authorization Dependency & Tenancy/Audit Endpoints
- **Depends on:** Task 5. *(PO Decision #2 flat explicit org roles locked — no parent→child inheritance.)*
- **Files:** `backend/app/modules/authorization/deps.py`, `backend/app/modules/tenancy/{service.py,router.py,schemas.py}`, `backend/app/modules/audit/router.py`, `backend/tests/test_rbac_and_isolation.py`.
- **Tests First:** `SEC-07` (`X-Tenant-ID` spoofing -> `403`), `SEC-09` (`auth_version` instant revocation), `SEC-13` (concurrent Tenant A/B pool isolation with `pool_size=2, max_overflow=0`), recursive-CTE org cycle prevention, flat explicit default-deny RBAC (verifying parent org role does NOT grant child org access).
- **Minimal Implementation:** `require_permission(...)` dependency checking JWT + active session + `auth_version` + flat permission set; RLS-backed org, invite-only membership creation/update, and audit list endpoints.
- **Verify:** `pytest tests/test_rbac_and_isolation.py`.

### Task 7: Gate 4 Verification, Security Scans, Performance Smoke & Graphify Update
- **Depends on:** Tasks 1–6.
- **Files:** `docs/reports/m1-qa-report.md`, `docs/reports/m1-security-report.md`, `docs/reports/m1-performance-report.md`, `tests/perf/m1_auth_smoke.js`.
- **Checks:** Full `pytest` (PG18 RLS suite), `ruff`, `mypy --strict`, `pip-audit`, `semgrep`, `trivy fs`, lightweight `k6` login/me smoke test, incremental `graphify update .`, independent `security-reviewer` review.
- **Gate:** Stop for **Gate 4 review** and **Gate 5 Product Owner approval**.

---

## Rollback / Safety Note
- Every Alembic migration must implement reversible `downgrade()`.
- Zero production DBs or AWS resources are touched in M1.
