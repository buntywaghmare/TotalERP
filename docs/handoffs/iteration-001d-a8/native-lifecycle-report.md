# Native Windows Lifecycle Report — Iteration 001D-A8

- **Launcher:** `backend/scripts/run_disposable_pg18_tests.ps1` (synchronized heading & default output path: `001D-A8`).
- **State machine:** `NOT_CREATED` → `INITIALIZED` → `START_REQUESTED` → `STARTED` → `STOP_REQUESTED` → `STOPPED` → `DELETED`.
- **Protected cleanup isolation:** Separate `try/catch` blocks cover shutdown, data-directory deletion, manifest deletion, fresh-venv deletion (`VENV_DELETED=True` included in `$overallOk`), and final report writing.
- **Process verification:** `Get-DisposablePostgresPids()` queries `Win32_Process` for exact `postgres.exe` executable path and disposable data directory command line (never stops solely by port `5433`; never touches shared `5432`).
- **Live result:** `CHECKS_OK=True RESIDUALS_OK=True STOPPED=True DELETED=True MANIFEST_DELETED=True VENV_DELETED=True SHARED_COMPARISON=UNCHANGED OVERALL_OK=True`.
