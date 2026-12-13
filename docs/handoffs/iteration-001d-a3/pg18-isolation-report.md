# PostgreSQL 18 Disposable Cluster Isolation & Recovery (001D-A3)

- **Approved disposable test root:** `%LOCALAPPDATA%\GlobalERP-Dev\disposable-pg-root`
- **Disposable cluster directory:** `%LOCALAPPDATA%\GlobalERP-Dev\disposable-pg-root\pg18-test-cluster` (`localhost:5433`, DB `erp_role_test_disposable`)
- **Shared dev cluster:** `C:\Program Files\PostgreSQL\18\data` (`localhost:5432`, DB `global_erp_dev`) — **refused by guard; verified `SHARED_5432_UNCHANGED: True` before/after suite.**

## Recovery Procedure (External Termination / `SIGKILL` / Power Loss)
`try/finally` handles ordinary Python exceptions only — **not** `SIGKILL` or power loss.
1. Never touch Windows service `postgresql-x64-18` (port `5432`).
2. Stop any orphaned disposable `postgres.exe` bound strictly to the disposable directory:
   ```powershell
   & 'C:\Program Files\PostgreSQL\18\bin\pg_ctl.exe' -D "$env:LOCALAPPDATA\GlobalERP-Dev\disposable-pg-root\pg18-test-cluster" stop -m immediate
   ```
3. Delete the disposable cluster directory:
   ```powershell
   Remove-Item -Path "$env:LOCALAPPDATA\GlobalERP-Dev\disposable-pg-root\pg18-test-cluster" -Recurse -Force
   ```
4. Re-initialize fresh via `initdb.exe` on the next run.
