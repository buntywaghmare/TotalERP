# Custom ERP Agent Inventory

All 9 custom agents reside under `.agents/agents/` in native Antigravity Markdown format (`name` + `description` YAML frontmatter).

| # | Agent | File | Primary Tools / Skills | Mode | Key Constraint |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `erp-orchestrator` | `.agents/agents/erp-orchestrator.md` | All workflow skills, gates 1–5 | Coordinator | Cannot approve its own work; max 2 active agents (prefer 1) |
| 2 | `context-analyst` | `.agents/agents/context-analyst.md` | Graphify, repo files, specs/ADRs | Read-only | Must check Graphify/repo before claiming absence |
| 3 | `solution-architect` | `.agents/agents/solution-architect.md` | EGM Elephant, ADRs, PostgreSQL RLS | Design | Requires Gate 2 approval before planning/coding |
| 4 | `planner` | `.agents/agents/planner.md` | EGM specs, Superpowers `writing-plans` | Planning | Requires Gate 3 approval before implementation |
| 5 | `lean-implementer` | `.agents/agents/lean-implementer.md` | Ponytail principles, TDD, linters | Implementation | Only approved tasks; minimal diffs; never cut security/ledger corners |
| 6 | `ui-ux-designer` | `.agents/agents/ui-ux-designer.md` | UI/UX Pro Max skills (`search.py`) | UI/UX | WCAG 2.2 AA; no backend changes |
| 7 | `qa-engineer` | `.agents/agents/qa-engineer.md` | `pytest`, targeted Playwright | Verification | Targeted tests; verify RLS, ledger & idempotency |
| 8 | `security-reviewer` | `.agents/agents/security-reviewer.md` | OWASP ASVS 5.0, Semgrep, Trivy, `pip-audit` | Read-only Reviewer | Independent Gate 4; Critical/High blocks release |
| 9 | `performance-engineer` | `.agents/agents/performance-engineer.md` | `k6`, SQL `EXPLAIN ANALYZE` | Performance | Lightweight local runs; never load-test prod |

**Concurrency rule:** Maximum **2 active agents** simultaneously on this 16 GB RAM / Intel i3-5005U machine; prefer **1 active agent** for normal implementation.
