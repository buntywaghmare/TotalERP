# Security Tooling Report

## Installed Security Scanners & Verification

| Tool | Version | Location | Capability | Verification Command | Result |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Semgrep** | `1.189.0` | `C:\Users\waghm\.local\bin\semgrep.exe` (`uv tool`) | SAST for Python/TypeScript, authz & injection patterns | `semgrep --version` | PASS (`1.189.0`) |
| **Trivy** | `0.77.0` | Winget (`AquaSecurity.Trivy`) | Filesystem CVEs, secrets, Dockerfile & Terraform IaC misconfigs | `trivy --version` | PASS (`Version: 0.77.0`) |
| **pip-audit** | `2.10.1` | `backend\.venv\Scripts\pip-audit.exe` | Python dependency vulnerability auditing | `pip-audit --skip-editable` | PASS (`No known vulnerabilities found`) |
| **npm audit** | Built into npm `12.2.3` | `fnm` Node `v26.13.1` | Frontend dependency vulnerability auditing | Run automatically during `npm install` | PASS (`found 0 vulnerabilities`) |

## Security Baseline

- **OWASP ASVS 5.0** is established as the verification baseline in `AGENTS.md`, `.agents/agents/security-reviewer.md`, and `.agents/skills/erp-security-review/SKILL.md`.
- Mandatory secret scanning is handled locally by `trivy fs --scanners secret .` (no duplicate secret-scanner installed).
- Unresolved `Critical` or `High` findings block Gate 4 (QA & Security Review) and Gate 5 (Release Approval).

## Honest Notes & Limits

- First execution of `trivy fs` will download the Aqua vulnerability DB (kept deferred to keep initial setup fast and lean).
- Semgrep ruleset scans require network access (or cached rules) on first run; Windows native Semgrep `1.189.0` CLI is installed, and if any specific Semgrep rule hits Windows multiprocessing quirks later, CI/CD (Linux GitLab runner) serves as authoritative verification.
- No secrets, API keys, or credentials were written or exposed during setup.
