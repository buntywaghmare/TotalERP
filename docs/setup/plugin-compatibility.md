# Plugin Compatibility Report

## Installed Antigravity Plugins

| Plugin | Version | Source Repo | Install Method | Components Loaded | Compatibility & Known Limits |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **chrome-devtools-plugin** | `1.10.1` | `antigravity-plugins-official` | Pre-existing | 6 skills | Enabled; preserved untouched. |
| **egm** (Elephant-Goldfish Model) | `0.2.0` | `https://github.com/google/elephant-goldfish-model` | Manual full-bundle copy to `~/.gemini/config/plugins/egm` (after `agy plugin install` hit transient Windows rename `Access is denied`) | 9 skills, 10 agents, `resources/`, `docs/`, `assets/` | **Verified Goldfish fresh-context support** via live `invoke_subagent` test (subagent confirmed `NO` prior history and caught 2 real ambiguities in `AGENTS.md`). Limits: (1) `skills/egm-lite/SKILL.md` is 24,411 bytes (loader truncates after 24,000 bytes). (2) Per `docs/harnesses.md`, `egm-synthesizer` and `egm-bootstrap-orchestrator` run read-only on `agy`, so use direct parallel dispatch from the root agent. (3) Standalone Antigravity IDE is unsupported; Antigravity Desktop App + `agy` CLI are supported. |
| **superpowers** | `7.1.0` | `https://github.com/obra/superpowers` | `agy plugin install https://github.com/obra/superpowers` | 15 skills (`brainstorming`, `diagnosing-superpowers`, `dispatching-parallel-agents`, `executing-plans`, `finishing-a-development-branch`, `receiving-code-review`, `requesting-code-review`, `subagent-driven-development`, `systematic-debugging`, `test-driven-development`, `using-git-worktrees`, `using-superpowers`, `verification-before-completion`, `writing-plans`, `writing-skills`) | Native `.antigravity-plugin/plugin.json` manifest; full skill support. |
| **ponytail** | `5.4.0` | `https://github.com/DietrichGebert/ponytail` | `agy plugin install https://github.com/DietrichGebert/ponytail` | 7 skills (`ponytail`, `ponytail-audit`, `ponytail-debt`, `ponytail-gain`, `ponytail-help`, `ponytail-review`, `ponytail-task-to-pr`; commands converted to skills) | Native `plugin.json`; per `INSTALL.md`, Antigravity has no lifecycle hooks so mode levels (`lite`/`full`/`ultra`/`off`) do not persist across turns. Always-on ruleset fallback is embedded in project `AGENTS.md` §6. |

## Non-Plugin Tool Integrations

| Tool | Official Repo | Integration Type | Antigravity Notes |
| :--- | :--- | :--- | :--- |
| **Graphify** | `https://github.com/Graphify-Labs/graphify` (redirected from `safishamsi/graphify`) | PyPI package `graphifyy` + `graphify install --platform antigravity-windows` | Installs global skill to `~/.gemini/config/skills/graphify/SKILL.md` and CLI (`graphify`, `graphify-mcp`). Deterministic AST parsing works 100% locally with no LLM. |
| **UI/UX Pro Max** | `https://github.com/nextlevelbuilder/ui-ux-pro-max-skill` | `npx ui-ux-pro-max-cli init --ai antigravity` | Installs 7 project-local skills into `.agents/skills/` including offline Python search engine (`search.py`). |

## Live Goldfish Verification Evidence

- Invoked read-only `research` subagent (`5e8dd3f1-745c-4656-a3f4-716b707cfd48`) on `AGENTS.md`.
- Result: confirmed zero prior conversation history (`NO`), accurately summarized 5 gates and 16 GB/i3 constraints, and identified 2 real ambiguities (Gate 4 sign-off owner and explicit Gate 2 stop in §4), which were subsequently fixed in `AGENTS.md`.
