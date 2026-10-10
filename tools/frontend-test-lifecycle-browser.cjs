#!/usr/bin/env node
// Public component/client transport faults only. Real HTTP mode is reported separately.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const { spawn, execFileSync } = require('node:child_process');
const { randomUUID, createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const net = require('node:net');
const root = path.resolve(__dirname, '..');
const port = Number(process.env.TEST_LIFECYCLE_FIXTURE_PORT);
const backend = process.env.TEST_LIFECYCLE_API_ORIGIN;
assert(backend || Number.isInteger(port) && port > 1024 && port < 65536 && ![5173, 8000, 55432, 55433, 18083, 18090, 18141].includes(port), 'dedicated explicit fixture port required');
const origin = backend || 'http://127.0.0.1:' + port;
assert(/^http:\/\/127\.0\.0\.1:\d+$/.test(origin), 'isolated loopback server required');
const runId = (backend ? 'real-api-' : 'transport-') + new Date().toISOString().replace(/[^0-9]/g, '') + '-' + randomUUID().slice(0, 8);
const evidence = path.join(root, '.local', 'test-lifecycle-browser', runId);
const git = args => execFileSync('git', args, { cwd: root, encoding: 'utf8' }).trim();
const sourceSnapshot = () => Object.fromEntries(git(['ls-files', '--cached', '--others', '--exclude-standard', 'apps/web', 'tools/frontend-test-lifecycle-browser.cjs', 'pnpm-lock.yaml']).split(/\r?\n/).filter(Boolean).map(file => [file, createHash('sha256').update(fs.readFileSync(path.join(root, file))).digest('hex')]));
function artifactSnapshot(directory) {
  if (!fs.existsSync(directory)) return null;
  const entries = [];
  function visit(current) { for (const entry of fs.readdirSync(current, { withFileTypes: true })) { const absolute = path.join(current, entry.name); if (entry.isDirectory()) visit(absolute); else if (entry.isFile()) entries.push([path.relative(directory, absolute), createHash('sha256').update(fs.readFileSync(absolute)).digest('hex')]); } }
  visit(directory); return Object.fromEntries(entries.sort(([a], [b]) => a.localeCompare(b)));
}
const result = { runId, boundary: backend ? 'REAL_HTTP_POSTGRESQL_SYNTHETIC_IDENTITY_EXECUTOR' : 'PUBLIC_UI_SERVICE_TRANSPORT_DOUBLE_ONLY', head: git(['rev-parse', 'HEAD']), dirtyPaths: git(['status', '--short']), node: process.version, origin, checks: [], screenshots: [], externalRequests: [], pageErrors: [], status: 'FAIL' };
result.sourceHashesAtStart = sourceSnapshot();
if (backend) result.frontendArtifactHashes = artifactSnapshot(process.env.TEST_LIFECYCLE_FRONTEND_DIST || path.join(root, '.local/test-lifecycle-ui-api-dist'));
const button = (page, name) => page.getByRole('button', { name, exact: true });
async function screenshot(page, name) { const file = name + '.png'; await page.screenshot({ path: path.join(evidence, file), fullPage: true }); result.screenshots.push(file); }
async function state(page) { return page.evaluate(() => window.testLifecycleFixture.snapshot()); }
async function fault(page, path, method, kind) { await page.evaluate(value => window.testLifecycleFixture.fault(value.path, value.method, value.kind), { path, method, kind }); }
async function navigate(page, route) {
  await page.evaluate(route => { history.pushState({}, '', route); window.dispatchEvent(new PopStateEvent('popstate')); }, route);
}
async function login(page, subject, route) {
  await page.goto(origin + '/login?returnTo=' + encodeURIComponent(route));
  await Promise.race([button(page, '使用企业单点登录').waitFor(), button(page, 'Continue as synthetic ' + subject).waitFor()]);
  if (await button(page, '使用企业单点登录').isVisible()) await button(page, '使用企业单点登录').click();
  await button(page, 'Continue as synthetic ' + subject).click();
  await page.waitForURL(url => !url.pathname.includes('/login') && !url.pathname.includes('synthetic-oidc'));
}
async function business(page, ids) {
  await navigate(page, '/businesses/' + ids.business + '/capabilities');
  await page.getByRole('combobox', { name: '冻结的业务能力', exact: true }).waitFor();
  assert.equal(await button(page, '准备测试候选').isDisabled(), true);
  await page.getByRole('combobox', { name: '冻结的业务能力', exact: true }).selectOption(ids.capability);
  if (!backend) {
    await fault(page, '/business-capability-publications/candidates', 'POST', 'denied');
    await button(page, '准备测试候选').click();
    await page.getByText(/当前身份未获此项独立 TEST 权限/).waitFor();
    assert.equal(await page.getByRole('combobox', { name: '冻结的业务能力', exact: true }).inputValue(), ids.capability);
    assert.equal((await state(page)).evidence, null);
    result.checks.push('Business missing selection blocks; current-authority rejection preserves selected capability without test evidence');
  }
  await button(page, '准备测试候选').click();
  await button(page, '执行 Query 测试').waitFor();
  ids.candidate = new URL(page.url()).searchParams.get('candidate');
  assert.equal(await button(page, '确认 TEST 发布').isDisabled(), true);
  if (!backend) {
    await fault(page, '/business-capability-publications/candidates/' + ids.candidate + '/tests', 'POST', 'denied');
    await button(page, '执行 Query 测试').click();
    await page.getByText(/当前身份未获此项独立 TEST 权限/).waitFor();
    assert.equal(await page.getByText('匹配执行证据已记录', { exact: true }).count(), 0);
    assert.equal(await button(page, '确认 TEST 发布').isDisabled(), true);
  }
  await button(page, '执行 Query 测试').click();
  await page.getByText('匹配执行证据已记录', { exact: true }).waitFor();
  if (!backend) assert.equal((await state(page)).publication, null);
  await screenshot(page, 'business-query-evidence-before-publication');
  await page.getByRole('checkbox', { name: '我已核对精确候选与执行证据，确认发布到 TEST', exact: true }).check();
  if (!backend) {
    await fault(page, '/business-capability-publications/candidates/' + ids.candidate + '/publish', 'POST', 'conflict');
    await button(page, '确认 TEST 发布').click();
    await page.getByText(/前置条件不满足或修订已变化/).waitFor();
    assert.equal((await state(page)).publication, null);
    assert.equal(await page.getByRole('checkbox', { name: '我已核对精确候选与执行证据，确认发布到 TEST', exact: true }).isChecked(), true);
    await fault(page, '/business-capability-publications/candidates/' + ids.candidate + '/publish', 'POST', 'lost');
  }
  await button(page, '确认 TEST 发布').click();
  if (!backend) {
    await page.getByText(/发布或停用响应尚未核实/).waitFor();
    await button(page, '重新读取发布').click();
    await button(page, '读取发布状态').click();
  }
  await page.getByText('TEST 发布已读取确认', { exact: true }).waitFor();
  if (backend) ids.publication = result.apiResponses.filter(row => row.path.endsWith('/publish') && row.status < 300).at(-1)?.body.id;
  if (!backend) {
    const calls = (await state(page)).calls;
    assert.equal(calls.filter(row => row.method === 'POST' && row.path.endsWith('/publish')).length, 2, 'one rejected publication and one uncertain write; recovery must not POST');
    assert(calls.some(row => row.method === 'GET' && row.path.startsWith('/business-capability-publications?')));
  }
  result.checks.push(backend ? 'Actual Business page prepares exact candidate, executes real Query evidence, and explicitly publishes to TEST; test success alone does not publish' : 'Business candidate → executed Query evidence → explicit TEST publication; test rejection/current-dependency conflict do not manufacture success; lost publication response read back without another POST');
  await screenshot(page, 'business-test-publication');
}
async function createAgent(page, ids) {
  await navigate(page, '/agents');
  await button(page, '创建 Agent').click();
  const dialog = page.getByRole('dialog', { name: '创建业务 Agent', exact: true });
  await dialog.getByRole('textbox', { name: 'Agent名称', exact: true }).fill('生命周期页面验收 Agent');
  await dialog.getByRole('textbox', { name: '用途说明', exact: true }).fill('隔离合成数据验证 TEST 页面完整操作链');
  await button(dialog, '取消').click();
  await button(page, '创建 Agent').click();
  assert.equal(await dialog.getByRole('textbox', { name: 'Agent名称', exact: true }).inputValue(), '生命周期页面验收 Agent');
  await button(dialog, '创建并进入装配').click();
  await page.getByRole('dialog', { name: '选择业务与版本', exact: true }).waitFor();
  ids.agent = new URL(page.url()).pathname.split('/')[2];
  const chooser = page.getByRole('dialog', { name: '选择业务与版本', exact: true });
  const candidate = chooser.getByRole('checkbox').first();
  await candidate.check();
  await button(chooser, '应用业务选择').click();
  await page.getByText('已保存当前修订', { exact: true }).waitFor();
  result.checks.push('Agent centre create cancel retains input; returned stable ID navigates to Builder; explicit Business selection saves exact publication IDs');
  await screenshot(page, 'agent-created-business-selected');
}
async function agentLifecycle(page, ids) {
  assert.equal(await button(page, '冻结用于 TEST').isDisabled(), true, 'model prerequisite must block freeze');
  await button(page, '交互与固定引用').click();
  const editor = page.getByRole('dialog', { name: '交互与固定引用', exact: true });
  const instruction = '请先明确选择业务；写操作需独立 Human 确认。';
  await editor.getByRole('textbox', { name: '交互 Instructions', exact: true }).fill(instruction);
  await editor.getByRole('textbox', { name: '模型策略 ID', exact: true }).fill(ids.policy);
  await editor.getByRole('textbox', { name: '模型策略版本', exact: true }).fill(ids.policyVersion || '1');
  await button(editor, '添加额外知识引用').click();
  await editor.getByRole('textbox', { name: '知识资源 ID 1', exact: true }).fill(ids.knowledge || ids.policy);
  await editor.getByRole('textbox', { name: '知识版本 1', exact: true }).fill('1');
  if (!backend) {
    await fault(page, '/agents/' + ids.agent + '/draft', 'PUT', 'denied');
    await button(editor, '保存交互与引用').click();
    await editor.getByText(/403/).waitFor();
    assert.equal(await editor.getByRole('textbox', { name: '交互 Instructions', exact: true }).inputValue(), instruction);
    await fault(page, '/agents/' + ids.agent + '/draft', 'PUT', 'conflict');
    await button(editor, '保存交互与引用').click();
    await editor.getByText(/409/).waitFor();
    await button(editor, '读取最新草稿并保留输入').click();
    await editor.getByText(/修订对比/).waitFor();
    assert.equal(await editor.getByRole('textbox', { name: '交互 Instructions', exact: true }).inputValue(), instruction);
    await button(editor, '以最新草稿修订重新确认').click();
    await fault(page, '/agents/' + ids.agent + '/draft', 'PUT', 'lost');
  }
  await button(editor, '保存交互与引用').click();
  await editor.waitFor({ state: 'hidden' });
  await page.getByText(/Extra Knowledge 引用可保存与冻结/).waitFor();
  await screenshot(page, 'agent-instructions-exact-references');
  await button(page, '交互与固定引用').click();
  assert.equal(await editor.getByRole('textbox', { name: '交互 Instructions', exact: true }).inputValue(), instruction);
  assert.equal(await editor.getByRole('textbox', { name: '知识版本 1', exact: true }).inputValue(), '1');
  await button(editor, '移除额外引用 1').click();
  await button(editor, '保存交互与引用').click();
  await editor.waitFor({ state: 'hidden' });
  result.checks.push(backend ? 'Actual Agent page saves and reads back Instructions/model/Extra Knowledge exact references; knowledge runtime limitation is visible and user explicitly removes extra reference before runnable TEST' : 'Agent Instructions/model/Extra Knowledge exact references save and read back; knowledge runtime limitation visible; explicit remove before runnable TEST; draft conflict preserves inputs and accepts latest revision only explicitly');
  await button(page, '冻结用于 TEST').click();
  await button(page, '配置 TEST 入口').waitFor();
  ids.version = new URL(page.url()).searchParams.get('version');
  assert.equal(await button(page, '确认提交 Agent TEST').count(), 0, 'freeze must not configure or test');
  await button(page, '配置 TEST 入口').click();
  const config = page.getByRole('dialog', { name: '配置 TEST 入口', exact: true });
  await config.getByRole('textbox', { name: '访问对象 ID', exact: true }).fill(ids.actor);
  await config.getByRole('textbox', { name: 'TEST Human 受众 ID', exact: true }).fill(ids.actor);
  if (!backend) {
    await fault(page, '/agents/' + ids.agent + '/versions/' + ids.version + '/runtime-configuration', 'PUT', 'denied');
    await button(config, '保存 TEST 入口').click();
    await config.getByText(/403/).waitFor();
    assert.equal(await config.getByRole('textbox', { name: 'TEST Human 受众 ID', exact: true }).inputValue(), ids.actor);
    await fault(page, '/agents/' + ids.agent + '/versions/' + ids.version + '/runtime-configuration', 'PUT', 'lost');
  }
  await button(config, '保存 TEST 入口').click();
  if (!backend) {
    await config.getByText(/写入结果待核实/).waitFor();
    assert.equal(await button(config, '保存 TEST 入口').isDisabled(), true);
    await button(config, '读取本次配置结果').click();
  }
  await config.waitFor({ state: 'hidden' });
  await button(page, '确认提交 Agent TEST').waitFor();
  if (backend) ids.configuration = result.apiResponses.filter(row => row.method === 'PUT' && row.path.endsWith('/runtime-configuration') && row.status < 300).at(-1)?.body.id;
  else {
    await button(page, '配置 TEST 入口').click();
    await fault(page, '/agents/' + ids.agent + '/versions/' + ids.version + '/runtime-configuration', 'PUT', 'conflict');
    await button(config, '保存 TEST 入口').click();
    await config.getByText(/409/).waitFor();
    await button(config, '读取最新配置并保留输入').click();
    await config.getByText(/修订对比/).waitFor();
    await button(config, '以最新修订重新确认').click();
    await button(config, '保存 TEST 入口').click();
    await config.waitFor({ state: 'hidden' });
  }
  assert.equal(await button(page, '确认启用 TEST').isDisabled(), true);
  result.checks.push(backend ? 'Actual Agent freeze opens exact version; explicit TEST Human audience and channel configuration; missing evidence blocks enable' : 'Frozen Agent navigates to exact version; explicit TEST Human audience/channel config; missing evidence blocks enable; rejected/uncertain/conflicting config never silently succeeds');
  await screenshot(page, 'agent-test-configured-not-enabled');
  const input = '读取本业务实例集合';
  await page.getByRole('textbox', { name: '测试输入', exact: true }).fill(input);
  if (!backend) {
    await fault(page, '/agent-runtime-configurations/' + ids.configuration + '/tests', 'POST', 'denied');
    await button(page, '确认提交 Agent TEST').click();
    await page.getByText(/本次请求明确被拒绝/).waitFor();
    assert.equal(await page.getByRole('textbox', { name: '测试输入', exact: true }).inputValue(), input);
    await fault(page, '/agent-runtime-configurations/' + ids.configuration + '/tests', 'POST', 'lost');
  }
  await button(page, '确认提交 Agent TEST').click();
  if (!backend) {
    await button(page, '核对同一测试申请').waitFor();
    const submitted = (await state(page)).calls.filter(row => row.path.endsWith('/tests') && row.path.startsWith('/agent-runtime-configurations')).at(-1);
    const savedStorage = await page.evaluate(() => Object.entries(sessionStorage).filter(([key]) => key !== 'test-lifecycle-ui-transport-v1'));
    assert.equal(JSON.stringify(savedStorage).includes(input), false, 'test recovery must not persist input plaintext');
    await page.reload();
    await page.getByRole('textbox', { name: '测试输入', exact: true }).waitFor();
    assert.equal(await page.getByRole('textbox', { name: '测试输入', exact: true }).inputValue(), '');
    await page.getByRole('textbox', { name: '测试输入', exact: true }).fill('不同输入应被阻断');
    await button(page, '核对同一测试申请').click();
    const before = (await state(page)).calls.filter(row => row.path.endsWith('/tests') && row.path.startsWith('/agent-runtime-configurations')).length;
    assert.equal(before, 2, 'changed recovered input must not call API');
    await page.getByRole('textbox', { name: '测试输入', exact: true }).fill(input);
    await button(page, '核对同一测试申请').click();
    await button(page, '读取测试证据').waitFor();
    const calls = (await state(page)).calls.filter(row => row.path.endsWith('/tests') && row.path.startsWith('/agent-runtime-configurations'));
    assert.deepEqual(calls.at(-1).body, submitted.body, 'unknown retry must preserve original body/key');
    await page.getByText('测试已受理，等待 Worker', { exact: true }).waitFor();
    assert.equal(await button(page, '确认启用 TEST').isDisabled(), true);
    await page.evaluate(() => window.testLifecycleFixture.outcome('outcome_unproven'));
    await button(page, '读取测试证据').click();
    await page.getByText('执行结果待核实', { exact: true }).waitFor();
    assert.equal(await button(page, '确认启用 TEST').isDisabled(), true);
    await screenshot(page, 'agent-test-unproven-not-enabled');
    await page.evaluate(() => window.testLifecycleFixture.outcome('passed'));
    await button(page, '读取测试证据').click();
  } else {
    await button(page, '读取测试证据').waitFor();
    for (let attempt = 0; attempt < 90; attempt++) {
      if (await page.getByText('所选 Query 测试通过', { exact: true }).count()) break;
      assert.equal(await button(page, '确认启用 TEST').isDisabled(), true);
      await button(page, '读取测试证据').click();
      await page.waitForTimeout(1000);
    }
  }
  await page.getByText('所选 Query 测试通过', { exact: true }).waitFor();
  assert.equal(await page.getByRole('textbox', { name: '测试输入', exact: true }).inputValue(), input, 'manual current readback must also restore the canonical claim input');
  await page.getByText(/保存的启用状态不保证当前可进入/).waitFor();
  await screenshot(page, 'agent-test-selected-query-passed');
  if (!backend) {
    await fault(page, '/agent-runtime-configurations/' + ids.configuration + '/deploy', 'POST', 'denied');
    await button(page, '确认启用 TEST').click();
    await page.getByText(/403/).waitFor();
    assert.equal((await state(page)).availability, null);
    await fault(page, '/agent-runtime-configurations/' + ids.configuration + '/deploy', 'POST', 'lost');
  }
  await button(page, '确认启用 TEST').click();
  if (!backend) {
    await page.getByText(/操作结果待核实/).waitFor();
    assert.equal(await button(page, '确认启用 TEST').isDisabled(), true);
    await button(page, '读取本次可用性结果').click();
  }
  await page.getByText(/保存的状态：已启用 TEST/).waitFor();
  await screenshot(page, 'agent-explicitly-enabled');
  if (!backend) await fault(page, '/agent-runtime-configurations/' + ids.configuration + '/disable', 'POST', 'lost');
  await button(page, '确认停用 TEST').click();
  if (!backend) { await page.getByText(/操作结果待核实/).waitFor(); await button(page, '读取本次可用性结果').click(); }
  await page.getByText(/保存的状态：已停用 TEST/).waitFor();
  if (backend) {
    const retainedRoute = new URL(page.url()).pathname + new URL(page.url()).search;
    const mutationCount = result.apiResponses.filter(row => row.method !== 'GET').length;
    await login(page, 'reader', retainedRoute);
    await page.getByText('所选 Query 测试通过', { exact: true }).waitFor();
    await page.getByText(/保存的状态：已停用 TEST/).waitFor();
    assert.equal(result.apiResponses.filter(row => row.method !== 'GET').length, mutationCount, 'reauthenticated readback must not mutate or redispatch');
    result.checks.push('Fresh real frontend load and synthetic reauthentication read the retained exact claim/result and disabled availability using GET only');
  }
  result.checks.push(backend ? 'Real Worker/fixed Gateway selected Query result precedes explicit enable; pending does not enable; saved state disclaims current entry admission; explicit disable retains evidence' : 'TEST accepted/pending/unproven differs from selected Query pass; current pass still needs explicit TEST enable; persisted enabled status disclaims current entry admission; explicit disable retains history');
  if (!backend) result.checks.push('TEST first rejection retains editable input; lost response reload stores only digest/key and rejects changed input; same body/key recovers one claim; lost availability writes recovered by GET only');
  await page.setViewportSize({ width: 1586, height: 992 });
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'TEST admin at second formal desktop width must not overflow');
  await screenshot(page, 'agent-disabled-wide-desktop');
  await page.setViewportSize({ width: 1448, height: 1086 });
}
async function disableBusiness(page, ids) {
  await navigate(page, '/businesses/' + ids.business + '/capabilities?version=' + ids.businessVersion + '&candidate=' + ids.candidate);
  await button(page, '停用 TEST 发布').waitFor();
  assert.equal(await button(page, '停用 TEST 发布').isDisabled(), true);
  await page.getByRole('checkbox', { name: '确认停用此 TEST 发布，保留历史事实', exact: true }).check();
  if (!backend) await fault(page, '/business-capability-publications/' + ids.publication + '/disable', 'POST', 'lost');
  await button(page, '停用 TEST 发布').click();
  if (!backend) {
    await page.getByText(/发布或停用响应尚未核实/).waitFor();
    await button(page, '读取发布状态').click();
  }
  await page.getByText('TEST 发布已停用', { exact: true }).waitFor();
  result.checks.push(backend ? 'Actual Business page explicitly disables TEST publication while retaining publication and evidence' : 'Explicit Business TEST disable retains publication/evidence; lost disable result needs readback and cannot remain a green enabled state');
  await screenshot(page, 'business-disabled');
}
async function businessAction(page, ids) {
  const info = result.fixture;
  await navigate(page, '/businesses/' + ids.business + '/capabilities?version=' + ids.businessVersion);
  await page.getByRole('combobox', { name: '冻结的业务能力', exact: true }).selectOption(info.action_capability_id);
  await button(page, '准备测试候选').click();
  await page.getByRole('combobox', { name: '同版本 TEST 工作流部署', exact: true }).selectOption(info.deployment_id);
  await button(page, '读取目标与前置条件').click();
  await page.getByRole('checkbox', { name: '我确认执行此 TEST Action，可能产生隔离环境的业务事实', exact: true }).waitFor();
  assert.equal(await button(page, '确认提交 Action 测试').isDisabled(), true);
  const card = page.getByRole('heading', { name: '执行 Action 测试', exact: true }).locator('xpath=ancestor::section[contains(@class,"card")][1]');
  for (const input of await card.locator('input:not([type=checkbox]):not([readonly]), textarea:not([readonly])').all()) await input.fill('隔离 Action 页面验收');
  await page.getByRole('checkbox', { name: '我确认执行此 TEST Action，可能产生隔离环境的业务事实', exact: true }).check();
  await button(page, '确认提交 Action 测试').click();
  await button(page, '读取 Action 命令回执').waitFor();
  assert.equal(await page.getByText('匹配执行证据已记录', { exact: true }).count(), 0);
  for (let attempt = 0; attempt < 60; attempt++) {
    await button(page, '读取 Action 命令回执').click();
    if (await button(page, '记录匹配 Action 测试证据').count()) break;
    await page.waitForTimeout(500);
  }
  await button(page, '记录匹配 Action 测试证据').click();
  await page.getByText('匹配执行证据已记录', { exact: true }).waitFor();
  await page.getByRole('checkbox', { name: '我已核对精确候选与执行证据，确认发布到 TEST', exact: true }).check();
  await button(page, '确认 TEST 发布').click();
  await page.getByText('TEST 发布已读取确认', { exact: true }).waitFor();
  await screenshot(page, 'business-action-execution-evidence-published');
  const writes = result.apiResponses.filter(row => row.path.endsWith('/action-tests') && row.method === 'POST');
  assert.equal(writes.length, 1, 'one UI confirmation creates one Action intent');
  result.checks.push('Business Action UI selects exact deployment, reads current prerequisites, explicitly confirms, reads succeeded command, records separate matching evidence, explicitly publishes; RuntimeDispatcher/PostgreSQL real, external workflow synthetic');
}
async function deniedIdentity(browser, ids) {
  const context = await browser.newContext({ viewport: { width: 1448, height: 1086 }, reducedMotion: 'reduce' });
  await context.route('**/*', route => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
  const page = await context.newPage(); page.setDefaultTimeout(15000);
  const calls = [];
  page.on('response', response => { if (response.url().startsWith(origin + '/v1/')) calls.push({ path: new URL(response.url()).pathname, method: response.request().method(), status: response.status() }); });
  await login(page, 'admin', '/businesses/' + ids.business + '/capabilities');
  await page.getByText('服务请求失败（403）', { exact: true }).waitFor();
  assert(calls.some(row => row.status === 403));
  assert.equal(calls.filter(row => row.method !== 'GET').length, 0);
  assert.equal(await button(page, '确认 TEST 发布').count(), 0);
  await screenshot(page, 'business-ungranted-identity-denied');
  result.checks.push('Separate synthetic ungranted Human is denied on the actual Business page; no mutation or implicit administrator authority');
  result.deniedIdentityCalls = calls;
  await context.close();
}
async function main() {
  fs.mkdirSync(evidence, { recursive: true });
  let server, browser, page, log = '';
  try {
    if (!backend) {
      await new Promise((resolve, reject) => { const probe = net.createServer(); probe.once('error', reject); probe.listen({ host: '127.0.0.1', port, exclusive: true }, () => probe.close(resolve)); });
      const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => !key.startsWith('VITE_')));
      server = spawn(process.execPath, ['node_modules/vite/bin/vite.js', '--config', 'tests/test-lifecycle-ui-vite.config.ts', '--host', '127.0.0.1', '--port', String(port), '--strictPort'], { cwd: path.join(root, 'apps/web'), env: { ...env, VITE_DATA_MODE: 'mock' }, stdio: ['ignore', 'pipe', 'pipe'] });
      server.stdout.on('data', chunk => { log += chunk; }); server.stderr.on('data', chunk => { log += chunk; });
      let ready = false;
      for (let i = 0; i < 80; i++) { try { ready = (await fetch(origin + '/tests/test-lifecycle-ui-fixture.html')).ok; } catch { /* own startup */ } if (ready) break; if (server.exitCode !== null) throw new Error('owned server exited'); await new Promise(resolve => setTimeout(resolve, 250)); }
      assert(ready, 'fixture startup failed');
    }
    assert(process.env.CHROME_EXECUTABLE, 'explicit isolated Chrome executable required');
    browser = await chromium.launch({ executablePath: process.env.CHROME_EXECUTABLE, headless: true });
    const context = await browser.newContext({ viewport: { width: 1448, height: 1086 }, reducedMotion: 'reduce' });
    await context.route('**/*', route => {
      const url = new URL(route.request().url());
      if (url.origin === origin) return route.continue();
      result.externalRequests.push(url.origin + url.pathname); return route.abort();
    });
    page = await context.newPage(); page.setDefaultTimeout(15000);
    page.on('pageerror', error => result.pageErrors.push(error.message));
    let ids;
    if (backend) {
      const info = await (await fetch(origin + '/__test_fixture/info')).json();
      result.fixture = info; result.apiResponses = [];
      page.on('response', async response => {
        if (!response.url().startsWith(origin + '/v1/')) return;
        let body; try { body = await response.json(); } catch { body = null; }
        result.apiResponses.push({ method: response.request().method(), path: new URL(response.url()).pathname, status: response.status(), body });
      });
      await login(page, 'reader', '/businesses/' + info.business_id + '/capabilities');
      ids = { actor: info.actor_id, business: info.business_id, businessVersion: info.business_version_id, capability: info.capability_id, candidate: info.candidate_id, policy: info.model_policy.resource_id, policyVersion: info.model_policy.version };
    } else {
      await page.goto(origin + '/tests/test-lifecycle-ui-fixture.html');
      ids = await page.evaluate(() => window.testLifecycleFixture.ids);
    }
    await business(page, ids);
    await createAgent(page, ids);
    if (process.env.TEST_LIFECYCLE_PHASE !== 'business') await agentLifecycle(page, ids);
    if (backend && result.fixture.action_capability_id) await businessAction(page, ids);
    await disableBusiness(page, ids);
    if (backend) await deniedIdentity(browser, ids);
    assert.deepEqual(result.pageErrors, []); assert.deepEqual(result.externalRequests, []);
    result.status = 'PASS_WITH_LIMITATIONS';
    result.ids = ids;
    if (backend) {
      result.observedTestStates = [...new Set(result.apiResponses.filter(row => row.path.startsWith('/v1/agent-runtime-tests/') && row.status === 200).map(row => row.body?.state))];
      result.observedActionStates = [...new Set(result.apiResponses.filter(row => /^\/v1\/business-capability-publications\/action-tests\/[^/]+$/.test(row.path) && row.status === 200).map(row => row.body?.state))];
    }
    result.limitations = backend ? ['Synthetic identity/model/Workflow executor; no real model quality, knowledge retrieval, external channel or human visual approval', 'TEST only; selected Query coverage is not all Actions or PROD'] : ['PUBLIC_UI_SERVICE_TRANSPORT_DOUBLE_ONLY; no backend or worker claim', 'No real identity, PostgreSQL, model, knowledge retrieval, external channel or human visual approval'];
  } catch (error) { result.error = error.stack || String(error); if (page) { await screenshot(page, 'failure').catch(() => {}); fs.writeFileSync(path.join(evidence, 'failure.txt'), await page.locator('body').innerText().catch(() => 'unavailable')); } throw error; }
  finally {
    if (browser) await browser.close();
    if (server) server.kill('SIGTERM');
    result.sourceHashes = sourceSnapshot();
    result.sourceChangedDuringRun = [...new Set([...Object.keys(result.sourceHashesAtStart), ...Object.keys(result.sourceHashes)])].filter(file => result.sourceHashesAtStart[file] !== result.sourceHashes[file]);
    if (backend) result.frontendArtifactChangedDuringRun = JSON.stringify(result.frontendArtifactHashes) !== JSON.stringify(artifactSnapshot(process.env.TEST_LIFECYCLE_FRONTEND_DIST || path.join(root, '.local/test-lifecycle-ui-api-dist')));
    fs.writeFileSync(path.join(evidence, 'server.log'), log);
    fs.writeFileSync(path.join(evidence, 'report.json'), JSON.stringify(result, null, 2) + '\n');
    console.log(JSON.stringify({ status: result.status, evidence, checks: result.checks, error: result.error }, null, 2));
  }
}
main().catch(() => { process.exitCode = 1; });
