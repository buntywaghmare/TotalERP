# Environment Audit

**Captured:** 2026-12-13 (local session)

## Hardware & Operating System

| Component | Detected Value | Notes |
| :--- | :--- | :--- |
| **OS** | Microsoft Windows 10 Home Single Language (`10.0.19045`) 64-bit | Confirmed |
| **Laptop Model** | Lenovo `80E5` (G50-80) | Confirmed |
| **CPU** | Intel(R) Core(TM) i3-5005U @ 2.00 GHz (2 cores / 4 logical) | Constrained; avoid parallel heavy jobs |
| **RAM** | 15.92 GB total / 10.12 GB free at audit time | Cap at 2 active agents (prefer 1) |
| **GPU** | AMD Radeon (TM) R5 M330; Intel(R) HD Graphics 5500 | No NVIDIA CUDA GPU |
| **Disk C:** | 111.16 GB total / 31.28 GB free | Keep caches/installs lean |
| **Disk D:** | 405.83 GB total / 131.84 GB free | Available for large artifacts if needed |

## IDE & Shell Baseline

| Component | Version / Path |
| :--- | :--- |
| **Antigravity CLI (`agy`)** | `1.5.20` (`C:\Users\waghm\AppData\Local\agy\bin\agy.exe`) |
| **VS Code** | Present (`C:\Program Files\Microsoft VS Code\bin\code.cmd`) |
| **Shell** | Windows PowerShell 5.1 |

## Pre-Existing Developer Tools

| Tool | Pre-Setup Status | Location / Version |
| :--- | :--- | :--- |
| `git` | Installed | `2.54.0.windows.1` (`C:\Program Files\Git\cmd\git.exe`) |
| `node` | Installed (via `fnm`) | `v26.13.1` |
| `npm` / `npx` | Installed (via `fnm`) | `12.2.3` |
| `python` | Installed | `3.12.10` (`C:\Users\waghm\AppData\Local\Programs\Python\Python312\python.exe`) |
| `py` launcher | Installed | `3.13` (Store, default) & `3.12` (64-bit) |
| `winget` | Installed | Windows App Installer |
| `fnm` | Installed | Winget package |
| `uv`, `pipx`, `docker`, `terraform`, `k6`, `semgrep`, `trivy`, `ruff`, `mypy`, `pytest`, `pip-audit`, `eslint`, `tsc`, `prettier`, `playwright` | Not found | Handled in setup (see `installed-tools.md`) |

## Project Root

- No active workspace was open at session start.
- Created new workspace at `C:\Users\waghm\.gemini\antigravity\scratch\global-erp-saas` with Git initialized on branch `main`.
- **Recommendation:** Set `C:\Users\waghm\.gemini\antigravity\scratch\global-erp-saas` as the active workspace in Antigravity Desktop App.

## Pre-Existing Antigravity Plugins

| Plugin | Version | Status | Notes |
| :--- | :--- | :--- | :--- |
| `chrome-devtools-plugin` | `1.10.1` | Enabled (6 skills) | Preserved untouched |
