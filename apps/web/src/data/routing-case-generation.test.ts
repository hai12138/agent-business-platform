import { expect, it } from 'vitest';
import type { FrozenAgentVersion } from './agent-assembly';
import type { AgentTestConfiguration } from './agent-runtime-test';
import { DataError } from './contracts';
import {
  RoutingCaseGenerationClient, casesFromGeneration, decodeGeneration, fittingPositives, generateInCalls, generationCountValid, generationErrorText, generationRequestError, generationTotal,
  mergeGeneratedCalls, planGenerationCalls, type GeneratedCases, type GenerationReadback,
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

it('bounds counts so that capabilities × positives + negatives stays within 1000', () => {
  expect(generationTotal(3, 3, 4)).toBe(13);
  expect(generationCountValid(3, 3, 4)).toBe(true);
  expect(generationCountValid(9, 5, 6)).toBe(true); // 51 cases: several calls, no longer refused
  expect(generationCountValid(20, 10, 800)).toBe(true); // exactly 1000
  expect(generationCountValid(20, 10, 801)).toBe(false); // 1001
  expect(generationCountValid(50, 20, 0)).toBe(true);
  expect(generationCountValid(50, 21, 0)).toBe(false);
  expect(generationCountValid(3, 0, 4)).toBe(false);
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
  expect(fittingPositives(16, 4)).toBe(3);
  expect(generationCountValid(16, fittingPositives(16, 4), 4)).toBe(true);
  expect(fittingPositives(5, 4)).toBe(3);
  expect(fittingPositives(400, 4)).toBe(2);
  expect(fittingPositives(1000, 4)).toBe(1);
});

const ids = (count: number) => Array.from({ length: count }, (_, index) => u(100 + index));

it('plans calls that each stay within one model call, and together reach the wanted counts', () => {
  expect(planGenerationCalls(3, 3, 4)).toEqual([{ positives: 3, negatives: 4 }]);
  const plan = planGenerationCalls(10, 10, 20);
  expect(plan.length).toBeGreaterThan(1);
  for (const call of plan) {
    expect(call.positives).toBeGreaterThanOrEqual(1);
    expect(call.positives).toBeLessThanOrEqual(5);
    expect(call.negatives).toBeLessThanOrEqual(10);
    expect(10 * call.positives + call.negatives).toBeLessThanOrEqual(50);
  }
  expect(plan.reduce((sum, call) => sum + call.positives, 0)).toBeGreaterThanOrEqual(10);
  expect(plan.reduce((sum, call) => sum + call.negatives, 0)).toBe(20);
  expect(planGenerationCalls(60, 3, 4)).toEqual([]); // more targets than one call can hold
  expect(planGenerationCalls(1, 1000, 0)).toHaveLength(200);
});

const callCases = (targets: string[], positives: number, negatives: number, tag: string): GeneratedCases => ({
  positives: targets.flatMap(target => Array.from({ length: positives }, (_, index) => ({ publicationId: target, utterance: tag + target.slice(-3) + '-' + index }))),
  negatives: Array.from({ length: negatives }, (_, index) => tag + 'n' + index),
});

it('merges calls: duplicates by text are dropped and the counts are exactly those asked for', () => {
  const targets = ids(2);
  const first = callCases(targets, 5, 3, 'a'), second = callCases(targets, 5, 3, 'a'), third = callCases(targets, 5, 3, 'b');
  const merged = mergeGeneratedCalls([first, second, third], 7, 5);
  expect(merged.positives.filter(item => item.publicationId === targets[0])).toHaveLength(7);
  expect(merged.positives.filter(item => item.publicationId === targets[1])).toHaveLength(7);
  expect(new Set(merged.positives.map(item => item.utterance)).size).toBe(14);
  expect(merged.negatives).toHaveLength(5);
  expect(new Set(merged.negatives).size).toBe(5);
});

function fakeDeps(targets: string[], options: { failCall?: number } = {}) {
  const requests: { positives: number; negatives: number; key: string }[] = [];
  const progress: [number, number][] = [];
  let reads = 0;
  return {
    requests, progress,
    deps: {
      request: async (positives: number, negatives: number, key: string) => { requests.push({ positives, negatives, key }); return { id: 'run-' + requests.length }; },
      read: async (id: string): Promise<GenerationReadback> => {
        reads += 1;
        const index = Number(id.slice(4)), call = requests[index - 1];
        const run = { id, configurationId: 'c', positivesPerCapability: call.positives, negativeCount: call.negatives };
        if (reads % 2 === 1) return { run, state: 'pending', cases: null, errorCode: null };
        if (options.failCall === index) return { run, state: 'failed', cases: null, errorCode: 'routing_case_generation_failed' };
        return { run, state: 'completed', cases: callCases(targets, call.positives, call.negatives, 'k' + index + '-'), errorCode: null };
      },
      wait: async () => undefined,
      progress: (done: number, total: number) => { progress.push([done, total]); },
      cancelled: () => false,
    },
  };
}

it('generates 120 cases in several sequential calls of at most 50, each with its own key, merged and deduplicated', async () => {
  const targets = ids(10);
  const { deps, requests, progress } = fakeDeps(targets);
  const outcome = await generateInCalls(deps, 10, 10, 20, 'routing-cases:t');
  expect(outcome.failure).toBeUndefined();
  expect(requests.length).toBe(outcome.calls);
  expect(requests.length).toBeGreaterThan(2);
  expect(new Set(requests.map(item => item.key)).size).toBe(requests.length);
  for (const request of requests) expect(10 * request.positives + request.negatives).toBeLessThanOrEqual(50);
  expect(outcome.cases.positives).toHaveLength(100);
  expect(outcome.cases.negatives).toHaveLength(20);
  expect(casesFromGeneration(outcome.cases)).toHaveLength(120);
  expect(progress.at(-1)).toEqual([requests.length, requests.length]);
});

it('stops at a failed call, keeps what the earlier calls produced and never retries', async () => {
  const targets = ids(10);
  const { deps, requests } = fakeDeps(targets, { failCall: 2 });
  const outcome = await generateInCalls(deps, 10, 10, 20, 'routing-cases:t');
  expect(outcome.failure).toEqual({ call: 2, text: generationErrorText('routing_case_generation_failed') });
  expect(requests).toHaveLength(2);
  expect(outcome.done).toBe(1);
  expect(outcome.cases.positives).toHaveLength(50);
  expect(outcome.cases.negatives).toHaveLength(0);
});

it('a rejected request also stops the run with its Chinese message', async () => {
  const { deps } = fakeDeps(ids(2));
  deps.request = async () => { throw new Error('routing_case_generation_in_progress'); };
  const outcome = await generateInCalls(deps, 2, 3, 4, 'routing-cases:t');
  expect(outcome.failure?.call).toBe(1);
  expect(outcome.failure?.text).toContain('已有一次用例生成正在进行');
  expect(outcome.cases.positives).toHaveLength(0);
});

it('says 1000 in the limit message', () => {
  expect(generationErrorText('routing_case_generation_count_invalid')).toContain('生成数量超过 1000 条上限');
});
