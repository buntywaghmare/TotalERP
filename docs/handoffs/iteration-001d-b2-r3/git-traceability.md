# Iteration 001D-B2-R3 — Unified Git & Artifact Traceability

- **Branch:** `feat/iter-001d-b2-r3-semgrep-and-commit-integrity`
- **Unified Tested Commit SHA (Local PG 18.7 + GitHub Semgrep CI + Scoped `source-package.zip`):** `e6f255bde5152f2438176dc748f46f2d64be6386`
- **GitHub Repository:** `https://github.com/buntywaghmare/TotalERP`
- **GitHub Actions Passing Run:** `https://github.com/buntywaghmare/TotalERP/actions/runs/49106196468` (Job `151055251072`, Artifact `semgrep-ac16-evidence` ID `16672339972`, `1947` bytes)

## Scoped Source-Package Provenance (NOT a Full Repository Archive)
Generated directly from unified commit `e6f255bde5152f2438176dc748f46f2d64be6386` via:
``sh
git archive --format=zip --output=source-package.zip e6f255bde5152f2438176dc748f46f2d64be6386 backend/app backend/tests backend/alembic backend/alembic.ini backend/scripts/bootstrap_db.sql backend/pyproject.toml backend/uv.lock .gitlab-ci.yml .semgrepignore .github/workflows/semgrep-ac16.yml docs/specs/m1-auth-rls/database-design.md docs/specs/m1-auth-rls/acceptance-criteria.md docs/adr/ADR-0001-multitenant-rls-and-auth-foundation.md
``
- **Bytes:** `172738`
- **SHA-256:** `b37ddc0dfb6538bad54a71ebc4a97e8f372e1b95dd7b69e82dd915e804102570`

### Intentionally Excluded Tracked Areas (Outside B2-R3 Scope)
- `.agents/` — Antigravity agent/skill instruction files (no runtime ERP code)
- `frontend/` — Tooling-only scaffold (no React/Vite app yet)
- `scripts/chatgpt_handoff/` — Local browser review-handoff automation
- `tests/perf/` — Deferred k6 performance benchmark placeholders
- `docs/handoffs/` — Historical iteration reports/reviews
- `AGENTS.md`, `GEMINI.md`, other `docs/specs/m1-auth-rls/` files — Governance/planning docs outside DB verification scope