# Iteration 001A — Implementation Report

## Source & Manifest Changes
- `backend/pyproject.toml` — Pinned dependencies (`argon2-cffi==25.1.0`, `cryptography==51.0.1`, `pyjwt==2.15.1`), `[project.optional-dependencies].dev`, Hatchling wheel config.
- `backend/uv.lock` — Generated reproducible lockfile (46 packages).
- `backend/app/modules/identity/security.py` — Production-cost `DUMMY_PASSWORD_HASH`, parameterless `dummy_verify_password(password)`, safe handling of malformed Argon2 hashes.
- `backend/app/modules/audit/validation.py` — `math.isfinite()` + `allow_nan=False` rejecting `NaN`/`Infinity`/`-Infinity`.
- `backend/app/modules/authorization/policy.py` — Added `check_tenant_mutation_ownership(...)` and `check_role_assignment_or_invite(...)`.

## Contract Updates
- `docs/specs/m1-auth-rls/database-design.md` — Tightened `create_invitation`, `revoke_invitation`, `update_membership_status`, `assign_membership_role`, `revoke_membership_role`.
- `docs/specs/m1-auth-rls/acceptance-criteria.md` — Updated `AC-08` and `AC-09`.

## Fresh Venv Verification (A4)
- Created temporary venv, ran `uv pip install -e ".[dev]"`, exited `0`.
- Ran `pytest -q` inside fresh venv without `PYTHONPATH`: **`42 passed in 1.65s`** (`EXIT=0`).
- Removed temporary venv afterwards to keep C: drive clean.
