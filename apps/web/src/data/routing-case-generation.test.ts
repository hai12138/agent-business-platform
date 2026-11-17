import { expect, it } from 'vitest';
import type { FrozenAgentVersion } from './agent-assembly';
import type { AgentTestConfiguration } from './agent-runtime-test';
import { DataError } from './contracts';
import {
  RoutingCaseGenerationClient, casesFromGeneration, decodeGeneration, fittingPositives, generationCountValid, generationErrorText, generationRequestError, generationTotal,
} from './routing-case-generation';

const u = (n: number) => 'a7a00000-0000-4000-8000-' + String(n).padStart(12, '0');
const capabilities = Array.from({ length: 3 }, (_, index) => ({ publication_id: u(10 + index) }));
const version = { id: u(3), agent_id: u(4), revision: 1, capabilities, configuration: { publication_ids: capabilities.map(item => item.publication_id) } } as unknown as FrozenAgentVersion;
const configuration = { id: u(5), revision: 2, digest: 'ab'.repeat(32), version, channels: ['web'] } as unknown as AgentTestConfiguration;
const generation = (over: Record<string, unknown> = {}) => ({ id: u(50), configuration_id: u(5), positives_per_capability: 3, negative_count: 4, ...over });
const completed = {
  generation: generation(), state: 'completed',
  result: { positives: [{ publication_id: u(10), utterance: '我要发起招聘' }, { publication_id: u(11), utterance: '查一下进度' }], negatives: ['今天天气怎么样'], error_code: null },
};

it('bounds counts so that capabilities × positives + negatives stays within 50', () => {
  expect(generationTotal(3, 3, 4)).toBe(13);
  expect(generationCountValid(3, 3, 4)).toBe(true);
  expect(generationCountValid(9, 5, 5)).toBe(true);
  expect(generationCountValid(9, 5, 6)).toBe(false);
  expect(generationCountValid(3, 0, 4)).toBe(false);
  expect(generationCountValid(3, 6, 4)).toBe(false);
  expect(generationCountValid(3, 3, 11)).toBe(false);
  expect(generationCountValid(3, 3, -1)).toBe(false);
  expect(generationCountValid(0, 3, 4)).toBe(false);
});

it('posts the exact configuration revision and counts, then validates the returned run', async () => {
  const calls: { path: string; method?: string; body?: unknown }[] = [];
  const client = new RoutingCaseGenerationClient({ request: async (path, method, body) => { calls.push({ path, method, body }); return generation(); } });
  expect((await client.request(configuration, 'web', 3, 4, 'routing-cases:k1')).id).toBe(u(50));
  expect(calls).toEqual([{ path: '/agent-runtime-configurations/' + u(5) + '/routing-case-generations', method: 'POST', body: { expected_configuration_revision: 2, channel: 'web', positives_per_capability: 3, negative_count: 4, idempotency_key: 'routing-cases:k1' } }]);
});

it.each([
  ['positives too high', 6, 4, 'k'],
  ['positives zero', 0, 4, 'k'],
  ['negatives too high', 3, 11, 'k'],
  ['total over 50', 5, 36, 'k'],
  ['bad key', 3, 4, 'bad key'],
])('refuses to send %s', async (_name, positives, negatives, key) => {
  let sent = 0;
  const client = new RoutingCaseGenerationClient({ request: async () => { sent++; return generation(); } });
  await expect(client.request(configuration, 'web', positives, negatives, key)).rejects.toBeInstanceOf(DataError);
  expect(sent).toBe(0);
});

it('rejects a run for another configuration or with other counts, and an unsupported channel', async () => {
  await expect(new RoutingCaseGenerationClient({ request: async () => generation({ configuration_id: u(6) }) }).request(configuration, 'web', 3, 4, 'k')).rejects.toBeInstanceOf(DataError);
  await expect(new RoutingCaseGenerationClient({ request: async () => generation({ negative_count: 5 }) }).request(configuration, 'web', 3, 4, 'k')).rejects.toBeInstanceOf(DataError);
  await expect(new RoutingCaseGenerationClient({ request: async () => generation() }).request(configuration, 'h5', 3, 4, 'k')).rejects.toBeInstanceOf(DataError);
});

it('reads pending, completed and failed generations and turns completed results into cases', async () => {
  const read = (value: unknown) => new RoutingCaseGenerationClient({ request: async () => value }).read(u(50), configuration);
  expect((await read({ generation: generation(), state: 'pending', result: null })).state).toBe('pending');
  const done = await read(completed);
  expect(casesFromGeneration(done.cases!)).toEqual([
    { utterance: '我要发起招聘', expectedPublicationId: u(10) },
    { utterance: '查一下进度', expectedPublicationId: u(11) },
    { utterance: '今天天气怎么样', expectedPublicationId: null },
  ]);
  const failed = await read({ generation: generation(), state: 'failed', result: { positives: [], negatives: [], error_code: 'routing_case_generation_output_invalid' } });
  expect(failed).toMatchObject({ state: 'failed', cases: null, errorCode: 'routing_case_generation_output_invalid' });
});

it.each([
  ['foreign capability', { ...completed, result: { ...completed.result, positives: [{ publication_id: u(99), utterance: '办理' }] } }],
  ['blank utterance', { ...completed, result: { ...completed.result, negatives: ['  '] } }],
  ['state without result', { generation: generation(), state: 'completed', result: null }],
  ['failed without code', { generation: generation(), state: 'failed', result: { positives: [], negatives: [], error_code: null } }],
  ['unknown state', { ...completed, state: 'done' }],
  ['no positives', { ...completed, result: { ...completed.result, positives: [] } }],
])('rejects a malformed readback: %s', (_name, value) => {
  expect(() => decodeGeneration(value, new Set([u(10), u(11), u(12)]))).toThrow(DataError);
});

it('maps stable codes to Chinese and never shows raw codes', () => {
  expect(generationErrorText('routing_case_generation_model_unavailable')).toContain('业务分析');
  expect(generationErrorText('routing_case_generation_output_invalid')).toContain('数量不足');
  expect(generationErrorText('something_unknown')).toBe('模型生成失败，请稍后重试');
  expect(generationRequestError(new Error('routing_case_generation_model_unavailable'))).toContain('业务分析');
  expect(generationRequestError(new Error('boom'))).toBe('用例生成未能提交，请稍后重试');
});

it('defaults the positives so the whole generation fits within the case limit', () => {
  expect(fittingPositives(16, 4)).toBe(2);
  expect(generationCountValid(16, fittingPositives(16, 4), 4)).toBe(true);
  expect(generationCountValid(16, 3, 4)).toBe(false);
  expect(fittingPositives(5, 4)).toBe(3);
  expect(fittingPositives(60, 4)).toBe(1);
});
