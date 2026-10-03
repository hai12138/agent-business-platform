// Public UI/Service transport-double regression, NOT real API/engine/SSO acceptance.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const { spawn, execFileSync } = require('node:child_process');
const { createHash, randomUUID } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const net = require('node:net');

const port = Number(process.env.S5_FIXTURE_PORT);
assert(Number.isInteger(port) && port > 1024 && port < 65536 && ![5173, 8000, 55432, 18083, 18090].includes(port), 'explicit dedicated port required');
const root = path.resolve(__dirname, '..');
const origin = 'http://127.0.0.1:' + port;
const runId = 'f1-browser-fixture-' + new Date().toISOString().replace(/[^0-9]/g, '') + '-' + randomUUID().slice(0, 8);
const evidence = path.join(root, '.local', 's5-remediation', runId);
const id = 'a1100000-0000-4000-8000-000000000001';
const other = 'a1100000-0000-4000-8000-000000000002';

async function main() {
  // Never take over an occupied port or stop an existing server.
  await new Promise((resolve, reject) => { const probe = net.createServer(); probe.once('error', reject); probe.listen({ host: '127.0.0.1', port, exclusive: true }, () => probe.close(resolve)); });
  fs.mkdirSync(evidence, { recursive: true });
  const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => !key.startsWith('VITE_')));
  const server = spawn(process.execPath, ['node_modules/vite/bin/vite.js', '--config', 'tests/s5-remediation-vite.config.ts', '--host', '127.0.0.1', '--port', String(port), '--strictPort'], { cwd: path.join(root, 'apps', 'web'), env: { ...env, VITE_DATA_MODE: 'mock' }, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] });
  let serverLog = '';
  server.stdout.on('data', chunk => { serverLog += chunk; }); server.stderr.on('data', chunk => { serverLog += chunk; });
  let browser;
  const git = args => execFileSync('git', args, { cwd: root, encoding: 'utf8' }).trim();
  const sourcePaths = git(['ls-files', '--cached', '--others', '--exclude-standard', 'apps/web', 'tools/frontend-s5-remediation-fixture-browser.cjs', 'pnpm-lock.yaml']).split(/\r?\n/).filter(Boolean);
  const sourceHashes = Object.fromEntries(sourcePaths.map(file => [file, createHash('sha256').update(fs.readFileSync(path.join(root, file))).digest('hex')]));
  const result = { runId, boundary: 'PUBLIC_UI_SERVICE_TRANSPORT_DOUBLE_ONLY', head: git(['rev-parse', 'HEAD']), dirtyPaths: git(['status', '--short']), sourceHashes, node: process.version, platform: process.platform, architecture: process.arch, formalApi: 'NOT_USED', gateway: 'NOT_USED', oidc: 'NOT_USED', serverPid: server.pid, port, checks: [] };
  try {
    let ready = false;
    for (let attempt = 0; attempt < 40; attempt++) { try { ready = (await fetch(origin + '/tests/s5-remediation-fixture.html')).ok; } catch { /* own startup only */ } if (ready) break; if (server.exitCode !== null) throw new Error('fixture server exited'); await new Promise(resolve => setTimeout(resolve, 250)); }
    assert(ready, 'owned fixture server not ready');
    browser = await chromium.launch({ channel: 'msedge', headless: true });
    const context = await browser.newContext({ viewport: { width: 1448, height: 1086 }, reducedMotion: 'reduce' });
    await context.route('**/*', route => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
    const page = await context.newPage(); page.setDefaultTimeout(15000);
    const errors = []; page.on('pageerror', error => errors.push(error.message));
    await page.goto(origin + '/tests/s5-remediation-fixture.html?conversation=' + id + '&lost=1');
    await page.getByRole('heading', { name: '隔离会话 A', exact: true }).first().waitFor();
    await page.getByRole('textbox', { name: '消息', exact: true }).fill('测试准备');
    await page.getByRole('button', { name: '发送', exact: true }).click();
    await page.getByRole('heading', { name: '发起前核对', exact: true }).waitFor();
    const summary = page.locator('.user-summary');
    await summary.locator('input').first().fill('准备的A');
    await page.getByRole('button', { name: '生成动作确认', exact: true }).click();
    await page.getByRole('button', { name: '修改申请信息', exact: true }).waitFor();
    assert.equal(await summary.locator('input').first().inputValue(), '准备的A');
    assert.equal(await summary.locator('input').first().getAttribute('readonly'), '');
    await page.screenshot({ path: path.join(evidence, 'prepared-A-readonly.png'), fullPage: true });
    await page.getByRole('button', { name: '修改申请信息', exact: true }).click();
    await summary.locator('input').first().fill('修改的B');
    await page.getByRole('button', { name: '生成动作确认', exact: true }).click();
    await page.getByRole('button', { name: '修改申请信息', exact: true }).waitFor();
    assert.equal(await summary.locator('input').first().inputValue(), '修改的B');
    await page.getByRole('button', { name: '确认执行', exact: true }).click();
    await page.getByText(/服务端提交后响应丢失/).waitFor();
    assert.equal(await page.getByRole('button', { name: '修改申请信息', exact: true }).isDisabled(), true);
    await page.getByRole('button', { name: '确认执行', exact: true }).click();
    await page.getByText('当前回执已成功', { exact: true }).waitFor();
    const calls = await page.evaluate(() => window.s5FixtureCalls);
    const confirms = calls.filter(row => row.path.endsWith('/confirm'));
    assert.equal(confirms.length, 2); assert.deepEqual(confirms[0].body, confirms[1].body);
    const offers = calls.filter(row => row.path.endsWith('/action-offers'));
    assert.equal(offers[0].body.fields['a1100000-0000-4000-8000-000000000003'], '准备的A');
    assert.equal(offers[1].body.fields['a1100000-0000-4000-8000-000000000003'], '修改的B');
    assert.equal(Object.hasOwn(offers[1].body.fields, other), false);
    result.checks.push('A lock / explicit edit to new B offer / readonly exclusion / lost response same key');
    await page.goto(origin + '/tests/s5-remediation-fixture.html?conversation=' + id + '&delay=1');
    await page.getByRole('textbox', { name: '消息', exact: true }).fill('迟到准备'); await page.getByRole('button', { name: '发送', exact: true }).click();
    await page.getByRole('heading', { name: '发起前核对', exact: true }).waitFor(); await page.locator('.user-summary input').first().fill('旧会话输入');
    await page.getByRole('button', { name: '生成动作确认', exact: true }).click();
    await page.evaluate(next => { history.pushState({}, '', '/tests/s5-remediation-fixture.html?conversation=' + next); window.dispatchEvent(new PopStateEvent('popstate')); }, other);
    await page.getByRole('heading', { name: '隔离会话 B', exact: true }).first().waitFor();
    await page.waitForTimeout(2200);
    assert.equal(await page.locator('.user-summary').count(), 0);
    assert.equal(await page.getByRole('button', { name: '确认执行', exact: true }).isDisabled(), true);
    result.checks.push('A late prepare cannot populate B or enable confirmation');
    assert.deepEqual(errors, []);
    result.status = 'PASS'; fs.writeFileSync(path.join(evidence, 'result.json'), JSON.stringify(result, null, 2));
    console.log(JSON.stringify({ runId, evidence, status: result.status, checks: result.checks }));
  } catch (error) { result.status = 'FAIL'; result.error = String(error); fs.writeFileSync(path.join(evidence, 'result.json'), JSON.stringify(result, null, 2)); throw error; }
  finally { if (browser) await browser.close(); server.kill(); fs.writeFileSync(path.join(evidence, 'server.log'), serverLog); }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
