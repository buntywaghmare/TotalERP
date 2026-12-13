# ChatGPT Authenticated Browser Handoff

## One-Time Setup
1. Chrome DevTools MCP is registered in Antigravity (`agy mcp list`) pointing to `http://127.0.0.1:9222`.
2. Run `scripts/chatgpt_handoff/start_chrome_automation.ps1` to launch the dedicated Chrome profile (`%LOCALAPPDATA%\GlobalERP-Chrome-Automation`) bound **strictly to `127.0.0.1:9222`**.
3. Sign into ChatGPT manually in that Chrome window and open the **exact existing Global ERP SaaS conversation** (never create a new chat).
4. **Reload/restart Antigravity** (if not already loaded) so the newly registered `chrome-devtools` MCP server tools (`list_pages`, `navigate_page`, `take_snapshot`, `upload_file`, `click`, `fill`) appear in the session.
5. Verify the tab URL & visible context, then save **only the URL** (never cookies/tokens/passwords) into `scripts/chatgpt_handoff/handoff_config.json`.

## Reusable Per-Iteration Workflow
See [run_handoff.md](./run_handoff.md) for the exact step-by-step protocol and review prompt.

## Safety Rules
- Debugging port bound strictly to `127.0.0.1:9222` (never `0.0.0.0`).
- Never extract, copy, print, or store cookies, passwords, or tokens.
- Never silently create a new ChatGPT conversation or guess a URL.
- Never claim upload or review success without verifying the attachment in the composer and reading the actual response.
