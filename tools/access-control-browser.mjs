/** Real browser -> API -> PostgreSQL acceptance; only the external IdP is synthetic.
 * Run from the repository root with S1_TEST_DATABASE_URL and PLAYWRIGHT_MODULE.
 * Explicit --initialize-disposable-db acknowledges the dedicated S1 fixture reset.
 * No browser storage, React state, or query-cache injection is used.
 */
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const port = Number(process.env.ACCESS_BROWSER_PORT ?? '18080');
const origin = `http://127.0.0.1:${port}`;
const startedAt = new Date().toISOString();
const folder = path.join(root, '.local', 'access-control-browser', startedAt.replaceAll(/[:.]/g, '-'));
const frontend = path.join(folder, 'frontend');
const checks = [];
const contexts = [];
const pageErrors = [];
const httpFailures = [];
// Do not inherit any real API/IdP or feature mode configuration into this fixture.
const fixtureEnvironment = Object.fromEntries(Object.entries(process.env)
  .filter(([key]) => !/^(PLATFORM_|KEYCLOAK_|VITE_|PG)/i.test(key)));
let server;
let browser;

function record(name) { checks.push(name); console.log(`PASS ${name}`); }
function requireDisposableTarget() {
  assert(process.argv.includes('--initialize-disposable-db'), 'Explicit disposable reset required');
  const dsn = new URL(process.env.S1_TEST_DATABASE_URL ?? 'missing:');
  assert.deepEqual([dsn.protocol, dsn.hostname, dsn.port, dsn.pathname, dsn.username, dsn.search, dsn.hash],
    ['postgresql:', '127.0.0.1', '55432', '/s1_identity_test', 's1_identity_test', '', ''],
    'Refusing any database except the dedicated disposable S1 fixture');
  assert(Number.isInteger(port) && port >= 1024 && port <= 65535, 'Loopback port required');
}

async function run(command, args, options) {
  const child = spawn(command, args, { windowsHide: true, stdio: 'inherit', ...options });
  await new Promise((resolve, reject) => {
    child.once('error', reject);
    child.once('exit', code => code === 0 ? resolve() : reject(new Error(`Build exited ${code}`)));
  });
}

async function ready() {
  for (let attempt = 0; attempt < 120; attempt++) {
    if (server.exitCode !== null) throw new Error('Disposable browser server exited before ready');
    try {
      const response = await fetch(origin + '/__access_harness/status', { signal: AbortSignal.timeout(1000) });
      if (response.ok) return await response.json();
    } catch { /* Startup polling only; no claim of success until the public ready response. */ }
    await delay(250);
  }
  throw new Error('Disposable browser server did not become ready');
}

async function login(subject) {
  const context = await browser.newContext({ viewport: { width: 1448, height: 1086 }, reducedMotion: 'reduce' });
  contexts.push(context);
  const page = await context.newPage();
  const observed = { bearer: '', decisionResponses: [] };
  page.on('pageerror', error => pageErrors.push(error.message));
  // Observe the public HTTP transport, never internal token storage or component state.
  page.on('request', request => {
    if (request.url().startsWith(origin + '/v1/')) {
      const authorization = request.headers().authorization;
      if (authorization?.startsWith('Bearer ')) observed.bearer = authorization;
    }
  });
  page.on('response', response => {
    if (response.status() >= 400) httpFailures.push({
      path: new URL(response.url()).pathname, status: response.status(),
    });
    if (response.url() === origin + '/v1/access/decisions' && response.ok()) {
      void response.json().then(row => observed.decisionResponses.push(row)).catch(() => {
        // A browser shutdown may cancel an in-flight observation. The actual
        // command assertion still requires a completed public DENY response.
      });
    }
  });
  await page.goto(origin + '/login?returnTo=%2Fsecurity%2Fplatform-roles');
  await page.getByRole('button', { name: '使用企业单点登录', exact: true }).click();
  await page.getByRole('heading', { name: 'Synthetic enterprise SSO', exact: true }).waitFor();
  const authorization = new URL(page.url());
  assert.equal(authorization.searchParams.get('code_challenge_method'), 'S256');
  assert.equal(authorization.searchParams.get('response_type'), 'code');
  assert.equal(authorization.searchParams.get('redirect_uri'), origin + '/login');
  await page.getByRole('button', { name: `Continue as synthetic ${subject}`, exact: true }).click();
  if (subject === 'machine') {
    await page.getByText('企业认证校验失败，请重新登录或联系管理员。', { exact: true }).waitFor();
  } else {
    await page.getByRole('heading', { name: '平台角色与菜单权限', exact: true }).waitFor();
    await page.getByRole('button', { name: /Browser read-only catalog/ }).waitFor();
  }
  assert(observed.bearer, 'Browser must make a real authenticated HTTP request');
  assert(!new URL(page.url()).searchParams.has('code'), 'Callback authorization code must be removed');
  return { page, observed };
}

async function api(actor, route, method = 'GET', body) {
  const response = await fetch(origin + route, {
    method, redirect: 'error', signal: AbortSignal.timeout(15000),
    headers: { Authorization: actor.observed.bearer, 'Content-Type': 'application/json' },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
  return { status: response.status, body: await response.json() };
}

async function openCreate(actor, name, code) {
  const button = actor.page.getByRole('button', { name: '新建平台角色', exact: true });
  await button.click();
  const dialog = actor.page.getByRole('dialog', { name: '新建平台角色', exact: true });
  await dialog.getByLabel(/^角色名称/).fill(name);
  await dialog.getByLabel(/^稳定角色编码/).fill(code);
  await dialog.getByLabel('职责说明', { exact: true }).fill('Synthetic browser acceptance only');
  return dialog;
}

async function main() {
  requireDisposableTarget();
  const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
  // Refuse an occupied origin before any fixture reset; never interact with a pre-existing service.
  const net = await import('node:net');
  const probe = net.createServer();
  await new Promise((resolve, reject) => { probe.once('error', reject); probe.listen(port, '127.0.0.1', resolve); });
  await new Promise((resolve, reject) => probe.close(error => error ? reject(error) : resolve()));
  fs.mkdirSync(folder, { recursive: true });
  const vite = path.join(path.dirname(require.resolve('vite/package.json', {
    paths: [path.join(root, 'apps', 'web')],
  })), 'bin', 'vite.js');
  await run(process.execPath, [vite, 'build', '--outDir', frontend], {
    cwd: path.join(root, 'apps', 'web'),
    env: { ...fixtureEnvironment, VITE_DATA_MODE: 'hybrid', VITE_MODE_PLATFORM_ROLES: 'api',
      VITE_MODE_BUSINESS_ROLES: 'api', VITE_API_BASE_URL: '',
      VITE_OIDC_ISSUER: origin + '/synthetic-oidc', VITE_OIDC_CLIENT_ID: 'access-browser-public',
      VITE_OIDC_ALLOW_LOOPBACK: 'true' },
  });
  const python = path.join(root, 'apps', 'api', '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
  server = spawn(python, ['tests/access_browser_server.py', '--initialize-disposable-db',
    '--frontend-dir', frontend, '--port', String(port)], {
    cwd: path.join(root, 'apps', 'api'),
    env: { ...fixtureEnvironment, PYTHONPATH: path.join(root, 'apps', 'api') }, windowsHide: true,
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  // Access logs are disabled by the server: callback codes and bearer values never enter artifacts.
  server.stdout.on('data', chunk => process.stdout.write(chunk));
  server.stderr.on('data', chunk => process.stderr.write(chunk));
  const fixture = await ready();
  browser = await chromium.launch({ channel: 'msedge', headless: true });

  const admin = await login('admin');
  const adminSession = await api(admin, '/v1/access/session');
  assert.equal(adminSession.status, 200);
  assert.equal(adminSession.body.subject_id, fixture.subjects.admin);
  assert.equal(adminSession.body.subject_type, 'human');
  record('Enterprise SSO uses PKCE and resolves the stable Human platform ID');
  const before = await api(admin, '/v1/platform-roles');
  assert.equal(before.status, 200);
  assert(before.body.some(role => role.id === fixture.creator_role_id));
  assert(before.body.every(role => role.role_kind === 'platform'));
  await admin.page.screenshot({ path: path.join(folder, '01-admin-real-catalog.png'), fullPage: true });
  record('Real role catalog renders PostgreSQL records');

  const createdName = 'Browser UI created role';
  const dialog = await openCreate(admin, createdName, 'browser_ui_created');
  await dialog.getByRole('button', { name: '创建角色', exact: true }).click();
  await dialog.waitFor({ state: 'hidden' });
  await admin.page.getByRole('button', { name: new RegExp(createdName) }).waitFor();
  const after = await api(admin, '/v1/platform-roles');
  assert.equal(after.status, 200);
  assert.equal(after.body.filter(role => role.code === 'browser_ui_created').length, 1);
  assert.equal(after.body.length, before.body.length + 1);
  await admin.page.screenshot({ path: path.join(folder, '02-admin-created.png'), fullPage: true });
  record('Allowed visible create persists through the real API');

  const unauthorized = await login('unauthorized');
  assert.equal(await unauthorized.page.getByRole('button', { name: '新建平台角色', exact: true }).isDisabled(), true);
  const bypass = await api(unauthorized, '/v1/platform-roles', 'POST', { name: 'Blocked bypass', code: 'browser_blocked' });
  assert.equal(bypass.status, 403);
  assert.equal(bypass.body.decision, 'deny');
  assert.equal(bypass.body.subject_id, fixture.subjects.unauthorized);
  await unauthorized.page.screenshot({ path: path.join(folder, '03-read-only-denied.png'), fullPage: true });
  record('Read-only UI disables create and direct API bypass is DENY');

  const reader = await login('reader');
  const stale = await openCreate(reader, 'Must not persist after revoke', 'browser_after_revoke');
  const revoked = await api(admin,
    `/v1/platform-roles/${fixture.creator_role_id}/assignments/${fixture.creator_assignment_id}`, 'DELETE');
  assert.equal(revoked.status, 200);
  assert.equal(revoked.body.status, 'disabled');
  // A fresh command check must reject even while an already open form still looks enabled.
  await stale.getByRole('button', { name: '创建角色', exact: true }).click();
  await stale.getByText(/当前主体无权执行此操作/).waitFor();
  assert(reader.observed.decisionResponses.some(row => row.action === 'create'
    && row.resource_type === 'platform_role' && row.decision === 'deny'));
  const repeat = await api(reader, '/v1/platform-roles', 'POST', { name: 'Still blocked', code: 'browser_after_revoke' });
  assert.equal(repeat.status, 403);
  const retained = await api(admin, '/v1/platform-roles');
  assert.equal(retained.body.length, after.body.length);
  assert(!retained.body.some(role => ['browser_blocked', 'browser_after_revoke'].includes(role.code)));
  await reader.page.screenshot({ path: path.join(folder, '04-revoked-next-click.png'), fullPage: true });
  record('Backend revocation takes effect on the next visible command without reload');

  const machine = await login('machine');
  const machineSession = await api(machine, '/v1/access/session');
  assert.equal(machineSession.status, 200);
  assert.equal(machineSession.body.subject_type, 'service');
  assert.equal(machineSession.body.subject_id, fixture.subjects.machine);
  assert.equal((await api(machine, '/v1/platform-roles')).status, 403);
  await machine.page.screenshot({ path: path.join(folder, '05-machine-not-human.png'), fullPage: true });
  record('Service Identity cannot enter the Human UI or gain platform management');

  const protocol = await (await fetch(origin + '/__access_harness/status')).json();
  assert.equal(protocol.protocol_counts.authorization, 4);
  assert.equal(protocol.protocol_counts.pkce_exchange, 4);
  assert(protocol.protocol_counts.introspection >= 4);
  assert.deepEqual(pageErrors, []);
  record('Every login exchanges a one-use PKCE code and real introspection verifies API requests');
  fs.writeFileSync(path.join(folder, 'report.json'), JSON.stringify({ status: 'PASS', startedAt,
    checks, protocol: protocol.protocol_counts, limitations: [
      'External IdP is synthetic; no real Keycloak browser session is claimed.',
      'This validates API-backed security pages, not the unrelated Mock product catalog.',
    ] }, null, 2));
  console.log(`Evidence: ${folder}`);
}

try {
  await main();
} catch (error) {
  console.error(error instanceof Error ? error.message : 'Browser acceptance failed');
  const visiblePages = [];
  for (const [index, context] of contexts.entries()) {
    for (const page of context.pages()) {
      await page.screenshot({ path: path.join(folder, `failure-${index}.png`), fullPage: true });
      visiblePages.push({ path: new URL(page.url()).pathname,
        text: (await page.locator('body').innerText()).slice(0, 5000) });
    }
  }
  console.error(JSON.stringify({ httpFailures, pageErrors, visiblePages }));
  if (fs.existsSync(folder)) fs.writeFileSync(path.join(folder, 'report.json'),
    JSON.stringify({ status: 'FAIL', startedAt, checks, httpFailures, pageErrors, visiblePages,
      error: error instanceof Error ? error.message : 'Browser acceptance failed' }, null, 2));
  process.exitCode = 1;
} finally {
  for (const context of contexts) await context.close();
  if (browser) await browser.close();
  if (server && server.exitCode === null) {
    server.kill();
    await new Promise(resolve => server.once('exit', resolve));
  }
}
