# PostgreSQL 18 Isolation, Cleanup & Recovery Report (001D-A5)

- **Shared Dev Cluster:** `C:\Program Files\PostgreSQL\18\data` (`localhost:5432`, `global_erp_dev`) — **verified `SHARED_UNCHANGED=True` before/after suite.**
- **Disposable Test Cluster:** `%LOCALAPPDATA%\GlobalERP-Dev\disposable-pg-root\pg18-test-cluster` (`localhost:5433`, `erp_role_test_disposable`) — **verified `STOPPED=True`, `DELETED=True`, `MANIFEST_DELETED=True`, `RESIDUALS_OK=True`, `OVERALL_OK=True`.**
- **Pre-existing Directory Protection:** Confirmed live — creating `pg18-test-cluster\sentinel.txt` caused launcher exit `1` with `SENTINEL_INTACT: True`.

## Manual Recovery Procedure (Forced Termination / `SIGKILL` / Power Loss)
`try/finally` does **not** run on `SIGKILL` or power loss. Never touch Windows service `postgresql-x64-18` (port `5432`).
1. Confirm any orphaned `postgres.exe` belongs strictly to `disposable-pg-root\pg18-test-cluster`.
2. Stop only the disposable cluster:
   ```powershell
   & 'C:\Program Files\PostgreSQL\18\bin\pg_ctl.exe' -D "$env:LOCALAPPDATA\GlobalERP-Dev\disposable-pg-root\pg18-test-cluster" -m fast stop -w -t 30
   ```
3. Verify port `5433` is no longer accepting connections (`pg_isready.exe -h 127.0.0.1 -p 5433`).
4. After manually confirming the directory is disposable, delete `pg18-test-cluster` and `cluster-identity.manifest`, then re-run `backend/scripts/run_disposable_pg18_tests.ps1`.
