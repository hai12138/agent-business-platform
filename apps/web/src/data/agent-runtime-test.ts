import { platformId } from './access';
import { DataError, HttpResponseError } from './contracts';
import type { AgentResourceReference, AssembledCapability, FrozenAgentVersion, KnowledgeOption } from './agent-assembly';

/** The server's rule (agent/knowledge.py): a reference is usable iff its knowledge base is readable and its
 * published version is not older than the assembled one (versions are numeric strings). */
export function unusableKnowledge(references: readonly AgentResourceReference[], options: readonly KnowledgeOption[]): AgentResourceReference[] {
  return references.filter(reference => {
    const found = options.find(option => option.assetId === reference.resource_id);
    return !found || Number(found.publishedVersion) < Number(reference.version) || Number.isNaN(Number(found.publishedVersion));
  });
}

interface Transport { request(path: string, method?: string, body?: unknown): Promise<unknown> }
/** Test runs exist only for the web and H5 channels; a wechat entry is verified through the release channel. */
export type TestChannel = 'web' | 'h5';
export const testChannels = (channels: readonly ('web' | 'h5' | 'wechat')[]): TestChannel[] => channels.filter((channel): channel is TestChannel => channel !== 'wechat');
export interface AgentTestConfiguration {
  id: string; revision: number; digest: string; version: FrozenAgentVersion; channels: ('web' | 'h5' | 'wechat')[];
  policy: AgentEntryPolicy;
}
import type { SubjectModel } from './subjects';
export interface AgentEntryPolicy {
  access: { kind: 'users'; user_ids: string[] } | { kind: 'business_roles'; role_ids: string[] } | { kind: 'subjects'; subjects: SubjectModel[] };
  test_audience_user_ids: string[]; channels: ('web' | 'h5' | 'wechat')[];
  /** Visitors (no login) may open this agent through a public link; omitted while false. */
  public_visitor?: boolean;
}
export interface AgentTestAvailability {
  revision: number; enabled: boolean; matches: boolean; configurationId: string; actorId: string;
  configurationRevision: number; configurationDigest: string; claimId: string; claimHash: string;
  resultId: string; resultHash: string; modelHash: string; hash: string;
  /** Set when 问数 test evidence supports the deployment (the gateway fields are then empty for 问数-only agents). */
  dataQaEvidenceId?: string;
}
export interface AgentDeploymentReference {
  resultId: string;
  lineage: { resultHash: string; claimId: string; claimHash: string; modelHash: string } | null;
}
export function agentDeploymentReference(configuration: AgentTestConfiguration, result: AgentTestReadback): AgentDeploymentReference {
  if (result.state !== 'passed' || !result.matches || !result.resultId || !result.resultHash || result.claim.configurationId !== configuration.id || result.claim.configurationRevision !== configuration.revision || result.claim.configurationDigest !== configuration.digest || result.claim.versionId !== configuration.version.id) throw invalid();
  return { resultId: platformId(result.resultId), lineage: { resultHash: hash(result.resultHash), claimId: platformId(result.claim.id), claimHash: hash(result.claim.hash), modelHash: hash(result.claim.modelHash) } };
}
export type AgentModelEvidence = 'test_adapter' | 'real_provider';
export interface AgentTestClaim {
  id: string; hash: string; configurationId: string; configurationRevision: number; configurationDigest: string;
  versionId: string; actorId: string; traceId: string; modelHash: string; modelEvidence: AgentModelEvidence;
  channel: 'web' | 'h5'; input: string; key: string; capabilities: AssembledCapability[];
}
export type AgentTestState = 'requested' | 'accepted' | 'routing' | 'failed' | 'cancelled' | 'routing_completed' | 'outcome_unproven' | 'passed';
export interface AgentTestReadback {
  claim: AgentTestClaim; state: AgentTestState; matches: boolean;
  resultId?: string; resultHash?: string; coverage?: 'selected_query'; conversationId?: string; turnId?: string;
  session?: AgentTestSessionOutcome;
}
export interface AgentTestSessionOutcome { runStatus: string; reply?: string; reason?: 'no_query_call' | 'query_error' }
export function sessionOutcome(value: unknown): AgentTestSessionOutcome | undefined {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return undefined;
  const row = value as Record<string, unknown>;
  return { runStatus: String(row.run_status ?? ''), reply: typeof row.reply === 'string' ? row.reply : undefined, reason: row.reason === 'no_query_call' || row.reason === 'query_error' ? row.reason : undefined };
}
const invalid = () => new DataError('validation', '智能体测试来源或证据关联无效');
const object = (value: unknown): Record<string, unknown> => {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw invalid();
  return value as Record<string, unknown>;
};
const hash = (value: unknown) => { if (typeof value !== 'string' || !/^[a-f0-9]{64}$/.test(value)) throw invalid(); return value; };
const revision = (value: unknown) => { if (!Number.isSafeInteger(value) || Number(value) < 1) throw invalid(); return Number(value); };
const text = (value: unknown, maximum: number) => { if (typeof value !== 'string' || !value.trim() || value.length > maximum) throw invalid(); return value; };
const capabilityKeys: (keyof AssembledCapability)[] = ['publication_id', 'candidate_id', 'digest', 'business_id', 'business_version_id', 'business_hash', 'capability_id', 'capability_version'];
const sameCapability = (a: Record<string, unknown>, b: AssembledCapability) => capabilityKeys.every(key => a[key] === b[key]);
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
/** Entry policies compare as sets: the order of channels and people carries no meaning. */
const canonicalPolicy = (policy: AgentEntryPolicy) => ({
  access: policy.access.kind === 'users' ? { ...policy.access, user_ids: [...policy.access.user_ids].sort() } : policy.access.kind === 'business_roles' ? { ...policy.access, role_ids: [...policy.access.role_ids].sort() } : policy.access,
  test_audience_user_ids: [...policy.test_audience_user_ids].sort(), channels: [...policy.channels].sort(),
  public_visitor: policy.public_visitor === true,
});
const samePolicy = (a: AgentEntryPolicy, b: AgentEntryPolicy) => same(canonicalPolicy(a), canonicalPolicy(b));
export const agentWriteUncertain = (reason: unknown) => !(reason instanceof HttpResponseError && [400, 401, 403, 404, 409, 422].includes(reason.status));

/** Only knowledge is assembled: nothing to test for capability coverage (freeze requires knowledge in that case). */
export const isKnowledgeOnly = (version: FrozenAgentVersion) => version.capabilities.length === 0 && !version.configuration.data_qa_models?.length && version.configuration.extra_knowledge.length > 0;

export function decodeAgentEntryPolicy(value: unknown, version: FrozenAgentVersion): AgentEntryPolicy {
  const row = object(value), selector = object(row.access);
  const ids = (value: unknown) => {
    if (!Array.isArray(value) || !value.length || value.length > 200) throw invalid();
    const result = value.map(platformId);
    if (new Set(result).size !== result.length) throw invalid();
    return result;
  };
  if (!Array.isArray(row.channels) || !row.channels.length || row.channels.length > 3 ||
    row.channels.some(channel => !version.configuration.channel_intent.includes(channel)) || new Set(row.channels).size !== row.channels.length) throw invalid();
  const access = selector.kind === 'users' ? { kind: 'users' as const, user_ids: ids(selector.user_ids) } :
    selector.kind === 'business_roles' ? { kind: 'business_roles' as const, role_ids: ids(selector.role_ids) } :
    selector.kind === 'subjects' && Array.isArray(selector.subjects) && selector.subjects.length && selector.subjects.length <= 50 ? { kind: 'subjects' as const, subjects: selector.subjects as SubjectModel[] } : undefined;
  if (!access) throw invalid();
  if (row.public_visitor !== undefined && typeof row.public_visitor !== 'boolean') throw invalid();
  return { access, test_audience_user_ids: ids(row.test_audience_user_ids), channels: row.channels as ('web' | 'h5' | 'wechat')[], ...(row.public_visitor === true ? { public_visitor: true } : {}) };
}

function decodeConfiguration(value: unknown, version: FrozenAgentVersion): AgentTestConfiguration {
  const row = object(value), policy = decodeAgentEntryPolicy(row.policy, version);
  if (row.agent_id !== version.agent_id || row.agent_version_id !== version.id || row.agent_hash !== version.integrity_hash || row.environment !== 'TEST') throw invalid();
  return { id: platformId(row.id), revision: revision(row.revision), digest: hash(row.digest), version, channels: policy.channels, policy };
}

function decodeAvailability(value: unknown, configuration: AgentTestConfiguration): AgentTestAvailability {
  const row = object(value), version = configuration.version;
  if (row.configuration_id !== configuration.id || row.agent_id !== version.agent_id || row.agent_version_id !== version.id || row.agent_hash !== version.integrity_hash || row.environment !== 'TEST' || typeof row.enabled !== 'boolean' ||
    !Array.isArray(row.capabilities) || row.capabilities.length !== version.capabilities.length || row.capabilities.some((cap, index) => !sameCapability(object(cap), version.capabilities[index]))) throw invalid();
  platformId(row.actor_id); platformId(row.trace_id);
  if (typeof row.changed_at !== 'string' || !Number.isFinite(Date.parse(row.changed_at))) throw invalid();
  const configurationRevision = revision(row.configuration_revision), configurationDigest = hash(row.configuration_digest);
  return { configurationId: configuration.id, configurationRevision, configurationDigest, actorId: platformId(row.actor_id),
    revision: revision(row.revision), enabled: row.enabled,
    matches: configurationRevision === configuration.revision && configurationDigest === configuration.digest,
    claimId: row.claim_id == null ? '' : platformId(row.claim_id), claimHash: row.claim_hash == null ? '' : hash(row.claim_hash),
    resultId: row.result_id == null ? '' : platformId(row.result_id), resultHash: row.result_hash == null ? '' : hash(row.result_hash),
    modelHash: row.model_evidence_hash == null ? '' : hash(row.model_evidence_hash), hash: hash(row.integrity_hash),
    ...(row.dataqa_evidence_id == null ? {} : { dataQaEvidenceId: platformId(row.dataqa_evidence_id) }) };
}

function decodeClaim(value: unknown, configuration: AgentTestConfiguration, ownerId: string): AgentTestClaim {
  const row = object(value), model = object(row.model_evidence), policy = object(model.policy), version = configuration.version;
  if (row.configuration_id !== configuration.id || row.agent_id !== version.agent_id || row.agent_version_id !== version.id || row.agent_hash !== version.integrity_hash || row.actor_id !== ownerId || row.environment !== 'TEST' || !['web', 'h5'].includes(String(row.channel))) throw invalid();
  if (!['test_adapter', 'real_provider'].includes(String(model.evidence_kind)) || model.pool !== 'agent_runtime' || model.task !== 'intent_classification' || model.environment !== 'TEST' || !version.configuration.model_policy || policy.resource_id !== version.configuration.model_policy.resource_id || policy.version !== version.configuration.model_policy.version) throw invalid();
  if (!Array.isArray(row.capabilities) || row.capabilities.length !== version.capabilities.length || row.capabilities.some((cap, index) => !sameCapability(object(cap), version.capabilities[index]))) throw invalid();
  const key = text(row.idempotency_key, 160);
  if (!/^[A-Za-z0-9.:-]+$/.test(key)) throw invalid();
  return { id: platformId(row.id), hash: hash(row.integrity_hash), configurationId: configuration.id,
    configurationRevision: revision(row.configuration_revision), configurationDigest: hash(row.configuration_digest), versionId: version.id,
    actorId: ownerId, traceId: platformId(row.trace_id), modelHash: hash(row.model_evidence_hash), modelEvidence: model.evidence_kind as AgentModelEvidence,
    channel: row.channel as 'web' | 'h5', input: text(row.user_input, 16000), key, capabilities: version.capabilities };
}

/** Administration uses exact Agent evidence; it cannot invoke the S3 deployment launcher. */
export class AgentRuntimeTestClient {
  constructor(private readonly transport: Transport) {}
  async configuration(version: FrozenAgentVersion): Promise<AgentTestConfiguration | null> {
    const value = await this.transport.request('/agents/' + platformId(version.agent_id) + '/versions/' + platformId(version.id) + '/runtime-configuration');
    if (value === null) return null;
    return decodeConfiguration(value, version);
  }
  async configure(version: FrozenAgentVersion, previous: AgentTestConfiguration | null, policy: AgentEntryPolicy): Promise<AgentTestConfiguration> {
    const input = decodeAgentEntryPolicy(policy, version), expected = previous?.revision ?? 0;
    if (previous && previous.version.id !== version.id) throw invalid();
    const result = decodeConfiguration(await this.transport.request('/agents/' + platformId(version.agent_id) + '/versions/' + platformId(version.id) + '/runtime-configuration', 'PUT', { expected_revision: expected, policy: input }), version);
    if (result.revision !== expected + 1 || previous && result.id !== previous.id || !samePolicy(result.policy, input)) throw invalid();
    return result;
  }
  /** Read-only recovery. Later revisions never prove that this write succeeded. */
  async recoverConfiguration(version: FrozenAgentVersion, previous: AgentTestConfiguration | null, policy: AgentEntryPolicy): Promise<AgentTestConfiguration> {
    const input = decodeAgentEntryPolicy(policy, version), current = await this.configuration(version);
    if (!current || current.revision !== (previous?.revision ?? 0) + 1 || previous && current.id !== previous.id || !samePolicy(current.policy, input)) throw new DataError('conflict', '未读到本次配置的精确下一修订；请对比最新配置，不要重复写入');
    return current;
  }
  async availability(configuration: AgentTestConfiguration): Promise<AgentTestAvailability | null> {
    const value = await this.transport.request('/agent-runtime-configurations/' + platformId(configuration.id) + '/availability');
    return value === null ? null : decodeAvailability(value, configuration);
  }
  private referencedDeploymentMatches(value: AgentTestAvailability, previousRevision: number, reference: AgentDeploymentReference, actorId: string) {
    return value.enabled && value.matches && value.actorId === actorId && value.revision === previousRevision + 1 && value.resultId === reference.resultId &&
      (!reference.lineage || value.resultHash === reference.lineage.resultHash && value.claimId === reference.lineage.claimId && value.claimHash === reference.lineage.claimHash && value.modelHash === reference.lineage.modelHash);
  }
  /** A result identifier is a reference, never client-supplied proof of a passed test. */
  async deployReference(configuration: AgentTestConfiguration, previousRevision: number, reference: AgentDeploymentReference, actorId: string): Promise<AgentTestAvailability> {
    if (!Number.isSafeInteger(previousRevision) || previousRevision < 0) throw invalid();
    platformId(actorId);
    const value = decodeAvailability(await this.transport.request('/agent-runtime-configurations/' + platformId(configuration.id) + '/deploy', 'POST', { expected_configuration_revision: configuration.revision, expected_availability_revision: previousRevision, result_id: platformId(reference.resultId) }), configuration);
    if (!this.referencedDeploymentMatches(value, previousRevision, reference, actorId)) throw invalid();
    return value;
  }
  /** A version with no capabilities and no data-QA models has no test result to cite: the API enables it without one. */
  async deployWithoutResult(configuration: AgentTestConfiguration, previous: AgentTestAvailability | null, actorId: string): Promise<AgentTestAvailability> {
    platformId(actorId);
    if (!isKnowledgeOnly(configuration.version) || previous && previous.configurationId !== configuration.id) throw invalid();
    const value = decodeAvailability(await this.transport.request('/agent-runtime-configurations/' + platformId(configuration.id) + '/deploy', 'POST', { expected_configuration_revision: configuration.revision, expected_availability_revision: previous?.revision ?? 0 }), configuration);
    if (!value.enabled || !value.matches || value.actorId !== actorId || value.revision !== (previous?.revision ?? 0) + 1) throw invalid();
    return value;
  }
  async recoverDeployReference(configuration: AgentTestConfiguration, previousRevision: number, reference: AgentDeploymentReference, actorId: string): Promise<AgentTestAvailability> {
    platformId(actorId); platformId(reference.resultId);
    if (!Number.isSafeInteger(previousRevision) || previousRevision < 0) throw invalid();
    const value = await this.availability(configuration);
    if (!value || !this.referencedDeploymentMatches(value, previousRevision, reference, actorId)) throw new DataError('conflict', '未读到原结果 ID 对应的精确启用状态；保留原请求，不重复启用。');
    return value;
  }
  private deploymentMatches(value: AgentTestAvailability, previous: AgentTestAvailability | null, result: AgentTestReadback) {
    return value.enabled && value.matches && value.revision === (previous?.revision ?? 0) + 1 && value.resultId === result.resultId && value.resultHash === result.resultHash && value.claimId === result.claim.id && value.claimHash === result.claim.hash && value.modelHash === result.claim.modelHash;
  }
  async deploy(configuration: AgentTestConfiguration, previous: AgentTestAvailability | null, result: AgentTestReadback): Promise<AgentTestAvailability> {
    if (result.state !== 'passed' || !result.matches || !result.resultId || !result.resultHash || result.claim.configurationId !== configuration.id || result.claim.configurationRevision !== configuration.revision || result.claim.configurationDigest !== configuration.digest || previous && previous.configurationId !== configuration.id) throw invalid();
    const value = decodeAvailability(await this.transport.request('/agent-runtime-configurations/' + platformId(configuration.id) + '/deploy', 'POST', { expected_configuration_revision: configuration.revision, expected_availability_revision: previous?.revision ?? 0, result_id: platformId(result.resultId) }), configuration);
    if (!this.deploymentMatches(value, previous, result)) throw invalid();
    return value;
  }
  async recoverDeploy(configuration: AgentTestConfiguration, previous: AgentTestAvailability | null, result: AgentTestReadback): Promise<AgentTestAvailability> {
    const value = await this.availability(configuration);
    if (!value || !this.deploymentMatches(value, previous, result)) throw new DataError('conflict', '未读到本次启用的精确证据；请重新核对配置、证据与可用性修订');
    return value;
  }
  private disabledMatches(value: AgentTestAvailability, previous: AgentTestAvailability) {
    return !value.enabled && value.revision === previous.revision + (previous.enabled ? 1 : 0) &&
      value.configurationRevision === previous.configurationRevision && value.configurationDigest === previous.configurationDigest &&
      value.resultId === previous.resultId && value.resultHash === previous.resultHash && value.claimId === previous.claimId && value.claimHash === previous.claimHash && value.modelHash === previous.modelHash;
  }
  async disable(configuration: AgentTestConfiguration, previous: AgentTestAvailability): Promise<AgentTestAvailability> {
    if (previous.configurationId !== configuration.id) throw invalid();
    const value = decodeAvailability(await this.transport.request('/agent-runtime-configurations/' + platformId(configuration.id) + '/disable', 'POST', { expected_availability_revision: revision(previous.revision) }), configuration);
    if (!this.disabledMatches(value, previous)) throw invalid();
    return value;
  }
  async recoverDisable(configuration: AgentTestConfiguration, previous: AgentTestAvailability): Promise<AgentTestAvailability> {
    const value = await this.availability(configuration);
    if (!value || !this.disabledMatches(value, previous)) throw new DataError('conflict', '未读到本次停用的精确修订；请重新读取可用性');
    return value;
  }
  async request(configuration: AgentTestConfiguration, ownerId: string, channel: 'web' | 'h5', input: string, key: string): Promise<AgentTestClaim> {
    if (!configuration.channels.includes(channel) || !input.trim() || input.trim().length > 16000 || !/^[A-Za-z0-9.:-]{1,160}$/.test(key)) throw invalid();
    const claim = decodeClaim(await this.transport.request('/agent-runtime-configurations/' + platformId(configuration.id) + '/tests', 'POST', {
      expected_configuration_revision: configuration.revision, channel, user_input: input.trim(), idempotency_key: key,
    }), configuration, platformId(ownerId));
    if (claim.configurationRevision !== configuration.revision || claim.configurationDigest !== configuration.digest || claim.channel !== channel || claim.input !== input.trim() || claim.key !== key) throw invalid();
    return claim;
  }
  /** The caller's newest runtime test for this configuration, read from the backend, or null. */
  async latest(configuration: AgentTestConfiguration, ownerId: string): Promise<AgentTestReadback | null> {
    const rows = await this.transport.request('/agent-runtime-configurations/' + platformId(configuration.id) + '/tests?limit=1');
    if (!Array.isArray(rows) || rows.length > 1) throw invalid();
    if (!rows.length) return null;
    return this.read(platformId(object(object(rows[0]).claim).id), configuration, ownerId);
  }
  async read(id: string, configuration: AgentTestConfiguration, ownerId: string): Promise<AgentTestReadback> {
    const row = object(await this.transport.request('/agent-runtime-tests/' + platformId(id)));
    const claim = decodeClaim(row.claim, configuration, platformId(ownerId));
    const states: AgentTestState[] = ['requested', 'accepted', 'routing', 'failed', 'cancelled', 'routing_completed', 'outcome_unproven', 'passed'];
    if (claim.id !== id || !states.includes(row.state as AgentTestState) || typeof row.source_matches_current_configuration !== 'boolean') throw invalid();
    const view: AgentTestReadback = { claim, state: row.state as AgentTestState, session: sessionOutcome(row.session), matches: row.source_matches_current_configuration && claim.configurationRevision === configuration.revision && claim.configurationDigest === configuration.digest };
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
