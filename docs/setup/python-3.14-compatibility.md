# Python 3.14 Compatibility Report

**Status:** **NOT INSTALLED** (Pending separate Product Owner approval)  
**Current local venv:** `backend/.venv` remains untouched on **Python 3.12.10** (system also has Microsoft Store Python 3.13).

## Key Python 3.14 Runtime Changes Affecting ERP Stack

- **PEP 649 / PEP 749 (Deferred evaluation of annotations):** Type hints are evaluated lazily rather than eagerly at definition time, affecting runtime-introspecting frameworks (FastAPI, Pydantic v2, SQLAlchemy 2.x, mypy).
- **PEP 750 (Template strings / t-strings) & PEP 758 (parenthesis-free `except`):** Supported by Ruff, mypy, and psycopg 3; keep `target-version` aligned across dev and CI.
- **Standard CPython vs. free-threaded (`3.14t`):** Stick to **standard CPython 3.14** for initial ERP deployment; some C-extension wheels and subinterpreter edge cases remain less mature on free-threaded `3.14t`.

## Dependency Compatibility Matrix

| Dependency | Python 3.14 Status | Known Issues / Breaking Notes | Recommended Minimum / Strategy |
| :--- | :--- | :--- | :--- |
| **FastAPI** | Compatible | Recent releases dropped **Pydantic v1** compatibility on Python 3.14. Ensure no legacy `class Config:` / `orm_mode` patterns. | Latest FastAPI release compatible with Pydantic v2; pin via `uv.lock`. |
| **Pydantic** | Compatible (v2 only) | **`pydantic.v1` is unsupported / removed for Python 3.14.** Use `model_config = ConfigDict(from_attributes=True)`. | Latest Pydantic `2.x` (`pydantic-core` with cp314 wheels). |
| **SQLAlchemy** | Compatible (`2.x`) | Requires Python 3.14-compatible `greenlet` wheels for async ORM usage. PEP 695 aliases in `Mapped[]` stabilized. | Latest SQLAlchemy `2.0.x` + `greenlet` with cp314 wheels. |
| **Alembic** | Compatible | Inherits schema reflection compatibility from SQLAlchemy `2.x`. | Latest Alembic `1.x` paired with SQLAlchemy `2.x`. |
| **psycopg 3 (`psycopg`)** | Compatible | Supports Python 3.14 including PEP 750 t-strings for safe SQL templates. Use binary/standard wheels matching OS. | Latest `psycopg[binary,pool]` `3.x` (prefer over legacy `psycopg2`). |
| **asyncpg** | Compatible (`>=0.31.0`) | Older versions fail on CPython 3.14 interpreter changes. | `asyncpg>=0.31.0` if chosen over async `psycopg 3`. |
| **pytest** | Compatible | Standard suite runs cleanly. If using async tests, pair with updated `pytest-asyncio`. | Installed in venv: `pytest 9.2.0` (upgrade lock when switching to 3.14). |
| **Ruff** | Compatible | Supports Python 3.14 syntax (PEP 649/750/758). Update `target-version = "py314"` only after upgrading venv. | Installed in venv: `ruff 0.17.7`. |
| **mypy** | Compatible | Tracks PEP 649/749 typing semantics. Update `python_version = "3.14"` only after upgrading venv. | Installed in venv: `mypy 2.4.1`. |
| **pip-audit** | Compatible | Requires Python 3.10+; scans lockfiles/venvs targeting 3.14 cleanly. | Installed in venv: `pip-audit 2.10.1`. |
| **Uvicorn / Starlette** | Compatible | Keep aligned with FastAPI's pinned Starlette range and latest Uvicorn release. | Pin via `uv.lock` with FastAPI. |
| **OpenTelemetry Python** | Compatible (verify exact extras) | Pin OTLP HTTP/gRPC exporter extras carefully; `grpcio` wheels lag occasionally on new Python minors/platforms. | Prefer `opentelemetry-exporter-otlp-proto-http` unless gRPC is required; verify cp314 wheel availability in CI before pinning. |
| **redis-py (`redis`)** | Compatible | Pure-Python core works cleanly; verify `hiredis` wheel if enabling C accelerator. | Latest `redis` `5.x`+ (optional `hiredis` only if cp314 wheel confirmed). |
| **boto3 / botocore (AWS SQS/S3)** | Compatible | Pure-Python AWS SDK; verify `awscrt` only if optional CRT extras are added. | Latest `boto3` pinned in `uv.lock`. |

## Recommended Decision

1. **Keep `backend/.venv` on Python 3.12.10** until you approve installing Python 3.14.
2. **When approved**, install **standard CPython 3.14** (not `3.14t`) via `uv python install 3.14` (user-local, non-admin, won't overwrite system Python 3.12/3.13!), create a lockfile with `uv lock`, and verify every dependency resolves with binary wheels on both Windows 10 and Linux CI (GitLab / ECS Fargate container image).
3. **Avoid** `pydantic.v1`, `psycopg2`, and unpinned `grpcio`/C-extension extras.
