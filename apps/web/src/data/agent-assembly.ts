import { DataError } from './contracts';
import { platformId } from './access';

export interface AgentResourceReference { resource_id: string; version: string }
export type BaseCapabilityId = 'current_time' | 'attachments' | 'knowledge_search' | 'process_analytics' | 'browser' | 'scheduled_tasks';
export const baseCapabilityIds: readonly BaseCapabilityId[] = ['current_time', 'attachments', 'knowledge_search', 'process_analytics', 'browser', 'scheduled_tasks'];
export interface BaseCapability { id: BaseCapabilityId; name: string; description: string; requires: 'knowledge' | 'business' | null }
export interface AgentConfiguration {
  name: string; description: string; instruction: string;
  model_policy: AgentResourceReference | null;
  publication_ids: string[]; extra_knowledge: AgentResourceReference[];
  channel_intent: ('web' | 'h5' | 'wechat')[];
  router: { mode: 'authorized_intent'; ambiguous: 'clarify'; no_match: 'clarify' };
  /** Absent = legacy behaviour; a list = exactly these base tools (subject to their preconditions). */
  base_capabilities?: BaseCapabilityId[];
  /** Assembled 问数 models (business ids); the agent follows each model's latest published version. */
  data_qa_models?: string[];
  /** Assembled 资料库 with what the agent may do in each (CR-DATA-SPACES-20261221). */
  data_spaces?: { space_id: string; access: 'read' | 'write' | 'build' }[];
  /** A registered Chat model chosen directly; legacy drafts keep only `model_policy`. */
  model?: AgentResourceReference;
}
export interface AgentDraft {
  id: string; revision: number; configuration: AgentConfiguration;
  created_by: string; created_at: string; updated_at: string;
}
export interface AssembledCapability {
  publication_id: string; candidate_id: string; digest: string;
  business_id: string; business_version_id: string; business_hash: string;
  capability_id: string; capability_version: string;
}
/** Where an agent is still published or switched on; deletion needs each one ended first. */
export interface AgentUsage { kind: 'release_deployment' | 'release_channel' | 'runtime_availability' | 'wechat_binding' | 'wechat_enrollment'; label: string }
const USAGE_KINDS = ['release_deployment', 'release_channel', 'runtime_availability', 'wechat_binding', 'wechat_enrollment'];
export interface FrozenAgentVersion {
  id: string; agent_id: string; revision: number; configuration: AgentConfiguration;
  capabilities: AssembledCapability[]; integrity_hash: string;
  actor_id: string; trace_id: string; frozen_at: string;
}
export interface AgentBusinessCapability {
  publicationId: string; candidateId: string; capabilityId: string;
  name: string; kind: 'Query' | 'Action'; version: string;
  operation: 'instances' | 'instance' | 'task' | 'start' | 'task_action' | 'enterprise_query' | 'enterprise_action';
  semantics: string; sideEffects: string; inputFields: string[]; outputFields: string[];
  selectable: boolean;
}
export interface AgentBusinessGroup {
  key: string; businessId: string; versionId: string; hash: string; revision: number;
  name: string; purpose: string; selectable: boolean; capabilities: AgentBusinessCapability[];
}
interface Transport { request(path: string, method?: string, body?: unknown): Promise<unknown> }
const invalid = () => new DataError('validation', '智能体契约响应无效');
function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw invalid();
  return value as Record<string, unknown>;
}
function text(value: unknown, maximum: number, required = false): string {
  if (typeof value !== 'string') throw invalid();
  const normalized = value.trim(); // Existing Definition.str_strip_whitespace, not new semantics.
  if (normalized.length > maximum || required && !normalized) throw invalid();
  return normalized;
}
function revision(value: unknown): number {
  if (!Number.isSafeInteger(value) || Number(value) < 1) throw invalid();
  return Number(value);
}
function date(value: unknown): string {
  const result = text(value, 100, true);
  if (!Number.isFinite(Date.parse(result))) throw invalid();
  return result;
}
function hash(value: unknown): string {
  if (typeof value !== 'string' || !/^[a-f0-9]{64}$/.test(value)) throw invalid();
  return value;
}
function array<T>(value: unknown, decode: (item: unknown) => T, maximum = 100): T[] {
  if (!Array.isArray(value) || value.length > maximum) throw invalid();
  return value.map(decode);
}
function reference(value: unknown): AgentResourceReference {
  const row = object(value), version = text(row.version, 200, true);
  if (['latest', 'current', '*'].includes(version.toLowerCase())) throw invalid();
  return { resource_id: platformId(row.resource_id), version };
}
export function decodeAgentConfiguration(value: unknown): AgentConfiguration {
  const row = object(value), router = object(row.router);
  const publications = array(row.publication_ids, platformId);
  const channels = array(row.channel_intent, value => {
    if (value !== 'web' && value !== 'h5' && value !== 'wechat') throw invalid();
    return value;
  }, 3);
  const knowledge = array(row.extra_knowledge, reference);
  if (new Set(publications).size !== publications.length || new Set(channels).size !== channels.length ||
    new Set(knowledge.map(item => item.resource_id + ':' + item.version)).size !== knowledge.length ||
    router.mode !== 'authorized_intent' || router.ambiguous !== 'clarify' || router.no_match !== 'clarify') throw invalid();
  const base = row.base_capabilities === undefined ? undefined : array(row.base_capabilities, value => {
    if (!baseCapabilityIds.includes(value as BaseCapabilityId)) throw invalid();
    return value as BaseCapabilityId;
  }, 10);
  if (base && new Set(base).size !== base.length) throw invalid();
  const dataQa = row.data_qa_models === undefined ? [] : array(row.data_qa_models, platformId, 20);
  if (new Set(dataQa).size !== dataQa.length) throw invalid();
  const spaces = row.data_spaces === undefined ? [] : array(row.data_spaces, value => {
    const item = object(value);
    if (!['read', 'write', 'build'].includes(item.access as string)) throw invalid();
    return { space_id: platformId(item.space_id), access: item.access as 'read' | 'write' | 'build' };
  }, 20);
  if (new Set(spaces.map(item => item.space_id)).size !== spaces.length) throw invalid();
  return { name: text(row.name, 160, true), description: text(row.description, 4000),
    instruction: text(row.instruction, 16000), model_policy: row.model_policy === null ? null : reference(row.model_policy),
    publication_ids: publications, extra_knowledge: knowledge, channel_intent: channels,
    router: { mode: 'authorized_intent', ambiguous: 'clarify', no_match: 'clarify' }, ...(base ? { base_capabilities: base } : {}), ...(dataQa.length ? { data_qa_models: dataQa } : {}), ...(spaces.length ? { data_spaces: spaces } : {}), ...(row.model === undefined || row.model === null ? {} : { model: reference(row.model) }) };
}
function decodeDraft(value: unknown): AgentDraft {
  const row = object(value);
  return { id: platformId(row.id), revision: revision(row.revision), configuration: decodeAgentConfiguration(row.configuration),
    created_by: platformId(row.created_by), created_at: date(row.created_at), updated_at: date(row.updated_at) };
}
export function decodeVersion(value: unknown): FrozenAgentVersion {
  const row = object(value);
  return { id: platformId(row.id), agent_id: platformId(row.agent_id), revision: revision(row.revision),
    configuration: decodeAgentConfiguration(row.configuration), capabilities: array(row.capabilities, value => {
      const cap = object(value);
      return { publication_id: platformId(cap.publication_id), candidate_id: platformId(cap.candidate_id), digest: hash(cap.digest),
        business_id: platformId(cap.business_id), business_version_id: platformId(cap.business_version_id), business_hash: hash(cap.business_hash),
        capability_id: platformId(cap.capability_id), capability_version: text(cap.capability_version, 200, true) };
    }, 10000), integrity_hash: hash(row.integrity_hash), actor_id: platformId(row.actor_id), trace_id: platformId(row.trace_id), frozen_at: date(row.frozen_at) };
}

/** Exact S5 assembly contracts. Freezing a version never deploys an entry or invents a TEST pass. */
export interface KnowledgeOption { assetId: string; name: string; description: string; publishedVersion: string }

/** A directly chosen model is recorded server-side through its hidden policy, so only that field may differ. */
function sameSaved(saved: AgentConfiguration, sent: AgentConfiguration): boolean {
  const view = (value: AgentConfiguration) => JSON.stringify(sent.model ? { ...value, model_policy: null } : value);
  return view(saved) === view(sent);
}

export class AgentAssemblyClient {
  constructor(private readonly transport: Transport) {}
  async list(limit = 100, offset = 0): Promise<AgentDraft[]> {
    if (!Number.isSafeInteger(limit) || limit < 1 || limit > 100 || !Number.isSafeInteger(offset) || offset < 0) throw invalid();
    return array(await this.transport.request('/agents?limit=' + limit + '&offset=' + offset), decodeDraft);
  }
  async get(id: string): Promise<AgentDraft> {
    const result = decodeDraft(await this.transport.request('/agents/' + platformId(id)));
    if (result.id !== id) throw invalid();
    return result;
  }
  async baseCapabilities(): Promise<BaseCapability[]> {
    return array(await this.transport.request('/agent-base-capabilities'), value => {
      const row = object(value);
      if (!baseCapabilityIds.includes(row.id as BaseCapabilityId) || (row.requires !== null && row.requires !== 'knowledge' && row.requires !== 'business')) throw invalid();
      return { id: row.id as BaseCapabilityId, name: text(row.name, 80, true), description: text(row.description, 400), requires: row.requires };
    });
  }
  async create(configuration: AgentConfiguration): Promise<AgentDraft> {
    const input = decodeAgentConfiguration(configuration);
    const result = decodeDraft(await this.transport.request('/agents', 'POST', input));
    if (result.revision !== 1 || JSON.stringify(result.configuration) !== JSON.stringify(input)) throw invalid();
    return result;
  }
  async save(id: string, expected: number, configuration: AgentConfiguration): Promise<AgentDraft> {
    const path = '/agents/' + platformId(id) + '/draft';
    const input = { expected_revision: revision(expected), configuration: decodeAgentConfiguration(configuration) };
    let result: AgentDraft;
    try { result = decodeDraft(await this.transport.request(path, 'PUT', input)); }
    catch (reason) {
      if (!(reason instanceof DataError) || reason.code !== 'network') throw reason;
      // Never blindly repeat a write. Only the exact next revision and exact content prove it.
      const current = await this.get(id);
      if (current.revision === expected) throw reason;
      if (current.revision !== expected + 1 || !sameSaved(current.configuration, input.configuration)) throw new DataError('conflict', '保存结果无法确定，当前草稿已变化；请重新读取，输入不会自动覆盖');
      return current;
    }
    if (result.id !== id || result.revision !== expected + 1 || !sameSaved(result.configuration, input.configuration)) throw invalid();
    return result;
  }
  async freeze(id: string, expected: number): Promise<FrozenAgentVersion> {
    let result: FrozenAgentVersion;
    try {
      result = decodeVersion(await this.transport.request('/agents/' + platformId(id) + '/versions', 'POST',
        { expected_revision: revision(expected), confirmed: true }));
    } catch (reason) {
      if (!(reason instanceof DataError) || reason.code !== 'network') throw reason;
      const matches = (await this.versions(id)).filter(version => version.revision === expected);
      if (matches.length !== 1) throw new DataError('conflict', '冻结结果未确认，请读取该修订的版本记录；不能假定已冻结');
      result = matches[0];
    }
    if (result.agent_id !== id || result.revision !== expected) throw invalid();
    return result;
  }
  /** Published knowledge the person may select; the server resolves the exact published version. */
  async usages(id: string): Promise<AgentUsage[]> {
    return array(await this.transport.request('/agents/' + platformId(id) + '/usages'), value => {
      const row = object(value);
      if (typeof row.label !== 'string' || !row.label || row.label.length > 200 || typeof row.kind !== 'string' || !USAGE_KINDS.includes(row.kind)) throw new DataError('validation', '智能体使用情况响应无效');
      return { kind: row.kind as AgentUsage['kind'], label: row.label };
    }, 100);
  }
  /** Soft delete: the agent leaves lists; versions, conversations and audit stay. */
  async remove(id: string): Promise<void> {
    await this.transport.request('/agents/' + platformId(id), 'DELETE');
  }
  async knowledgeOptions(): Promise<KnowledgeOption[]> {
    return array(await this.transport.request('/agents/knowledge-options'), item => {
      const row = object(item);
      return { assetId: platformId(row.asset_id), name: text(row.name, 200, true), description: text(row.description, 4000), publishedVersion: text(row.published_version, 200, true) };
    }, 500);
  }
  async versions(id: string): Promise<FrozenAgentVersion[]> {
    const result = array(await this.transport.request('/agents/' + platformId(id) + '/versions'), decodeVersion, 10000);
    if (result.some(version => version.agent_id !== id)) throw invalid();
    return result;
  }
  async businesses(limit = 100, offset = 0): Promise<AgentBusinessGroup[]> {
    if (!Number.isSafeInteger(limit) || limit < 1 || limit > 100 || !Number.isSafeInteger(offset) || offset < 0) throw invalid();
    const page = await this.businessPage('/business-capability-publications?limit=' + limit + '&offset=' + offset, limit);
    // Only the groups touching a page boundary can be split; the rest of a directory page is already complete.
    const split = (index: number) => (page.count === limit && index === page.groups.length - 1) || (offset > 0 && index === 0);
    return Promise.all(page.groups.map((observed, index) => split(index) ? this.exactBusiness(observed) : observed));
  }
  /** Selection always works from the exact version read, never from a directory page that may split a Business. */
  exactBusinesses(groups: readonly AgentBusinessGroup[]): Promise<AgentBusinessGroup[]> {
    return Promise.all(groups.map(group => this.exactBusiness(group)));
  }
  private async exactBusiness(observed: AgentBusinessGroup): Promise<AgentBusinessGroup> {
    const path = '/business-capability-publications?limit=100&offset=0&business_id=' + observed.businessId + '&business_version_id=' + observed.versionId;
    const exact = await this.businessPage(path, 100);
    if (exact.count === 100) {
      const next = await this.businessPage(path.replace('offset=0', 'offset=100'), 100);
      if (next.count) throw new DataError('validation', '该业务超出智能体可装配的 100 个发布项上限，不能部分装配');
    }
    const complete = exact.groups[0];
    if (exact.groups.length !== 1 || !complete || complete.key !== observed.key || complete.hash !== observed.hash || complete.revision !== observed.revision) throw new DataError('conflict', '业务目录已变化，请重新读取后选择');
    return complete;
  }
  private async businessPage(path: string, maximum: number): Promise<{ groups: AgentBusinessGroup[]; count: number }> {
    const rows = array(await this.transport.request(path), object, maximum);
    const groups = new Map<string, AgentBusinessGroup>(), publications = new Set<string>();
    for (const row of rows) {
      const pub = object(row.publication), candidate = object(row.candidate), mapping = object(candidate.mapping), declaration = object(candidate.declaration);
      const businessId = platformId(mapping.business_id), versionId = platformId(mapping.business_version_id), key = businessId + ':' + versionId;
      const publicationId = platformId(pub.id), candidateId = platformId(candidate.id), capabilityId = platformId(mapping.capability_id);
      if (publications.has(publicationId) || pub.candidate_id !== candidateId || declaration.id !== capabilityId ||
        typeof pub.enabled !== 'boolean' || typeof row.selectable !== 'boolean' || row.selectable && !pub.enabled ||
        declaration.kind !== 'Query' && declaration.kind !== 'Action' ||
        !['instances', 'instance', 'task', 'start', 'task_action', 'enterprise_query', 'enterprise_action'].includes(String(mapping.operation))) throw invalid();
      publications.add(publicationId);
      const businessHash = hash(candidate.business_hash), businessRevision = revision(row.business_revision), name = text(row.business_name, 160, true), purpose = text(row.business_purpose, 4000, true);
      hash(candidate.digest); revision(pub.revision);
      const previous = groups.get(key);
      if (previous && (previous.hash !== businessHash || previous.revision !== businessRevision || previous.name !== name || previous.purpose !== purpose)) throw invalid();
      const group = previous ?? { key, businessId, versionId, hash: businessHash, revision: businessRevision, name, purpose, selectable: true, capabilities: [] };
      group.capabilities.push({ publicationId, candidateId, capabilityId, name: text(declaration.name, 160, true), kind: declaration.kind,
        version: text(declaration.version, 200, true), operation: mapping.operation as AgentBusinessCapability['operation'],
        semantics: text(declaration.semantics, 8000), sideEffects: text(declaration.side_effects, 8000),
        inputFields: array(declaration.input_fields, platformId, 200), outputFields: array(declaration.output_fields, platformId, 200), selectable: row.selectable });
      group.selectable &&= row.selectable;
      groups.set(key, group);
    }
    return { groups: [...groups.values()], count: rows.length };
  }
  selectBusinesses(configuration: AgentConfiguration, groups: readonly AgentBusinessGroup[], keys: readonly string[]): AgentConfiguration {
    const selected = keys.map(key => groups.find(group => group.key === key));
    if (new Set(keys).size !== keys.length || selected.some(group => !group?.selectable)) throw new DataError('validation', '只能选择当前已发布且依赖可用的精确业务版本');
    return decodeAgentConfiguration({ ...structuredClone(configuration), publication_ids: selected.flatMap(group => group!.capabilities.map(cap => cap.publicationId)) });
  }
}

/** Local prerequisites are guidance; the authoritative freeze re-resolves every dependency. */
export function agentFreezePrerequisites(configuration: AgentConfiguration): string[] {
  const issues: string[] = [];
  if (!configuration.publication_ids.length && !configuration.data_qa_models?.length && !configuration.extra_knowledge.length && !configuration.data_spaces?.length) issues.push('请选择至少一个已发布业务能力、问数能力、资料库或知识库');
  if (!configuration.model_policy) issues.push('请保存精确模型策略引用');
  if (!configuration.channel_intent.length) issues.push('请选择至少一个网页或移动网页渠道意图');
  return issues;
}
