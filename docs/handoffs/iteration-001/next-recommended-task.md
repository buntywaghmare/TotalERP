# Iteration 001 — Next Recommended Task

**Await independent review of Iteration 001 and Product Owner approval before starting Iteration 002.**

Recommended **Iteration 002** (once approved):
1. Install or connect an isolated local **PostgreSQL 18** test database (requires explicit Product Owner approval).
2. Implement `backend/scripts/bootstrap_db.sql` (5 roles, schema `erp_auth`, zero `CREATE` post-bootstrap).
3. Implement SQLAlchemy 2.x models, `backend/app/core/tenant_context.py` (`SET LOCAL`), and Alembic migration `0001_auth_rls_foundation.py` with all 11 tables, RLS policies, column grants, triggers, and `erp_auth.*` functions.
4. Execute real PG18 integration tests (`SEC-01`–`SEC-35`).
