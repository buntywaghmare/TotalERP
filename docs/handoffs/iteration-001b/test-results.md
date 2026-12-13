# Iteration 001B — Test Results

See `verification-output.txt` for exact commands and complete raw output.

| Check | Command | Exit Code | Result |
| :--- | :--- | :--- | :--- |
| `pytest -v` | `.\.venv\Scripts\pytest.exe -v` | `0` | **48 passed** (0 failed) |
| `ruff check app tests` | `.\.venv\Scripts\ruff.exe check app tests` | `0` | **All checks passed!** |
| `mypy --strict app tests` | `.\.venv\Scripts\mypy.exe --strict app tests` | `0` | **Success: no issues found in 15 source files** |
| `pip-audit --skip-editable` | `.\.venv\Scripts\pip-audit.exe --skip-editable` | `0` | **No known vulnerabilities found** |
| Fresh temp venv install | `uv pip install -e ".[dev]"` + `pytest -q` | `0` | **48 passed** |

*PostgreSQL 18 DB integration tests (`SEC-01`–`SEC-35`) were **NOT** executed (PostgreSQL 18 not installed).*
