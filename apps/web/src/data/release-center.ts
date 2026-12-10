import { platformId } from './access';
import { decodeVersion, type FrozenAgentVersion } from './agent-assembly';
import { decodeAgentEntryPolicy, type AgentEntryPolicy } from './agent-runtime-test';
import { DataError, HttpResponseError, type ReleaseConflictCode } from './contracts';
import { subtleDigest } from './webcrypto';

export type Environment = 'TEST';
export type Operation = 'capture' | 'preflight' | 'promote' | 'pause' | 'resume' | 'disable' | 'rollback' | 'channel_create' | 'channel_update' | 'channel_verify' | 'channel_bind';
export type Kind = 'candidate' | 'deployment' | 'channel';
export type ChannelKind = 'web' | 'h5' | 'wechat' | 'wecom' | 'feishu' | 'api';
export interface Check { code: string; passed: boolean; source_id: string | null; source_hash: string | null; rate_percent?: number | null; observed_at?: string | null; uncovered_publication_ids?: string[]; has_negative?: boolean | null; manual_passed?: number | null }
export interface Source { version: FrozenAgentVersion; configuration: { id: string; revision: number; policy: AgentEntryPolicy }; availability: { revision: number; enabled: boolean } | null }
export interface TestVersion extends Source { state: 'enabled' | 'disabled' | 'stale' | 'unavailable' }
export interface Candidate { id: string; owner_id: string; environment: Environment; source: Source; content_hash: string; captured_at: string }
export interface Deployment { id: string; candidate_id: string; agent_id: string; agent_version_id: string; content_hash: string; environment: Environment; revision: number; state: 'active' | 'paused' | 'disabled'; created_at: string; changed_at: string }
export interface ChannelConfig { name: string; settings: { kind: ChannelKind; corporation_id?: string; application_id?: string; credential_reference?: string; verification_reference?: string; encryption_reference?: string; service_identity_id?: string; requests_per_minute?: number; audience?: 'visitor' }; audience_user_ids: string[]; callback_url: string | null }
export interface Channel { id: string; agent_id: string; environment: Environment; revision: number; configuration: ChannelConfig; enabled: boolean; deployment_id: string | null; verification_checks: Check[]; verified_configuration_hash: string | null; created_at: string; changed_at: string }
export interface Preflight { id: string; candidate_id: string; content_hash: string; checks: Check[]; checked_at: string }
export interface Receipt { id: string; actor_id: string; operation: Operation; key: string; request_hash: string; resource_id: string; revision: number; result_id: string; recorded_at: string }
export interface Page<T> { items: T[]; next_offset: number | null }
export interface TestPage extends Page<TestVersion> { enabled_count: number; version_count: number; observed_at: string }
export interface Pending { actor: string; key: string; operation: Operation; hash: string; target: string | null }
interface Transport { request(path: string, method?: string, body?: unknown): Promise<unknown> }
const invalid = () => new DataError('validation', '发布数据不完整，请重新读取');
const obj = (v: unknown): Record<string, unknown> => { if (!v || typeof v !== 'object' || Array.isArray(v)) throw invalid(); return v as Record<string, unknown>; };
const str = (v: unknown): string => { if (typeof v !== 'string' || v.length > 4000) throw invalid(); return v; };
const num = (v: unknown, min = 1): number => { if (!Number.isSafeInteger(v) || Number(v) < min) throw invalid(); return Number(v); };
const bool = (v: unknown): boolean => { if (typeof v !== 'boolean') throw invalid(); return v; };
const hash = (v: unknown): string => { if (typeof v !== 'string' || !/^[a-f0-9]{64}$/.test(v)) throw invalid(); return v; };
const date = (v: unknown): string => { const s = str(v); if (!Number.isFinite(Date.parse(s))) throw invalid(); return s; };
const choice = <T extends string>(v: unknown, values: readonly T[]): T => { if (typeof v !== 'string' || !values.includes(v as T)) throw invalid(); return v as T; };
const env = (v: unknown) => choice(v, ['TEST'] as const);
const array = <T>(v: unknown, decode: (v: unknown) => T, max = 100): T[] => { if (!Array.isArray(v) || v.length > max) throw invalid(); return v.map(decode); };
const nullableId = (v: unknown) => v === null ? null : platformId(v);
const operations: readonly Operation[] = ['capture', 'preflight', 'promote', 'pause', 'resume', 'disable', 'rollback', 'channel_create', 'channel_update', 'channel_verify', 'channel_bind'];
const check = (v: unknown): Check => { const r = obj(v); return { code: str(r.code), passed: bool(r.passed), source_id: nullableId(r.source_id), source_hash: r.source_hash === null ? null : hash(r.source_hash), rate_percent: Number.isInteger(r.rate_percent) ? Number(r.rate_percent) : null, observed_at: typeof r.observed_at === 'string' ? r.observed_at : null, uncovered_publication_ids: Array.isArray(r.uncovered_publication_ids) ? r.uncovered_publication_ids.map(platformId) : [], has_negative: typeof r.has_negative === 'boolean' ? r.has_negative : null, manual_passed: Number.isInteger(r.manual_passed) ? Number(r.manual_passed) : null }; };
function source(value: unknown): Source {
  const r = obj(value), version = decodeVersion(r.version), c = obj(r.configuration), a = r.availability === null ? null : obj(r.availability);
  if (c.agent_id !== version.agent_id || c.agent_version_id !== version.id || c.agent_hash !== version.integrity_hash || c.environment !== 'TEST') throw invalid();
  if (a && (a.configuration_id !== c.id || a.agent_version_id !== version.id || a.environment !== 'TEST')) throw invalid();
  return { version, configuration: { id: platformId(c.id), revision: num(c.revision), policy: decodeAgentEntryPolicy(c.policy, version) }, availability: a ? { revision: num(a.revision), enabled: bool(a.enabled) } : null };
}
export function decodeCandidate(value: unknown): Candidate { const r = obj(value), s = source(r.source); if (r.content_hash !== s.version.integrity_hash || !s.availability?.enabled) throw invalid(); return { id: platformId(r.id), owner_id: platformId(r.owner_id), environment: env(r.environment), source: s, content_hash: hash(r.content_hash), captured_at: date(r.captured_at) }; }
export function decodeDeployment(value: unknown): Deployment { const r = obj(value); return { id: platformId(r.id), candidate_id: platformId(r.candidate_id), agent_id: platformId(r.agent_id), agent_version_id: platformId(r.agent_version_id), content_hash: hash(r.content_hash), environment: env(r.environment), revision: num(r.revision), state: choice(r.state, ['active', 'paused', 'disabled'] as const), created_at: date(r.created_at), changed_at: date(r.changed_at) }; }
export function decodeChannelConfig(value: unknown): ChannelConfig {
  const r = obj(value), s = obj(r.settings), kind = choice(s.kind, ['web', 'h5', 'wechat', 'wecom', 'feishu', 'api'] as const), settings: ChannelConfig['settings'] = { kind };
  if (kind === 'wecom') settings.corporation_id = str(s.corporation_id);
  if (kind === 'wecom' || kind === 'feishu') { settings.application_id = str(s.application_id); settings.verification_reference = platformId(s.verification_reference); settings.encryption_reference = platformId(s.encryption_reference); }
  if (kind !== 'web' && kind !== 'h5' && kind !== 'wechat') settings.credential_reference = platformId(s.credential_reference);
  if ((kind === 'web' || kind === 'h5') && s.audience === 'visitor') settings.audience = 'visitor';
  if (kind === 'api') { settings.service_identity_id = platformId(s.service_identity_id); settings.requests_per_minute = num(s.requests_per_minute); if (settings.requests_per_minute > 10000) throw invalid(); }
  const audience = array(r.audience_user_ids, platformId, 200); if (new Set(audience).size !== audience.length) throw invalid();
  return { name: str(r.name), settings, audience_user_ids: audience, callback_url: r.callback_url === null ? null : str(r.callback_url) };
}
export function decodeChannel(value: unknown): Channel { const r = obj(value); return { id: platformId(r.id), agent_id: platformId(r.agent_id), environment: env(r.environment), revision: num(r.revision), configuration: decodeChannelConfig(r.configuration), enabled: bool(r.enabled), deployment_id: nullableId(r.deployment_id), verification_checks: array(r.verification_checks, check), verified_configuration_hash: r.verified_configuration_hash === null ? null : hash(r.verified_configuration_hash), created_at: date(r.created_at), changed_at: date(r.changed_at) }; }
function page<T>(v: unknown, decode: (v: unknown) => T): Page<T> { const r = obj(v); if (r.scope !== 'visible_page') throw invalid(); return { items: array(r.items, decode), next_offset: r.next_offset === null ? null : num(r.next_offset, 0) }; }
export function decodeTestPage(v: unknown): TestPage { const r = obj(v), p = page(v, item => { const row = obj(item); if (row.source_kind !== 'test_availability') throw invalid(); return { ...source(row), state: choice(row.state, ['enabled', 'disabled', 'stale', 'unavailable'] as const) }; }); const enabled = num(r.enabled_count, 0), count = num(r.version_count, 0); if (count !== p.items.length || enabled !== p.items.filter(x => x.state === 'enabled').length) throw invalid(); return { ...p, enabled_count: enabled, version_count: count, observed_at: date(r.observed_at) }; }
export function decodeReceipt(v: unknown, pending: Pending): Receipt { const r = obj(v); if (r.actor_id !== pending.actor || r.key !== pending.key || r.operation !== pending.operation || r.request_hash !== pending.hash) throw invalid(); return { id: platformId(r.id), actor_id: platformId(r.actor_id), operation: choice(r.operation, operations), key: platformId(r.key), request_hash: hash(r.request_hash), resource_id: platformId(r.resource_id), revision: num(r.revision), result_id: platformId(r.result_id), recorded_at: date(r.recorded_at) }; }
export class ReleaseCenterClient {
  constructor(private transport: Transport) {}
  async tests(offset = 0): Promise<TestPage> { return decodeTestPage(await this.transport.request('/release-center/test-versions?limit=20&offset=' + num(offset, 0))); }
  async candidates(environment: Environment, offset = 0) { return page(await this.transport.request(`/release-center/records/candidate?environment=${env(environment)}&limit=20&offset=${num(offset, 0)}`), decodeCandidate); }
  async deployments(environment: Environment, offset = 0) { return page(await this.transport.request(`/release-center/records/deployment?environment=${env(environment)}&limit=20&offset=${num(offset, 0)}`), decodeDeployment); }
  async channels(environment: Environment, offset = 0) { return page(await this.transport.request(`/release-center/records/channel?environment=${env(environment)}&limit=20&offset=${num(offset, 0)}`), decodeChannel); }
  async preflight(id: string): Promise<Preflight> { const r = obj(await this.transport.request('/release-center/preflights/' + platformId(id))); if (r.id !== id) throw invalid(); return { id, candidate_id: platformId(r.candidate_id), content_hash: hash(r.content_hash), checks: array(r.checks, check), checked_at: date(r.checked_at) }; }
  async history(channel: string): Promise<Channel[]> { const rows = array(await this.transport.request('/release-center/history/channel/' + platformId(channel)), decodeChannel, 10000); if (rows.some(r => r.id !== channel)) throw invalid(); return rows; }
  async submit(pending: Pending, body: Record<string, unknown>): Promise<Receipt> { if (body.idempotency_key !== pending.key || await requestHash(pending.operation, pending.target, body) !== pending.hash) throw invalid(); return decodeReceipt(await this.transport.request(commandPath(pending), 'POST', body), pending); }
  async recover(pending: Pending): Promise<Receipt> { return decodeReceipt(await this.transport.request('/release-center/receipts/' + choice(pending.operation, operations) + '/' + platformId(pending.key)), pending); }
}
function commandPath(p: Pending): string { const prefix = '/release-center/'; if (p.operation === 'capture') return prefix + 'candidates'; if (p.operation === 'channel_create') return prefix + 'channels'; const id = platformId(p.target); if (p.operation === 'preflight' || p.operation === 'promote') return prefix + `candidates/${id}/${p.operation}`; if (p.operation === 'pause' || p.operation === 'resume' || p.operation === 'disable') return prefix + `deployments/${id}/${p.operation}`; return prefix + `channels/${id}/${({ channel_update: 'configuration', channel_verify: 'verify', channel_bind: 'bind', rollback: 'rollback' })[p.operation]}`; }
const canonical = (value: unknown): unknown => Array.isArray(value) ? value.map(canonical) : value && typeof value === 'object' ? Object.fromEntries(Object.entries(value).sort(([a], [b]) => a < b ? -1 : a > b ? 1 : 0).map(([k, v]) => [k, canonical(v)])) : value;
export async function requestHash(operation: Operation, target: string | null, body: Record<string, unknown>): Promise<string> { const bytes = new TextEncoder().encode(JSON.stringify(canonical({ operation, id: target, body }))); return Array.from(new Uint8Array(await subtleDigest('SHA-256', bytes)), x => x.toString(16).padStart(2, '0')).join(''); }
/** Identity and request digest only. Unknown outcomes remain locked across reloads. */
export class ReleaseJournal {
  constructor(private storage: Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>) {}
  private key(actor: string) { return 'abp.release.pending.v1:' + platformId(actor); }
  read(actor: string): Pending | undefined { const raw = this.storage.getItem(this.key(actor)); if (!raw) return; const r = obj(JSON.parse(raw)); if (Object.keys(r).sort().join(',') !== 'actor,hash,key,operation,target' || r.actor !== actor) throw invalid(); return { actor, key: platformId(r.key), operation: choice(r.operation, operations), hash: hash(r.hash), target: nullableId(r.target) }; }
  begin(p: Pending) { if (this.read(p.actor)) throw new DataError('conflict', '请先核实原请求'); const raw = JSON.stringify(p); this.storage.setItem(this.key(p.actor), raw); if (this.storage.getItem(this.key(p.actor)) !== raw) throw invalid(); }
  clear(p: Pending) { const current = this.read(p.actor); if (!current || current.actor !== p.actor || current.key !== p.key || current.operation !== p.operation || current.hash !== p.hash || current.target !== p.target) throw invalid(); this.storage.removeItem(this.key(p.actor)); }
}
export const checkLabels: Record<string, string> = { immutable_content: '版本内容摘要', test_availability_current: '测试启用与依赖', capability_execution: '能力执行证据', capability_query_execution: '查询执行证据', capability_action_execution: '操作执行证据', knowledge_publication: '已发布知识与来源', model_binding: '模型绑定与测试证据', environment_runtime: '目标环境运行链', channel_adapter: '渠道适配器', routing_evaluation_passed: '自动测试通过率' };
export const ROUTING_GATE_PERCENT = 90;

const conflictMessages: Record<ReleaseConflictCode, string> = {
  release_channel_not_declared: '该版本未声明此渠道。请在智能体版本及测试入口配置中声明后重新发布。',
  release_channel_unverified: '渠道配置尚未验证，请先验证当前配置。',
  release_audience_widening: '所选人员超出智能体入口的使用人员范围',
  release_preflight_blocked: '版本依赖或验证记录已变化，请重新预检并处理未通过项。',
  release_revision_conflict: '记录已变化或已停用，请刷新后查看当前状态。',
  release_source_revision_conflict: '来源配置已变化，请刷新后重新准备候选。',
  release_channel_target_mismatch: '目标部署当前不可用或与渠道不匹配，请选择可用的同一智能体部署。',
  release_channel_exists: '该智能体已配置此渠道，请编辑现有渠道。',
  release_channel_unbound: '渠道尚未绑定发布版本，请先绑定可用版本。',
  release_rollback_target_not_in_history: '只能回滚到该渠道历史中使用过的部署。',
};
export function releaseErrorMessage(error: unknown): string {
  if (error instanceof HttpResponseError) {
    if (error.status === 409 && error.reasonCode && Object.hasOwn(conflictMessages, error.reasonCode)) return conflictMessages[error.reasonCode as ReleaseConflictCode];
    if (error.status === 503) return '发布管理尚未配置。测试版本仍可查看。';
  }
  return error instanceof Error ? error.message : '读取失败，请重试';
}
