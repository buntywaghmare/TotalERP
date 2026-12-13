# Iteration 001B — Known Issues & Blockers

1. **PostgreSQL 18 / Docker not installed:** SQL contracts (`database-design.md` Rev 6) and `SEC-01`–`SEC-35` DB tests are **not** implemented or executed.
2. **ChatGPT automated browser upload:** `chrome-devtools` MCP server is registered (`agy mcp list`), but tools are not mounted in this existing conversation (requires opening a **new** Antigravity conversation after reload), and the dedicated Chrome tab is still on `https://chatgpt.com/` homepage (not the `/c/<id>` conversation URL).
3. **Python 3.14 not installed:** Local environment remains on Python `3.12.10`.
