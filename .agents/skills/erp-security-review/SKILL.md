---
name: erp-security-review
description: >-
  Runs independent security verification against OWASP ASVS 5.0 for multi-tenant
  Global ERP SaaS changes using Semgrep, Trivy, pip-audit, secret checks, and
  manual RLS/authz/audit review. Use at Gate 4 before approving any feature.
---

# ERP Security Review

## Purpose
Provide independent, repeatable security assurance for code, dependencies, containers, IaC, and multi-tenant data boundaries.

## When to Invoke
- After implementation and QA testing (Step 8 / Gate 4).
- When modifying authentication, RBAC, PostgreSQL RLS, migrations, payment/accounting logic, file uploads, Dockerfiles, or Terraform.

## Required Inputs
- Git diff or list of changed files and modules.
- Approved specification security requirements (`docs/specs/`).
- Available scanner CLIs (`semgrep`, `trivy`, `pip-audit`, `npm audit`).

## Workflow
1. **Static Analysis (SAST)** — Run `semgrep` on changed Python/TypeScript files using relevant rulesets (skip/report if unavailable).
2. **Dependency Audit** — Run `pip-audit` for Python dependencies (and `npm audit` when `frontend/package.json` exists).
3. **IaC, Container & Secret Scan** — Run `trivy fs .` (and `trivy config` for Docker/Terraform) to detect misconfigurations, vulnerabilities, and committed secrets.
4. **OWASP ASVS 5.0 & ERP Review** — Verify:
   - AuthN/AuthZ enforcement on every endpoint and worker handler.
   - Multi-tenant isolation at both application and PostgreSQL RLS layers.
   - Immutable posted accounting entries and append-only inventory ledgers.
   - Input validation, parameterized SQL, safe serialization, and audit logging.
   - Zero secrets/PII leaked in logs, errors, or tests.
5. **Report Findings** — Classify by severity (`Critical`, `High`, `Medium`, `Low`) with file references and remediation guidance.

## Quality Checks
- Review performed by an independent `security-reviewer` context (never the implementer).
- No real credentials or tokens echoed into reports.
- Exact commands, versions, and exit codes recorded.

## Expected Outputs
- Security review report saved to `docs/reports/security-<feature-or-date>.md`.
- Clear Gate 4 status: `PASS`, `PASS WITH ACCEPTED RISKS`, or `BLOCKED`.

## Failure Conditions
- Any unresolved `Critical` or `High` vulnerability or secret exposure.
- Missing tenant isolation or broken RBAC check.
- Scanner execution skipped without explicit disclosure.
