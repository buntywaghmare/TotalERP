# Iteration 001C — Test Results

See `verification-output.txt` for exact commands, full output, and exit codes.

- `pytest -v`: **61 passed** (`0` failed)
- `ruff check app tests`: **All checks passed**
- `mypy --strict app tests`: **Success: no issues found in 15 source files**
- `pip-audit --skip-editable`: **No known vulnerabilities found**
- Fresh temp venv (`uv pip install -e ".[dev]"` + `pytest -q`): **61 passed**

*PostgreSQL 18 DB integration tests (`SEC-01`–`SEC-35`) remain NOT executed (PG18 not installed).*
