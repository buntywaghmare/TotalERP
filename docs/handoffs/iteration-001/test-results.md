# Iteration 001 — Test Results

Raw captured output is stored in `verification-output.txt`.

| Check | Command | Exit Code | Result |
| :--- | :--- | :--- | :--- |
| **pytest** | `.\.venv\Scripts\pytest.exe -v` (with `PYTHONPATH=.`) | `0` | **30 passed in 0.59s** (0 failed) |
| **ruff** | `.\.venv\Scripts\ruff.exe check app tests` | `0` | **All checks passed!** |
| **mypy (strict)** | `.\.venv\Scripts\mypy.exe app tests` | `0` | **Success: no issues found in 15 source files** |
| **pip-audit** | `.\.venv\Scripts\pip-audit.exe --skip-editable` | `0` | **No known vulnerabilities found** |

## TDD Defect Caught & Fixed During Iteration
1. `test_valid_metadata_passes`: caught that depth counter incremented on scalar leaf values; fixed to count container depth (`dict`/`list`) only.
2. `test_rejects_alg_none_and_hs256_confusion`: PyJWT `2.15.1` blocks encoding HS256 with a PEM public key directly; test updated to encode HS256 with a symmetric secret string and verify our decoder rejects it.
3. Fixed 4 Ruff `E501` line-length wraps and 1 `I001` import-order warning.

## Untested in This Iteration (Blocked by Missing PG18)
- Live PostgreSQL 18 RLS integration tests (`SEC-01`–`SEC-35` DB-layer assertions) have **not** been executed because PostgreSQL 18 / Docker are not installed yet.
