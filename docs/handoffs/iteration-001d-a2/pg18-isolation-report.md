# PostgreSQL 18 Disposable Cluster Isolation & Recovery Report (001D-A2)

## Cluster Separation
| Property | Shared Dev Cluster | Disposable Test Cluster (001D-A2) |
| :--- | :--- | :--- |
| Windows Service | `postgresql-x64-18` (Running) | None (user-mode `pg_ctl` started per run, stopped in `finally`) |
| Port / Listener | `localhost:5432` | `localhost:5433` |
| Data Directory | `C:\Program Files\PostgreSQL\18\data` | `%LOCALAPPDATA%\GlobalERP-Dev\pg18-test-cluster` |
| Database | `global_erp_dev` | `erp_role_test_disposable` |
| Role-Mutation Tests | **REFUSED by guard** | **Allowed (`ERP_PG_DISPOSABLE_TEST_CLUSTER=1`)** |
| Engine Version | PostgreSQL `18.7` | PostgreSQL `18.7` |
| Post-Run State | Untouched | Stopped & removed (zero idle RAM) |

## Guard Logic (`backend/tests/test_pg_roles_bootstrap.py`)
Every cluster-mutating test calls `_assert_disposable_cluster(admin_conn)` before running `GRANT`/`CREATE ROLE`/`DROP ROLE`, verifying:
1. `ERP_PG_DISPOSABLE_TEST_CLUSTER == "1"`
2. `current_database() != "global_erp_dev"`
3. `SHOW port != "5432"`
4. `SHOW data_directory` contains `test-cluster` and does NOT contain `program files/postgresql/18/data`

## Interruption & Recovery Procedure (Disposable Cluster Only)
If a test run is forcibly killed mid-flight (`SIGKILL` / power loss):
1. Verify port `5433` only (never touch `postgresql-x64-18` / port `5432`).
2. Stop any orphaned disposable `postgres.exe` bound to `%LOCALAPPDATA%\GlobalERP-Dev\pg18-test-cluster`:
   ```powershell
   & 'C:\Program Files\PostgreSQL\18\bin\pg_ctl.exe' -D "$env:LOCALAPPDATA\GlobalERP-Dev\pg18-test-cluster" stop -m immediate
   ```
3. Remove the disposable directory:
   ```powershell
   Remove-Item -Path "$env:LOCALAPPDATA\GlobalERP-Dev\pg18-test-cluster" -Recurse -Force
   ```
4. Re-initialize fresh via `initdb.exe` on the next test run. Because roles are isolated to the disposable cluster, an interrupted run can **never** leave residual roles or memberships on `global_erp_dev` (`5432`).
