// Actual App/HTTP/PostgreSQL validation. Identity, model and external Workflow ports are synthetic.
const assert = require('node:assert/strict');

module.exports = async function runMixed({ browser, page, ids, result, origin, button, navigate, login, screenshot, business, businessAction, createAgent }) {
  const info = async () => {
    const response = await fetch(origin + '/__test_fixture/info'); assert.equal(response.status, 200);
    const value = await response.json(); assert.deepEqual(value.worker_errors, {}); return value;
  };
  const responses = predicate => result.apiResponses.filter(predicate);
  const offerWrites = () => responses(row => row.method === 'POST' && row.path.endsWith('/action-offers'));
  const confirmWrites = () => responses(row => row.method === 'POST' && row.path.endsWith('/confirm'));
  const fresh = await info();
  assert.deepEqual(fresh.ordinary_action_counts, { offers: 0, confirmations: 0, executions: 0, test_results: 0 }, 'mixed browser validation requires its own untouched fixture');
  result.freshFixtureCounts = fresh.ordinary_action_counts;
  await business(page, ids);
  await businessAction(page, ids);
  ids.actionPublication = responses(row => row.path.endsWith('/publish') && row.status < 300 && row.body?.candidate_id === result.fixture.action_candidate_id).at(-1)?.body.id;
  assert(ids.actionPublication);
  await createAgent(page, ids);
  const saved = responses(row => row.method === 'PUT' && row.path === '/v1/agents/' + ids.agent + '/draft' && row.status < 300).at(-1)?.body;
  assert.deepEqual([...saved.configuration.publication_ids].sort(), [ids.publication, ids.actionPublication].sort());
  await button(page, '交互与固定引用').click();
  const editor = page.getByRole('dialog', { name: '交互与固定引用', exact: true });
  await editor.getByRole('textbox', { name: '交互 Instructions', exact: true }).fill('通过独立 Human 确认执行 TEST Action。');
  await editor.getByRole('textbox', { name: '模型策略 ID', exact: true }).fill(ids.policy);
  await editor.getByRole('textbox', { name: '模型策略版本', exact: true }).fill(ids.policyVersion);
  await button(editor, '保存交互与引用').click(); await editor.waitFor({ state: 'hidden' });
  await button(page, '冻结用于 TEST').click(); await button(page, '配置 TEST 入口').waitFor();
  ids.version = new URL(page.url()).searchParams.get('version');
  await button(page, '配置 TEST 入口').click();
  const config = page.getByRole('dialog', { name: '配置 TEST 入口', exact: true });
  await config.getByRole('textbox', { name: '访问对象 ID', exact: true }).fill(ids.actor);
  await config.getByRole('textbox', { name: 'TEST Human 受众 ID', exact: true }).fill(ids.actor);
  await button(config, '保存 TEST 入口').click(); await config.waitFor({ state: 'hidden' });
  ids.configuration = responses(row => row.method === 'PUT' && row.path.endsWith('/runtime-configuration') && row.status < 300).at(-1)?.body.id;
  assert(ids.configuration); assert.equal(await button(page, '确认启用 TEST').isDisabled(), true);
  await page.getByRole('textbox', { name: '测试输入', exact: true }).fill('读取本业务实例集合');
  await button(page, '确认提交 Agent TEST').click(); await button(page, '读取测试证据').waitFor();
  for (let attempt = 0; attempt < 90; attempt++) {
    if (await page.getByText('所选 Query 测试通过', { exact: true }).count()) break;
    assert.equal(await button(page, '确认启用 TEST').isDisabled(), true);
    await button(page, '读取测试证据').click(); await page.waitForTimeout(1000);
  }
  await page.getByText('所选 Query 测试通过', { exact: true }).waitFor();
  const execution = responses(row => row.path.startsWith('/v1/agent-runtime-tests/') && row.body?.state === 'passed').at(-1)?.body;
  assert.equal(execution?.result.coverage.kind, 'selected_query');
  assert.equal(execution.result.coverage.capability.publication_id, ids.publication);
  assert.equal(execution.claim.capabilities.length, 2);
  result.selectedQueryEvidence = execution;
  await button(page, '确认启用 TEST').click(); await page.getByText(/保存的状态：已启用 TEST/).waitFor();
  await screenshot(page, 'mixed-agent-selected-query-enabled');
  result.checks.push('Fresh mixed Query+Action Agent is assembled/frozen through real pages; retained selected_query evidence explicitly enables TEST without claiming Action pass coverage');

  const before = await info(); result.ordinaryAction = { before };
  const unchangedEffects = value => {
    for (const name of ['confirmations', 'executions', 'test_results']) assert.equal(value.ordinary_action_counts[name], before.ordinary_action_counts[name]);
    assert.equal(value.synthetic_workflow_start_count, before.synthetic_workflow_start_count);
  };
  await navigate(page, '/portal'); await button(page, '进入对话').click();
  await page.getByRole('textbox', { name: '消息', exact: true }).waitFor();
  const conversationRoute = new URL(page.url()).pathname + new URL(page.url()).search;
  ids.conversation = new URL(page.url()).searchParams.get('conversation');
  const created = responses(row => row.method === 'POST' && row.path === '/v1/conversations' && row.status < 300).at(-1)?.body;
  assert.equal(created?.id, ids.conversation); assert.equal(created.mode, 'runtime'); assert.equal(created.agent_id, ids.agent);
  assert.equal(await button(page, '确认执行').isDisabled(), true);
  await page.getByRole('textbox', { name: '消息', exact: true }).fill('synthetic-start-process 我在文字中说确认，但仍需单独 Human 确认。');
  await button(page, '发送').click(); await button(page, '生成动作确认').waitFor({ timeout: 100000 });
  unchangedEffects(await info()); assert.equal(await button(page, '确认执行').isDisabled(), true);
  const panel = page.getByRole('heading', { name: '发起前核对', exact: true }).locator('xpath=ancestor::section[contains(@class,"card")][1]');
  const inputs = panel.locator('input:not([type=checkbox]):not([readonly]), textarea:not([readonly])');
  assert(await inputs.count() > 0, 'real declared Start fields are required for the normalization regression');
  const normalized = '隔离普通 Action 输入', raw = '\u0085\u00a0\u2003\u202f\u3000  ' + normalized + '  \u3000\u202f\u2003\u00a0\u0085';
  for (const input of await inputs.all()) { await input.fill(raw); assert.equal(await input.inputValue(), raw); }
  await button(page, '生成动作确认').click(); await button(page, '修改申请信息').waitFor();
  assert.equal(await page.getByText('动作确认摘要与当前输入不一致', { exact: true }).count(), 0);
  const initialOffer = offerWrites().at(-1); assert.equal(initialOffer.status, 201);
  assert(Object.keys(initialOffer.request.fields).length > 0);
  assert(Object.values(initialOffer.request.fields).every(value => value === normalized));
  assert.deepEqual(initialOffer.body.request, initialOffer.request, 'the retained offer must exactly match the normalized request');
  const unconfirmed = await info(); unchangedEffects(unconfirmed);
  assert.equal(unconfirmed.ordinary_action_counts.offers, before.ordinary_action_counts.offers + 1);
  await page.getByText('待你确认，尚未执行', { exact: true }).waitFor();
  await screenshot(page, 'ordinary-unicode-normalized-unconfirmed');
  result.normalization = { rawInput: raw, request: initialOffer.request, retainedOffer: initialOffer.body };

  // A separate fresh synthetic Human cannot read/confirm this owner's prepared Conversation.
  const deniedContext = await browser.newContext({ viewport: { width: 1448, height: 1086 }, reducedMotion: 'reduce' });
  await deniedContext.exposeBinding('recordUnhandled', (_source, reason) => result.unhandledRejections.push(String(reason)));
  await deniedContext.addInitScript(() => window.addEventListener('unhandledrejection', event => { void window.recordUnhandled(String(event.reason)); }));
  await deniedContext.route('**/*', route => {
    const url = new URL(route.request().url()); if (url.origin === origin) return route.continue();
    result.externalRequests.push(url.origin + url.pathname); return route.abort();
  });
  const deniedPage = await deniedContext.newPage(); deniedPage.setDefaultTimeout(15000);
  deniedPage.on('pageerror', error => result.pageErrors.push(error.message));
  const deniedCalls = [];
  deniedPage.on('response', response => { if (response.url().startsWith(origin + '/v1/')) deniedCalls.push({ path: new URL(response.url()).pathname, method: response.request().method(), status: response.status() }); });
  try {
    await login(deniedPage, 'admin', conversationRoute);
    await deniedPage.getByText('服务请求失败（403）', { exact: true }).first().waitFor();
    assert(deniedCalls.some(row => row.path.startsWith('/v1/conversations/') && row.status === 403));
    assert.equal(deniedCalls.filter(row => row.method !== 'GET').length, 0);
    assert.equal(await button(deniedPage, '确认执行').isDisabled(), true);
    unchangedEffects(await info()); await screenshot(deniedPage, 'ordinary-other-human-owner-denied');
    result.ordinaryDeniedOwner = { calls: deniedCalls };
  } finally { await deniedContext.close(); }
  await button(page, '修改申请信息').click(); await button(page, '生成动作确认').waitFor();
  assert.equal(await button(page, '确认执行').isDisabled(), true); unchangedEffects(await info());
  await button(page, '生成动作确认').click(); await button(page, '修改申请信息').waitFor();
  unchangedEffects(await info()); assert.equal(confirmWrites().length, 0, 'chat text, offers and editing must not confirm an Action');
  result.checks.push('Unicode-space nonempty fields produce a real 201 matching offer; messages/preparation/editing and a separate non-owner 403 produce no confirmation or effect');

  // Drop only the actual successful confirmation response. The backend still commits its own real cause.
  let dropped;
  const confirmationRoute = origin + '/v1/conversation-action-offers/*/confirm';
  await page.route(confirmationRoute, async route => {
    if (dropped) return route.continue();
    const response = await route.fetch();
    dropped = { request: route.request().postDataJSON(), status: response.status(), body: await response.json() };
    await route.abort('failed');
  });
  await button(page, '确认执行').click();
  await page.getByText(/输入已锁定，只可恢复同一确认/).waitFor();
  assert.equal(dropped?.status, 201); assert.equal(dropped.request.confirmed, true);
  assert.equal(await page.getByText('当前回执已成功', { exact: true }).count(), 0);
  assert.equal(await button(page, '修改申请信息').isDisabled(), true);
  await screenshot(page, 'ordinary-confirmation-response-lost-not-success');
  await button(page, '确认执行').click();
  await page.getByText('当前回执已成功', { exact: true }).waitFor({ timeout: 100000 });
  await page.unroute(confirmationRoute);
  const confirmation = confirmWrites().filter(row => row.status === 201).at(-1);
  assert(confirmation); assert.deepEqual(confirmation.request, dropped.request); assert.deepEqual(confirmation.body, dropped.body);
  const invocation = confirmation.body;
  const receipt = responses(row => row.path === '/v1/conversation-action-invocations/' + invocation.id + '/receipt' && row.status === 200 && row.body?.result.state === 'succeeded').at(-1)?.body;
  assert(receipt); assert.equal(receipt.invocation_ref, invocation.id); assert.equal(receipt.execution_id, invocation.execution_id); assert.equal(receipt.trace_id, invocation.trace_id);
  result.observedReceiptStates = [...new Set(responses(row => row.path === '/v1/conversation-action-invocations/' + invocation.id + '/receipt' && row.status === 200).map(row => row.body?.result.state))];
  let after;
  for (let attempt = 0; attempt < 40; attempt++) { after = await info(); if (after.ordinary_action_deliveries[invocation.id]) break; await page.waitForTimeout(250); }
  assert.equal(after.ordinary_action_counts.confirmations, before.ordinary_action_counts.confirmations + 1);
  assert.equal(after.ordinary_action_counts.executions, before.ordinary_action_counts.executions + 1);
  assert.equal(after.ordinary_action_counts.test_results, before.ordinary_action_counts.test_results);
  assert.equal(after.synthetic_workflow_start_count, before.synthetic_workflow_start_count + 1);
  assert.equal(after.ordinary_action_deliveries[invocation.id].status, 'success');
  assert.equal(after.ordinary_action_deliveries[invocation.id].gateway_payload_sha256, execution.result.gateway_payload_sha256);
  result.ordinaryAction = { before, unconfirmed, droppedConfirmation: dropped, invocation, receipt, after, conversationRoute, selectedQueryEvidenceUnchanged: true };
  await screenshot(page, 'ordinary-action-real-runtime-receipt');
  const mutations = responses(row => row.method !== 'GET').length;
  await login(page, 'reader', conversationRoute); await page.getByText('当前回执已成功', { exact: true }).waitFor();
  assert.equal(responses(row => row.method !== 'GET').length, mutations, 'history readback must not resubmit messages, confirmations or actions');
  await screenshot(page, 'ordinary-action-retained-history');
  await navigate(page, '/testing?agent=' + ids.agent + '&version=' + ids.version);
  await button(page, '确认停用 TEST').click(); await page.getByText(/保存的状态：已停用 TEST/).waitFor();
  await navigate(page, conversationRoute); await page.getByText('服务请求失败（403）', { exact: true }).first().waitFor();
  await screenshot(page, 'ordinary-history-denied-after-test-disable');
  result.checks.push('Explicit ordinary Human confirmation survives actual response-body loss with the identical key/body and one real Gateway/S3 execution; succeeded receipt/history are retained; no Agent passing result is created; TEST disable denies later history reads');
  result.limitations = ['Gateway, HTTP, PostgreSQL and S3 journal are real; identity/model/Workflow external ports are synthetic; no paid model or external channel execution', 'Browser proves ordinary Start Action with nonempty normalized string fields; TaskAction comments, nulls, dates, numeric fields, attachments and same-Human mid-flight grant revocation are not browser-proven', 'Separate non-owner denial and local edit-before-confirm are verified; editing an offer is not a backend cancellation or rollback', 'Ordinary Action execution is separate from selected_query Agent TEST evidence; no Action-only Agent pass or PROD claim', 'Local 655c4ac continuation with the reviewed normalization fix; not combined validation with the integration coordinator branch'];
};
