// Persistent ChatGPT Handoff Controller (speaks MCP JSON-RPC to chrome-devtools-mcp)
// Zero cookies, passwords, or auth tokens are ever read, printed, or stored.
//
// Usage:
//   node scripts/chatgpt_handoff/handoff_controller.mjs --mode verify
//   node scripts/chatgpt_handoff/handoff_controller.mjs --mode snapshot
//   node scripts/chatgpt_handoff/handoff_controller.mjs --mode submit --zip docs/handoffs/iteration-001b.zip --out docs/handoffs/iteration-001b/chatgpt-review.md

import { spawn } from 'node:child_process';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';

const WORKSPACE = 'C:\\Users\\waghm\\.gemini\\antigravity\\scratch\\global-erp-saas';
const CONFIG_PATH = path.join(WORKSPACE, 'scripts', 'chatgpt_handoff', 'handoff_config.json');
const AUDIT_LOG_PATH = path.join(WORKSPACE, 'scripts', 'chatgpt_handoff', 'handoff_audit.log');
const STATE_PATH = path.join(WORKSPACE, 'scripts', 'chatgpt_handoff', 'handoff_state.json');

const REVIEW_PROMPT =
  'Please independently review the attached Global ERP SaaS development iteration. ' +
  'Inspect the actual source files, tests, database contracts and handoff evidence. ' +
  'Identify security, architecture, implementation and test issues. ' +
  'If corrections are required, provide the next precise Antigravity task. ' +
  'If the iteration passes, state the approval decision and the next recommended task. ' +
  'Do not assume reported test results are correct without examining the evidence.';

function parseArgs(argv) {
  const args = { mode: 'verify', zip: null, out: null, dryRun: false };
  for (let i = 2; i < argv.length; i++) {
    if (argv[i] === '--mode') args.mode = argv[++i];
    else if (argv[i] === '--zip') args.zip = path.resolve(WORKSPACE, argv[++i]);
    else if (argv[i] === '--out') args.out = path.resolve(WORKSPACE, argv[++i]);
    else if (argv[i] === '--dry-run') args.dryRun = true;
  }
  return args;
}

function logAudit(entry) {
  const line = JSON.stringify({ ts: new Date().toISOString(), ...entry }) + '\n';
  fs.appendFileSync(AUDIT_LOG_PATH, line, 'utf8');
  console.log(`[AUDIT] ${entry.step}: ${entry.status}${entry.detail ? ' — ' + entry.detail : ''}`);
}

function sha256File(filePath) {
  return crypto.createHash('sha256').update(fs.readFileSync(filePath)).digest('hex');
}

function validateZip(zipPath) {
  if (!zipPath || !fs.existsSync(zipPath)) {
    throw new Error(`ZIP not found: ${zipPath}`);
  }
  const buf = fs.readFileSync(zipPath);
  if (buf.length < 22 || buf[0] !== 0x50 || buf[1] !== 0x4b) {
    throw new Error(`File is not a valid ZIP archive: ${zipPath}`);
  }
  return { size: buf.length, sha256: sha256File(zipPath) };
}

class McpClient {
  constructor() {
    this.nextId = 1;
    this.pending = new Map();
    this.buffer = '';
    this.proc = spawn(
      'npx.cmd',
      [
        '-y',
        'chrome-devtools-mcp@latest',
        '--browserUrl',
        'http://127.0.0.1:9222',
        `--workspace=${WORKSPACE}`,
        '--no-usage-statistics',
      ],
      { stdio: ['pipe', 'pipe', 'pipe'], shell: true },
    );
    this.proc.stdout.on('data', (chunk) => this._onData(chunk));
    this.proc.stderr.on('data', () => {});
  }

  _onData(chunk) {
    this.buffer += chunk.toString('utf8');
    let idx;
    while ((idx = this.buffer.indexOf('\n')) !== -1) {
      const line = this.buffer.slice(0, idx).trim();
      this.buffer = this.buffer.slice(idx + 1);
      if (!line) continue;
      try {
        const msg = JSON.parse(line);
        if (msg.id && this.pending.has(msg.id)) {
          const { resolve, reject } = this.pending.get(msg.id);
          this.pending.delete(msg.id);
          if (msg.error) reject(new Error(JSON.stringify(msg.error)));
          else resolve(msg.result);
        }
      } catch {
        // ignore non-JSON stdout lines
      }
    }
  }

  request(method, params = {}, timeoutMs = 45000) {
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error(`MCP timeout after ${timeoutMs}ms on ${method}`));
      }, timeoutMs);
      this.pending.set(id, {
        resolve: (val) => {
          clearTimeout(timer);
          resolve(val);
        },
        reject: (err) => {
          clearTimeout(timer);
          reject(err);
        },
      });
      this.proc.stdin.write(JSON.stringify({ jsonrpc: '2.0', id, method, params }) + '\n');
    });
  }

  async init() {
    await this.request('initialize', {
      protocolVersion: '2024-11-05',
      capabilities: {},
      clientInfo: { name: 'global-erp-handoff', version: '1.0.0' },
    });
    this.proc.stdin.write(JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' }) + '\n');
  }

  async callTool(name, args = {}, timeoutMs = 60000) {
    return this.request('tools/call', { name, arguments: args }, timeoutMs);
  }

  close() {
    try {
      this.proc.kill();
    } catch {
      // ignore
    }
  }
}

function getTextContent(result) {
  return (result?.content || []).map((c) => c.text || '').join('\n');
}

function findPageId(listPagesText, expectedUrl) {
  const lines = listPagesText.split('\n');
  for (const line of lines) {
    if (line.includes(expectedUrl)) {
      const m = line.match(/^\s*(\d+):/);
      if (m) return Number(m[1]);
    }
  }
  return null;
}

function findUid(snapshotText, patterns) {
  for (const pat of patterns) {
    const m = snapshotText.match(pat);
    if (m) return m[1];
  }
  return null;
}

function loadState() {
  if (!fs.existsSync(STATE_PATH)) return { submitted: {} };
  return JSON.parse(fs.readFileSync(STATE_PATH, 'utf8'));
}

function saveState(state) {
  fs.writeFileSync(STATE_PATH, JSON.stringify(state, null, 2) + '\n', 'utf8');
}

async function setFileViaCdp(expectedUrl, filePath) {
  const tabsRes = await fetch('http://127.0.0.1:9222/json/list');
  const tabs = await tabsRes.json();
  const tab = tabs.find((t) => t.type === 'page' && t.url && t.url.startsWith(expectedUrl));
  if (!tab || !tab.webSocketDebuggerUrl) {
    throw new Error(`Could not find CDP webSocketDebuggerUrl for ${expectedUrl}`);
  }
  const ws = new WebSocket(tab.webSocketDebuggerUrl);
  let nextId = 1;
  const pending = new Map();
  ws.addEventListener('message', (ev) => {
    const msg = JSON.parse(String(ev.data));
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      if (msg.error) reject(new Error(JSON.stringify(msg.error)));
      else resolve(msg.result);
    }
  });
  await new Promise((resolve, reject) => {
    ws.addEventListener('open', resolve, { once: true });
    ws.addEventListener('error', reject, { once: true });
  });
  const send = (method, params = {}) =>
    new Promise((resolve, reject) => {
      const id = nextId++;
      pending.set(id, { resolve, reject });
      ws.send(JSON.stringify({ id, method, params }));
    });
  try {
    const doc = await send('DOM.getDocument', { depth: 1 });
    const q = await send('DOM.querySelectorAll', {
      nodeId: doc.root.nodeId,
      selector: 'input[type="file"]',
    });
    const nodeIds = q.nodeIds || [];
    if (!nodeIds.length) {
      throw new Error('No <input type="file"> element found in page DOM.');
    }
    // Prefer an input without accept="image/*" (general file upload)
    let chosen = nodeIds[0];
    for (const nid of nodeIds) {
      const attrsRes = await send('DOM.getAttributes', { nodeId: nid });
      const attrs = attrsRes.attributes || [];
      const acceptIdx = attrs.indexOf('accept');
      const acceptVal = acceptIdx >= 0 ? attrs[acceptIdx + 1] : '';
      if (!acceptVal || !acceptVal.startsWith('image/')) {
        chosen = nid;
        break;
      }
    }
    await send('DOM.setFileInputFiles', { nodeId: chosen, files: [filePath] });
    return { nodeId: chosen, totalInputs: nodeIds.length };
  } finally {
    ws.close();
  }
}

async function main() {
  const args = parseArgs(process.argv);
  const config = JSON.parse(fs.readFileSync(CONFIG_PATH, 'utf8'));
  const client = new McpClient();
  try {
    await client.init();
    logAudit({ step: 'mcp_init', status: 'OK' });

    const pagesRes = await client.callTool('list_pages', {});
    const pagesText = getTextContent(pagesRes);
    const pageId = findPageId(pagesText, config.conversation_url);
    if (pageId === null) {
      logAudit({ step: 'verify_tab', status: 'FAIL', detail: 'Target conversation tab not open' });
      console.error('OPEN PAGES:\n' + pagesText);
      process.exitCode = 2;
      return;
    }
    logAudit({ step: 'verify_tab', status: 'OK', detail: `pageId=${pageId}` });

    if (args.mode === 'verify' || args.mode === 'snapshot') {
      const snap = getTextContent(await client.callTool('take_snapshot', { pageId }));
      console.log('SNAPSHOT_LEN=' + snap.length);
      if (args.mode === 'snapshot') {
        const snapPath = path.join(WORKSPACE, 'scripts', 'chatgpt_handoff', 'last-snapshot.txt');
        fs.writeFileSync(snapPath, snap, 'utf8');
        console.log('Saved snapshot to:', snapPath);
      } else {
        console.log(snap.slice(-1500));
      }
      logAudit({ step: 'verify_context', status: 'OK', detail: `chars=${snap.length}` });
      return;
    }

    if (args.mode === 'submit') {
      if (!args.zip || !args.out) {
        throw new Error('--zip and --out are required for submit mode');
      }
      const zipInfo = validateZip(args.zip);
      logAudit({ step: 'zip_validate', status: 'OK', detail: `${zipInfo.size} bytes sha256=${zipInfo.sha256.slice(0, 12)}` });

      const state = loadState();
      const dupKey = `${config.conversation_url}|${zipInfo.sha256}`;
      if (state.submitted[dupKey]) {
        logAudit({ step: 'duplicate_guard', status: 'SKIPPED', detail: `Already submitted at ${state.submitted[dupKey]}` });
        return;
      }

      // Inspect current message text before sending (works across ChatGPT DOM versions)
      const beforeEval = await client.callTool('evaluate_script', {
        pageId,
        function: `() => {
          const articles = Array.from(document.querySelectorAll('article, [data-turn-id], section'));
          return {
            url: location.href,
            title: document.title,
            bodyLen: document.body.innerText.length,
            articleCount: articles.length,
            hasFileInput: !!document.querySelector('input[type="file"]'),
            lastMarker: document.body.innerText.slice(-200),
          };
        }`,
      });
      const beforeText = getTextContent(beforeEval);
      console.log('BEFORE_STATE:', beforeText);
      const jsonMatch = beforeText.match(/\{[\s\S]*\}/);
      const beforeState = jsonMatch ? JSON.parse(jsonMatch[0]) : null;
      if (!beforeState || !beforeState.url.startsWith(config.conversation_url)) {
        throw new Error(`Conversation URL mismatch: ${beforeState?.url}`);
      }
      logAudit({ step: 'verify_url_dom', status: 'OK', detail: `articleCount=${beforeState.articleCount} bodyLen=${beforeState.bodyLen}` });

      // Attach ZIP deterministically via CDP DOM.setFileInputFiles on the general <input type="file">
      const cdpUp = await setFileViaCdp(config.conversation_url, args.zip);
      logAudit({ step: 'upload_file_cdp', status: 'OK', detail: `nodeId=${cdpUp.nodeId} inputs=${cdpUp.totalInputs}` });

      // Verify attachment name appears in composer/page
      const baseName = path.basename(args.zip);
      let attached = false;
      for (let i = 0; i < 10; i++) {
        await new Promise((r) => setTimeout(r, 1500));
        const checkRes = await client.callTool('evaluate_script', {
          pageId,
          function: `() => document.body.innerText.includes(${JSON.stringify(baseName)})`,
        });
        if (getTextContent(checkRes).includes('true')) {
          attached = true;
          break;
        }
      }
      if (!attached) {
        throw new Error(`Attachment verification failed: '${baseName}' not visible after upload.`);
      }
      logAudit({ step: 'verify_attachment', status: 'OK', detail: baseName });

      if (args.dryRun) {
        logAudit({ step: 'dry_run', status: 'STOPPED_BEFORE_SEND' });
        return;
      }

      // Fill composer & click Send
      const snap1 = getTextContent(await client.callTool('take_snapshot', { pageId }));
      const boxUid = findUid(snap1, [
        /uid=([^\s]+)\s+textbox\s+"Ask ChatGPT"/i,
        /uid=([^\s]+)\s+textbox[^\n]*(?:Ask anything|Message|ChatGPT)/i,
        /uid=([^\s]+)\s+textbox/i,
      ]);
      if (!boxUid) throw new Error('Could not locate ChatGPT composer textbox UID.');
      await client.callTool('fill', { pageId, uid: boxUid, value: REVIEW_PROMPT });
      logAudit({ step: 'fill_prompt', status: 'OK' });

      await new Promise((r) => setTimeout(r, 800));
      const snap2 = getTextContent(await client.callTool('take_snapshot', { pageId }));
      const sendUid = findUid(snap2, [
        /uid=([^\s]+)\s+button\s+"Send prompt"/i,
        /uid=([^\s]+)\s+button\s+"Send"/i,
      ]);
      if (!sendUid) throw new Error('Could not locate Send button UID.');
      await client.callTool('click', { pageId, uid: sendUid });
      logAudit({ step: 'send_message', status: 'OK' });

      state.submitted[dupKey] = new Date().toISOString();
      saveState(state);

      // Poll until new response text appears AND streaming stops
      let finalResponse = null;
      let prevLen = -1;
      let stableTicks = 0;
      for (let t = 0; t < 120; t++) {
        await new Promise((r) => setTimeout(r, 3000));
        const pollRes = await client.callTool('evaluate_script', {
          pageId,
          function: `() => {
            const streaming = !!document.querySelector('button[aria-label*="Stop"], button[data-testid="stop-button"]');
            const fullText = document.body.innerText;
            const articles = Array.from(document.querySelectorAll('article'));
            const lastArticle = articles.length ? articles[articles.length - 1].innerText : '';
            return {
              bodyLen: fullText.length,
              streaming,
              articleCount: articles.length,
              lastArticle,
              tail: fullText.slice(${Math.max(0, 0)}),
            };
          }`,
        });
        const pm = getTextContent(pollRes).match(/\{[\s\S]*\}/);
        if (!pm) continue;
        const p = JSON.parse(pm[0]);
        const grew = p.bodyLen > beforeState.bodyLen + 100 || p.articleCount > beforeState.articleCount;
        if (grew && !p.streaming) {
          if (p.bodyLen === prevLen) {
            stableTicks++;
            if (stableTicks >= 2) {
              const promptIdx = p.tail.lastIndexOf(REVIEW_PROMPT.slice(0, 60));
              finalResponse = p.lastArticle.length > 40
                ? p.lastArticle
                : (promptIdx >= 0 ? p.tail.slice(promptIdx + REVIEW_PROMPT.length) : p.tail.slice(-6000));
              break;
            }
          } else {
            stableTicks = 0;
            prevLen = p.bodyLen;
          }
        }
      }

      if (!finalResponse) {
        throw new Error('Timed out waiting for completed ChatGPT response.');
      }

      fs.mkdirSync(path.dirname(args.out), { recursive: true });
      const header =
        `# ChatGPT Independent Review\n\n` +
        `- **Conversation:** ${config.conversation_url}\n` +
        `- **Archive:** ${baseName} (sha256: \`${zipInfo.sha256}\`)\n` +
        `- **Captured At:** ${new Date().toISOString()}\n\n---\n\n`;
      fs.writeFileSync(args.out, header + finalResponse.trim() + '\n', 'utf8');
      logAudit({ step: 'save_review', status: 'OK', detail: `${args.out} (${finalResponse.length} chars)` });
    }
  } catch (err) {
    logAudit({ step: 'error', status: 'FAIL', detail: err.message });
    console.error(err);
    process.exitCode = 1;
  } finally {
    client.close();
  }
}

main();
