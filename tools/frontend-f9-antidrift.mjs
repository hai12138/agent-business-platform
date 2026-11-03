/**
 * Zero-install F9 browser-visible guard. Node 24 (repository engine) strips the
 * public TypeScript contract; no Playwright, browser download or dev-only hook.
 * Official protocol: https://github.com/ChromeDevTools/devtools-protocol
 * Headless: https://developer.chrome.com/docs/automation-and-testing/debug-headless
 * Isolated profile: https://developer.chrome.com/blog/remote-debugging-port
 *
 * node tools/frontend-f9-antidrift.mjs --base-url http://127.0.0.1:4173
 * node tools/frontend-f9-antidrift.mjs --self-test
 * Missing browser / page / protocol support is FAIL, never SKIP.
 */
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { mkdir, mkdtemp, realpath, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { setTimeout as pause } from 'node:timers/promises';
import { auditProductObservation, productPrimaryNavigation } from '../apps/web/src/ui/product-policy.ts';

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const timeoutMs = 15000;
const options = { baseUrl: 'http://127.0.0.1:4173', browser: '', selfTest: false };
const report = { task: 'F9 browser-visible anti-drift', status: 'FAIL', mode: 'product', node: process.version, checks: [], errors: [], observations: [] };
let artifactDir;

function readOptions() {
  const argv = process.argv.slice(2);
  for (let index = 0; index < argv.length; index++) {
    const option = argv[index];
    if (option === '--self-test') options.selfTest = true;
    else if (option === '--base-url' && argv[index + 1]) options.baseUrl = argv[++index];
    else if (option === '--browser' && argv[index + 1]) options.browser = argv[++index];
    else throw new Error('Unknown or incomplete argument: ' + option);
  }
  const url = new URL(options.baseUrl);
  assert(['127.0.0.1', 'localhost', '[::1]'].includes(url.hostname) && ['http:', 'https:'].includes(url.protocol), 'Only the local synthetic preview may be tested.');
  assert(!url.username && !url.password && !url.search && !url.hash && url.pathname === '/', 'Base URL must be a credential-free localhost origin.');
  options.baseUrl = url.origin;
  report.mode = options.selfTest ? 'guard-self-test (not product acceptance)' : 'product';
  report.baseUrl = options.baseUrl;
}

function browserExecutable() {
  const candidates = options.browser ? [path.resolve(options.browser)] : process.platform === 'win32' ? [
    'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
    'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  ] : process.platform === 'darwin' ? [
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
  ] : ['/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium', '/usr/bin/chromium-browser', '/usr/bin/microsoft-edge'];
  const found = candidates.find(candidate => existsSync(candidate));
  if (!found) throw new Error('BROWSER_MISSING: install/provision an approved Chrome or Edge separately, or pass --browser. This guard never downloads a browser.');
  return found;
}

async function until(check, description, ms = timeoutMs) {
  const deadline = Date.now() + ms;
  let lastError;
  do {
    try { const value = await check(); if (value) return value; } catch (error) { lastError = error.message; }
    await pause(100);
  } while (Date.now() < deadline);
  throw new Error('TIMEOUT: ' + description + (lastError ? ' (' + lastError + ')' : ''));
}

class Cdp {
  constructor(socket) {
    this.socket = socket;
    this.nextId = 0;
    this.pending = new Map();
    this.pageErrors = [];
    socket.addEventListener('message', event => {
      const message = JSON.parse(String(event.data));
      if (message.id) {
        const pending = this.pending.get(message.id);
        if (!pending) return;
        clearTimeout(pending.timer);
        this.pending.delete(message.id);
        if (message.error) pending.reject(new Error(message.error.message));
        else pending.resolve(message.result);
      } else if (message.method === 'Runtime.exceptionThrown') {
        this.pageErrors.push(message.params.exceptionDetails.exception?.description ?? message.params.exceptionDetails.text);
      }
    });
    socket.addEventListener('close', () => {
      for (const pending of this.pending.values()) { clearTimeout(pending.timer); pending.reject(new Error('CDP socket closed')); }
      this.pending.clear();
    });
  }
  static async connect(url) {
    assert.equal(typeof WebSocket, 'function', 'Node built-in WebSocket is required; use the pinned Node 24 runtime.');
    const socket = new WebSocket(url);
    await new Promise((resolve, reject) => {
      const timer = setTimeout(() => { socket.close(); reject(new Error('CDP connection timed out')); }, timeoutMs);
      socket.addEventListener('open', () => { clearTimeout(timer); resolve(); }, { once: true });
      socket.addEventListener('error', () => { clearTimeout(timer); reject(new Error('CDP connection failed')); }, { once: true });
    });
    return new Cdp(socket);
  }
  call(method, params = {}, sessionId) {
    const id = ++this.nextId;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => { this.pending.delete(id); reject(new Error('CDP timeout: ' + method)); }, timeoutMs);
      this.pending.set(id, { resolve, reject, timer });
      this.socket.send(JSON.stringify({ id, method, params, ...(sessionId ? { sessionId } : {}) }));
    });
  }
  close() { this.socket.close(); }
}

// This function only reads DOM and accessibility labels, not React state, storage,
// source files or private application objects. Both dev and production builds work.
function readVisiblePage() {
  const visible = element => element.getClientRects().length > 0 && getComputedStyle(element).visibility !== 'hidden' && !element.closest('[hidden],[aria-hidden="true"]');
  const name = element => (element.getAttribute('aria-label') || [...(element.labels ?? [])].map(label => label.innerText).join(' ') || element.innerText || element.getAttribute('placeholder') || '').trim().replace(/\s+/g, ' ');
  const heading = [...document.querySelectorAll('main h1,main h2,h1,.empty h2')].find(visible);
  return {
    path: location.pathname, heading: heading?.innerText.trim() ?? '', text: document.body.innerText,
    controls: [...document.querySelectorAll('button,a,[role="button"],input,textarea,select,[contenteditable="true"]')].filter(visible).map(element => ({
      role: element.getAttribute('role') || (element.tagName === 'A' ? 'link' : ['INPUT', 'TEXTAREA'].includes(element.tagName) ? 'textbox' : element.tagName.toLowerCase()),
      name: name(element), disabled: element.disabled === true || element.getAttribute('aria-disabled') === 'true',
      editable: ['INPUT', 'TEXTAREA', 'SELECT'].includes(element.tagName) && !element.readOnly && !element.disabled || element.isContentEditable,
    })),
    // Secondary resource links are not additional top-level destinations.
    navigation: [...document.querySelectorAll('nav[aria-label="主导航"] a.nav-item')].filter(visible).map(element => ({ name: name(element), path: new URL(element.href).pathname })),
  };
}

class BrowserPage {
  constructor(cdp, session) { this.cdp = cdp; this.session = session; }
  call(method, params) { return this.cdp.call(method, params, this.session); }
  async evaluate(expression) {
    const result = await this.call('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (result.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description ?? result.exceptionDetails.text);
    return result.result.value;
  }
  async observe() { return this.evaluate('(' + readVisiblePage.toString() + ')()'); }
  async goto(route, expectedHeading) {
    const result = await this.call('Page.navigate', { url: options.baseUrl + route });
    assert(!result.errorText, result.errorText);
    await until(async () => {
      const view = await this.observe();
      return view.path === route.split('?')[0] && view.heading && (!expectedHeading || view.heading === expectedHeading) && view;
    }, 'visible page ' + route);
    return this.observe();
  }
  async click(name, role = 'button') {
    const point = await this.evaluate(`(() => {
      const selectors = ${JSON.stringify(role)} === 'link' ? 'a' : 'button,[role="button"]';
      const matches = [...document.querySelectorAll(selectors)].filter(element =>
        element.getClientRects().length && getComputedStyle(element).visibility !== 'hidden' &&
        (element.getAttribute('aria-label') || element.innerText).trim().replace(/\\s+/g,' ') === ${JSON.stringify(name)});
      if (matches.length !== 1) throw new Error('Expected one visible action: ' + ${JSON.stringify(name)} + '; found ' + matches.length);
      const element = matches[0];
      if (element.disabled || element.getAttribute('aria-disabled') === 'true') throw new Error('Action is disabled');
      element.scrollIntoView({block:'center'});const rect=element.getBoundingClientRect();
      const x=rect.x+rect.width/2,y=rect.y+rect.height/2,hit=document.elementFromPoint(x,y);
      if (!hit || !element.contains(hit)) throw new Error('Action is occluded');
      return {x,y};
    })()`);
    await this.call('Input.dispatchMouseEvent', { type: 'mousePressed', button: 'left', clickCount: 1, ...point });
    await this.call('Input.dispatchMouseEvent', { type: 'mouseReleased', button: 'left', clickCount: 1, ...point });
  }
  async snapshot(name) {
    const image = await this.call('Page.captureScreenshot', { format: 'png' });
    await writeFile(path.join(artifactDir, name + '.png'), Buffer.from(image.data, 'base64'));
  }
}

async function startBrowser() {
  const executable = browserExecutable();
  const profile = await mkdtemp(path.join(tmpdir(), 'abp-f9-cdp-'));
  report.browser = executable;
  const child = spawn(executable, ['--headless', '--remote-debugging-port=0', '--remote-debugging-address=127.0.0.1', '--user-data-dir=' + profile, '--no-first-run', '--no-default-browser-check', '--disable-background-networking', '--disable-sync', '--window-size=1586,992', 'about:blank'], { windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] });
  let output = '', spawnError;
  child.on('error', error => { spawnError = error; });
  for (const stream of [child.stdout, child.stderr]) stream.on('data', data => { output = (output + String(data)).slice(-16000); });
  let cdp;
  const stop = async () => {
    if (cdp) {
      try { await cdp.call('Browser.close'); } catch { /* Browser may close before its reply. */ }
      cdp.close();
    }
    if (child.exitCode === null) child.kill();
    await until(() => child.exitCode !== null || child.signalCode !== null, 'owned browser exit', 5000).catch(error => report.errors.push(error.message));
    // Delete only the unique profile created above, never a user's browser profile.
    const parent = await realpath(tmpdir());
    const resolved = await realpath(profile).catch(() => '');
    assert(resolved && path.dirname(resolved).toLowerCase() === parent.toLowerCase() && path.basename(resolved).startsWith('abp-f9-cdp-'), 'Unexpected temporary profile target; refusing cleanup.');
    await rm(resolved, { recursive: true, force: true, maxRetries: 4, retryDelay: 250 });
  };
  try {
    const endpoint = await until(() => {
      if (spawnError) throw spawnError;
      return output.match(/DevTools listening on (ws:\/\/127\.0\.0\.1:\d+\/devtools\/browser\/[\w-]+)/)?.[1];
    }, 'local CDP endpoint');
    cdp = await Cdp.connect(endpoint);
    const version = await cdp.call('Browser.getVersion');
    report.browserVersion = version.product;
    const { targetId } = await cdp.call('Target.createTarget', { url: 'about:blank' });
    const { sessionId } = await cdp.call('Target.attachToTarget', { targetId, flatten: true });
    const page = new BrowserPage(cdp, sessionId);
    await page.call('Runtime.enable');
    await page.call('Page.enable');
    await page.call('Emulation.setDeviceMetricsOverride', { width: 1586, height: 992, deviceScaleFactor: 1, mobile: false });
    await page.call('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
    return { page, cdp, stop };
  } catch (error) { await stop(); throw error; }
}

async function check(name, action, page) {
  try { await action(); report.checks.push({ name, status: 'PASS' }); console.log('PASS ' + name); }
  catch (error) {
    report.checks.push({ name, status: 'FAIL', error: error.message });
    console.error('FAIL ' + name + ': ' + error.message);
    if (page) await page.snapshot('failure-' + report.checks.length).catch(() => {});
  }
}

function verify(view, { shell = true } = {}) {
  const failures = auditProductObservation(view);
  if (shell) assert.equal(view.navigation.length, 8, 'Primary navigation must be visibly rendered, not an empty/loading shell.');
  assert.deepEqual(failures, [], 'Frozen product policy violations: ' + JSON.stringify(failures));
  report.observations.push(view);
}

async function selfTest(page) {
  // Deliberately invalid synthetic HTML, not a DOM mutation in the application.
  await page.call('Page.navigate', { url: 'data:text/html;charset=utf-8,' + encodeURIComponent('<h1>Guard negative fixture</h1><button>新增知识需求</button><button>从业务模板创建</button><p>完成度 82%</p><button>编辑 Workflow</button><button>部署到测试环境</button><button>编辑业务能力权限</button><p>部署结果待核对</p><button onclick="this.textContent=\'Clicked\'">Probe click</button>') });
  await until(async () => (await page.observe()).heading === 'Guard negative fixture', 'negative fixture');
  const observation = await page.observe();
  const rules = auditProductObservation({ ...observation, path: '/resources/requirements' }).map(item => item.rule);
  assert(rules.includes('UI-01') && rules.includes('UI-02'), 'Visible invalid CTA must be rejected.');
  assert(auditProductObservation({ ...observation, path: '/dashboard' }).some(item => item.rule === 'UI-03'));
  assert(auditProductObservation({ ...observation, path: '/agents/agent1/builder' }).some(item => item.rule === 'UI-07'));
  assert(auditProductObservation({ ...observation, path: '/releases' }).some(item => item.rule === 'K03-CONTEXT'));
  assert(auditProductObservation({ ...observation, path: '/businesses/synthetic/designer' }).some(item => item.rule === 'K03-UNKNOWN'));
  assert(auditProductObservation({ ...observation, path: '/security/platform-roles' }).some(item => item.rule === 'K03-CONTEXT'));
  await page.click('Probe click');
  assert((await page.observe()).controls.some(control => control.name === 'Clicked'), 'Native CDP click must change visible state.');
  await page.snapshot('negative-fixture-rejected');
  report.checks.push({ name: 'Real browser rejects visible negative fixtures and dispatches a native click', status: 'PASS' });
}

async function productChecks(page) {
  const routes = ['/dashboard', '/businesses', '/businesses/biz1', '/businesses/biz1/designer', '/agents', '/agents/agent1/builder', '/agents/agent1-draft/builder', '/agents/agent1/knowledge', '/resources/knowledge', '/resources/requirements', '/resources/requirements/requirement1', '/resources/capabilities', '/testing', '/releases', '/security/users', '/security/organizations', '/security/platform-roles', '/security/business-roles', '/settings/models'];
  for (const route of routes) await check('rendered policy ' + route, async () => {
    const view = await page.goto(route);
    assert(!/页面不存在|加载失败/.test(view.heading), 'Formal route must render its actual product page.');
    verify(view);
    await page.snapshot('route-' + report.checks.length);
  }, page);
  await check('Business primary CTA opens modeling', async () => {
    const before = await page.goto('/businesses');
    const control = before.controls.find(item => item.name === '创建业务');
    assert(control, 'Formal Business create action is missing.');
    await page.click(control.name, control.role);
    const after = await until(async () => { const view = await page.observe(); return view.path === '/businesses/new' && view.heading === '创建业务' && view.text.includes('业务分析助手') && view.text.includes('业务蓝图预览') && view; }, 'Business modeling flow');
    verify(after);
    await page.snapshot('business-create-modeling');
  }, page);
  await check('Agent capability provenance opens readonly contract', async () => {
    await page.goto('/agents/agent1/builder');
    const view = await page.observe();
    assert(view.text.includes('已发布业务能力') && view.text.includes('业务'), 'Capability provenance must be visible.');
    const label = view.controls.find(control => control.role === 'button' && control.name === '提交采购申请')?.name;
    assert(label, 'Readonly Capability contract action is missing.');
    await page.click(label);
    await until(async () => (await page.observe()).text.includes('已发布业务能力（只读）'), 'readonly Capability dialog');
    verify(await page.observe());
    await page.snapshot('agent-readonly-contract');
  }, page);
  for (const route of ['/business-templates', '/releases/not-a-page', '/businesses/biz1/not-a-tab', '/agents/agent1/not-a-tab', '/resources/users/u1', '/settings/models/id/extra']) await check('unknown route rejected ' + route, async () => {
    const view = await page.goto(route, '页面不存在');
    assert.equal(view.heading, '页面不存在');
    verify(view);
  }, page);
  await check('workspace menu has only formal destinations', async () => {
    await page.goto('/dashboard');
    const workspace = (await page.observe()).controls.find(control => control.role === 'button' && /^工作空间/.test(control.name));
    assert(workspace, 'Workspace menu action is missing.');
    await page.click(workspace.name);
    const view = await page.observe();
    assert(!view.controls.some(control => /设计系统|交互预览场景|模板市场/.test(control.name)));
    assert(view.controls.some(control => control.name === '智能体门户'));
    assert(view.controls.some(control => control.name === '全局我的工作'));
    verify(view);
  }, page);
  await check('eight primary menus navigate through visible links', async () => {
    for (const item of productPrimaryNavigation) {
      await page.goto('/dashboard');
      await page.click(item.name, 'link');
      const view = await until(async () => { const current = await page.observe(); return current.path === item.path && current.heading && current; }, 'menu destination ' + item.path);
      verify(view);
    }
  }, page);
}

async function main() {
  artifactDir = path.join(root, '.local', 'frontend-f9-antidrift', new Date().toISOString().replace(/[:.]/g, '-') + '-' + process.pid);
  await mkdir(artifactDir, { recursive: true });
  let browser;
  try {
    readOptions();
    if (!options.selfTest) {
      const response = await fetch(options.baseUrl, { signal: AbortSignal.timeout(timeoutMs), redirect: 'error' });
      assert(response.ok, 'Preview HTTP status: ' + response.status);
    }
    browser = await startBrowser();
    if (options.selfTest) await selfTest(browser.page);
    else await productChecks(browser.page);
    if (browser.cdp.pageErrors.length) report.errors.push(...browser.cdp.pageErrors);
  } catch (error) { report.errors.push(error.message); }
  finally {
    if (browser) await browser.stop().catch(error => report.errors.push('Browser cleanup: ' + error.message));
    report.status = report.errors.length || report.checks.some(item => item.status === 'FAIL') || !report.checks.length ? 'FAIL' : 'PASS';
    await writeFile(path.join(artifactDir, 'report.json'), JSON.stringify(report, null, 2) + '\n');
    console.log(JSON.stringify({ status: report.status, mode: report.mode, passed: report.checks.filter(item => item.status === 'PASS').length, failed: report.checks.filter(item => item.status === 'FAIL').length, errors: report.errors, report: path.join(artifactDir, 'report.json') }));
    process.exitCode = report.status === 'PASS' ? 0 : 1;
  }
}
await main();
