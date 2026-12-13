# Iteration 001C-R2 — Known Issues & Blockers

1. **PostgreSQL 18 / Docker not installed:** SQL contracts (`database-design.md` Rev 6) and `SEC-01`–`SEC-35` DB tests are specified only — not implemented or executed (awaiting Product Owner approval).
2. **Python 3.14 not installed:** Local environment remains on Python `3.12.10` (pending separate approval).
3. **No `.git` metadata inside ZIP:** Full Git commit objects stay in the local repository; `git-traceability.md` captures verbatim branch, SHA, parent, status, diff stat, and log output.
4. **API / UI not implemented:** FastAPI routers, cookie/CSRF middleware, and frontend screens remain pending after DB foundation approval.
