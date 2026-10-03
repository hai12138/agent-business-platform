import { platformId } from './access';
import { DataError } from './contracts';
import type { AssembledCapability, FrozenAgentVersion } from './agent-assembly';

interface Transport { request(path: string, method?: string, body?: unknown): Promise<unknown> }
export interface AgentTestConfiguration {
  id: string; revision: number; digest: string; version: FrozenAgentVersion; channels: ('web' | 'h5')[];
}
export interface AgentTestClaim {
  id: string; hash: string; configurationId: string; configurationRevision: number; configurationDigest: string;
  versionId: string; actorId: string; traceId: string; modelHash: string; modelEvidence: 'test_adapter';
  channel: 'web' | 'h5'; input: string; key: string; capabilities: AssembledCapability[];
}
export type AgentTestState = 'requested' | 'accepted' | 'routing' | 'failed' | 'cancelled' | 'routing_completed' | 'outcome_unproven' | 'passed';
export interface AgentTestReadback {
  claim: AgentTestClaim; state: AgentTestState; matches: boolean;
  resultId?: string; resultHash?: string; coverage?: 'selected_query'; conversationId?: string; turnId?: string;
}
const invalid = () => new DataError('validation', 'Agent TEST 来源或证据关联无效');
const object = (value: unknown): Record<string, unknown> => {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw invalid();
  return value as Record<string, unknown>;
};
const hash = (value: unknown) => { if (typeof value !== 'string' || !/^[a-f0-9]{64}$/.test(value)) throw invalid(); return value; };
const revision = (value: unknown) => { if (!Number.isSafeInteger(value) || Number(value) < 1) throw invalid(); return Number(value); };
const text = (value: unknown, maximum: number) => { if (typeof value !== 'string' || !value.trim() || value.length > maximum) throw invalid(); return value; };
const capabilityKeys: (keyof AssembledCapability)[] = ['publication_id', 'candidate_id', 'digest', 'business_id', 'business_version_id', 'business_hash', 'capability_id', 'capability_version'];
const sameCapability = (a: Record<string, unknown>, b: AssembledCapability) => capabilityKeys.every(key => a[key] === b[key]);

function decodeClaim(value: unknown, configuration: AgentTestConfiguration, ownerId: string): AgentTestClaim {
  const row = object(value), model = object(row.model_evidence), policy = object(model.policy), version = configuration.version;
  if (row.configuration_id !== configuration.id || row.agent_id !== version.agent_id || row.agent_version_id !== version.id || row.agent_hash !== version.integrity_hash || row.actor_id !== ownerId || row.environment !== 'TEST' || !['web', 'h5'].includes(String(row.channel))) throw invalid();
  if (model.evidence_kind !== 'test_adapter' || model.pool !== 'agent_runtime' || model.task !== 'intent_classification' || model.environment !== 'TEST' || !version.configuration.model_policy || policy.resource_id !== version.configuration.model_policy.resource_id || policy.version !== version.configuration.model_policy.version) throw invalid();
  if (!Array.isArray(row.capabilities) || row.capabilities.length !== version.capabilities.length || row.capabilities.some((cap, index) => !sameCapability(object(cap), version.capabilities[index]))) throw invalid();
  const key = text(row.idempotency_key, 160);
  if (!/^[A-Za-z0-9.:-]+$/.test(key)) throw invalid();
  return { id: platformId(row.id), hash: hash(row.integrity_hash), configurationId: configuration.id,
    configurationRevision: revision(row.configuration_revision), configurationDigest: hash(row.configuration_digest), versionId: version.id,
    actorId: ownerId, traceId: platformId(row.trace_id), modelHash: hash(row.model_evidence_hash), modelEvidence: 'test_adapter',
    channel: row.channel as 'web' | 'h5', input: text(row.user_input, 16000), key, capabilities: version.capabilities };
}

/** Administration uses exact Agent evidence; it cannot invoke the S3 deployment launcher. */
export class AgentRuntimeTestClient {
  constructor(private readonly transport: Transport) {}
  async configuration(version: FrozenAgentVersion): Promise<AgentTestConfiguration | null> {
    const value = await this.transport.request('/agents/' + platformId(version.agent_id) + '/versions/' + platformId(version.id) + '/runtime-configuration');
    if (value === null) return null;
    const row = object(value), policy = object(row.policy);
    if (row.agent_id !== version.agent_id || row.agent_version_id !== version.id || row.agent_hash !== version.integrity_hash || row.environment !== 'TEST' || !Array.isArray(policy.channels) || !policy.channels.length || policy.channels.length > 2 || policy.channels.some(channel => channel !== 'web' && channel !== 'h5') || new Set(policy.channels).size !== policy.channels.length) throw invalid();
    return { id: platformId(row.id), revision: revision(row.revision), digest: hash(row.digest), version,
      channels: policy.channels as ('web' | 'h5')[] };
  }
  async request(configuration: AgentTestConfiguration, ownerId: string, channel: 'web' | 'h5', input: string, key: string): Promise<AgentTestClaim> {
    if (!configuration.channels.includes(channel) || !input.trim() || input.trim().length > 16000 || !/^[A-Za-z0-9.:-]{1,160}$/.test(key)) throw invalid();
    const claim = decodeClaim(await this.transport.request('/agent-runtime-configurations/' + platformId(configuration.id) + '/tests', 'POST', {
      expected_configuration_revision: configuration.revision, channel, user_input: input.trim(), idempotency_key: key,
    }), configuration, platformId(ownerId));
    if (claim.configurationRevision !== configuration.revision || claim.configurationDigest !== configuration.digest || claim.channel !== channel || claim.input !== input.trim() || claim.key !== key) throw invalid();
    return claim;
  }
  async read(id: string, configuration: AgentTestConfiguration, ownerId: string): Promise<AgentTestReadback> {
    const row = object(await this.transport.request('/agent-runtime-tests/' + platformId(id)));
    const claim = decodeClaim(row.claim, configuration, platformId(ownerId));
    const states: AgentTestState[] = ['requested', 'accepted', 'routing', 'failed', 'cancelled', 'routing_completed', 'outcome_unproven', 'passed'];
    if (claim.id !== id || !states.includes(row.state as AgentTestState) || typeof row.source_matches_current_configuration !== 'boolean') throw invalid();
    const view: AgentTestReadback = { claim, state: row.state as AgentTestState, matches: row.source_matches_current_configuration };
    if (row.attempt === null) {
      if (row.dispatch !== null || row.result !== null || row.state !== 'requested') throw invalid();
      return view;
    }
    const attempt = object(row.attempt);
    if (attempt.claim_id !== id || attempt.claim_hash !== claim.hash || attempt.actor_id !== ownerId || attempt.trace_id !== claim.traceId) throw invalid();
    platformId(attempt.id);
    view.conversationId = platformId(attempt.conversation_id); view.turnId = platformId(attempt.turn_id);
    const dispatch = row.dispatch === null ? null : object(row.dispatch);
    if (dispatch && (dispatch.claim_id !== id || dispatch.attempt_id !== attempt.id || dispatch.actor_id !== ownerId || dispatch.trace_id !== claim.traceId)) throw invalid();
    if (row.result === null) {
      if (row.state === 'passed') throw invalid();
      return view;
    }
    const result = object(row.result), coverage = object(result.coverage);
    if (!dispatch || row.state !== 'passed' || result.state !== 'passed' || result.claim_id !== id || result.claim_hash !== claim.hash || result.attempt_id !== attempt.id || result.conversation_id !== attempt.conversation_id || result.turn_id !== attempt.turn_id || result.invocation_id !== dispatch.invocation_id || result.invocation_hash !== dispatch.invocation_hash || result.model_evidence_hash !== claim.modelHash || result.actor_id !== ownerId || result.trace_id !== claim.traceId || coverage.kind !== 'selected_query' || coverage.channel !== claim.channel || !claim.capabilities.some(cap => sameCapability(object(coverage.capability), cap))) throw invalid();
    view.resultId = platformId(result.id); view.resultHash = hash(result.integrity_hash); view.coverage = 'selected_query';
    return view;
  }
}
