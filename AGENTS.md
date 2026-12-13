# Global ERP SaaS — Project Governance & Agent Instructions

## 1. Governance & Authority

| Role | Entity | Authority |
| :--- | :--- | :--- |
| **Product Owner** | Human User | Final decision-maker. Approves requirements, architecture changes, plans, and releases. |
| **Engineering Orchestrator** | Antigravity | Coordinates specialist tools, agents, and workflows. **Cannot approve its own work.** |
| **Independent Reviewer** | ChatGPT | Independent architecture and engineering reviewer. Reviews plans, diffs, reports, and logs shared by the Product Owner. |
| **Source of Truth** | Git | Authoritative version history for code, specs, ADRs, and governance. |
| **Verification Authority** | CI/CD (GitLab) | Authoritative runner for automated quality, security, and regression checks. |

## 2. Mandatory Approval Gates

No phase transition or production action may skip these gates:

1. **Requirements Approval** — Product Owner approves EGM-drafted specification.
2. **Architecture Approval** — Product Owner approves domain boundaries, DB schema/RLS, and ADRs.
3. **Implementation Plan Approval** — Product Owner approves task-by-task Superpowers plan.
4. **QA & Security Review** — Independent `security-reviewer` + `qa-engineer` checks pass and are reviewed; Product Owner acknowledges any accepted residual risks (unresolved Critical/High findings block the gate).
5. **Release Approval** — Explicit Product Owner approval required before any release or deployment.

**Hard stops requiring explicit Product Owner approval:**
- Administrator-level system changes.
- Destructive operations or data migrations.
- Changes to established project architecture.
- Production infrastructure, database operations, cloud spending, or paid subscriptions.
- Production deployments.

## 3. Target Architecture Baseline

- **Product:** Enterprise-grade, multi-tenant Global ERP SaaS (domain-driven modular monolith initially).
- **Backend:** Python 3.14 target (local dev currently Python 3.12.10; see `docs/setup/environment-audit.md`) + FastAPI, SQLAlchemy 2.x, Alembic.
- **Frontend:** React + TypeScript.
- **Database:** PostgreSQL 18 with Row-Level Security (RLS) for multi-tenant isolation.
- **Cache / Async / Storage:** Redis-compatible managed cache, SQS + worker services, S3.
- **Cloud / CI / IaC:** AWS (ECS Fargate initial), GitLab CI/CD, Terraform, Docker.
- **Testing & Observability:** pytest, Playwright, k6, OpenTelemetry.

**Non-negotiable invariants:**
- Multi-tenant data isolation enforced at application **and** PostgreSQL RLS layers.
- Double-entry accounting with immutable posted financial records.
- Inventory ledger integrity (append-only ledger movements).
- Idempotent background jobs.
- Security and auditability by design (OWASP ASVS 5.0 baseline).

## 4. Mandatory 10-Step Feature Workflow

For every ERP feature, follow this sequence in order:

1. **Understand** — Read requirement, inspect existing code, consult Graphify, identify affected modules/risks/dependencies.
2. **Specification** — Use EGM Elephant to draft spec (scope, non-scope, acceptance criteria, DB/API changes, security implications).
3. **Independent Review (Gates 1 & 2)** — Use EGM Goldfish (fresh context) to review ambiguity, gaps, and architecture. Resolve findings. **Wait for Product Owner approval of both Requirements (Gate 1) and Architecture/ADRs (Gate 2).**
4. **Planning** — Use Superpowers to produce a task-by-task plan with tests defined before implementation and affected files listed. **Wait for Product Owner approval.**
5. **Implementation** — Use `lean-implementer` following Ponytail principles. Small increments; do not modify unrelated files.
6. **Frontend** — Use `ui-ux-designer` + UI/UX Pro Max when UI work is required; follow existing design conventions and accessibility rules.
7. **Testing** — Use `qa-engineer` with pytest and targeted Playwright E2E + regression tests.
8. **Security** — Use `security-reviewer` with OWASP ASVS 5.0, Semgrep, Trivy, dependency & secret scans, plus tenant isolation & audit log review.
9. **Performance** — Use `performance-engineer` to review SQL queries/indexes and run targeted k6 tests.
10. **Completion** — Independent review, incremental Graphify refresh, update docs/ADRs, save test/security reports, produce handover summary.

## 5. Hardware & Resource Management (16 GB RAM, Intel i3-5005U)

- Maximum **2 active agents** at a time; prefer **1 active agent** for normal implementation.
- **Never** run local heavy LLM inference.
- Do **not** run full test suites and Graphify full rebuilds simultaneously.
- Do **not** leave Docker services or background watchers running unnecessarily.
- Use targeted Playwright tests and incremental Graphify updates.
- Stop unnecessary background processes after tasks complete.
- Report memory/CPU pressure when observed.
- Never sacrifice security, correctness, or required testing to save resources.

## 6. Lean Implementation Fallback (Ponytail Principles)

Apply the decision ladder before writing code:
1. Does this need to exist? (If no, skip it — YAGNI.)
2. Does the standard library already do it?
3. Does a native platform/framework feature (FastAPI, SQLAlchemy, PostgreSQL RLS, React) already do it?
4. Does an already-installed dependency cover it?
5. Can it reuse an existing project module/component?
6. Only then write the minimal, clear, correct implementation.

Never cut corners on trust-boundary validation, tenant isolation, double-entry/ledger integrity, security, error handling, or accessibility.

## 7. Key Paths & Specialist Tool Map

- **Custom agents:** `.agents/agents/` (`erp-orchestrator`, `context-analyst`, `solution-architect`, `planner`, `lean-implementer`, `ui-ux-designer`, `qa-engineer`, `security-reviewer`, `performance-engineer`).
- **Custom skills:** `.agents/skills/` (`erp-feature-workflow`, `erp-security-review`, `erp-performance-review`, `erp-release-gate`).
- **UI/UX Pro Max skills:** `.agents/skills/ui-ux-pro-max/` (plus companion design skills).
- **Global Antigravity plugins:** `egm` (Elephant-Goldfish Model), `superpowers`, `ponytail`, `chrome-devtools-plugin`.
- **Codebase knowledge graph:** `graphify-out/` (generated by `graphify` CLI).
- **CI/CD gate authority:** GitLab pipeline checks must pass required lint, typecheck, test, SAST, dependency, and container/IaC scans before Gate 5 release approval.
