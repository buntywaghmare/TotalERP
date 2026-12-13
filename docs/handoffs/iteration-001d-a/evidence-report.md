# Iteration 001D-A Evidence Report — PostgreSQL 18 Local Foundation

**Date:** 2026-12-13  
**Branch:** `feat/iter-001d-a-pg18-bootstrap`  
**Parent Commit:** `b50d0b4` (`feat/iter-001c-r2-traceability`)  
**Design Reference:** `docs/specs/m1-auth-rls/database-design.md` (Rev 6, §1.1–§1.2)

## 1. Installation & Environment Verification
- **OS:** Windows 10 Home Single Language (`10.0.19045`) 64-bit
- **Official Installer:** `postgresql-18.7-4-windows-x64.exe` (`399.62 MB`, downloaded from `https://get.enterprisedb.com/postgresql/postgresql-18.7-4-windows-x64.exe`)
- **SHA-256 Verified:** `876970dc052a2d519510d746ad71f48950257f9311ee7884b85b5002e890b714` (exact match with `winget show --id PostgreSQL.PostgreSQL.18 -e`)
- **Components:** PostgreSQL Server + Command Line Tools (`pgAdmin,stackbuilder` disabled to stay lean on Lenovo G50-80 16 GB RAM / i3-5005U)
- **Elevation:** Legitimate Windows UAC elevation used (`Start-Process -Verb RunAs`); installer ran with restricted-ACL `--optionfile` deleted immediately in `finally`.
- **Network Safety:** `listen_addresses = 'localhost'`, port `5432`, no firewall ports opened, no remote access enabled.
- **Credential Hygiene:** Unique CSPRNG passwords for `postgres`, `erp_migrator`, `erp_provisioner`, and `erp_app` stored strictly outside Git in `%LOCALAPPDATA%\GlobalERP-Dev\` with owner-only NTFS ACL. Zero passwords in repo, logs, ZIP, or ChatGPT.

## 2. Database Version & Connectivity Evidence
Verbatim evidence saved in `docs/handoffs/iteration-001d-a/pg18-verification.txt`:
- `psql --version`: `psql (PostgreSQL) 18.7`
- `SELECT version();`: `PostgreSQL 18.7 on x86_64-windows, compiled by msvc-19.44.35230, 64-bit` (`server_version_num = 180007`)
- Windows service: `Name=postgresql-x64-18 Status=Running StartType=Automatic`
- Port / Listen: `5432` / `localhost`
- Encoding / Database: `UTF8` / dedicated local dev database `global_erp_dev`

## 3. Effective Five-Role & Schema Privilege Matrix
Bootstrap script: `backend/scripts/bootstrap_db.sql` (idempotent; executed twice, exit `0`, post-bootstrap assertions passed).

| Role | `LOGIN` | `SUPER` | `BYPASSRLS` | `CREATEDB` | `CREATEROLE` | `REPL` | `INHERIT` | `erp_auth` `USAGE/CREATE` | `public` `USAGE/CREATE` | `DB CONNECT` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `erp_app` | `t` | `f` | `f` | `f` | `f` | `f` | `f` | `t / f` | `t / f` | `t` |
| `erp_auth_definer` | `f` | `f` | `f` | `f` | `f` | `f` | `f` | `t / f` | `t / f` | `f` |
| `erp_migrator` | `t` | `f` | `f` | `f` | `f` | `f` | `f` | `t / t` *(owner)* | `t / t` | `t` |
| `erp_provision_definer` | `f` | `f` | `f` | `f` | `f` | `f` | `f` | `t / f` | `t / f` | `f` |
| `erp_provisioner` | `t` | `f` | `f` | `f` | `f` | `f` | `f` | `t / f` | `t / f` | `t` |

- Zero cross-role memberships in `pg_catalog.pg_auth_members`.
- `PUBLIC` holds zero `USAGE`/`CREATE` on `erp_auth`, zero `CREATE` on `public`, and zero `CONNECT` on `global_erp_dev`.

## 4. Tests & Quality Checks Executed
Verbatim output saved in `docs/handoffs/iteration-001d-a/verification-output.txt`:
- `uv lock --check` → **EXIT_CODE: 0** (`Resolved 49 packages in 2ms`)
- `pytest -v` → **EXIT_CODE: 0** (`68 passed in 3.20s` — 61 unit tests + 7 live PG18 role/privilege/idempotency tests)
- `ruff check app tests` → **EXIT_CODE: 0** (`All checks passed!`)
- `mypy --strict app tests` → **EXIT_CODE: 0** (`Success: no issues found in 16 source files`)
- `pip-audit --skip-editable` → **EXIT_CODE: 0** (`No known vulnerabilities found`)

New live PG18 tests (`backend/tests/test_pg_roles_bootstrap.py`):
1. `test_expected_roles_exist_with_exact_rev6_attributes`
2. `test_zero_cross_role_memberships`
3. `test_schema_ownership_and_create_lockdown`
4. `test_erp_app_cannot_perform_privileged_operations` (CREATE TABLE in `public`/`erp_auth`, CREATE ROLE, SET ROLE escalation to `erp_auth_definer`/`erp_migrator`/`erp_provision_definer`, CREATE DATABASE)
5. `test_role_connectivity_login_roles_only`
6. `test_bootstrap_script_is_idempotent`
7. `test_database_is_postgresql_18_localhost_only`

## 5. Strict Scope Compliance
NOT implemented in 001D-A (intentionally deferred to 001D-B):
- Alembic migration `0001_auth_rls_foundation.py`
- 11 application tables
- 23 `erp_auth.*` functions
- RLS policies & integrity triggers
- `SEC-01`–`SEC-35` live integration tests
- Docker Desktop, Python 3.14, AWS provisioning, or production changes

## 6. Dependencies Changed
Added `psycopg[binary]>=3.2,<4.0` to `[project.optional-dependencies] dev` in `backend/pyproject.toml` and locked `psycopg==3.3.10` / `psycopg-binary==3.3.10` / `tzdata==2026.6` in `backend/uv.lock`.

## 7. Next Stage (After Independent Review Gate)
Upon ChatGPT review approval of `iteration-001d-a.zip`, proceed to **Iteration 001D-B** (Alembic migration `0001_auth_rls_foundation.py`, 11 tables, 23 `erp_auth.*` functions, RLS policies, triggers, and live `SEC-01`–`SEC-35` integration tests).
