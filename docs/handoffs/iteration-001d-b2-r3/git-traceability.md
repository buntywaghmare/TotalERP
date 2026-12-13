# Iteration 001D-B2-R3 — Final Evidence Integrity Closure Traceability

- **Branch:** `feat/iter-001d-b2-r3-semgrep-and-commit-integrity`
- **Pinned Semgrep CI Commit SHA:** `e50f4c83e55069586921aaa54a05ee438ac64088` (Run `49107098259`, `conclusion: success`, Job `151058102774`, Artifact `16673068191`, `1935` bytes)
- **Local Disposable PG 18.7 Verified Commit SHA:** `e6f255bde5152f2438176dc748f46f2d64be6386` (`116/116 pytest`, clean `0002` upgrade/downgrade/upgrade, `ruff`, `mypy --strict`, `pip-audit`)
- **Diff in `backend/`, `docs/specs/`, `docs/adr/` between `e6f255bde5152f2438176dc748f46f2d64be6386` and `e50f4c83e55069586921aaa54a05ee438ac64088`:** `NONE (zero changes to backend, specs, or ADR)`
- **Pinned Semgrep Image:** `semgrep/semgrep:1.188.0`
- **Validator Negative/Positive Tests:** `pytest -v scripts/ci/test_validate_semgrep_report.py` -> **6 passed in 0.25s**
- **Scoped `source-package.zip` Bytes:** `175127`
- **Scoped `source-package.zip` SHA-256:** `660c0c84ca67bf1c53db6564646fa8c607a0930cd02607778ba633101ebf54d8`
- **Archive Command:** `git archive --format=zip --output=source-package.zip e50f4c83e55069586921aaa54a05ee438ac64088 backend/app backend/tests backend/alembic backend/alembic.ini backend/scripts/bootstrap_db.sql backend/pyproject.toml backend/uv.lock .gitlab-ci.yml .semgrepignore .github/workflows/semgrep-ac16.yml scripts/ci/validate_semgrep_report.py scripts/ci/test_validate_semgrep_report.py docs/specs/m1-auth-rls/database-design.md docs/specs/m1-auth-rls/acceptance-criteria.md docs/adr/ADR-0001-multitenant-rls-and-auth-foundation.md`