# Testing & Performance Tooling Report

## Backend Testing & Quality (`backend\.venv`)

| Tool | Version | Config | Smoke Command | Result |
| :--- | :--- | :--- | :--- | :--- |
| **pytest** | `9.2.0` | `backend/pyproject.toml` | `.\.venv\Scripts\pytest.exe -q` | PASS (`1 passed in 0.06s`) |
| **Ruff** | `0.17.7` | `backend/pyproject.toml` (`E,F,I,UP,B`) | `.\.venv\Scripts\ruff.exe check .` | PASS (`All checks passed!`) |
| **mypy** | `2.4.1` (compiled) | `backend/pyproject.toml` (`strict = true`) | `.\.venv\Scripts\mypy.exe tests` | PASS (`Success: no issues found in 1 source file`) |

## Frontend Testing & Quality (`frontend\`)

| Tool | Version | Config | Smoke Command | Result |
| :--- | :--- | :--- | :--- | :--- |
| **TypeScript (`tsc`)** | `6.0.3` | `frontend/tsconfig.json` (`strict: true`) | `npx tsc --noEmit` | PASS (`EXIT=0`) |
| **ESLint** | `v10.17.0` | `frontend/eslint.config.js` | `npx eslint .` | PASS (`EXIT=0`) |
| **Prettier** | `3.10.2` | `frontend/.prettierrc.json` | `npx prettier --check tests playwright.config.ts tsconfig.json .prettierrc.json eslint.config.js package.json` | PASS (`All matched files use Prettier code style!`) |
| **Playwright** | `1.66.0` | `frontend/playwright.config.ts` (`workers: 1`, headless) | `npx playwright test` | PASS (`1 passed (1.9s)` in Chromium v1259) |

**Resource tuning:** `playwright.config.ts` sets `workers: 1` and `retries: 0` so browser tests stay lightweight on the 16 GB RAM / dual-core i3 workstation.

## Performance Tooling

| Tool | Version | Smoke Script | Verification Command | Result |
| :--- | :--- | :--- | :--- | :--- |
| **k6** | `2.4.0` | `tests/perf/env_smoke.js` (`vus: 1, iterations: 1`) | `k6 run tests\perf\env_smoke.js` | PASS (`1/1` complete, `basic arithmetic works` ✓) |

## Deferred Until Project Code Exists

- SQL query plan analysis (`EXPLAIN ANALYZE`) requires a running PostgreSQL 18 instance (deferred until backend DB setup is approved).
- Real API load testing and E2E auth/multi-tenant journeys will be added per feature in Gate 3/4 once ERP endpoints and UI exist.
- Playwright MCP was intentionally omitted (optional).
