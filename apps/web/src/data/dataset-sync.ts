import { platformId } from './access';
import type { AccountLabel } from './account-labels';
import { DataError } from './contracts';
import type { DatasetDefinition, DatasetKind } from './datasets';
import { platform } from './service';

interface Port { request(path: string, method?: string, body?: unknown): Promise<unknown> }
export interface Consent { source_id: string; allowed: boolean; set_by: string | null; set_at: string | null; note: string }
export interface SyncConfig {
  dataset_revision: number; mode: 'full' | 'incremental'; cursor_field: string | null; lookback_seconds: number; interval_seconds: number;
  retention_mode: 'forever' | 'days'; retention_days: number | null; weekly_reconcile: boolean; page_size: number | null; requests_per_second: number | null;
  state: 'active' | 'paused' | 'blocked'; state_reason: string | null; cursor_value: { type: string; value: string } | null; next_run_at: string | null; consecutive_failures: number;
}
export interface SyncRun {
  id: string; kind: 'scheduled' | 'manual' | 'reconcile'; state: 'queued' | 'running' | 'completed' | 'failed' | 'aborted'; created_at: string; started_at: string | null; finished_at: string | null;
  rows_read: number; rows_written: number; rows_rejected: number; rejected_reasons: Record<string, number>; data_as_of: string | null; schema_check: { new_fields?: string[]; duplicate_keys?: number; warnings?: string[]; key_check?: { duplicates: number }; reconcile?: { marked_deleted: number; restored: number } } | null; error_code: string | null;
}
export interface SyncOverview { config: SyncConfig | null; runs: SyncRun[] }
export interface SyncForm {
  mode: 'full' | 'incremental'; cursorField: string; lookbackAmount: string; lookbackUnit: Unit; intervalAmount: string; intervalUnit: Unit;
  retention: 'forever' | 'days'; retentionDays: string; weekly: boolean; pageSize: string; rps: string;
}
export type Unit = 'minute' | 'hour' | 'day';

const invalid = () => new DataError('validation', '同步响应不符合公开合同，请重新读取核实');
const isRecord = (value: unknown): value is Record<string, unknown> => !!value && typeof value === 'object' && !Array.isArray(value);
const lazy = (): Port => platform.http;

export const unitSeconds: Record<Unit, number> = { minute: 60, hour: 3600, day: 86400 };
export const unitLabels: Record<Unit, string> = { minute: '分钟', hour: '小时', day: '天' };
export const stateLabels = { active: '正常', paused: '已暂停', blocked: '已阻止' } as const;
export const runStateLabels = { queued: '排队中', running: '运行中', completed: '成功', failed: '失败', aborted: '已中止' } as const;
export const runKindLabels = { scheduled: '定时', manual: '手动', reconcile: '核对' } as const;
export const codeLabels: Record<string, string> = {
  storage_consent_required: '数据源未允许落库', schema_type_changed: '源端字段类型已变化', schema_missing_field: '源端缺少已确认的字段', schema_field_missing: '源端缺少已确认的字段',
  repeated_failure: '连续失败已达上限', consent_revoked: '落库许可已撤销', paused_by_user: '已手动暂停', row_limit: '超过单次 100 万行上限，已中止', time_limit: '超过单次 30 分钟上限，已中止',
  page_limit: '超过单次页数上限，已中止', interrupted: '运行被中断', source_read_failed: '读取源端失败', source_unavailable: '源端无法连接', source_rate_limited: '源端限流，重试后仍失败',
  source_http_rejected: '源端拒绝了请求', source_response_invalid: '源端返回的内容无法解析', source_response_too_large: '源端响应过大', credential_unavailable: '凭据不可用',
  destination_not_approved: '出网目的地未获批准', catalog_unavailable: '无法读取源端目录', type_integer: '整数类型不符', type_decimal: '小数类型不符', type_boolean: '布尔类型不符',
  type_date: '日期格式不符', type_datetime: '时间格式不符', null_primary_key: '主键为空', duplicate_key: '主键重复（已拒收）', duplicate_keys: '主键重复（已拒收）',
};
export const codeLabel = (code: string | null | undefined) => (code ? codeLabels[code] ?? code : '');

export function decodeConsent(value: unknown): Consent {
  if (!isRecord(value) || typeof value.allowed !== 'boolean') throw invalid();
  return { source_id: String(value.source_id), allowed: value.allowed, set_by: typeof value.set_by === 'string' ? value.set_by : null, set_at: typeof value.set_at === 'string' ? value.set_at : null, note: String(value.note ?? '') };
}
export function decodeOverview(value: unknown): SyncOverview {
  if (!isRecord(value) || !Array.isArray(value.runs)) throw invalid();
  const config = isRecord(value.config) ? (value.config as unknown as SyncConfig) : null;
  return { config: config ? { ...config, requests_per_second: config.requests_per_second === null || config.requests_per_second === undefined ? null : Number(config.requests_per_second) } : null, runs: value.runs.filter(isRecord).map(row => row as unknown as SyncRun) };
}
export const loadConsent = async (sourceId: string, port: Port = lazy()) => decodeConsent(await port.request('/data-sources/' + platformId(sourceId) + '/storage-consent'));
export const saveConsent = async (sourceId: string, allowed: boolean, note: string, port: Port = lazy()) => decodeConsent(await port.request('/data-sources/' + platformId(sourceId) + '/storage-consent', 'PUT', { allowed, note }));
export const loadSync = async (id: string, port: Port = lazy()) => decodeOverview(await port.request('/datasets/' + platformId(id) + '/sync'));
export const saveSync = async (id: string, body: Record<string, unknown>, port: Port = lazy()) => decodeOverview({ config: await port.request('/datasets/' + platformId(id) + '/sync', 'PUT', body), runs: [] }).config;
export const syncAction = async (id: string, action: 'run' | 'reconcile' | 'pause' | 'resume', port: Port = lazy()) => { await port.request('/datasets/' + platformId(id) + '/sync/' + action, 'POST', {}); };

export const consentText = (consent: Consent | undefined) => (consent?.allowed ? '允许落库' : '未允许');
/** "分钟/小时/天" from seconds, using the largest unit that divides evenly. */
export function splitSeconds(seconds: number): { amount: number; unit: Unit } {
  for (const unit of ['day', 'hour', 'minute'] as Unit[]) if (seconds >= unitSeconds[unit] && seconds % unitSeconds[unit] === 0) return { amount: seconds / unitSeconds[unit], unit };
  return { amount: Math.max(1, Math.round(seconds / 60)), unit: 'minute' };
}
export const durationText = (seconds: number) => { const { amount, unit } = splitSeconds(seconds); return amount + ' ' + unitLabels[unit]; };

export function syncState(config: SyncConfig | null, runs: SyncRun[]): string {
  if (!config) return '未配置';
  if (runs.some(run => run.state === 'queued' || run.state === 'running')) return '运行中';
  return stateLabels[config.state] + (config.state_reason ? '（' + codeLabel(config.state_reason) + '）' : '');
}
export const isRunning = (runs: SyncRun[]) => runs.some(run => run.state === 'queued' || run.state === 'running');

export function cursorOptions(definition: DatasetDefinition, kind: DatasetKind): { source_name: string; label: string }[] {
  const types = kind === 'rest_endpoint' ? ['date', 'datetime'] : ['integer', 'decimal', 'date', 'datetime'];
  if (kind === 'rest_endpoint' && !definition.rest?.params.some(param => param.purpose === 'time_from')) return [];
  return definition.fields.filter(field => types.includes(field.type)).map(field => ({ source_name: field.source_name, label: field.label }));
}

export function emptyForm(kind: DatasetKind): SyncForm {
  return { mode: 'full', cursorField: '', lookbackAmount: '0', lookbackUnit: 'minute', intervalAmount: '1', intervalUnit: 'hour', retention: 'forever', retentionDays: '365', weekly: false, pageSize: kind === 'rest_endpoint' ? '100' : '', rps: kind === 'rest_endpoint' ? '2' : '' };
}
export function formOf(config: SyncConfig | null, kind: DatasetKind): SyncForm {
  if (!config) return emptyForm(kind);
  const interval = splitSeconds(config.interval_seconds), lookback = splitSeconds(config.lookback_seconds || 60);
  return { mode: config.mode, cursorField: config.cursor_field ?? '', lookbackAmount: config.lookback_seconds ? String(lookback.amount) : '0', lookbackUnit: lookback.unit, intervalAmount: String(interval.amount), intervalUnit: interval.unit, retention: config.retention_mode, retentionDays: String(config.retention_days ?? 365), weekly: config.weekly_reconcile, pageSize: config.page_size === null ? '' : String(config.page_size), rps: config.requests_per_second === null ? '' : String(config.requests_per_second) };
}
const whole = (text: string) => (/^\d+$/.test(text.trim()) ? Number(text) : NaN);

/** Mirrors the server rules; returns problems in Chinese. */
export function formProblems(form: SyncForm, definition: DatasetDefinition, kind: DatasetKind): string[] {
  const problems: string[] = [];
  const interval = whole(form.intervalAmount) * unitSeconds[form.intervalUnit];
  if (!(interval >= 60)) problems.push('同步间隔不能短于 1 分钟');
  if (form.mode === 'incremental') {
    if (!cursorOptions(definition, kind).some(option => option.source_name === form.cursorField)) problems.push(kind === 'rest_endpoint' ? '增量需要接口声明“时间下限”参数，并选择日期或时间字段作为增量字段' : '请选择增量字段（整数、小数、日期或时间）');
    if (!definition.primary_key.length) problems.push('增量同步需要主键');
    const lookback = whole(form.lookbackAmount) * unitSeconds[form.lookbackUnit];
    if (!(lookback >= 0 && lookback <= 86400)) problems.push('回看窗口需在 0 到 1 天之间');
  }
  if (form.retention === 'days' && !(whole(form.retentionDays) >= 1 && whole(form.retentionDays) <= 36500)) problems.push('保留天数需为 1–36500 的整数');
  if (form.weekly && !definition.primary_key.length) problems.push('每周全量核对需要主键');
  if (kind === 'rest_endpoint') {
    if (!(whole(form.pageSize) >= 1 && whole(form.pageSize) <= 1000)) problems.push('每页条数需为 1–1000 的整数');
    const rps = Number(form.rps);
    if (!(rps >= 0.1 && rps <= 10)) problems.push('每秒请求数需在 0.1–10 之间');
  }
  return problems;
}
export function formBody(form: SyncForm, kind: DatasetKind): Record<string, unknown> {
  const incremental = form.mode === 'incremental';
  return {
    mode: form.mode, cursor_field: incremental ? form.cursorField : null, lookback_seconds: incremental ? whole(form.lookbackAmount) * unitSeconds[form.lookbackUnit] : 0,
    interval_seconds: whole(form.intervalAmount) * unitSeconds[form.intervalUnit], retention_mode: form.retention, retention_days: form.retention === 'days' ? whole(form.retentionDays) : null,
    weekly_reconcile: form.weekly, ...(kind === 'rest_endpoint' ? { page_size: whole(form.pageSize), requests_per_second: Number(form.rps) } : {}),
  };
}
export function rejectedText(reasons: Record<string, number>): string {
  const parts = Object.entries(reasons).map(([code, count]) => codeLabel(code) + ' ' + count);
  return parts.length ? parts.join('、') : '无';
}
export function schemaNote(check: SyncRun['schema_check']): string {
  if (!check) return '—';
  const notes: string[] = [];
  if (check.new_fields?.length) notes.push('源端新增字段：' + check.new_fields.join('、'));
  if (check.duplicate_keys) notes.push('主键重复 ' + check.duplicate_keys + ' 个（相关行已拒收）');
  if (check.reconcile) notes.push('标记删除 ' + check.reconcile.marked_deleted + ' 行，恢复 ' + check.reconcile.restored + ' 行');
  return notes.length ? notes.join('；') : '无变化';
}
export function elapsedText(run: Pick<SyncRun, 'started_at' | 'finished_at'>): string {
  if (!run.started_at || !run.finished_at) return '—';
  const seconds = Math.max(0, Math.round((Date.parse(run.finished_at) - Date.parse(run.started_at)) / 1000));
  return seconds < 60 ? seconds + ' 秒' : Math.floor(seconds / 60) + ' 分 ' + (seconds % 60) + ' 秒';
}
export const cursorText = (config: SyncConfig | null) => (config?.cursor_value ? config.cursor_value.value : '—');

/** A person's display name from the account-label directory; "未知人员（<8 位编号>）" when none resolves. */
export function personName(id: string | null | undefined, labels: ReadonlyMap<string, AccountLabel>): string {
  if (!id) return '—';
  const label = labels.get(id);
  if (label?.platform_user_id === id && label.status === 'available' && label.username) return label.username;
  return '未知人员（' + id.slice(0, 8) + '）';
}
