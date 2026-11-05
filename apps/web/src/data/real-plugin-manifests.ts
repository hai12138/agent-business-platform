import { access, accessToken, platformId, type AccessSession } from './access';
import { DataError, HttpResponseError } from './contracts';
import { HttpRepository } from './http';
import {decodeCalendar,type CalendarDefinition} from './calendar-domain';

export interface ManifestParameter { name: string; kind: 'boolean' | 'integer' | 'text' | 'resource_reference'; required: boolean; minimum: number | null; maximum: number | null; max_length: number | null }
export interface ManifestDependency { kind: 'plugin' | 'calendar' | 'service_identity' | 'channel' | 'data_egress_policy'; reference: { resource_id: string; version: string } }
export interface ManifestConfiguration {
  name: string; mechanism: 'sla' | 'calendar' | 'trigger' | 'notification'; environment: 'TEST';
  parameters: ManifestParameter[]; dependencies: ManifestDependency[]; timer_semantics: 'elapsed' | 'working_time' | 'none';
  pause_policy: 'retain_absolute_due_date'; interrupting: false;
  calendar?: CalendarDefinition;
}
export interface PluginManifest {
  id: string; revision: number; selected_revision: number; configuration: ManifestConfiguration; configuration_digest: string;
  disabled: boolean; owner_id: string; actor_id: string; trace_id: string; reason: string; created_at: string;
}
export interface PublishedPluginManifest {
  id: string; version: number; configuration: ManifestConfiguration; configuration_digest: string; disabled: boolean;
  published_at: string; schema_validated: true; execution_state: 'blocked'; blocker: 'calendar_and_runtime_qualification_required';
}
export interface ManifestPage { items: PluginManifest[]; next_offset: number | null }
interface Transport { request(path: string): Promise<unknown> }
interface Identity { session(): Promise<AccessSession>; generation(): number }
const invalid = () => new DataError('validation', '插件服务响应与公开契约不一致，请重试或联系管理员。');
function object(value: unknown, keys: readonly string[]): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value) || Object.keys(value).length !== keys.length || Object.keys(value).some(key => !keys.includes(key))) throw invalid();
  return value as Record<string, unknown>;
}
function text(value: unknown, maximum: number, minimum = 0): string {
  if (typeof value !== 'string' || [...value].length < minimum || [...value].length > maximum) throw invalid();
  return value;
}
function integer(value: unknown, minimum = 1, maximum = 1000000000): number {
  if (!Number.isSafeInteger(value) || Number(value) < minimum || Number(value) > maximum) throw invalid();
  return Number(value);
}
function choice<T extends string>(value: unknown, choices: readonly T[]): T {
  if (typeof value !== 'string' || !choices.includes(value as T)) throw invalid(); return value as T;
}
function boolean(value: unknown): boolean { if (typeof value !== 'boolean') throw invalid(); return value; }
function date(value: unknown): string { const result = text(value, 100, 1); if (!Number.isFinite(Date.parse(result)) || !/(Z|[+-]\d\d:\d\d)$/.test(result)) throw invalid(); return result; }
function digest(value: unknown): string { const result = text(value, 64, 64); if (!/^[a-f0-9]{64}$/.test(result)) throw invalid(); return result; }
function list<T>(value: unknown, decode: (value: unknown) => T, maximum = 50): T[] { if (!Array.isArray(value) || value.length > maximum) throw invalid(); return value.map(decode); }
function configuration(value: unknown): ManifestConfiguration {
  const hasCalendar=!!value&&typeof value==='object'&&Object.hasOwn(value,'calendar');
  const row = object(value, ['name', 'mechanism', 'environment', 'parameters', 'dependencies', 'timer_semantics', 'pause_policy', 'interrupting',...(hasCalendar?['calendar']:[])]);
  const name = text(row.name, 160, 1), mechanism = choice(row.mechanism, ['sla', 'calendar', 'trigger', 'notification']), timer = choice(row.timer_semantics, ['elapsed', 'working_time', 'none']);
  if (!name.trim() || row.environment !== 'TEST' || row.pause_policy !== 'retain_absolute_due_date' || row.interrupting !== false || ['sla', 'calendar'].includes(mechanism) && timer === 'none' || mechanism === 'notification' && timer !== 'none') throw invalid();
  const parameters = list(row.parameters, value => {
    const p = object(value, ['name', 'kind', 'required', 'minimum', 'maximum', 'max_length']);
    const name = text(p.name, 40, 1), kind = choice(p.kind, ['boolean', 'integer', 'text', 'resource_reference']);
    if (!/^[a-z][a-z0-9_]{0,39}$/.test(name)) throw invalid();
    const minimum = p.minimum === null ? null : integer(p.minimum, 0, 31536000), maximum = p.maximum === null ? null : integer(p.maximum, 0, 31536000), max_length = p.max_length === null ? null : integer(p.max_length, 1, 2000);
    if (kind === 'integer' ? minimum === null || maximum === null || minimum > maximum : minimum !== null || maximum !== null) throw invalid();
    if ((kind === 'text') !== (max_length !== null)) throw invalid();
    return { name, kind, required: boolean(p.required), minimum, maximum, max_length };
  });
  const dependencies = list(row.dependencies, value => {
    const d = object(value, ['kind', 'reference']), r = object(d.reference, ['resource_id', 'version']);
    const version = text(r.version, 200, 1); if (!version.trim() || ['latest', 'current', 'default', '*'].includes(version.trim().toLowerCase())) throw invalid();
    return { kind: choice(d.kind, ['plugin', 'calendar', 'service_identity', 'channel', 'data_egress_policy']), reference: { resource_id: platformId(r.resource_id), version } };
  });
  if (new Set(parameters.map(p => p.name)).size !== parameters.length || new Set(dependencies.map(d => d.kind + ':' + d.reference.resource_id.toLowerCase() + ':' + d.reference.version)).size !== dependencies.length) throw invalid();
  const calendar=hasCalendar?decodeCalendar(row.calendar):undefined;
  if(calendar&&(mechanism!=='calendar'||timer!=='working_time'||parameters.length||dependencies.length))throw invalid();
  return { name, mechanism, environment: 'TEST', parameters, dependencies, timer_semantics: timer, pause_policy: 'retain_absolute_due_date', interrupting: false,...(calendar?{calendar}:{}) };
}
function manifest(value: unknown): PluginManifest {
  const row = object(value, ['id', 'revision', 'selected_revision', 'configuration', 'configuration_digest', 'disabled', 'owner_id', 'actor_id', 'trace_id', 'reason', 'created_at']);
  const revision = integer(row.revision), selected_revision = integer(row.selected_revision); if (selected_revision > revision) throw invalid();
  return { id: platformId(row.id), revision, selected_revision, configuration: configuration(row.configuration), configuration_digest: digest(row.configuration_digest), disabled: boolean(row.disabled),
    owner_id: platformId(row.owner_id), actor_id: platformId(row.actor_id), trace_id: platformId(row.trace_id), reason: text(row.reason, 2000), created_at: date(row.created_at) };
}
function published(value: unknown): PublishedPluginManifest {
  const row = object(value, ['id', 'version', 'configuration', 'configuration_digest', 'disabled', 'published_at', 'schema_validated', 'execution_state', 'blocker']);
  if (row.schema_validated !== true || row.execution_state !== 'blocked' || row.blocker !== 'calendar_and_runtime_qualification_required') throw invalid();
  return { id: platformId(row.id), version: integer(row.version), configuration: configuration(row.configuration), configuration_digest: digest(row.configuration_digest), disabled: boolean(row.disabled), published_at: date(row.published_at), schema_validated: true, execution_state: 'blocked', blocker: 'calendar_and_runtime_qualification_required' };
}
/** Existing read-only Plugin Manifest contracts; no arbitrary URL, mutation or preview fallback. */
export class PluginManifestClient {
  constructor(private readonly transport: Transport, private readonly identity: Identity = { session: () => access.session(), generation: accessToken.snapshot }) {}
  private async read<T>(path: string, decode: (value: unknown) => T): Promise<T> {
    const generation = this.identity.generation();
    const current = () => { if (generation !== this.identity.generation()) throw new DataError('permission', '会话或权限已变化，请重新读取。'); };
    const session = await this.identity.session(); current();
    if (session.subject_type !== 'human') throw new DataError('permission', '插件管理需要已验证的人员会话。'); platformId(session.subject_id);
    const result = await this.transport.request(path); current(); return decode(result);
  }
  private pageAt(path: string, offset: number, identity?: string): Promise<ManifestPage> {
    integer(offset, 0, 10000);
    return this.read(path + '?limit=50&offset=' + offset, value => {
      const row = object(value, ['items', 'next_offset']), items = list(row.items, manifest);
      const next_offset = row.next_offset === null ? null : integer(row.next_offset, 1, 10050);
      if (next_offset !== null && next_offset !== offset + 50 || identity && items.some(item => item.id !== identity)) throw invalid();
      const keys = items.map(item => identity ? item.selected_revision : item.id.toLowerCase()); if (new Set(keys).size !== items.length) throw invalid();
      if (!identity && items.some(item => item.selected_revision !== item.revision)) throw invalid();
      return { items, next_offset };
    });
  }
  page(offset = 0) { return this.pageAt('/plugin-manifests', offset); }
  history(id: string, offset = 0) { return this.pageAt('/plugin-manifests/' + platformId(id) + '/revisions', offset, id); }
  get(id: string, revision?: number) {
    const path = '/plugin-manifests/' + platformId(id) + (revision === undefined ? '' : '/revisions/' + integer(revision));
    return this.read(path, value => { const result = manifest(value); if (result.id !== id || result.selected_revision !== (revision ?? result.revision)) throw invalid(); return result; });
  }
  version(id: string, version: number) {
    return this.read('/plugin-manifests/' + platformId(id) + '/versions/' + integer(version), value => { const result = published(value); if (result.id !== id || result.version !== version) throw invalid(); return result; });
  }
}
export function pluginReadMessage(error: unknown): string {
  if (error instanceof HttpResponseError) {
    if (error.status === 403) return '读取被拒绝（403）：需要当前测试环境范围的 plugin_manifest/read 权限。目录与精确资源分别授权。';
    if (error.status === 401) return '会话已失效，请重新登录后读取。';
    if (error.status === 404) return '所请求的插件、修订或发布版本不存在（404）；修订存在不代表已经发布。';
    if (error.status === 503) return '插件读取服务当前未配置或不可用（503），请联系管理员。';
  }
  if (error instanceof DataError && error.code === 'permission') return '身份或权限已变化，请重新验证会话后读取。';
  if (error instanceof DataError && error.code === 'network') return '插件服务连接失败，请重试；没有使用预览数据替代。';
  return '插件读取未完成或响应无效，请重试；未将失败结果计为零。';
}
export const pluginManifests = new PluginManifestClient(new HttpRepository(import.meta.env.VITE_API_BASE_URL ?? '/api'));
