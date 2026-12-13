# Reusable ChatGPT Iteration Handoff Workflow

**Inputs:**
- `<zip_path>`: path to `docs/handoffs/iteration-NNN.zip` (or test attachment)
- `<iteration_dir>`: `docs/handoffs/iteration-NNN/`
- Verified URL from `scripts/chatgpt_handoff/handoff_config.json`

## Steps (via `chrome-devtools` MCP tools)
1. **Verify ZIP exists & opens cleanly** (check non-zero byte size and valid ZIP entries).
2. **Check browser connection:** Call `list_pages`. If connection fails, run `scripts/chatgpt_handoff/start_chrome_automation.ps1` and ask the user to sign in manually.
3. **Locate & verify conversation:** Find the tab matching `conversation_url` from `handoff_config.json` (or `navigate_page` to it). Call `take_snapshot` and verify the URL and visible conversation context match **Global ERP SaaS** (not a new chat or login screen).
4. **Attach file:** Locate the file-upload button/input via `take_snapshot` and call `upload_file` with `<zip_path>`. Take a fresh snapshot and **verify the attachment pill/filename appears in the composer**.
5. **Send review request:** Fill the composer with:
   > "Please independently review the attached Global ERP SaaS development iteration. Inspect the actual source files, tests, database contracts and handoff evidence. Identify security, architecture, implementation and test issues. If corrections are required, provide the next precise Antigravity task. If the iteration passes, state the approval decision and the next recommended task. Do not assume reported test results are correct without examining the evidence."
   Click Send.
6. **Wait & capture response:** Poll with `wait_for` / `take_snapshot` until streaming finishes (no "Stop generating" button). Read the complete latest assistant response.
7. **Save review:** Write the verbatim response to `<iteration_dir>/chatgpt-review.md` and report verdict + next task.

## Failure Handling
- Record the exact failed tool/step and capture a diagnostic screenshot (`take_screenshot`) **without** exposing credentials/cookies.
- Do **not** claim upload or review success if any step failed.
- Ask the Product Owner for the minimum manual action needed.
