# Installed Tools Inventory

| Tool | Version | Status | Installation Location | Scope | Verification Command | Result |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **uv** | `0.13.15` | Installed | Winget (`astral-sh.uv`) | User | `uv --version` | PASS |
| **EGM (Elephant-Goldfish Model)** | `0.2.0` | Installed (manual copy per official docs) | `C:\Users\waghm\.gemini\config\plugins\egm` | Global plugin | `agy plugin validate` + live subagent test | PASS (1 warning: `egm-lite/SKILL.md` 24411 > 24000 bytes) |
| **Superpowers** | `7.1.0` | Installed (`agy plugin install`) | `C:\Users\waghm\.gemini\config\plugins\superpowers` | Global plugin | `agy plugin list` | PASS (15 skills) |
| **Ponytail** | `5.4.0` | Installed (`agy plugin install`) | `C:\Users\waghm\.gemini\config\plugins\ponytail` | Global plugin | `agy plugin list` | PASS (7 skills; rules in `AGENTS.md`) |
| **Graphify (`graphifyy`)** | `0.9.129` | Installed (`uv tool install graphifyy`) | `C:\Users\waghm\.local\bin\graphify.exe` + skill in `C:\Users\waghm\.gemini\config\skills\graphify` | User tool + global skill | `graphify update .` | PASS (2,427 nodes, 3,269 edges, 149 communities) |
| **UI/UX Pro Max** | CLI latest via `npx` | Installed (`uipro init --ai antigravity`) | `.agents/skills/` (7 skills) | Project-local | `python .agents/skills/ui-ux-pro-max/scripts/search.py ...` | PASS (`UIUX_EXIT=0`) |
| **pytest** | `9.2.0` | Installed | `backend\.venv\Scripts\pytest.exe` | Project-local venv | `pytest -q` | PASS (`1 passed in 0.06s`) |
| **Ruff** | `0.17.7` | Installed | `backend\.venv\Scripts\ruff.exe` | Project-local venv | `ruff check .` | PASS |
| **mypy** | `2.4.1` (compiled) | Installed | `backend\.venv\Scripts\mypy.exe` | Project-local venv | `mypy tests` | PASS |
| **pip-audit** | `2.10.1` | Installed | `backend\.venv\Scripts\pip-audit.exe` | Project-local venv | `pip-audit --skip-editable` | PASS (`No known vulnerabilities found`) |
| **TypeScript (`tsc`)** | `6.0.3` | Installed | `frontend\node_modules\.bin\tsc` | Project-local | `npx tsc --noEmit` | PASS |
| **ESLint** | `v10.17.0` | Installed | `frontend\node_modules\.bin\eslint` | Project-local | `npx eslint .` | PASS |
| **Prettier** | `3.10.2` | Installed | `frontend\node_modules\.bin\prettier` | Project-local | `npx prettier --check ...` | PASS |
| **Playwright (`@playwright/test`)** | `1.66.0` + Chromium v1259 | Installed | `frontend\node_modules` + `%LOCALAPPDATA%\ms-playwright` | Project-local + browser cache | `npx playwright test` | PASS (`1 passed (1.9s)`) |
| **Trivy** | `0.77.0` | Installed | Winget (`AquaSecurity.Trivy`) | User/System | `trivy --version` | PASS |
| **Semgrep** | `1.189.0` | Installed (`uv tool install semgrep`) | `C:\Users\waghm\.local\bin\semgrep.exe` | User tool | `semgrep --version` | PASS (native Windows CLI) |
| **k6** | `2.4.0` | Installed | Winget (`GrafanaLabs.k6`) | System | `k6 run tests\perf\env_smoke.js` | PASS (`1/1` iteration) |

## Not Installed (Intentionally Deferred / Requires Approval or Out of Scope)

- **Python 3.14:** ERP target runtime is Python 3.14; local dev currently has Python 3.12.10 and Store 3.13. Not installed automatically to avoid modifying system Python without approval.
- **Docker Desktop / WSL2 / PostgreSQL 18 / Terraform:** Heavyweight/system-level installs requiring admin approval and significant disk/RAM footprint; defer until backend/infra scaffolding begins.
- **Playwright MCP:** Explicitly marked optional and omitted to stay lightweight.
