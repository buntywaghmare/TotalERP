# Iteration 001A — Architecture Decisions

- No changes to `ADR-0001`.
- Reinforced contract parity between Python guards (`policy.py`) and PostgreSQL `erp_auth.*` function contracts (`database-design.md` §5):
  - Both role assignment and invitation creation inspect **actual target role permissions** (not role ID/code alone).
  - Cross-tenant mutation ownership is enforced against `session.active_tenant_id`.
- Chose Hatchling (`hatchling.build`) + `uv.lock` as the canonical reproducible Python packaging setup for `backend/`.
