# Global ERP SaaS — Workspace Instructions

This workspace uses [AGENTS.md](./AGENTS.md) as the primary governance document.

## Key Reminders
- **Custom agents:** `.agents/agents/` (9 specialist ERP agents). Run at most 2 simultaneously (prefer 1).
- **Custom skills:** `.agents/skills/` (`erp-feature-workflow`, `erp-security-review`, `erp-performance-review`, `erp-release-gate`).
- **Setup reports:** `docs/setup/`.
- **Specs & ADRs:** `docs/specs/` and `docs/adr/`.
- **Do not implement ERP business features** until requirements, architecture, and implementation plan pass their approval gates.
