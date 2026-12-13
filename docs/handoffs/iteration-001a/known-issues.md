# Iteration 001A — Known Issues & Browser Automation Limitation

1. **ChatGPT automated upload blocked (Part B):**
   - `chrome-devtools-plugin` (`1.10.1`) is installed as **skills only**; **no Chrome DevTools MCP server tools** (`list_pages`, `navigate_page`, `upload_file`, etc.) are connected/mounted in this Antigravity session.
   - Antigravity's built-in `browser` subagent runs an **isolated sandboxed webview**, so it cannot see your existing external authenticated Chrome tabs.
   - **Minimum one-time user action required:** Either (a) enable/configure the Chrome DevTools MCP server pointing to your authenticated Chrome remote-debugging session, **or** (b) share the exact ChatGPT conversation URL and sign in once inside the Antigravity built-in browser pane so future handoffs can verify that exact URL and upload the ZIP directly.
2. **PostgreSQL 18 / Docker not installed:** Live DB migrations and `SEC-01`–`SEC-35` DB execution remain blocked pending Product Owner approval.
3. **Python 3.14 not installed:** Local environment remains on Python `3.12.10`.
