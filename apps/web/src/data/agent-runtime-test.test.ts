import { expect, it } from 'vitest';
import type { FrozenAgentVersion } from './agent-assembly';
import { AgentRuntimeTestClient, type AgentTestConfiguration } from './agent-runtime-test';

const id = 'a1100000-0000-4000-8000-000000000001', other = 'a1100000-0000-4000-8000-000000000002', digest = 'ab'.repeat(32);
const capability = { publication_id: id, candidate_id: id, digest, business_id: id, business_version_id: id, business_hash: digest, capability_id: id, capability_version: '1' };
const version: FrozenAgentVersion = { id, agent_id: id, revision: 3, integrity_hash: digest, actor_id: id, trace_id: id, frozen_at: '2026-10-03T00:00:00Z', capabilities: [capability], configuration: { name: '精确 Agent', description: '', instruction: '', model_policy: { resource_id: id, version: '1' }, publication_ids: [id], extra_knowledge: [], channel_intent: ['web', 'h5'], router: { mode: 'authorized_intent', ambiguous: 'clarify', no_match: 'clarify' } } };
const configuration: AgentTestConfiguration = { id, revision: 2, digest, version, channels: ['web', 'h5'] };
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
  await expect(client.request(configuration, id, 'h5', claim.user_input, claim.idempotency_key)).rejects.toMatchObject({ code: 'validation' });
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
