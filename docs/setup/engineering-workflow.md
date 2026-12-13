# Global ERP SaaS Engineering Workflow

## Authority Model

- **Product Owner (You):** Final decision-maker. Approves requirements (Gate 1), architecture (Gate 2), implementation plan (Gate 3), residual security risks (Gate 4), and release/deployment (Gate 5).
- **Antigravity:** Engineering orchestrator coordinating specialist tools and agents. **Cannot approve its own work.**
- **ChatGPT:** Independent architecture & engineering reviewer for plans, diffs, reports, and logs shared by the Product Owner.
- **Git:** Source of truth.
- **CI/CD (GitLab):** Verification authority for automated checks.

## 10-Step Feature Lifecycle

```text
1. Understand        (context-analyst + Graphify)
2. Specification     (solution-architect + EGM Elephant)
3. Independent Rev.  (EGM Goldfish fresh context)         --> [GATE 1 & 2: Product Owner Approval]
4. Planning          (planner + Superpowers TDD plan)     --> [GATE 3: Product Owner Approval]
5. Implementation    (lean-implementer + Ponytail)
6. Frontend (if any) (ui-ux-designer + UI/UX Pro Max)
7. Testing           (qa-engineer + pytest + Playwright)
8. Security          (security-reviewer + ASVS 5.0/Scans) --> [GATE 4: Independent Review]
9. Performance       (performance-engineer + k6 + SQL)
10. Completion       (erp-release-gate + Graphify update) --> [GATE 5: Product Owner Release Approval]
```

## Resource Rules (16 GB RAM / Intel i3-5005U)

- Max **2 active agents** simultaneously; prefer **1 active agent**.
- No local heavy LLM inference.
- Never run full test suites and full Graphify rebuilds in parallel.
- Keep Playwright at `workers: 1` and run targeted specs.
- Use incremental `graphify update .` rather than full rebuilds with LLM passes.
- Stop idle background services/watchers after completing tasks.
