# Native PowerShell Failure-Injection Report — Iteration 001D-A8

Executed directly against `backend/scripts/run_disposable_pg18_tests.ps1` via `backend/scripts/test_launcher_failure_paths.ps1` (verbatim log: `failure-injection-output.txt`):

| Case | Scenario | Exit Code | Key Assertion | Result |
| :--- | :--- | :---: | :--- | :---: |
| 1 | Pre-existing unknown `pg18-test-cluster` directory | `1` | `sentinel_intact=True` | **PASS** |
| 2 | Pre-existing `cluster-identity.manifest` | `1` | `manifest_intact=True` | **PASS** |
| 3 | `pg_ctl start` failure (`start_fail`) | `1` | `stop_requested=True`, `report_written=True`, `OVERALL_ACCEPTANCE_OK: False` | **PASS** |
| 4 | Readiness timeout (`readiness_timeout`) | `1` | `stop_requested=True`, `OVERALL_ACCEPTANCE_OK: False` | **PASS** |
| 5 | `pg_ctl stop` failure (`stop_fail`) | `1` | `manifest_kept=True`, `dir_kept=True`, `recovery_logged=True` | **PASS** |
| 6 | Directory deletion failure (`delete_fail`) | `1` | `manifest_kept=True`, `dir_kept=True`, `recovery_logged=True` | **PASS** |
| 7 | Exception thrown inside `pg_ctl stop` (`stop_throw`) | `1` | `manifest_kept=True`, `error_logged=True`, `OVERALL_ACCEPTANCE_OK: False` | **PASS** |

All 7 scenarios exited non-zero, preserved unrelated/recovery data, never touched shared port `5432`, wrote complete diagnostic reports, and never falsely reported `OVERALL_ACCEPTANCE_OK: True`.
