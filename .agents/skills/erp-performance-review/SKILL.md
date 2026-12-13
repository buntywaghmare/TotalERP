---
name: erp-performance-review
description: >-
  Evaluates SQL queries, indexes, API latency, and resource utilization using
  targeted k6 tests and query plan inspection on constrained dev hardware. Use
  at Step 9 of the ERP workflow or when investigating slow endpoints or queries.
---

# ERP Performance Review

## Purpose
Catch database, API, and resource bottlenecks early while respecting the 16 GB RAM / Intel i3-5005U local workstation limits.

## When to Invoke
- Step 9 of the ERP feature workflow.
- Changes affecting high-volume tables (journal entries, ledger lines, inventory movements, audit logs), batch jobs, or core list endpoints.

## Required Inputs
- Target API endpoints, SQL queries, or background worker handlers.
- Baseline latency/error thresholds and expected tenant scale.
- Local/staging URL (never production without explicit approval).

## Workflow
1. **Static Query & Schema Review** — Inspect SQLAlchemy queries and Alembic migrations for N+1 patterns, unbounded `SELECT` queries, missing tenant-scoped composite indexes, and unsafe locks.
2. **Execution Plan Check** — Run `EXPLAIN (ANALYZE, BUFFERS)` against representative local/staging data when PostgreSQL is running.
3. **Targeted k6 Smoke/Load Test** — Run a lightweight `k6` script (`tests/perf/`) with low concurrency suitable for the dev laptop (report CPU/RAM pressure if high).
4. **Analyze Metrics** — Summarize p50/p95/p99 latency, error rate, throughput, and observed bottlenecks.
5. **Recommend Fixes** — Suggest minimal, measurable optimizations (index, eager load, pagination, caching) without premature microservices.

## Quality Checks
- No load testing executed against production.
- No simultaneous heavy test suites running during `k6` execution.
- RLS and transactional integrity remain intact in all proposed optimizations.

## Expected Outputs
- Performance report saved to `docs/reports/performance-<feature-or-date>.md`.
- Actionable bottleneck list with severity and measured before/after metrics when available.

## Failure Conditions
- Unbounded queries on tenant-scale tables or missing pagination on list endpoints.
- Error rate above target threshold or unacceptable latency regression.
- Local resource exhaustion preventing valid measurement (report honestly).
