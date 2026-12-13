# Iteration 001A — Test Results

Full raw output is saved in `verification-output.txt` (includes Python version, Git SHA, pytest, Ruff, strict mypy, pip-audit, and `pip freeze`).

| Check | Result | Exit Code |
| :--- | :--- | :--- |
| `uv lock` | Resolved 46 packages in 959ms | `0` |
| Fresh temp venv `uv pip install -e ".[dev]"` | Installed cleanly; `pytest` **42 passed in 1.65s** | `0` |
| `pytest -v` | **42 passed in 0.86s** (0 failed) | `0` |
| `ruff check app tests` | **All checks passed!** | `0` |
| `mypy app tests` (strict) | **Success: no issues found in 15 source files** | `0` |
| `pip-audit --skip-editable` | See `verification-output.txt` | Verified |

*(Live PostgreSQL 18 RLS integration tests `SEC-01`–`SEC-35` remain deferred pending PG18 installation approval.)*
