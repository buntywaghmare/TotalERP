---
name: erp-feature-workflow
description: >-
  Orchestrates the mandatory 10-step Global ERP SaaS feature lifecycle from
  Graphify context analysis through EGM specification/review, Superpowers
  planning, Ponytail implementation, QA, security, performance, and handover.
  Use when starting or advancing any new ERP feature or significant change.
---

# ERP Feature Workflow

## Purpose
Enforce a disciplined, gated, resource-safe engineering workflow for every Global ERP SaaS feature without duplicating instructions already provided by EGM, Superpowers, Graphify, Ponytail, or UI/UX Pro Max.

## When to Invoke
- Starting a new ERP feature, module enhancement, schema migration, or cross-cutting change.
- Resuming a feature between approval gates.

## Required Inputs
- User requirement statement or issue reference.
- Current project status and any existing spec (`docs/specs/`) or ADR (`docs/adr/`).
- Graphify output if available (`graphify-out/GRAPH_REPORT.md` or `graphify-out/graph.json`).

## Workflow
1. **Understand** — Delegate to `context-analyst` to query Graphify, inspect existing code, and map dependencies and risks.
2. **Specification** — Use EGM Elephant (`/egm:egm-brainstorm` / `/egm:egm-draft`) to draft the spec covering scope, non-scope, acceptance criteria, DB/API changes, and security implications.
3. **Independent Review (Gate 1 & 2)** — Use EGM Goldfish (`/egm:egm-review`) with fresh subagent context to detect ambiguities and architectural gaps. Resolve issues. **Stop and wait for Product Owner approval.**
4. **Planning (Gate 3)** — Delegate to `planner` using Superpowers (`writing-plans`, `test-driven-development`) to produce a task-by-task plan with tests defined first. **Stop and wait for Product Owner approval.**
5. **Implementation** — Delegate to `lean-implementer` following Ponytail principles. Keep diffs minimal and sequential (1 active agent preferred; max 2).
6. **Frontend (if applicable)** — Delegate to `ui-ux-designer` using UI/UX Pro Max skills (`ui-ux-pro-max`, `design-system`).
7. **Testing** — Delegate to `qa-engineer` for targeted `pytest` and Playwright regression/tenant-isolation tests.
8. **Security (Gate 4)** — Activate `erp-security-review` via `security-reviewer`.
9. **Performance** — Activate `erp-performance-review` via `performance-engineer`.
10. **Completion & Handover (Gate 5)** — Run `erp-release-gate`, refresh Graphify incrementally, update docs/ADRs, and deliver the handover package for Product Owner and ChatGPT review.

## Quality Checks
- Every approval gate has explicit Product Owner sign-off before advancing.
- At most 2 agents run concurrently; never overlap full test suites with full Graphify rebuilds.
- Core ERP invariants verified: tenant RLS, double-entry balance/immutability, inventory ledger integrity, job idempotency.

## Expected Outputs
- Approved spec in `docs/specs/<feature>.md` and ADRs in `docs/adr/`.
- Approved implementation plan and incremental code diffs.
- Test, security, and performance reports under `docs/reports/`.
- Updated `graphify-out/` and handover summary.

## Failure Conditions
- Advancing past Gates 1, 2, 3, or 5 without explicit Product Owner approval.
- Skipping EGM Goldfish fresh-context review (if subagent delegation is unavailable, stop and report).
- Unresolved `Critical` or `High` QA/security defects.
