---
name: erp-release-gate
description: >-
  Executes the final pre-release readiness checklist, refreshes Graphify
  incrementally, verifies Gate 1–4 evidence, and prepares the handover packet
  for Product Owner Gate 5 approval. Use before completing a feature or release.
---

# ERP Release Gate

## Purpose
Ensure every completed ERP feature or release candidate has verified evidence, updated documentation, and explicit Product Owner approval before deployment.

## When to Invoke
- Step 10 (Completion) of `erp-feature-workflow`.
- Preparing a release candidate, milestone handover, or review packet for ChatGPT and the Product Owner.

## Required Inputs
- Approved spec (`docs/specs/`) and ADRs (`docs/adr/`).
- Latest QA test report, security report, and performance report (`docs/reports/`).
- Git status/diff summary and CI/CD pipeline status when available.

## Workflow
1. **Verify Gates 1–4** — Confirm documented approval for requirements, architecture, plan, QA, and security review.
2. **Verify Clean Workspace & Git** — Confirm no unintended files, stray debug logs, or secrets are staged.
3. **Incremental Graphify Update** — Refresh the codebase knowledge graph incrementally (not during a running test suite).
4. **Update Documentation** — Confirm specs, ADRs, and changelogs reflect the actual implementation (flag drift via EGM if needed).
5. **Compile Handover Packet** — Produce a concise summary of changes, exact verification commands/results, known limitations, rollback steps, and items awaiting Gate 5 Product Owner approval.

## Quality Checks
- No release or production deployment executed automatically.
- No unresolved `Critical`/`High` QA or security findings.
- All claimed verifications backed by recorded command outputs.

## Expected Outputs
- Handover summary under `docs/reports/handover-<feature-or-date>.md`.
- Updated `graphify-out/` artifacts.
- Explicit Gate 5 decision prompt for the Product Owner.

## Failure Conditions
- Missing evidence for any mandatory gate (1–4).
- Uncommitted secrets, failing required checks, or unapproved scope changes.
- Attempting to self-approve release or deploy to production.
