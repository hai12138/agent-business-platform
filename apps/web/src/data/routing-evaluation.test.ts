import { expect, it } from 'vitest';
import type { FrozenAgentVersion } from './agent-assembly';
import type { AgentTestConfiguration } from './agent-runtime-test';
import type { CapabilityResultRow } from './business-testing';
import { DataError } from './contracts';
import {
  RoutingEvaluationClient, evaluationErrorText, evaluationRequestError, passRate, seedCapabilities, seedCases, effectiveVerdict, followUpFor } from './routing-evaluation';

const u = (n: number) => 'a7700000-0000-4000-8000-' + String(n).padStart(12, '0');
const digest = 'ab'.repeat(32);
const cap = (n: number) => ({ publication_id: u(n), candidate_id: u(n), digest, business_id: u(1), business_version_id: u(2), business_hash: digest, capability_id: u(100 + n), capability_version: '1' });
const version = { id: u(3), agent_id: u(4), revision: 1, capabilities: [cap(10), cap(11), cap(12)], configuration: { publication_ids: [u(10), u(11), u(12)] } } as unknown as FrozenAgentVersion;
const configuration = { id: u(5), revision: 2, digest, version, channels: ['web'] } as unknown as AgentTestConfiguration;
const rows: CapabilityResultRow[] = [
  { capabilityId: u(110), name: '发起招聘', kind: 'Action', published: true, enabled: true, testId: null, publishedAt: null, operation: 'start' },
  { capabilityId: u(111), name: '查询招聘进度', kind: 'Query', published: true, enabled: true, testId: null, publishedAt: null, operation: null },
  { capabilityId: u(112), name: '初试面试', kind: 'Action', published: true, enabled: true, testId: null, publishedAt: null, operation: 'approve' },
];
const run = (cases: unknown[] = [{ utterance: 'a', expected_publication_id: u(10) }]) => ({ id: u(50), configuration_id: u(5), channel: 'web', created_at: '2026-11-11T00:00:00Z', cases });
const summary = (over: Record<string, unknown> = {}) => ({ total: 1, passed: 0, failed: 0, error: 0, pending: 1, by_capability: [], negatives: { total: 0, passed: 0 }, ...over });

it('seeds positive cases per capability kind plus negatives with distinct utterances', () => {
  const capabilities = seedCapabilities(version, rows);
  expect(capabilities.map(item => item.name)).toEqual(['发起招聘', '查询招聘进度', '初试面试']);
  const cases = seedCases('招聘', capabilities);
  expect(cases).toEqual([
    { utterance: '我要发起招聘', expectedPublicationId: u(10), followUp: '我要新建一个招聘申请' },
    { utterance: '帮我新建一个招聘', expectedPublicationId: u(10), followUp: '我要新建一个招聘申请' },
    { utterance: '查一下招聘的进度', expectedPublicationId: u(11), followUp: '查一下我提交的招聘现在到哪一步了' },
    { utterance: '初试面试', expectedPublicationId: u(12) },
    { utterance: '今天天气怎么样', expectedPublicationId: null },
    { utterance: '帮我写一首诗', expectedPublicationId: null },
  ]);
  expect(new Set(cases.map(item => item.utterance)).size).toBe(cases.length);
});

it('posts the exact configuration revision and trimmed cases, then validates the returned run', async () => {
  const calls: { path: string; method?: string; body?: unknown }[] = [];
  const client = new RoutingEvaluationClient({ request: async (path, method, body) => { calls.push({ path, method, body }); return run([{ utterance: '查进度', expected_publication_id: u(10) }, { utterance: '天气', expected_publication_id: null }]); } });
  const created = await client.request(configuration, 'web', [{ utterance: ' 查进度 ', expectedPublicationId: u(10) }, { utterance: '天气', expectedPublicationId: null }], 'routing-eval:k1');
  expect(created.id).toBe(u(50));
  expect(calls).toEqual([{ path: '/agent-runtime-configurations/' + u(5) + '/routing-evaluations', method: 'POST', body: { expected_configuration_revision: 2, channel: 'web', idempotency_key: 'routing-eval:k1', cases: [{ utterance: '查进度', expected_publication_id: u(10) }, { utterance: '天气', expected_publication_id: null }] } }]);
});

it.each([
  ['empty', []],
  ['duplicate', [{ utterance: 'a', expectedPublicationId: u(10) }, { utterance: ' a ', expectedPublicationId: null }]],
  ['no positive', [{ utterance: 'a', expectedPublicationId: null }]],
  ['foreign capability', [{ utterance: 'a', expectedPublicationId: u(99) }]],
  ['blank', [{ utterance: '  ', expectedPublicationId: u(10) }]],
  ['too long', [{ utterance: 'x'.repeat(2001), expectedPublicationId: u(10) }]],
  ['too many', Array.from({ length: 1001 }, (_, index) => ({ utterance: 'u' + index, expectedPublicationId: u(10) }))],
])('refuses to send %s cases', async (_name, cases) => {
  let sent = 0;
  const client = new RoutingEvaluationClient({ request: async () => { sent++; return run(); } });
  await expect(client.request(configuration, 'web', cases, 'k')).rejects.toBeInstanceOf(DataError);
  expect(sent).toBe(0);
});

it('rejects a run for another configuration and a malformed channel key', async () => {
  const other = new RoutingEvaluationClient({ request: async () => ({ ...run(), configuration_id: u(6) }) });
  await expect(other.request(configuration, 'web', [{ utterance: 'a', expectedPublicationId: u(10) }], 'k')).rejects.toBeInstanceOf(DataError);
  const client = new RoutingEvaluationClient({ request: async () => run() });
  await expect(client.request(configuration, 'web', [{ utterance: 'a', expectedPublicationId: u(10) }], 'bad key')).rejects.toBeInstanceOf(DataError);
  await expect(client.request(configuration, 'h5', [{ utterance: 'a', expectedPublicationId: u(10) }], 'k')).rejects.toBeInstanceOf(DataError);
});

it('reads a readback and checks results against the run and summary', async () => {
  const body = { run: run([{ utterance: 'a', expected_publication_id: u(10) }, { utterance: 'b', expected_publication_id: null }]), state: 'running',
    results: [{ case_index: 0, verdict: 'passed', outcome: 'single_match', selected_publication_ids: [u(10)], error_code: null, presented_publication_ids: [u(10)], category: 'passed' }],
    summary: summary({ total: 2, passed: 1, pending: 1, by_capability: [{ publication_id: u(10), total: 1, passed: 1 }], negatives: { total: 1, passed: 0 } }) };
  const client = new RoutingEvaluationClient({ request: async () => body });
  const readback = await client.read(u(50));
  expect(readback.state).toBe('running');
  expect(readback.results[0]).toMatchObject({ caseIndex: 0, verdict: 'passed', selectedPublicationIds: [u(10)] });
  expect(passRate(readback.summary)).toBe(100);
  for (const broken of [
    { ...body, results: [{ ...body.results[0], case_index: 5 }] },
    { ...body, results: [{ ...body.results[0], verdict: 'error' }] },
    { ...body, summary: { ...body.summary, pending: 0 } },
    { ...body, state: 'done' },
    { ...body, run: { ...body.run, id: u(51) } },
  ]) await expect(new RoutingEvaluationClient({ request: async () => broken }).read(u(50))).rejects.toBeInstanceOf(DataError);
});

it('lists runs of this configuration only and maps error codes to Chinese', async () => {
  const items = [{ run: run(), summary: summary(), state: 'pending' }];
  expect(await new RoutingEvaluationClient({ request: async () => items }).list(configuration)).toHaveLength(1);
  await expect(new RoutingEvaluationClient({ request: async () => [{ ...items[0], run: { ...run(), configuration_id: u(9) } }] }).list(configuration)).rejects.toBeInstanceOf(DataError);
  expect(evaluationErrorText('routing_failed')).toBe('识别过程出错');
  expect(evaluationErrorText('whatever_unknown')).toBe('识别过程出错');
  expect(evaluationRequestError(new Error('routing_evaluation_duplicate_utterance'))).toBe('用例话术不能重复');
  expect(evaluationRequestError(new Error('boom'))).toBe('自动测试未能提交，请稍后重试');
});

it('builds follow-ups per CR 5m templates and sends them with the request', async () => {
  expect(followUpFor('招聘', { publicationId: u(1), name: 'x', kind: 'Action', operation: 'task_action', stepName: '初试', taskAction: 'approve' })).toBe('「初试」这一步我要批准，处理我当前的这条待办');
  expect(followUpFor('招聘', { publicationId: u(1), name: 'x', kind: 'Action', operation: 'task_action', stepName: '初试', taskAction: 'claim' })).toBe('「初试」这一步我要认领，处理我当前的这条待办');
  expect(followUpFor('招聘', { publicationId: u(1), name: 'x', kind: 'Action', operation: 'task_action', stepName: '初试', taskAction: 'submit' })).toBe('「初试」这一步我要提交，处理我当前的这条待办');
  expect(followUpFor('招聘', { publicationId: u(1), name: 'x', kind: 'Action', operation: 'instances' })).toBeUndefined();
});

it('decodes effective verdicts, overrides and follow-up fields and keeps old payloads valid', () => {
  expect(effectiveVerdict({ caseIndex: 0, verdict: 'failed', outcome: null, selectedPublicationIds: [], errorCode: null, presentedPublicationIds: [], category: 'not_recognized' })).toBe('failed');
  expect(effectiveVerdict({ caseIndex: 0, verdict: 'failed', verdictEffective: 'manual_passed', outcome: null, selectedPublicationIds: [], errorCode: null, presentedPublicationIds: [], category: 'not_recognized' })).toBe('manual_passed');
});

it('reads a case conversation and posts a message and an override with exact paths and bodies', async () => {
  const calls: { path: string; method?: string; body?: unknown }[] = [];
  const client = new RoutingEvaluationClient({ request: async (path, method, body) => {
    calls.push({ path, method, body });
    if (path.endsWith('/conversation')) return { items: [{ turn_id: u(70), kind: 'initial', user_text: '你好', state: 'completed', response_text: '请补充', outcome: 'clarification_required', selected_names: [], clarification: '哪一步？' }, { turn_id: u(71), kind: 'chat', user_text: '再来', state: 'pending' }] };
    if (path.endsWith('/messages')) return { turn_id: u(71) };
    return { id: u(72) };
  } });
  const items = await client.conversation(u(50), 2);
  expect(items.map(item => [item.kind, item.state, item.outcome, item.clarification])).toEqual([['initial', 'completed', 'clarification_required', '哪一步？'], ['chat', 'pending', null, null]]);
  expect(await client.postMessage(u(50), 2, ' 再来 ', 'k1')).toBe(u(71));
  await client.override(u(50), 2, 'pass', ' 理由 ', 'k2');
  expect(calls.map(call => [call.method ?? 'GET', call.path.replace(u(50), 'RUN')])).toEqual([['GET', '/routing-evaluations/RUN/cases/2/conversation'], ['POST', '/routing-evaluations/RUN/cases/2/messages'], ['POST', '/routing-evaluations/RUN/cases/2/override']]);
  expect(calls[1].body).toEqual({ text: '再来', idempotency_key: 'k1' });
  expect(calls[2].body).toEqual({ action: 'pass', reason: '理由', idempotency_key: 'k2' });
  await expect(client.override(u(50), 2, 'pass', '   ', 'k3')).rejects.toThrow();
  await expect(client.postMessage(u(50), 2, '', 'k4')).rejects.toThrow();
});

it('decodes follow-up rounds of a readback and posts the repair rollback with the base version', async () => {
  const calls: { path: string; method?: string; body?: unknown }[] = [];
  const client = new RoutingEvaluationClient({
    request: async (path, method, body) => {
      calls.push({ path, method, body });
      if (path.endsWith('/repair-rollback')) {
        return { agent_version_id: u(70), agent_revision: 6, configuration_id: u(71), configuration_revision: 1, reused: false, cases: [{ utterance: '原话', expected_publication_id: u(10) }], restored_case_indexes: [0], left_unreverted: [{ kind: 'capability_added', publication_id: u(12), business_version_id: null }] };
      }
      return { run: { ...run(), agent_version_id: u(3) }, results: [], summary: summary(), state: 'running', follow_ups: [{ case_index: 0, round: 1, kind: 'candidate_choice', text: '就「X」那一条' }] };
    },
  });
  const read = await client.read(u(50));
  expect(read.followUps).toEqual([{ caseIndex: 0, round: 1, kind: 'candidate_choice', text: '就「X」那一条' }]);
  expect(read.run.agentVersionId).toBe(u(3));
  const result = await client.rollbackRepair(u(50), u(3), 'repair-rollback:k');
  expect(calls.at(-1)).toEqual({ path: '/routing-evaluations/' + u(50) + '/repair-rollback', method: 'POST', body: { base_agent_version_id: u(3), idempotency_key: 'repair-rollback:k' } });
  expect(result.cases[0].utterance).toBe('原话');
  expect(result.restoredCaseIndexes).toEqual([0]);
  expect(result.leftUnreverted[0]).toEqual({ kind: 'capability_added', publicationId: u(12), businessVersionId: null });
  await expect(client.rollbackRepair(u(50), u(3), 'bad key!')).rejects.toBeInstanceOf(DataError);
});

it('sends the generated test values so the platform can answer field questions', async () => {
  const calls: { body?: unknown }[] = [];
  const client = new RoutingEvaluationClient({ request: async (_path, _method, body) => { calls.push({ body }); return run(); } });
  await client.request(configuration, 'web', [{ utterance: 'a', expectedPublicationId: u(10) }], 'k1', { [u(77)]: '测试-意见' });
  expect((calls[0].body as { field_values: unknown }).field_values).toEqual({ [u(77)]: '测试-意见' });
  await client.request(configuration, 'web', [{ utterance: 'a', expectedPublicationId: u(10) }], 'k2');
  expect(calls[1].body).not.toHaveProperty('field_values');
});

it('decodes the server release gate of a listed run and rejects a malformed one', async () => {
  const item = (gate: unknown) => ({ run: run(), summary: summary(), state: 'completed', gate });
  const ok = new RoutingEvaluationClient({ request: async () => [item({ passed: false, rate_percent: 80, uncovered_publication_ids: [u(10)], has_negative: false, manual_passed: 1 })] });
  const listed = await ok.list(configuration);
  expect(listed[0].gate).toEqual({ passed: false, ratePercent: 80, uncoveredPublicationIds: [u(10)], hasNegative: false, manualPassed: 1 });
  const bad = new RoutingEvaluationClient({ request: async () => [item({ passed: 'yes' })] });
  await expect(bad.list(configuration)).rejects.toBeInstanceOf(DataError);
  const none = new RoutingEvaluationClient({ request: async () => [item(undefined)] });
  expect((await none.list(configuration))[0].gate).toBeUndefined();
});

it.each([51, 1000])('sends a test set of %i cases', async count => {
  const sent: unknown[] = [];
  const client = new RoutingEvaluationClient({ request: async (_path, _method, body) => { sent.push(body); return run(); } });
  const cases = Array.from({ length: count }, (_, index) => ({ utterance: 'u' + index, expectedPublicationId: u(10) }));
  await client.request(configuration, 'web', cases, 'k').catch(() => undefined);
  expect((sent[0] as { cases: unknown[] }).cases).toHaveLength(count);
});

it('reads the progress and results of a 1000-case run, and refuses a result index beyond the run', async () => {
  const cases = Array.from({ length: 1000 }, (_, index) => ({ utterance: 'u' + index, expected_publication_id: u(10) }));
  const results = Array.from({ length: 120 }, (_, index) => ({ case_index: index, verdict: 'passed', outcome: 'single_match', selected_publication_ids: [u(10)], error_code: null, presented_publication_ids: [u(10)], category: 'passed' }));
  const body = { run: run(cases), state: 'running', results, summary: summary({ total: 1000, passed: 120, pending: 880, by_capability: [{ publication_id: u(10), total: 1000, passed: 120 }] }) };
  const readback = await new RoutingEvaluationClient({ request: async () => body }).read(u(50));
  expect(readback.run.cases).toHaveLength(1000);
  expect(readback.results).toHaveLength(120);
  expect(readback.summary.total - readback.summary.pending).toBe(120);
  const beyond = { ...body, results: [{ ...results[0], case_index: 1000 }] };
  await expect(new RoutingEvaluationClient({ request: async () => beyond }).read(u(50))).rejects.toBeInstanceOf(DataError);
});

it('sends a retest whose cases repeat and may all be negative (it repeats failures of its source run)', async () => {
  const bodies: unknown[] = [];
  const repeated = [{ utterance: '天气', expectedPublicationId: null, sourceCaseIndex: 4 }, { utterance: '天气', expectedPublicationId: null, sourceCaseIndex: 4 }];
  const client = new RoutingEvaluationClient({ request: async (_path, _method, body) => { bodies.push(body); return run([{ utterance: '天气', expected_publication_id: null }, { utterance: '天气', expected_publication_id: null }]); } });
  await client.request(configuration, 'web', repeated, 'retest:k', {}, u(50));
  expect(bodies[0]).toMatchObject({ purpose: 'retest', retest_of: u(50), cases: [{ source_case_index: 4 }, { source_case_index: 4 }] });
});

it('reads the server release gate, carried or not, and nothing when there is none', async () => {
  const gate = { passed: true, rate_percent: 95, observed_at: '2026-12-19T00:00:00Z', uncovered_publication_ids: [], has_negative: true, manual_passed: 0 };
  const paths: string[] = [];
  const answer = (value: unknown) => new RoutingEvaluationClient({ request: async (path: string) => { paths.push(path); return value; } });
  expect(await answer({ run_id: u(70), version_id: u(71), revision: 7, created_at: '2026-12-19T00:00:00Z', carried: true, gate }).releaseGate(configuration))
    .toEqual({ runId: u(70), versionId: u(71), revision: 7, carried: true, gate: { passed: true, ratePercent: 95, uncoveredPublicationIds: [], hasNegative: true, manualPassed: 0 } });
  expect(paths).toEqual(['/agent-runtime-configurations/' + u(5) + '/routing-gate']);
  expect(await answer(null).releaseGate(configuration)).toBeUndefined();
  await expect(answer({ run_id: u(70), version_id: u(71), revision: 7, carried: 'yes', gate }).releaseGate(configuration)).rejects.toThrow();
});
