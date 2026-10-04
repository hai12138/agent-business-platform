// CP3 public UI/Service transport-double checks, NOT real API/SSO/engine/model evidence.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const { spawn, execFileSync } = require('node:child_process');
const { createHash, randomUUID } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const net = require('node:net');

const port = Number(process.env.S5_CP3_BROWSER_PORT);
assert(Number.isInteger(port) && port > 1024 && port < 65536 && ![5173, 8000, 55432, 18083, 18090].includes(port), 'explicit dedicated port required');
const root = path.resolve(__dirname, '..');
const origin = 'http://127.0.0.1:' + port;
const runId = 'browser-' + new Date().toISOString().replace(/[^0-9]/g, '') + '-' + randomUUID().slice(0, 8);
const evidence = path.join(root, '.local', 's5-cp3-20261004', runId);
const id = number => 'a1100000-0000-4000-8000-' + String(number).padStart(12, '0');
const agentPath = '/agents/' + id(1) + '/my-work';

async function main() {
  await new Promise((resolve, reject) => { const probe = net.createServer(); probe.once('error', reject); probe.listen({ host: '127.0.0.1', port, exclusive: true }, () => probe.close(resolve)); });
  fs.mkdirSync(evidence, { recursive: true });
  const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => !key.startsWith('VITE_')));
  const server = spawn(process.execPath, ['node_modules/vite/bin/vite.js', '--config', 'tests/s5-cp3-vite.config.ts', '--host', '127.0.0.1', '--port', String(port), '--strictPort'], { cwd: path.join(root, 'apps', 'web'), env: { ...env, VITE_DATA_MODE: 'mock' }, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] });
  let serverLog = '', browser;
  server.stdout.on('data', chunk => { serverLog += chunk; }); server.stderr.on('data', chunk => { serverLog += chunk; });
  const git = args => execFileSync('git', args, { cwd: root, encoding: 'utf8' }).trim();
  const files = git(['ls-files', '--cached', '--others', '--exclude-standard', 'apps/web', 'tools/frontend-s5-cp3-browser.cjs', 'pnpm-lock.yaml']).split(/\r?\n/).filter(Boolean);
  const result = { runId, boundary: 'PUBLIC_UI_SERVICE_TRANSPORT_DOUBLE_ONLY', head: git(['rev-parse', 'HEAD']), sourceHashes: Object.fromEntries(files.map(file => [file, createHash('sha256').update(fs.readFileSync(path.join(root, file))).digest('hex')])), node: process.version, platform: process.platform, architecture: process.arch, serverPid: server.pid, port, oidc: 'NOT_USED', model: 'NOT_USED', checks: [] };
  try {
    let ready = false;
    for (let attempt = 0; attempt < 40; attempt++) { try { ready = (await fetch(origin + '/tests/s5-cp3-fixture.html')).ok; } catch { /* owned startup only */ } if (ready) break; if (server.exitCode !== null) throw new Error('owned fixture server exited'); await new Promise(resolve => setTimeout(resolve, 250)); }
    assert(ready, 'owned fixture server not ready');
    browser = await chromium.launch({ channel: 'msedge', headless: true });
    const context = await browser.newContext({ viewport: { width: 1448, height: 1086 }, reducedMotion: 'reduce' });
    await context.route('**/*', route => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
    const page = await context.newPage(); page.setDefaultTimeout(15000);
    const errors = []; page.on('pageerror', error => errors.push(error.message));
    await page.goto(origin + agentPath);
    const selector = page.getByRole('combobox', { name: 'Agent 装配版本', exact: true });
    await selector.waitFor(); await page.getByRole('heading', { name: '请选择可用 Agent 版本', exact: true }).waitFor();
    assert.equal(await selector.locator('option').count(), 3);
    assert.equal((await page.evaluate(() => window.cp3Fixture.calls)).filter(row => row.path.includes('/my-work')).length, 0);
    await selector.selectOption(id(2));
    await page.getByRole('button', { name: /版本 A 复核/ }).waitFor();
    assert.equal(await page.getByRole('button', { name: /版本 B 复核/ }).count(), 0);
    await page.screenshot({ path: path.join(evidence, 'web-exact-A.png'), fullPage: true });
    await selector.selectOption(id(3));
    await page.getByRole('button', { name: /版本 B 复核/ }).waitFor();
    assert.equal(await page.getByRole('button', { name: /版本 A 复核/ }).count(), 0);
    const calls = await page.evaluate(() => window.cp3Fixture.calls);
    assert(calls.some(row => row.path.includes(id(3) + '/my-work') && row.path.includes('after_id=' + id(4))));
    assert.equal(calls.filter(row => row.path.startsWith('/human-tasks?') || row.path === '/human-tasks').length, 0);
    result.checks.push('explicit ordinary exact selection / foreign Agent hidden / original Task / sparse-page continuation / no global fallback');

    await page.evaluate(() => { window.cp3Fixture.holdA = true; });
    await selector.selectOption(id(2));
    await page.waitForFunction(() => window.cp3Fixture.held.length === 1);
    assert.equal(await page.getByRole('button', { name: /版本 B 复核/ }).count(), 0);
    await selector.selectOption(id(3));
    await page.getByRole('button', { name: /版本 B 复核/ }).waitFor();
    await page.evaluate(() => { window.cp3Fixture.holdA = false; window.cp3Fixture.release(); });
    await page.waitForTimeout(150);
    assert.equal(await page.getByRole('button', { name: /版本 A 复核/ }).count(), 0);
    result.checks.push('version switch immediately clears prior rows / late A cannot populate B');

    await page.evaluate(next => { history.pushState({}, '', next); window.dispatchEvent(new PopStateEvent('popstate')); }, '/agents/' + id(10) + '/my-work');
    await page.getByRole('heading', { name: '请选择可用 Agent 版本', exact: true }).waitFor();
    assert.equal(await selector.locator('option').count(), 2);
    assert.equal(await page.getByRole('button', { name: /版本 B 复核/ }).count(), 0);
    await page.evaluate(next => { history.pushState({}, '', next); window.dispatchEvent(new PopStateEvent('popstate')); }, agentPath + '?configuration_id=' + id(3));
    await page.getByRole('button', { name: /版本 B 复核/ }).waitFor();
    result.checks.push('Agent route change clears selected version and old shared rows');

    await page.getByRole('tab', { name: '业务实例', exact: true }).click();
    await page.getByRole('link', { name: '版本 B 业务', exact: true }).waitFor();
    await page.screenshot({ path: path.join(evidence, 'web-exact-B-instances.png'), fullPage: true });
    await page.getByRole('link', { name: '版本 B 业务', exact: true }).click();
    assert(new URL(page.url()).pathname.endsWith(id(9)));
    await page.getByRole('button', { name: '查看相关记录', exact: true }).click();
    await page.getByText(id(9), { exact: true }).first().waitFor();
    await page.getByText(id(25), { exact: true }).first().waitFor();
    result.checks.push('instances use original shared ID / same Runtime detail and exact Business version');

    await page.goto(origin + agentPath + '?configuration_id=' + id(2));
    await page.getByRole('button', { name: /版本 A 复核/ }).waitFor();
    await page.evaluate(() => { window.cp3Fixture.sourceMismatch = true; });
    await page.getByRole('button', { name: '刷新', exact: true }).click();
    await page.getByText('Agent 待办来源已变更或响应无效，请重新选择当前版本', { exact: true }).waitFor();
    assert.equal(await page.getByRole('button', { name: /版本 A 复核/ }).count(), 0);
    assert.equal(await page.getByRole('button', { name: '批准', exact: true }).count(), 0);
    result.checks.push('hash mismatch fail closed / old rows and actions hidden');

    await page.reload(); await page.getByRole('button', { name: /版本 A 复核/ }).waitFor();
    await page.evaluate(() => { window.cp3Fixture.holdA = true; });
    await page.getByRole('button', { name: '刷新', exact: true }).click();
    await page.waitForFunction(() => window.cp3Fixture.held.length === 1);
    assert.equal(await page.getByRole('button', { name: /版本 A 复核/ }).count(), 0, 'refresh must hide stale work before response');
    assert.equal(await page.getByRole('button', { name: '批准', exact: true }).count(), 0);
    await page.evaluate(() => { window.cp3Fixture.revoked = true; window.cp3Fixture.holdA = false; window.cp3Fixture.release(); });
    await page.getByText(/服务请求失败（403）/).first().waitFor();
    assert.equal(await page.getByRole('button', { name: /版本 A 复核/ }).count(), 0);
    assert.equal((await page.evaluate(() => window.cp3Fixture.calls)).filter(row => row.method !== 'GET').length, 0);
    result.checks.push('refresh hides stale rows before delayed revocation response / no business replay');

    await page.reload(); await page.getByRole('button', { name: /版本 A 复核/ }).waitFor();
    await page.evaluate(() => { window.cp3Fixture.revoked = true; });
    await page.getByRole('button', { name: '刷新', exact: true }).click();
    await page.getByText(/服务请求失败（403）/).first().waitFor();
    assert.equal(await page.getByRole('button', { name: /版本 A 复核/ }).count(), 0);
    await page.evaluate(() => { window.cp3Fixture.revoked = false; window.cp3Fixture.reauthenticate(); });
    await page.getByRole('button', { name: /版本 A 复核/ }).waitFor();
    await page.goto(origin + '/my-work');
    await page.getByRole('button', { name: /版本 A 复核/ }).waitFor();
    await page.getByRole('button', { name: /版本 B 复核/ }).waitFor();
    result.checks.push('current access error removes data / identity generation remount / global My Work unchanged');

    await page.goto(origin + '/portal');
    await page.getByRole('link', { name: '本 Agent · My Work', exact: true }).click();
    assert(new URL(page.url()).searchParams.get('configuration_id') === id(2));
    await page.getByRole('button', { name: /版本 A 复核/ }).waitFor();
    await page.reload(); await page.getByRole('button', { name: /版本 A 复核/ }).waitFor();
    assert.equal((await page.evaluate(() => window.cp3Fixture.calls)).filter(row => row.method !== 'GET').length, 0);
    result.checks.push('ordinary Portal selected exact configuration / refresh reads only');

    await page.setViewportSize({ width: 430, height: 932 });
    await page.goto(origin + agentPath + '?channel=h5&configuration_id=' + id(3));
    await page.getByRole('button', { name: /版本 B 复核/ }).waitFor();
    assert((await page.evaluate(() => window.cp3Fixture.calls)).some(row => row.path.includes('/my-work?channel=h5')));
    const width = await page.evaluate(() => ({ content: document.documentElement.scrollWidth, viewport: window.innerWidth }));
    assert(width.content <= width.viewport + 1, JSON.stringify(width));
    await page.screenshot({ path: path.join(evidence, 'h5-exact-B.png'), fullPage: true });
    await page.getByRole('tab', { name: '业务实例', exact: true }).click();
    await page.getByRole('link', { name: '版本 B 业务', exact: true }).click();
    assert(new URL(page.url()).pathname === '/h5/instances/' + id(9));
    await page.getByRole('button', { name: '查看相关记录', exact: true }).click();
    await page.getByText(id(9), { exact: true }).first().waitFor();
    result.checks.push('H5 exact channel / original shared instance route / no horizontal page overflow');
    assert.deepEqual(errors, []);
    result.status = 'PASS'; fs.writeFileSync(path.join(evidence, 'result.json'), JSON.stringify(result, null, 2));
    console.log(JSON.stringify({ runId, evidence, status: result.status, checks: result.checks }));
  } catch (error) { result.status = 'FAIL'; result.error = String(error); fs.writeFileSync(path.join(evidence, 'result.json'), JSON.stringify(result, null, 2)); throw error; }
  finally { if (browser) await browser.close(); server.kill(); fs.writeFileSync(path.join(evidence, 'server.log'), serverLog); }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
