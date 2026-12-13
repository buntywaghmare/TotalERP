# Skill Inventory

## Custom ERP Skills (`.agents/skills/`)

| Skill | Path | Purpose | Key Gate / Step |
| :--- | :--- | :--- | :--- |
| `erp-feature-workflow` | `.agents/skills/erp-feature-workflow/SKILL.md` | Orchestrates the mandatory 10-step feature lifecycle | Steps 1–10 / Gates 1–5 |
| `erp-security-review` | `.agents/skills/erp-security-review/SKILL.md` | Independent OWASP ASVS 5.0 + Semgrep + Trivy + `pip-audit` review | Step 8 / Gate 4 |
| `erp-performance-review` | `.agents/skills/erp-performance-review/SKILL.md` | SQL query/index review + targeted lightweight `k6` testing | Step 9 |
| `erp-release-gate` | `.agents/skills/erp-release-gate/SKILL.md` | Gate 1–4 evidence check, incremental Graphify refresh, handover packet | Step 10 / Gate 5 |

Each custom `SKILL.md` includes YAML frontmatter (`name`, `description`) and covers Purpose, When to Invoke, Required Inputs, Workflow, Quality Checks, Expected Outputs, and Failure Conditions.

## UI/UX Pro Max Project-Local Skills (`.agents/skills/`)

Installed via `npx ui-ux-pro-max-cli init --ai antigravity`:
- `ui-ux-pro-max` (includes local `scripts/search.py` & `data/` CSV databases)
- `design-system`
- `design`
- `ui-styling`
- `brand`
- `banner-design`
- `slides`

## Global Skills (via Installed Plugins / CLI)

- **Graphify:** `C:\Users\waghm\.gemini\config\skills\graphify\SKILL.md`
- **EGM:** 9 skills via `egm` plugin (`0.2.0`)
- **Superpowers:** 15 skills via `superpowers` plugin (`7.1.0`)
- **Ponytail:** 7 skills via `ponytail` plugin (`5.4.0`)
- **Chrome DevTools:** 6 skills via `chrome-devtools-plugin` (`1.10.1`)
