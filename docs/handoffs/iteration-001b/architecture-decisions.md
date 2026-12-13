# Iteration 001B — Architecture Decisions

- Preserved `ADR-0001` and all locked Product Owner decisions (cookie+CSRF, flat org RBAC, invite-only provisioning, deferred PG18).
- Synced design revision number to **Rev 6** across `database-design.md`, `acceptance-criteria.md`, `development-status.md`, and handoff reports.
- Enforced strict separation between diagnostic app-callable audit events (`auth.access_denied`) and internal same-transaction mutation audit events (`erp_auth.write_internal_audit`).
