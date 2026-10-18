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
const sourceSnapshot = () => Object.fromEntries(git(['ls-files', '--cached', '--others', '--exclude-standard', 'apps/web', 'tools/frontend-test-lifecycle-browser.cjs', 'tools/frontend-mixed-conversation-browser.cjs', 'pnpm-lock.yaml']).split(/\r?\n/).filter(file => file && file !== 'apps/web/node_modules' && !file.startsWith('apps/web/node_modules/')).map(file => [file, createHash('sha256').update(fs.readFileSync(path.join(root, file))).digest('hex')]));
function artifactSnapshot(directory) {
  if (!fs.existsSync(directory)) return null;
  const entries = [];
  function visit(current) { for (const entry of fs.readdirSync(current, { withFileTypes: true })) { const absolute = path.join(current, entry.name); if (entry.isDirectory()) visit(absolute); else if (entry.isFile()) entries.push([path.relative(directory, absolute), createHash('sha256').update(fs.readFileSync(absolute)).digest('hex')]); } }
  visit(directory); return Object.fromEntries(entries.sort(([a], [b]) => a.localeCompare(b)));
}
const result = { runId, boundary: backend ? 'REAL_HTTP_POSTGRESQL_SYNTHETIC_IDENTITY_EXECUTOR' : 'PUBLIC_UI_SERVICE_TRANSPORT_DOUBLE_ONLY', phase: process.env.TEST_LIFECYCLE_PHASE || 'full', head: git(['rev-parse', 'HEAD']), dirtyPaths: git(['status', '--short']), node: process.version, origin, checks: [], screenshots: [], externalRequests: [], pageErrors: [], unhandledRejections: [], observationErrors: [], status: 'FAIL' };
result.sourceHashesAtStart = sourceSnapshot();
if (backend) result.frontendArtifactHashes = artifactSnapshot(process.env.TEST_LIFECYCLE_FRONTEND_DIST || path.join(root, '.local/test-lifecycle-ui-api-dist'));
const button = (page, name) => page.getByRole('button', { name, exact: true });
async function screenshot(page, name) { const file = name + '.png'; await page.screenshot({ path: path.join(evidence, file), fullPage: true }); result.screenshots.push(file); }
async function state(page) { return page.evaluate(() => window.testLifecycleFixture.snapshot()); }
async function fault(page, path, method, kind) { await page.evaluate(value => window.testLifecycleFixture.fault(value.path, value.method, value.kind), { path, method, kind }); }
const syntheticAccount = 'Synthetic lifecycle login';
async function savedAccounts(page, actor) {
  for (const prefix of ['访问对象：', '测试环境受众：', '当前平台用户 ']) {
    const row = page.locator('p').filter({ hasText: prefix });
    await row.getByText(syntheticAccount, { exact: true }).waitFor();
    assert((await row.innerText()).includes(actor), 'account display must retain the full Human ID');
  }
}
async function settleRecoveryReads(page) {
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  assert.equal((await state(page)).calls.filter(row => row.path.startsWith('/platform-user-account-labels')).length, 0, 'recovery pages without eligible Human targets must not read accounts');
}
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
    await page.getByText(/当前身份未获此项独立测试环境权限/).waitFor();
    assert.equal(await page.getByRole('combobox', { name: '冻结的业务能力', exact: true }).inputValue(), ids.capability);
    assert.equal((await state(page)).evidence, null);
    result.checks.push('Business missing selection blocks; current-authority rejection preserves selected capability without test evidence');
  }
  await button(page, '准备测试候选').click();
  await button(page, '执行查询测试').waitFor();
  ids.candidate = new URL(page.url()).searchParams.get('candidate');
  assert.equal(await button(page, '确认测试环境发布').isDisabled(), true);
  if (!backend) {
    await fault(page, '/business-capability-publications/candidates/' + ids.candidate + '/tests', 'POST', 'denied');
    await button(page, '执行查询测试').click();
    await page.getByText(/当前身份未获此项独立测试环境权限/).waitFor();
    assert.equal(await page.getByText('匹配执行证据已记录', { exact: true }).count(), 0);
    assert.equal(await button(page, '确认测试环境发布').isDisabled(), true);
  }
  await button(page, '执行查询测试').click();
  await page.getByText('匹配执行证据已记录', { exact: true }).waitFor();
  if (!backend) assert.equal((await state(page)).publication, null);
  await screenshot(page, 'business-query-evidence-before-publication');
  await page.getByRole('checkbox', { name: '我已核对精确候选与执行证据，确认发布到测试环境', exact: true }).check();
  if (!backend) {
    await fault(page, '/business-capability-publications/candidates/' + ids.candidate + '/publish', 'POST', 'conflict');
    await button(page, '确认测试环境发布').click();
    await page.getByText(/前置条件不满足或修订已变化/).waitFor();
    assert.equal((await state(page)).publication, null);
    assert.equal(await page.getByRole('checkbox', { name: '我已核对精确候选与执行证据，确认发布到测试环境', exact: true }).isChecked(), true);
    await fault(page, '/business-capability-publications/candidates/' + ids.candidate + '/publish', 'POST', 'lost');
  }
  await button(page, '确认测试环境发布').click();
  if (!backend) {
    await page.getByText(/发布或停用响应尚未核实/).waitFor();
    await button(page, '重新读取发布').click();
    await button(page, '读取发布状态').click();
  }
  await page.getByText('测试环境发布已读取确认', { exact: true }).waitFor();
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
  await button(page, '创建智能体').click();
  const dialog = page.getByRole('dialog', { name: '创建业务智能体', exact: true });
  await dialog.getByRole('textbox', { name: '智能体名称', exact: true }).fill('生命周期页面验收 Agent');
  await dialog.getByRole('textbox', { name: '用途说明', exact: true }).fill('隔离合成数据验证 TEST 页面完整操作链');
  await button(dialog, '取消').click();
  await button(page, '创建智能体').click();
  assert.equal(await dialog.getByRole('textbox', { name: '智能体名称', exact: true }).inputValue(), '生命周期页面验收 Agent');
  if (!backend) {
    const expected = '当前创建者 ' + syntheticAccount + ' · ' + ids.actor + '（不代表归属授权）';
    await page.waitForFunction(value => [...document.querySelectorAll('input')].some(input => input.readOnly && input.value === value), expected);
    assert.equal(await dialog.getByRole('textbox', { name: '归属管理员', exact: true }).inputValue(), expected);
  }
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
  assert.equal(await button(page, '冻结用于测试环境').isDisabled(), true, 'model prerequisite must block freeze');
  await button(page, '交互与固定引用').click();
  const editor = page.getByRole('dialog', { name: '交互与固定引用', exact: true });
  const instruction = '请先明确选择业务；写操作需独立 Human 确认。';
  await editor.getByRole('textbox', { name: '交互指令', exact: true }).fill(instruction);
  await editor.getByRole('textbox', { name: '模型策略 ID', exact: true }).fill(ids.policy);
  await editor.getByRole('textbox', { name: '模型策略版本', exact: true }).fill(ids.policyVersion || '1');
  await button(editor, '添加补充知识引用').click();
  await editor.getByRole('textbox', { name: '知识资源 ID 1', exact: true }).fill(ids.knowledge || ids.policy);
  await editor.getByRole('textbox', { name: '知识版本 1', exact: true }).fill('1');
  if (!backend) {
    await fault(page, '/agents/' + ids.agent + '/draft', 'PUT', 'denied');
    await button(editor, '保存交互与引用').click();
    await editor.getByText(/403/).waitFor();
    assert.equal(await editor.getByRole('textbox', { name: '交互指令', exact: true }).inputValue(), instruction);
    await fault(page, '/agents/' + ids.agent + '/draft', 'PUT', 'conflict');
    await button(editor, '保存交互与引用').click();
    await editor.getByText(/409/).waitFor();
    await button(editor, '读取最新草稿并保留输入').click();
    await editor.getByText(/修订对比/).waitFor();
    assert.equal(await editor.getByRole('textbox', { name: '交互指令', exact: true }).inputValue(), instruction);
    await button(editor, '以最新草稿修订重新确认').click();
    await fault(page, '/agents/' + ids.agent + '/draft', 'PUT', 'lost');
  }
  await button(editor, '保存交互与引用').click();
  await editor.waitFor({ state: 'hidden' });
  await page.getByText(/补充知识引用可保存与冻结/).waitFor();
  await screenshot(page, 'agent-instructions-exact-references');
  await button(page, '交互与固定引用').click();
  assert.equal(await editor.getByRole('textbox', { name: '交互指令', exact: true }).inputValue(), instruction);
  assert.equal(await editor.getByRole('textbox', { name: '知识版本 1', exact: true }).inputValue(), '1');
  await button(editor, '移除补充引用 1').click();
  await button(editor, '保存交互与引用').click();
  await editor.waitFor({ state: 'hidden' });
  result.checks.push(backend ? 'Actual Agent page saves and reads back Instructions/model/Extra Knowledge exact references; knowledge runtime limitation is visible and user explicitly removes extra reference before runnable TEST' : 'Agent Instructions/model/Extra Knowledge exact references save and read back; knowledge runtime limitation visible; explicit remove before runnable TEST; draft conflict preserves inputs and accepts latest revision only explicitly');
  await button(page, '冻结用于测试环境').click();
  await button(page, '配置测试环境入口').waitFor();
  ids.version = new URL(page.url()).searchParams.get('version');
  assert.equal(await button(page, '确认提交智能体测试').count(), 0, 'freeze must not configure or test');
  await button(page, '配置测试环境入口').click();
  const config = page.getByRole('dialog', { name: '配置测试环境入口', exact: true });
  await config.getByRole('textbox', { name: '访问对象 ID', exact: true }).fill(ids.actor);
  await config.getByRole('textbox', { name: '测试环境人员受众 ID', exact: true }).fill(ids.actor);
  if (!backend) {
    await fault(page, '/agents/' + ids.agent + '/versions/' + ids.version + '/runtime-configuration', 'PUT', 'denied');
    await button(config, '保存测试环境入口').click();
    await config.getByText(/403/).waitFor();
    assert.equal(await config.getByRole('textbox', { name: '测试环境人员受众 ID', exact: true }).inputValue(), ids.actor);
    await fault(page, '/agents/' + ids.agent + '/versions/' + ids.version + '/runtime-configuration', 'PUT', 'lost');
  }
  await button(config, '保存测试环境入口').click();
  if (!backend) {
    await config.getByText(/写入结果待核实/).waitFor();
    assert.equal(await button(config, '保存测试环境入口').isDisabled(), true);
    await button(config, '读取本次配置结果').click();
  }
  await config.waitFor({ state: 'hidden' });
  await button(page, '确认提交智能体测试').waitFor();
  if (!backend) await savedAccounts(page, ids.actor);
  if (backend) ids.configuration = result.apiResponses.filter(row => row.method === 'PUT' && row.path.endsWith('/runtime-configuration') && row.status < 300).at(-1)?.body.id;
  else {
    await button(page, '配置测试环境入口').click();
    await fault(page, '/agents/' + ids.agent + '/versions/' + ids.version + '/runtime-configuration', 'PUT', 'conflict');
    await button(config, '保存测试环境入口').click();
    await config.getByText(/409/).waitFor();
    await button(config, '读取最新配置并保留输入').click();
    await config.getByText(/修订对比/).waitFor();
    const latestPeople = config.locator('p').filter({ hasText: '已保存最新人员账号：' });
    await latestPeople.getByText(syntheticAccount, { exact: true }).waitFor();
    assert((await latestPeople.innerText()).includes(ids.actor));
    await button(config, '以最新修订重新确认').click();
    await button(config, '保存测试环境入口').click();
    await config.waitFor({ state: 'hidden' });
  }
  assert.equal(await button(page, '确认启用测试环境').isDisabled(), true);
  result.checks.push(backend ? 'Actual Agent freeze opens exact version; explicit TEST Human audience and channel configuration; missing evidence blocks enable' : 'Frozen Agent navigates to exact version; explicit TEST Human audience/channel config; missing evidence blocks enable; rejected/uncertain/conflicting config never silently succeeds');
  await screenshot(page, 'agent-test-configured-not-enabled');
  const input = '读取本业务实例集合';
  await page.getByRole('textbox', { name: '测试输入', exact: true }).fill(input);
  if (!backend) {
    await fault(page, '/agent-runtime-configurations/' + ids.configuration + '/tests', 'POST', 'denied');
    await button(page, '确认提交智能体测试').click();
    await page.getByText(/本次请求明确被拒绝/).waitFor();
    assert.equal(await page.getByRole('textbox', { name: '测试输入', exact: true }).inputValue(), input);
    await fault(page, '/agent-runtime-configurations/' + ids.configuration + '/tests', 'POST', 'lost');
  }
  await button(page, '确认提交智能体测试').click();
  if (!backend) {
    await button(page, '核对同一测试申请').waitFor();
    const submitted = (await state(page)).calls.filter(row => row.path.endsWith('/tests') && row.path.startsWith('/agent-runtime-configurations')).at(-1);
    const savedStorage = await page.evaluate(() => Object.entries(sessionStorage).filter(([key]) => key !== 'test-lifecycle-ui-transport-v1'));
    assert.equal(JSON.stringify(savedStorage).includes(input), false, 'test recovery must not persist input plaintext');
    await page.reload();
    await page.getByRole('textbox', { name: '测试输入', exact: true }).waitFor();
    await savedAccounts(page, ids.actor);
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
    await page.getByText('测试已受理，等待后台执行器', { exact: true }).waitFor();
    assert.equal(await button(page, '确认启用测试环境').isDisabled(), true);
    await page.evaluate(() => window.testLifecycleFixture.outcome('outcome_unproven'));
    await button(page, '读取测试证据').click();
    await page.getByText('执行结果待核实', { exact: true }).waitFor();
    assert.equal(await button(page, '确认启用测试环境').isDisabled(), true);
    await screenshot(page, 'agent-test-unproven-not-enabled');
    await page.evaluate(() => window.testLifecycleFixture.outcome('passed'));
    await button(page, '读取测试证据').click();
  } else {
    await button(page, '读取测试证据').waitFor();
    for (let attempt = 0; attempt < 90; attempt++) {
      if (await page.getByText('所选查询测试通过', { exact: true }).count()) break;
      assert.equal(await button(page, '确认启用测试环境').isDisabled(), true);
      await button(page, '读取测试证据').click();
      await page.waitForTimeout(1000);
    }
  }
  await page.getByText('所选查询测试通过', { exact: true }).waitFor();
  assert.equal(await page.getByRole('textbox', { name: '测试输入', exact: true }).inputValue(), input, 'manual current readback must also restore the canonical claim input');
  await page.getByText(/保存的启用状态不保证当前可进入/).waitFor();
  await screenshot(page, 'agent-test-selected-query-passed');
  if (!backend) {
    await fault(page, '/agent-runtime-configurations/' + ids.configuration + '/deploy', 'POST', 'denied');
    await button(page, '确认启用测试环境').click();
    await page.getByText(/403/).waitFor();
    assert.equal((await state(page)).availability, null);
    await fault(page, '/agent-runtime-configurations/' + ids.configuration + '/deploy', 'POST', 'lost');
  }
  await button(page, '确认启用测试环境').click();
  if (!backend) {
    await page.getByText(/操作结果待核实/).waitFor();
    assert.equal(await button(page, '确认启用测试环境').isDisabled(), true);
    await button(page, '读取本次可用性结果').click();
  }
  await page.getByText(/保存的状态：已启用测试环境/).waitFor();
  await screenshot(page, 'agent-explicitly-enabled');
  if (!backend) await fault(page, '/agent-runtime-configurations/' + ids.configuration + '/disable', 'POST', 'lost');
  await button(page, '确认停用测试环境').click();
  if (!backend) { await page.getByText(/操作结果待核实/).waitFor(); await button(page, '读取本次可用性结果').click(); }
  await page.getByText(/保存的状态：已停用测试环境/).waitFor();
  if (backend) {
    const retainedRoute = new URL(page.url()).pathname + new URL(page.url()).search;
    const mutationCount = result.apiResponses.filter(row => row.method !== 'GET').length;
    await login(page, 'reader', retainedRoute);
    await page.getByText('所选查询测试通过', { exact: true }).waitFor();
    await page.getByText(/保存的状态：已停用测试环境/).waitFor();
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
  await button(page, '停用测试环境发布').waitFor();
  assert.equal(await button(page, '停用测试环境发布').isDisabled(), true);
  await page.getByRole('checkbox', { name: '确认停用此测试环境发布，保留历史事实', exact: true }).check();
  if (!backend) await fault(page, '/business-capability-publications/' + ids.publication + '/disable', 'POST', 'lost');
  await button(page, '停用测试环境发布').click();
  if (!backend) {
    await page.getByText(/发布或停用响应尚未核实/).waitFor();
    await button(page, '读取发布状态').click();
  }
  await page.getByText('测试环境发布已停用', { exact: true }).waitFor();
  result.checks.push(backend ? 'Actual Business page explicitly disables TEST publication while retaining publication and evidence' : 'Explicit Business TEST disable retains publication/evidence; lost disable result needs readback and cannot remain a green enabled state');
  await screenshot(page, 'business-disabled');
}
async function businessAction(page, ids) {
  const info = result.fixture;
  await navigate(page, '/businesses/' + ids.business + '/capabilities?version=' + ids.businessVersion);
  if (await button(page, '选择其他能力').count()) await button(page, '选择其他能力').click();
  await page.getByRole('combobox', { name: '冻结的业务能力', exact: true }).selectOption(info.action_capability_id);
  await button(page, '准备测试候选').click();
  await page.getByRole('combobox', { name: '同版本测试环境工作流部署', exact: true }).selectOption(info.deployment_id);
  await button(page, '读取目标与前置条件').click();
  await page.getByRole('checkbox', { name: '我确认执行此测试环境操作，可能产生隔离环境的业务事实', exact: true }).waitFor();
  assert.equal(await button(page, '确认提交操作测试').isDisabled(), true);
  const card = page.getByRole('heading', { name: '执行操作测试', exact: true }).locator('xpath=ancestor::section[contains(@class,"card")][1]');
  for (const input of await card.locator('input:not([type=checkbox]):not([readonly]), textarea:not([readonly])').all()) await input.fill('隔离 Action 页面验收');
  await page.getByRole('checkbox', { name: '我确认执行此测试环境操作，可能产生隔离环境的业务事实', exact: true }).check();
  await button(page, '确认提交操作测试').click();
  await button(page, '读取操作命令回执').waitFor();
  assert.equal(await page.getByText('匹配执行证据已记录', { exact: true }).count(), 0);
  for (let attempt = 0; attempt < 60; attempt++) {
    await button(page, '读取操作命令回执').click();
    if (await button(page, '记录匹配操作测试证据').count()) break;
    await page.waitForTimeout(500);
  }
  await button(page, '记录匹配操作测试证据').click();
  await page.getByText('匹配执行证据已记录', { exact: true }).waitFor();
  await page.getByRole('checkbox', { name: '我已核对精确候选与执行证据，确认发布到测试环境', exact: true }).check();
  await button(page, '确认测试环境发布').click();
  await page.getByText('测试环境发布已读取确认', { exact: true }).waitFor();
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
  assert.equal(await button(page, '确认测试环境发布').count(), 0);
  await screenshot(page, 'business-ungranted-identity-denied');
  result.checks.push('Separate synthetic ungranted Human is denied on the actual Business page; no mutation or implicit administrator authority');
  result.deniedIdentityCalls = calls;
  await context.close();
}
async function actionStorageCase(browser, method, recoveryPath) {
  const label = 'action-storage-' + method + '-' + recoveryPath;
  const context = await browser.newContext({ viewport: { width: 1448, height: 1086 }, reducedMotion: 'reduce' });
  await context.route('**/*', route => {
    const url = new URL(route.request().url());
    if (url.origin === origin) return route.continue();
    result.externalRequests.push(url.origin + url.pathname); return route.abort();
  });
  await context.addInitScript(() => {
    window.__testLifecycleUnhandled = [];
    window.addEventListener('unhandledrejection', event => window.__testLifecycleUnhandled.push(String(event.reason)));
  });
  const page = await context.newPage(); page.setDefaultTimeout(15000);
  page.on('pageerror', error => result.pageErrors.push(label + ': ' + error.message));
  const record = { method, recoveryPath, status: 'FAIL' };
  result.storageCases ??= []; result.storageCases.push(record);
  const captureRejections = async () => result.unhandledRejections.push(...await page.evaluate(() => window.__testLifecycleUnhandled.map(reason => reason)));
  try {
    await page.goto(origin + '/tests/test-lifecycle-ui-fixture.html');
    const ids = await page.evaluate(() => window.testLifecycleFixture.ids);
    await navigate(page, '/businesses/' + ids.business + '/capabilities?version=' + ids.businessVersion);
    await page.getByRole('combobox', { name: '冻结的业务能力', exact: true }).selectOption(ids.actionCapability);
    await button(page, '准备测试候选').click();
    const target = page.getByRole('combobox', { name: '同版本测试环境工作流部署', exact: true });
    await target.selectOption(ids.deployment);
    await button(page, '读取目标与前置条件').click();
    const input = page.getByRole('textbox', { name: '合成 Action 输入', exact: true });
    const value = '隔离存储故障原输入 ' + method + ' ' + recoveryPath;
    await input.fill(value);
    const confirmation = page.getByRole('checkbox', { name: '我确认执行此测试环境操作，可能产生隔离环境的业务事实', exact: true });
    await confirmation.check();
    await page.evaluate(method => window.testLifecycleFixture.rejectActionWithStorageFault(method), method);
    await button(page, '确认提交操作测试').click();
    await page.getByText(/无法核对或清除操作恢复记录/).waitFor();
    await page.getByText('提交字段不符合既有契约；请核对输入，未确认成功。', { exact: true }).waitFor();
    const actionCalls = async () => (await state(page)).calls.filter(row => row.path.endsWith('/action-tests') && row.method === 'POST');
    const calls = await actionCalls(); assert.equal(calls.length, 1);
    const original = calls[0].body;
    assert.deepEqual(original.fields, { [ids.actionField]: value }); assert.equal(original.kind, 'start'); assert.equal(original.deployment_id, ids.deployment); assert.equal(original.confirmed, true); assert.equal(typeof original.idempotency_key, 'string'); assert(original.idempotency_key.length > 0);
    const faultState = await page.evaluate(() => window.testLifecycleFixture.storageSnapshot());
    assert.equal(faultState.method, method); assert.equal(faultState.active, true); assert(faultState.hits > 0);
    assert.equal(faultState.marker, faultState.markerBeforeRejection, 'cleanup failure must not replace/remove original recovery record');
    assert.equal(JSON.parse(faultState.marker).key, original.idempotency_key);
    const { fields: _originalFields, ...originalMetadata } = original;
    assert.deepEqual(JSON.parse(faultState.marker).request, originalMetadata);
    assert.equal(faultState.marker.includes(value), false, 'recovery marker must not persist business input plaintext');
    assert.equal(await input.inputValue(), value);
    assert.equal(await input.isDisabled(), true); assert.equal(await target.isDisabled(), true);
    assert.equal(await button(page, '使用同一请求标识恢复操作').isDisabled(), true);
    assert.equal(await button(page, '确认提交操作测试').count(), 0);
    await page.getByRole('checkbox', { name: '我已核对精确候选与执行证据，确认发布到测试环境', exact: true }).check();
    assert.equal(await button(page, '确认测试环境发布').isDisabled(), true);
    const assertNoSuccess = async () => {
      for (const text of ['匹配执行证据已记录', '测试环境发布已读取确认', '命令状态：已成功']) assert.equal(await page.getByText(text, { exact: true }).count(), 0);
      assert.equal((await state(page)).evidence, null); assert.equal((await state(page)).publication, null);
      assert.equal((await page.locator('body').innerText()).includes('synthetic private storage failure'), false);
    };
    await assertNoSuccess();
    assert.equal(await button(page, '读取操作命令回执').count(), 0);
    record.rejected = { request: original, storage: faultState, input: await input.inputValue(), targetDisabled: true, inputDisabled: true, recoveryDisabled: true };
    await page.evaluate(() => window.scrollTo(0, 0)); await screenshot(page, label + '-rejected');
    await page.evaluate(() => window.testLifecycleFixture.restoreStorage());
    assert.equal((await page.evaluate(() => window.testLifecycleFixture.storageSnapshot())).marker, faultState.marker);
    assert.equal((await actionCalls()).length, 1, 'restoring storage must not submit automatically');
    if (recoveryPath !== 'reload') {
      await settleRecoveryReads(page);
      const beforeCheck = (await state(page)).calls.length;
      await button(page, recoveryPath === 'marker' ? '重新核对原请求标识' : '重新核对当前目标').click();
      await page.getByText(/当前授权、修订或前置条件拒绝了请求/).waitFor({ state: 'hidden' });
      if (recoveryPath === 'marker') assert.equal((await state(page)).calls.length, beforeCheck, 'checking the original marker must not request current target or POST');
      record.rechecked = { confirmed: await confirmation.isChecked(), confirmationDisabled: await confirmation.isDisabled(), recoveryDisabled: await button(page, '使用同一请求标识恢复操作').isDisabled(), input: await input.inputValue() };
      assert.equal(record.rechecked.input, value); assert.equal(await target.isDisabled(), true); assert.equal(await input.isDisabled(), true);
      if (record.rechecked.recoveryDisabled && record.rechecked.confirmationDisabled && !record.rechecked.confirmed) {
        record.status = 'BLOCKED_PRODUCT_DEADLOCK';
        await page.evaluate(() => window.scrollTo(0, 0)); await screenshot(page, label + '-deadlock');
        fs.writeFileSync(path.join(evidence, label + '-deadlock.txt'), await page.locator('body').innerText());
        await assertNoSuccess(); assert.equal((await actionCalls()).length, 1);
        return;
      }
      if (!await confirmation.isChecked()) await confirmation.check();
    } else {
      await captureRejections();
      await page.reload();
      await page.getByText(/存在待核实的操作请求/).waitFor();
      await button(page, '读取目标与前置条件').click();
      await input.waitFor(); assert.equal(await input.inputValue(), '', 'reload recovery must not hydrate plaintext from storage');
      await input.fill('不同输入不能创建动作'); await confirmation.check();
      await button(page, '使用同一请求标识恢复操作').click();
      await page.getByText(/恢复输入与原操作不一致/).waitFor();
      assert.equal((await actionCalls()).length, 1, 'mismatched recovered input must not reach transport');
      await input.fill(value);
    }
    await button(page, '使用同一请求标识恢复操作').click();
    await button(page, '读取操作命令回执').waitFor();
    const recoveredCalls = await actionCalls();
    assert.equal(recoveredCalls.length, 2); assert.deepEqual(recoveredCalls[1].body, original, 'recovery must preserve the complete original request and key');
    await page.getByText('已受理不代表执行通过；成功命令仍需独立记录测试证据。', { exact: true }).waitFor();
    await assertNoSuccess();
    await page.getByRole('checkbox', { name: '我已核对精确候选与执行证据，确认发布到测试环境', exact: true }).check();
    assert.equal(await button(page, '确认测试环境发布').isDisabled(), true);
    record.recovered = { request: recoveredCalls[1].body, storage: await page.evaluate(() => window.testLifecycleFixture.storageSnapshot()), acceptedOnly: true };
    const recoveredMarker = JSON.parse(record.recovered.storage.marker), originalMarker = JSON.parse(faultState.marker);
    for (const key of ['key', 'fingerprint', 'request']) assert.deepEqual(recoveredMarker[key], originalMarker[key], 'accepted recovery must preserve original ' + key);
    assert.equal(recoveredMarker.intent.id, ids.actionIntent); assert.equal(recoveredMarker.intent.command_id, ids.actionCommand); assert.equal(recoveredMarker.intent.input.idempotency_key, original.idempotency_key);
    assert.equal(record.recovered.storage.marker.includes(value), false, 'accepted recovery must not persist business input plaintext');
    record.status = 'PASS';
    await page.evaluate(() => window.scrollTo(0, 0)); await screenshot(page, label + '-same-key-accepted');
    result.checks.push('Business Action first 422 + sessionStorage.' + method + ' failure: original key/input retained, new Action blocked, ' + recoveryPath + ' recovery preserves exact request; accepted is not executed/published');
  } catch (error) {
    record.error = error.stack || String(error);
    await screenshot(page, label + '-failure').catch(() => {});
    fs.writeFileSync(path.join(evidence, label + '-failure.txt'), await page.locator('body').innerText().catch(() => 'unavailable'));
    throw error;
  } finally { await captureRejections().catch(error => result.observationErrors.push(label + ': ' + String(error))); await context.close(); }
}
async function taskActionRecoveryCase(browser, mode) {
  const label = 'task-action-' + mode;
  const context = await browser.newContext({ viewport: { width: 1448, height: 1086 }, reducedMotion: 'reduce' });
  await context.route('**/*', route => {
    const url = new URL(route.request().url());
    if (url.origin === origin) return route.continue();
    result.externalRequests.push(url.origin + url.pathname); return route.abort();
  });
  await context.addInitScript(() => {
    window.__testLifecycleUnhandled = [];
    window.addEventListener('unhandledrejection', event => window.__testLifecycleUnhandled.push(String(event.reason)));
  });
  const page = await context.newPage(); page.setDefaultTimeout(15000);
  page.on('pageerror', error => result.pageErrors.push(label + ': ' + error.message));
  const record = { mode, status: 'FAIL' }; result.taskRecoveryCases ??= []; result.taskRecoveryCases.push(record);
  const captureRejections = async () => result.unhandledRejections.push(...await page.evaluate(() => window.__testLifecycleUnhandled));
  try {
    await page.goto(origin + '/tests/test-lifecycle-ui-fixture.html');
    const ids = await page.evaluate(() => window.testLifecycleFixture.ids);
    const actionPath = '/business-capability-publications/candidates/' + ids.taskCandidate + '/action-tests';
    const markerKey = 'business-test-action:' + ids.actor + ':' + ids.taskCandidate;
    const readMarker = async () => page.evaluate(key => sessionStorage.getItem(key), markerKey);
    const calls = async () => (await state(page)).calls.filter(row => row.path === actionPath && row.method === 'POST');
    const assertUnproven = async () => {
      for (const text of ['匹配执行证据已记录', '测试环境发布已读取确认', '命令状态：已成功']) assert.equal(await page.getByText(text, { exact: true }).count(), 0);
      assert.equal((await state(page)).evidence, null); assert.equal((await state(page)).publication, null);
      await page.getByRole('checkbox', { name: '我已核对精确候选与执行证据，确认发布到测试环境', exact: true }).check();
      assert.equal(await button(page, '确认测试环境发布').isDisabled(), true);
    };
    if (mode === 'new-entry-denied') await page.evaluate(() => window.testLifecycleFixture.taskAccess({ denyInteraction: true }));
    await navigate(page, '/businesses/' + ids.business + '/capabilities?version=' + ids.businessVersion);
    await page.getByRole('combobox', { name: '冻结的业务能力', exact: true }).selectOption(ids.taskCapability);
    await page.getByRole('combobox', { name: '已声明的人员任务节点', exact: true }).selectOption(ids.taskNode);
    await button(page, '准备测试候选').click();
    await page.getByRole('textbox', { name: '平台人员任务 ID', exact: true }).fill(ids.task);
    await button(page, '读取目标与前置条件').click();
    if (mode === 'new-entry-denied') {
      await page.getByText(/当前身份未获此项独立测试环境权限/).first().waitFor();
      await page.getByText('当前目标读取未通过', { exact: true }).waitFor();
      await page.getByText('当前目标读取未通过', { exact: true }).waitFor();
      assert.equal(await readMarker(), null); assert.equal((await calls()).length, 0); assert.equal((await state(page)).taskEffectCount ?? 0, 0);
      assert.equal(await button(page, '确认提交操作测试').count(), 0); assert.equal(await button(page, '使用同一请求标识恢复操作').count(), 0);
      await assertUnproven();
      record.status = 'PASS'; record.effectCount = 0;
      await screenshot(page, label);
      result.checks.push('Task Action without a recovery marker: current interaction 403 does not expose a submit control or create an effect');
      return;
    }
    const input = page.getByRole('textbox', { name: '合成 Action 输入', exact: true });
    const comment = page.getByRole('textbox', { name: '处理意见', exact: true });
    const value = '原任务合成字段 ' + mode, opinion = '原审批意见 ' + mode;
    await input.fill(value); await comment.fill(opinion);
    const confirmation = page.getByRole('checkbox', { name: '我确认执行此测试环境操作，可能产生隔离环境的业务事实', exact: true });
    await confirmation.check();
    await fault(page, actionPath, 'POST', 'lost');
    await button(page, '确认提交操作测试').click();
    await page.getByText(/未取得可信回执，结果待核实/).waitFor();
    const originalCalls = await calls(); assert.equal(originalCalls.length, 1);
    const original = originalCalls[0].body;
    assert.deepEqual(original.fields, { [ids.actionField]: value }); assert.equal(original.comment, opinion);
    assert.equal(original.kind, 'task_action'); assert.equal(original.task_id, ids.task); assert.equal(original.action, 'approve'); assert.equal(original.expected_revision, 4); assert.equal(original.target_user_id, null); assert.equal(original.confirmed, true); assert.equal(typeof original.idempotency_key, 'string'); assert(original.idempotency_key.length > 0);
    const marker = await readMarker(); assert(marker); assert.equal(JSON.parse(marker).key, original.idempotency_key);
    assert.equal(marker.includes(value), false); assert.equal(marker.includes(opinion), false);
    assert.equal((await state(page)).taskEffectCount, 1); await assertUnproven();
    assert.equal(await button(page, '读取操作命令回执').count(), 0);
    record.original = { request: original, marker, effectCount: 1 };
    await captureRejections(); await page.reload();
    await page.getByText(/存在待核实的操作请求/).waitFor();
    await button(page, '读取目标与前置条件').click();
    await page.getByText(/当前身份未获此项独立测试环境权限/).first().waitFor();
      await page.getByText('当前目标读取未通过', { exact: true }).waitFor();
    await page.getByText('当前目标读取未通过', { exact: true }).waitFor();
    await input.waitFor(); await comment.waitFor();
    assert.equal(await input.inputValue(), ''); assert.equal(await comment.inputValue(), '');
    assert.equal(await page.getByRole('textbox', { name: '平台人员任务 ID', exact: true }).isDisabled(), true);
    await input.fill('不同字段应阻断'); await comment.fill(opinion); await confirmation.check();
    await button(page, '使用同一请求标识恢复操作').click();
    await page.getByText(/恢复输入与原操作不一致/).waitFor(); assert.equal((await calls()).length, 1); assert.equal(await readMarker(), marker);
    await input.fill(value); await comment.fill('不同意见应阻断');
    await button(page, '使用同一请求标识恢复操作').click();
    await page.getByText(/恢复输入与原操作不一致/).waitFor(); assert.equal((await calls()).length, 1); assert.equal(await readMarker(), marker);
    await comment.fill(opinion);
    await screenshot(page, label + '-interaction-403-recovery-form');
    if (mode === 'replay-denied') await page.evaluate(() => window.testLifecycleFixture.taskAccess({ denyReplay: true }));
    await button(page, '使用同一请求标识恢复操作').click();
    if (mode === 'replay-denied') {
      await page.getByText(/当前授权、修订或前置条件拒绝了请求/).waitFor();
      assert.equal(await button(page, '读取操作命令回执').count(), 0); assert.equal(await readMarker(), marker);
      assert.equal(await input.inputValue(), value); assert.equal(await comment.inputValue(), opinion);
      assert.equal(await button(page, '确认提交操作测试').count(), 0); assert.equal(await button(page, '使用同一请求标识恢复操作').isDisabled(), true);
      const deniedCalls = await calls(); assert.equal(deniedCalls.length, 2); assert.deepEqual(deniedCalls[1].body, original);
      record.denied = { request: deniedCalls[1].body, marker: await readMarker(), effectCount: (await state(page)).taskEffectCount, transportReply: (await state(page)).taskResponses.filter(row => row.path === actionPath).at(-1) };
      assert.equal(record.denied.effectCount, 1); assert.equal(record.denied.transportReply.status, 403); assert.equal(record.denied.transportReply.delivered, true);
      await assertUnproven(); await screenshot(page, label + '-authoritative-403');
      await page.evaluate(() => window.testLifecycleFixture.taskAccess({ denyReplay: false }));
      await settleRecoveryReads(page);
      const beforeCheck = (await state(page)).calls.length;
      await button(page, '重新核对原请求标识').click();
      await page.getByText(/当前授权、修订或前置条件拒绝了请求/).waitFor({ state: 'hidden' });
      assert.equal((await state(page)).calls.length, beforeCheck, 'marker recheck after restored admission must perform no HTTP request');
      assert.equal(await readMarker(), marker); assert.equal((await state(page)).taskEffectCount, 1);
      await page.getByText('当前目标读取未通过', { exact: true }).waitFor();
      await button(page, '使用同一请求标识恢复操作').click();
    }
    await button(page, '读取操作命令回执').waitFor();
    await page.getByText('已受理不代表执行通过；成功命令仍需独立记录测试证据。', { exact: true }).waitFor();
    const acceptedMarker = await readMarker();
    assert.equal(acceptedMarker.includes(value), false); assert.equal(acceptedMarker.includes(opinion), false);
    const recovered = JSON.parse(acceptedMarker), before = JSON.parse(marker);
    for (const key of ['key', 'fingerprint', 'request']) assert.deepEqual(recovered[key], before[key]);
    assert.equal(recovered.intent.id, ids.taskIntent); assert.equal(recovered.intent.command_id, ids.taskCommand); assert.equal(recovered.intent.input.idempotency_key, original.idempotency_key);
    const restoredCalls = await calls(); assert.equal(restoredCalls.length, mode === 'replay-denied' ? 3 : 2); for (const call of restoredCalls) assert.deepEqual(call.body, original);
    assert.equal((await state(page)).taskEffectCount, 1); await assertUnproven();
    record.recovered = { request: restoredCalls.at(-1).body, marker: await readMarker(), effectCount: (await state(page)).taskEffectCount, transportReply: (await state(page)).taskResponses.filter(row => row.path === actionPath).at(-1) };
    assert.equal(record.recovered.transportReply.status, 202);
    assert.equal(record.recovered.transportReply.delivered, true);
    record.status = 'PASS'; await screenshot(page, label + '-result');
    result.checks.push('Task Action lost response + current interaction 403: Frozen schema recovery rejects changed fields/comment locally, preserves complete original revision 4/body/key, and ' + (mode === 'replay-denied' ? 'honors authoritative replay 403, then locally rechecks original marker before explicit same-key recovery when admission is restored' : 'returns the original intent') + '; exactly one synthetic transport effect, no execution/publication success claimed');
  } catch (error) {
    record.error = error.stack || String(error); await screenshot(page, label + '-failure').catch(() => {});
    fs.writeFileSync(path.join(evidence, label + '-failure.txt'), await page.locator('body').innerText().catch(() => 'unavailable'));
    throw error;
  } finally { await captureRejections().catch(error => result.observationErrors.push(label + ': ' + String(error))); await context.close(); }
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
    result.browserVersion = browser.version();
    if (['storage', 'recovery', 'task-recovery'].includes(result.phase)) {
      assert(!backend, 'storage fault phase requires the isolated transport fixture');
      if (result.phase !== 'task-recovery') for (const method of ['getItem', 'removeItem']) for (const recoveryPath of ['same-page', 'reload']) await actionStorageCase(browser, method, recoveryPath);
      if (result.phase !== 'task-recovery') await actionStorageCase(browser, 'getItem', 'marker');
      if (result.phase !== 'storage') for (const mode of ['resume', 'replay-denied', 'new-entry-denied']) await taskActionRecoveryCase(browser, mode);
      assert.deepEqual(result.pageErrors, []); assert.deepEqual(result.unhandledRejections, []); assert.deepEqual(result.observationErrors, []); assert.deepEqual(result.externalRequests, []);
      assert.deepEqual((result.storageCases ?? []).filter(row => row.status !== 'PASS'), [], 'storage recovery must remain operable without forcing disabled controls');
      assert.deepEqual((result.taskRecoveryCases ?? []).filter(row => row.status !== 'PASS'), [], 'Task Action recovery must preserve original provenance and authoritative rejection');
      result.status = 'PASS_WITH_LIMITATIONS';
      result.limitations = ['PUBLIC_UI_SERVICE_TRANSPORT_DOUBLE_ONLY; synthetic 422, 403, lost responses and Storage prototype exceptions in isolated Chrome; effect counts are fixture counters; no real backend, database, workflow, model or external channel claim'];
      return;
    }
    const context = await browser.newContext({ viewport: { width: 1448, height: 1086 }, reducedMotion: 'reduce' });
    await context.exposeBinding('recordUnhandled', (_source, reason) => result.unhandledRejections.push(String(reason)));
    await context.addInitScript(() => window.addEventListener('unhandledrejection', event => { void window.recordUnhandled(String(event.reason)); }));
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
        result.apiResponses.push({ method: response.request().method(), path: new URL(response.url()).pathname, status: response.status(), request: response.request().postDataJSON(), body });
      });
      await login(page, 'reader', '/businesses/' + info.business_id + '/capabilities');
      ids = { actor: info.actor_id, business: info.business_id, businessVersion: info.business_version_id, capability: info.capability_id, candidate: info.candidate_id, policy: info.model_policy.resource_id, policyVersion: info.model_policy.version };
    } else {
      await page.goto(origin + '/tests/test-lifecycle-ui-fixture.html');
      ids = await page.evaluate(() => window.testLifecycleFixture.ids);
    }
    if (result.phase === 'mixed-conversation') {
      assert(backend, 'mixed Conversation requires the actual isolated API');
      result.boundary = 'REAL_HTTP_POSTGRESQL_GATEWAY_S3_SYNTHETIC_IDENTITY_MODEL_WORKFLOW_PORTS';
      await require('./frontend-mixed-conversation-browser.cjs')({ browser, page, ids, result, origin, button, navigate, login, screenshot, business, businessAction, createAgent });
      assert.deepEqual(result.pageErrors, []); assert.deepEqual(result.unhandledRejections, []); assert.deepEqual(result.externalRequests, []);
      result.status = 'PASS_WITH_LIMITATIONS'; result.ids = ids; return;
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
    if (result.sourceChangedDuringRun.length || result.frontendArtifactChangedDuringRun) {
      result.status = 'FAIL'; result.error = [result.error, 'Source or frontend artifact changed during browser validation'].filter(Boolean).join('\n'); process.exitCode = 1;
    }
    fs.writeFileSync(path.join(evidence, 'server.log'), log);
    fs.writeFileSync(path.join(evidence, 'report.json'), JSON.stringify(result, null, 2) + '\n');
    console.log(JSON.stringify({ status: result.status, evidence, checks: result.checks, error: result.error }, null, 2));
  }
}
main().catch(() => { process.exitCode = 1; });
