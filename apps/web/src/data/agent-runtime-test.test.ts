import { describe, expect, it } from 'vitest';
import type { FrozenAgentVersion } from './agent-assembly';
import { AgentRuntimeTestClient, decodeAgentEntryPolicy, testChannels, unusableKnowledge, type AgentTestConfiguration } from './agent-runtime-test';
import { DataError, HttpResponseError } from './contracts';

const id = 'a1100000-0000-4000-8000-000000000001', other = 'a1100000-0000-4000-8000-000000000002', digest = 'ab'.repeat(32);
const capability = { publication_id: id, candidate_id: id, digest, business_id: id, business_version_id: id, business_hash: digest, capability_id: id, capability_version: '1' };
const version: FrozenAgentVersion = { id, agent_id: id, revision: 3, integrity_hash: digest, actor_id: id, trace_id: id, frozen_at: '2026-10-03T00:00:00Z', capabilities: [capability], configuration: { name: '精确 Agent', description: '', instruction: '', model_policy: { resource_id: id, version: '1' }, publication_ids: [id], extra_knowledge: [], channel_intent: ['web', 'h5'], router: { mode: 'authorized_intent', ambiguous: 'clarify', no_match: 'clarify' } } };
const configuration: AgentTestConfiguration = { id, revision: 2, digest, version, channels: ['web', 'h5'], policy: { access: { kind: 'users', user_ids: [id] }, test_audience_user_ids: [id], channels: ['web', 'h5'] } };
const claim = { id, configuration_id: id, configuration_revision: 2, configuration_digest: digest, agent_id: id, agent_version_id: id, agent_hash: digest, actor_id: id, environment: 'TEST', channel: 'h5', user_input: '读取当前事项', idempotency_key: 'same-test', integrity_hash: digest, trace_id: id, model_evidence_hash: digest, capabilities: [capability], model_evidence: { policy: { resource_id: id, version: '1' }, pool: 'agent_runtime', task: 'intent_classification', environment: 'TEST', evidence_kind: 'test_adapter' } };
const attempt = { id, claim_id: id, claim_hash: digest, conversation_id: id, turn_id: id, actor_id: id, trace_id: id };
const dispatch = { claim_id: id, attempt_id: id, invocation_id: id, invocation_hash: digest, actor_id: id, trace_id: id };
const result = { id, state: 'passed', claim_id: id, claim_hash: digest, attempt_id: id, conversation_id: id, turn_id: id, invocation_id: id, invocation_hash: digest, model_evidence_hash: digest, actor_id: id, trace_id: id, integrity_hash: digest, coverage: { kind: 'selected_query', channel: 'h5', capability } };

it('requests only the exact Agent configuration and reads its selected Query evidence', async () => {
  const calls: { path: string; method?: string; body?: unknown }[] = [];
  const client = new AgentRuntimeTestClient({ request: async (path, method, body) => {
    calls.push({ path, method, body });
    return method === 'POST' ? claim : { claim, attempt, dispatch, result, state: 'passed', source_matches_current_configuration: true };
  } });
  expect((await client.request(configuration, id, 'h5', '  读取当前事项 ', 'same-test')).id).toBe(id);
  expect((await client.read(id, configuration, id))).toMatchObject({ state: 'passed', resultId: id, coverage: 'selected_query', matches: true });
  expect(calls).toEqual([{ path: '/agent-runtime-configurations/' + id + '/tests', method: 'POST', body: { expected_configuration_revision: 2, channel: 'h5', user_input: '读取当前事项', idempotency_key: 'same-test' } }, { path: '/agent-runtime-tests/' + id, method: undefined, body: undefined }]);
});

it.each(['agent', 'version', 'owner', 'revision', 'digest', 'input', 'key', 'capability', 'model'])('rejects a substituted %s request source', async mismatch => {
  const altered = structuredClone(claim);
  if (mismatch === 'agent') altered.agent_id = other;
  if (mismatch === 'version') altered.agent_version_id = other;
  if (mismatch === 'owner') altered.actor_id = other;
  if (mismatch === 'revision') altered.configuration_revision++;
  if (mismatch === 'digest') altered.configuration_digest = 'cd'.repeat(32);
  if (mismatch === 'input') altered.user_input = '另一输入';
  if (mismatch === 'key') altered.idempotency_key = 'other-test';
  if (mismatch === 'capability') altered.capabilities[0].publication_id = other;
  if (mismatch === 'model') altered.model_evidence.policy.version = '2';
  const client = new AgentRuntimeTestClient({ request: async () => altered });
  await expect(client.request(configuration, id, 'h5', claim.user_input, claim.idempotency_key)).rejects.toMatchObject({ code: 'validation', message: '智能体测试来源或证据关联无效' });
});

it('keeps real provider evidence distinct and rejects unknown evidence kinds', async () => {
  const real = structuredClone(claim); real.model_evidence.evidence_kind = 'real_provider';
  expect((await new AgentRuntimeTestClient({ request: async () => real }).request(configuration, id, 'h5', claim.user_input, claim.idempotency_key)).modelEvidence).toBe('real_provider');
  const unknown = structuredClone(claim); unknown.model_evidence.evidence_kind = 'provider_quality';
  await expect(new AgentRuntimeTestClient({ request: async () => unknown }).request(configuration, id, 'h5', claim.user_input, claim.idempotency_key)).rejects.toMatchObject({ code: 'validation' });
});

it('keeps requested, unproven and stale-configuration results distinct from current passing evidence', async () => {
  for (const state of ['requested', 'outcome_unproven', 'passed']) {
    const client = new AgentRuntimeTestClient({ request: async () => ({ claim, attempt: state === 'requested' ? null : attempt, dispatch: state === 'requested' ? null : dispatch, result: state === 'passed' ? result : null, state, source_matches_current_configuration: false }) });
    const view = await client.read(id, configuration, id);
    expect(view.state).toBe(state); expect(view.matches).toBe(false);
    expect(view.resultId).toBe(state === 'passed' ? id : undefined);
  }
});

it.each(['missing', 'other-result', 'other-attempt', 'other-coverage'])('rejects fabricated passed evidence: %s', async mismatch => {
  const row = { claim, attempt, dispatch, result: structuredClone(result) as typeof result | null, state: 'passed', source_matches_current_configuration: true };
  if (mismatch === 'missing') row.result = null;
  else if (mismatch === 'other-result') row.result!.claim_id = other;
  else if (mismatch === 'other-attempt') row.result!.attempt_id = other;
  else row.result!.coverage.capability.publication_id = other;
  const client = new AgentRuntimeTestClient({ request: async () => row });
  await expect(client.read(id, configuration, id)).rejects.toMatchObject({ code: 'validation' });
});

it('does not invent an absent configuration or accept a configuration for another version', async () => {
  expect(await new AgentRuntimeTestClient({ request: async () => null }).configuration(version)).toBeNull();
  const client = new AgentRuntimeTestClient({ request: async () => ({ id, revision: 2, digest, agent_id: id, agent_version_id: other, agent_hash: digest, environment: 'TEST', policy: { channels: ['web'] } }) });
  await expect(client.configuration(version)).rejects.toMatchObject({ code: 'validation' });
});

const configurationRow = { id, revision: 2, digest, agent_id: id, agent_version_id: id, agent_hash: digest, environment: 'TEST', policy: configuration.policy };
const availabilityRow = { configuration_id: id, configuration_revision: 2, configuration_digest: digest, agent_id: id, agent_version_id: id, agent_hash: digest,
  claim_id: id, claim_hash: digest, result_id: id, result_hash: digest, model_evidence_hash: digest, capabilities: [capability], environment: 'TEST', enabled: true, revision: 1, actor_id: id, trace_id: id, changed_at: '2026-10-10T00:00:00Z', integrity_hash: digest };
const readbackRow = { claim, attempt, dispatch, result, state: 'passed', source_matches_current_configuration: true };
async function passing() { return new AgentRuntimeTestClient({ request: async () => readbackRow }).read(id, configuration, id); }

it('saves the complete explicit entry policy and rehydrates it without implicit availability', async () => {
  const calls: { path: string; method?: string; body?: unknown }[] = [];
  const client = new AgentRuntimeTestClient({ request: async (path, method, body) => { calls.push({ path, method, body }); return { ...configurationRow, revision: method === 'PUT' ? 3 : 2 }; } });
  expect(await client.configuration(version)).toEqual(configuration);
  expect((await client.configure(version, configuration, configuration.policy)).revision).toBe(3);
  expect(calls[1]).toEqual({ path: '/agents/' + id + '/versions/' + id + '/runtime-configuration', method: 'PUT', body: { expected_revision: 2, policy: configuration.policy } });
  expect(calls.some(call => call.path.includes('deploy'))).toBe(false);
});

it.each(['empty-audience', 'duplicate-human', 'platform-role', 'channel-subset', 'empty-channel'])('rejects invalid entry policy before sending: %s', async scenario => {
  const policy: Record<string, unknown> = { ...structuredClone(configuration.policy) };
  if (scenario === 'empty-audience') policy.test_audience_user_ids = [];
  if (scenario === 'duplicate-human') policy.access = { kind: 'users', user_ids: [id, id] };
  if (scenario === 'platform-role') policy.access = { kind: 'platform_roles', role_ids: [id] };
  if (scenario === 'channel-subset') policy.channels = ['wecom'];
  if (scenario === 'empty-channel') policy.channels = [];
  expect(() => decodeAgentEntryPolicy(policy, version)).toThrow();
});

it('accepts only exact one-step configuration readback after an uncertain save', async () => {
  const methods: (string | undefined)[] = [];
  let row = { ...configurationRow, revision: 3 };
  const client = new AgentRuntimeTestClient({ request: async (_path, method) => { methods.push(method); if (method === 'PUT') throw new DataError('network', 'lost'); return row; } });
  await expect(client.configure(version, configuration, configuration.policy)).rejects.toMatchObject({ code: 'network' });
  expect((await client.recoverConfiguration(version, configuration, configuration.policy)).revision).toBe(3);
  row = { ...configurationRow, revision: 4 };
  await expect(client.recoverConfiguration(version, configuration, configuration.policy)).rejects.toMatchObject({ code: 'conflict' });
  row = { ...configurationRow, revision: 2 };
  await expect(client.recoverConfiguration(version, configuration, configuration.policy)).rejects.toMatchObject({ code: 'conflict' });
  expect(methods).toEqual(['PUT', undefined, undefined, undefined]);
});

it('initial configuration uses expected revision zero and role selectors remain distinct', async () => {
  const policy = { ...configuration.policy, access: { kind: 'business_roles' as const, role_ids: [other] } };
  const client = new AgentRuntimeTestClient({ request: async (_path, method, body) => {
    expect(method).toBe('PUT'); expect(body).toEqual({ expected_revision: 0, policy });
    return { ...configurationRow, revision: 1, policy };
  } });
  expect((await client.configure(version, null, policy)).policy).toEqual(policy);
});

it('deploys only passing exact evidence with both current revision preconditions', async () => {
  const result = await passing();
  const calls: unknown[] = [];
  const client = new AgentRuntimeTestClient({ request: async (path, method, body) => { calls.push({ path, method, body }); return availabilityRow; } });
  expect(await client.deploy(configuration, null, result)).toMatchObject({ enabled: true, matches: true, revision: 1, resultId: id });
  expect(calls).toEqual([{ path: '/agent-runtime-configurations/' + id + '/deploy', method: 'POST', body: { expected_configuration_revision: 2, expected_availability_revision: 0, result_id: id } }]);
});

it.each(['pending', 'stale', 'other-config', 'changed-digest', 'missing-result'])('does not send a deployment for %s evidence', async scenario => {
  const evidence = await passing();
  if (scenario === 'pending') evidence.state = 'requested';
  if (scenario === 'stale') evidence.matches = false;
  if (scenario === 'other-config') evidence.claim.configurationId = other;
  if (scenario === 'changed-digest') evidence.claim.configurationDigest = 'cd'.repeat(32);
  if (scenario === 'missing-result') evidence.resultId = undefined;
  const client = new AgentRuntimeTestClient({ request: async () => { throw new Error('must not send'); } });
  await expect(client.deploy(configuration, null, evidence)).rejects.toMatchObject({ code: 'validation' });
});

it.each(['result_id', 'result_hash', 'claim_id', 'claim_hash', 'model_evidence_hash', 'revision', 'configuration_digest'])('rejects substituted deployment lineage %s', async key => {
  const row = { ...availabilityRow, [key]: key === 'revision' ? 2 : key.endsWith('_id') ? other : 'cd'.repeat(32) };
  await expect(new AgentRuntimeTestClient({ request: async () => row }).deploy(configuration, null, await passing())).rejects.toMatchObject({ code: 'validation' });
});

it('keeps a drifted historical availability readable and independently disables it', async () => {
  const drifted = { ...availabilityRow, configuration_revision: 1, configuration_digest: 'cd'.repeat(32) };
  const calls: unknown[] = [];
  const client = new AgentRuntimeTestClient({ request: async (path, method, body) => { calls.push({ path, method, body }); return method === 'POST' ? { ...drifted, enabled: false, revision: 2 } : drifted; } });
  const before = (await client.availability(configuration))!;
  expect(before).toMatchObject({ enabled: true, matches: false, configurationRevision: 1 });
  expect(await client.disable(configuration, before)).toMatchObject({ enabled: false, matches: false, revision: 2, configurationRevision: 1 });
  expect(calls[1]).toEqual({ path: '/agent-runtime-configurations/' + id + '/disable', method: 'POST', body: { expected_availability_revision: 1 } });
});

it('permits idempotent already-disabled response while preserving exact source evidence', async () => {
  const client = new AgentRuntimeTestClient({ request: async () => ({ ...availabilityRow, enabled: false }) });
  const before = (await client.availability(configuration))!;
  expect((await client.disable(configuration, before)).revision).toBe(1);
});

it('lost deploy response uses read-only recovery and rejects a later concurrent revision', async () => {
  const methods: (string | undefined)[] = [], evidence = await passing();
  let row = availabilityRow;
  const client = new AgentRuntimeTestClient({ request: async (_path, method) => { methods.push(method); if (method === 'POST') throw new DataError('network', 'lost'); return row; } });
  await expect(client.deploy(configuration, null, evidence)).rejects.toMatchObject({ code: 'network' });
  expect((await client.recoverDeploy(configuration, null, evidence)).enabled).toBe(true);
  row = { ...row, revision: 2 };
  await expect(client.recoverDeploy(configuration, null, evidence)).rejects.toMatchObject({ code: 'conflict' });
  expect(methods).toEqual(['POST', undefined, undefined]);
});

it.each([403, 409, 503])('does not manufacture a configuration success or retry after HTTP %s', async status => {
  let count = 0;
  const client = new AgentRuntimeTestClient({ request: async () => { count++; throw new HttpResponseError(status, status === 403 ? 'permission' : 'conflict', 'rejected'); } });
  await expect(client.configure(version, configuration, configuration.policy)).rejects.toMatchObject({ status });
  expect(count).toBe(1);
});

it('never treats server matches=true as current evidence when local revision or digest differs', async () => {
  const changed = { ...configuration, revision: 3, digest: 'cd'.repeat(32) };
  const client = new AgentRuntimeTestClient({ request: async () => readbackRow });
  expect((await client.read(id, changed, id)).matches).toBe(false);
});

it('deploys a result reference from another tester without reading that owner claim', async () => {
  const calls: unknown[] = [];
  const client = new AgentRuntimeTestClient({ request: async (path, method, body) => { calls.push({ path, method, body }); return { ...availabilityRow, claim_id: other }; } });
  const saved = await client.deployReference(configuration, 0, { resultId: id, lineage: null }, id);
  expect(saved).toMatchObject({ actorId: id, claimId: other, resultId: id, enabled: true });
  expect(calls).toEqual([{ path: '/agent-runtime-configurations/' + id + '/deploy', method: 'POST', body: { expected_configuration_revision: 2, expected_availability_revision: 0, result_id: id } }]);
});
it.each(['actor_id', 'result_id', 'configuration_id', 'agent_version_id', 'agent_hash', 'capabilities', 'configuration_digest', 'configuration_revision', 'revision', 'enabled'])('rejects a substituted external-result deployment: %s', async key => {
  const row = { ...availabilityRow, [key]: key === 'capabilities' ? [] : key === 'enabled' ? false : key.endsWith('revision') ? 9 : key.endsWith('_id') ? other : 'cd'.repeat(32) };
  await expect(new AgentRuntimeTestClient({ request: async () => row }).deployReference(configuration, 0, { resultId: id, lineage: null }, id)).rejects.toMatchObject({ code: 'validation' });
});
it.each([403, 409, 503])('keeps external result rejection %s distinct from a pass and never retries', async status => {
  let posts = 0;
  const client = new AgentRuntimeTestClient({ request: async () => { posts++; throw new HttpResponseError(status, 'conflict', 'denied'); } });
  await expect(client.deployReference(configuration, 0, { resultId: id, lineage: null }, id)).rejects.toMatchObject({ status });
  expect(posts).toBe(1);
});
it('lost external deployment uses only the original configuration availability and rejects absent, foreign or later state', async () => {
  const methods: (string | undefined)[] = [];
  let row: unknown = null;
  const client = new AgentRuntimeTestClient({ request: async (path, method) => { expect(path).toMatch(/^\/agent-runtime-configurations\//); methods.push(method); if (method === 'POST') throw new DataError('network', 'lost'); return row; } });
  const reference = { resultId: id, lineage: null };
  await expect(client.deployReference(configuration, 0, reference, id)).rejects.toMatchObject({ code: 'network' });
  for (row of [null, { ...availabilityRow, enabled: false }, { ...availabilityRow, revision: 2 }, { ...availabilityRow, actor_id: other }, { ...availabilityRow, result_id: other }]) {
    await expect(client.recoverDeployReference(configuration, 0, reference, id)).rejects.toMatchObject({ code: 'conflict' });
  }
  row = availabilityRow;
  expect((await client.recoverDeployReference(configuration, 0, reference, id)).resultId).toBe(id);
  expect(methods).toEqual(['POST', undefined, undefined, undefined, undefined, undefined, undefined]);
});

it('saves and recovers an entry configuration whose channels are web, h5 and wechat', async () => {
  const wide = { ...version, configuration: { ...version.configuration, channel_intent: ['web', 'h5', 'wechat'] as ('web' | 'h5' | 'wechat')[] } } as FrozenAgentVersion;
  const policy = { access: { kind: 'users' as const, user_ids: [id] }, test_audience_user_ids: [id], channels: ['web', 'h5', 'wechat'] as ('web' | 'h5' | 'wechat')[] };
  const row = { ...configurationRow, revision: 1, policy };
  const client = new AgentRuntimeTestClient({ request: async (_path, method) => method === 'PUT' ? row : row });
  const saved = await client.configure(wide, null, policy);
  expect(saved.channels).toEqual(['web', 'h5', 'wechat']);
  expect(saved.policy).toEqual(policy);
  expect((await client.recoverConfiguration(wide, null, policy)).revision).toBe(1);
  expect(testChannels(saved.channels)).toEqual(['web', 'h5']);
});

it('does not mistake a reordered channel list for a different configuration', async () => {
  const wide = { ...version, configuration: { ...version.configuration, channel_intent: ['web', 'h5', 'wechat'] as ('web' | 'h5' | 'wechat')[] } } as FrozenAgentVersion;
  const asked = { access: { kind: 'users' as const, user_ids: [id] }, test_audience_user_ids: [id], channels: ['web', 'h5', 'wechat'] as ('web' | 'h5' | 'wechat')[] };
  const answered = { ...asked, channels: ['wechat', 'web', 'h5'] };
  const client = new AgentRuntimeTestClient({ request: async () => ({ ...configurationRow, revision: 1, policy: answered }) });
  expect((await client.configure(wide, null, asked)).revision).toBe(1);
  expect((await client.recoverConfiguration(wide, null, asked)).revision).toBe(1);
  const other = { ...asked, channels: ['web', 'h5'] as ('web' | 'h5' | 'wechat')[] };
  await expect(new AgentRuntimeTestClient({ request: async () => ({ ...configurationRow, revision: 1, policy: other }) }).configure(wide, null, asked)).rejects.toBeTruthy();
});

const knowledgeOnlyVersion: FrozenAgentVersion = { ...version, capabilities: [], configuration: { ...version.configuration, extra_knowledge: [{ resource_id: id, version: '2' }] } };
const knowledgeOnlyConfiguration: AgentTestConfiguration = { ...configuration, version: knowledgeOnlyVersion };
const knowledgeOnlyRow = { ...availabilityRow, claim_id: null, claim_hash: null, result_id: null, result_hash: null, model_evidence_hash: null, capabilities: [] };

it('enables a knowledge-only version without any test result id', async () => {
  const calls: { path: string; method?: string; body?: unknown }[] = [];
  const client = new AgentRuntimeTestClient({ request: async (path, method, body) => { calls.push({ path, method, body }); return knowledgeOnlyRow; } });
  const value = await client.deployWithoutResult(knowledgeOnlyConfiguration, null, id);
  expect(value.enabled && value.matches && value.resultId === '').toBe(true);
  expect(calls).toEqual([{ path: '/agent-runtime-configurations/' + id + '/deploy', method: 'POST', body: { expected_configuration_revision: 2, expected_availability_revision: 0 } }]);
});

it('never enables a version that has capabilities without a result', async () => {
  let called = false;
  const client = new AgentRuntimeTestClient({ request: async () => { called = true; return knowledgeOnlyRow; } });
  await expect(client.deployWithoutResult(configuration, null, id)).rejects.toMatchObject({ code: 'validation' });
  expect(called).toBe(false);
});

describe('unusable assembled knowledge', () => {
  const option = (assetId: string, publishedVersion: string) => ({ assetId, name: assetId, description: '', publishedVersion });
  const reference = (resource_id: string, version: string) => ({ resource_id, version });
  it('flags a missing knowledge base and an older published version, comparing numerically', () => {
    expect(unusableKnowledge([reference('gone', '1')], [option('other', '5')])).toEqual([reference('gone', '1')]);
    expect(unusableKnowledge([reference('a', '8')], [option('a', '8')])).toEqual([]);
    expect(unusableKnowledge([reference('a', '8')], [option('a', '9')])).toEqual([]);
    expect(unusableKnowledge([reference('a', '8')], [option('a', '7')])).toEqual([reference('a', '8')]);
    expect(unusableKnowledge([reference('a', '9')], [option('a', '10')])).toEqual([]);
    expect(unusableKnowledge([reference('a', '10')], [option('a', '9')])).toEqual([reference('a', '10')]);
    expect(unusableKnowledge([], [])).toEqual([]);
  });
});
