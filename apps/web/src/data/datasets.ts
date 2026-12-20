import { sourceErrorText } from './source-errors';
import { platformId } from './access';
import { DataError } from './contracts';
import { platform } from './service';

export type FieldType = 'text' | 'integer' | 'decimal' | 'boolean' | 'date' | 'datetime' | 'enum';
export type Classification = 'Public' | 'Internal' | 'Sensitive' | 'Restricted';
export type FieldRole = 'dimension' | 'measure' | 'none';
export type DatasetKind = 'postgresql_relation' | 'mysql_relation' | 'rest_endpoint';
export const relationKinds: DatasetKind[] = ['postgresql_relation', 'mysql_relation'];
export const sourceKindOf = (kind: DatasetKind) => (kind === 'postgresql_relation' ? 'postgresql' : kind === 'mysql_relation' ? 'mysql' : 'rest');
export type JobState = 'queued' | 'running' | 'completed' | 'failed';
export interface DatasetField { source_name: string; label: string; type: FieldType; unit?: string | null; enum_values: string[]; classification: Classification; classification_suggested?: boolean; row_permission: boolean; role: FieldRole }
export interface RestParameter { name: string; in: 'query' | 'body'; required: boolean; purpose: string }
export interface DatasetDefinition { fetch_mode: 'synced' | 'live'; time_semantics: 'event' | 'snapshot' | 'cumulative' | 'static'; primary_key: string[]; time_field: string | null; grain: 'day' | 'hour' | 'minute' | null; fields: DatasetField[]; rest?: { params: RestParameter[]; list_path: string } }
export interface DatasetRecord { id: string; tenant_id: string; name: string; description: string; source_id: string; binding_id: string; binding_revision: number; kind: DatasetKind; locator: Record<string, unknown>; current_revision: number; updated_at: string }
export interface DatasetRevision { dataset_id: string; revision: number; state: 'draft' | 'confirmed'; definition: DatasetDefinition; created_at: string; confirmed_at: string | null }
export interface Snapshot { id: string; read_at: string; source: 'catalog' | 'openapi' | 'sample'; content: Record<string, unknown> }
export interface ProposalIssue { kind: string; index?: number; key?: string; source_name?: string | null; attribute?: string; error?: string; errors: string[] }
export interface Proposal {
  items: { fields: Partial<DatasetField>[]; dataset: Record<string, unknown>; candidate_metrics: { name: string; kind: string; field?: string; description?: string }[] };
  invalid: ProposalIssue[];
  model: { registry_id: string | null; revision: string | null };
  analyzed_fields: string[];
}
export interface DatasetJob { id: string; dataset_id: string | null; kind: 'list_relations' | 'read_structure' | 'analyze'; state: JobState; result: Record<string, unknown> | null; error_code: string | null; created_at: string; finished_at: string | null; validation_errors: unknown[] | null }
export interface Relation { schema: string; name: string; kind: string; comment: string; estimated_rows: number }

interface Port { request(path: string, method?: string, body?: unknown): Promise<unknown> }
const invalid = () => new DataError('validation', '数据集响应不符合公开合同，请重新读取核实');
const isRecord = (value: unknown): value is Record<string, unknown> => !!value && typeof value === 'object' && !Array.isArray(value);
const lazy = (): Port => platform.http;

export const kindLabels: Record<DatasetKind, string> = { postgresql_relation: '数据库表（PostgreSQL）', mysql_relation: '数据库表（MySQL）', rest_endpoint: '接口' };
export const fetchModeLabels = { synced: '同步', live: '实时' } as const;
export const typeLabels: Record<FieldType, string> = { text: '文本', integer: '整数', decimal: '小数', boolean: '布尔', date: '日期', datetime: '时间', enum: '枚举' };
export const classificationLabels: Record<Classification, string> = { Public: '公开', Internal: '内部', Sensitive: '敏感', Restricted: '受限' };
export const roleLabels: Record<FieldRole, string> = { dimension: '维度', measure: '度量', none: '无' };
export const timeSemanticsLabels = { event: '事件（带时间戳的记录）', snapshot: '快照（只有当前值）', cumulative: '累计（单调累计值）', static: '维度（主数据）' } as const;
export const grainLabels = { day: '天', hour: '小时', minute: '分钟' } as const;
export const jobErrorLabels: Record<string, string> = {
  interrupted: '任务被中断，请重试', destination_not_approved: '出网目的地未获批准，请联系运维登记网络许可', credential_unavailable: '凭据不可用',
  catalog_unavailable: '无法读取目录，请稍后重试', relation_not_found: '找不到该表或视图', snapshot_required: '请先读取结构', proposal_invalid: 'AI 的提议没有可用内容',
  dataset_analysis_unavailable: '未配置可用的分析模型', analytics_model_unavailable: '未配置可用的分析模型',
};
export const droppedReasons: Record<string, string> = {
  bad_row_permission: '需为 true 或 false', bad_classification: '分级取值无效', bad_role: '维度/度量取值无效', bad_type: '类型取值无效', bad_label: '业务名称需为 1–80 个字符', bad_unit: '单位过长或类型不对',
  bad_enum_values: '枚举值格式无效', enum_values_require_enum_type: '只有枚举类型可以有枚举值', unknown_key: '不认识的字段', bad_time_semantics: '时间含义取值无效', bad_fetch_mode: '取数方式取值无效',
  bad_grain: '粒度取值无效', bad_primary_key: '主键必须是已有字段', bad_time_field: '时间字段必须是日期或时间字段', unknown_source_name: '没有这个源字段', no_valid_attribute: '没有可用的内容', not_an_object: '格式不对',
};
Object.assign(jobErrorLabels, sourceErrorText);
jobErrorLabels.definition_invalid = '读取结构得到的字段定义无效，已记录出错的字段；请把详情反馈给管理员。';
Object.assign(droppedReasons, sourceErrorText);
export const reasonText = (code: string) => droppedReasons[code] ?? code;
/** Attributes the model proposed for one field that were dropped, with their reasons. */
export const droppedFor = (proposal: Proposal, name: unknown): ProposalIssue[] => proposal.invalid.filter(item => item.kind === 'field' && item.attribute !== undefined && item.source_name === name);
/** Issues shown in the general list: whole items and anything not attached to a listed field item. */
export const generalIssues = (proposal: Proposal): ProposalIssue[] => proposal.invalid.filter(item => !(item.kind === 'field' && item.attribute !== undefined) && !(item.kind === 'dataset' && item.attribute !== undefined));
export const droppedDataset = (proposal: Proposal): ProposalIssue[] => proposal.invalid.filter(item => item.kind === 'dataset' && item.attribute !== undefined);
export const jobFailure = (code: string | null, detail?: unknown[] | null) => {
  const base = (code && jobErrorLabels[code]) || '任务失败' + (code ? '（' + code + '）' : '');
  const rows = (detail ?? []).filter((row): row is Record<string, unknown> => !!row && typeof row === 'object');
  const paths = rows.filter(row => typeof row.path === 'string').map(row => String(row.path) + (typeof row.message === 'string' ? '：' + row.message : ''));
  if (paths.length) return base + ' 详情：' + paths.slice(0, 5).join('；');
  const kind = rows.find(row => typeof row.exception === 'string')?.exception;
  return code === 'definition_invalid' || !kind || (code && jobErrorLabels[code]) ? base : base + ' 异常类型：' + String(kind);
};

export function decodeDefinition(value: unknown): DatasetDefinition {
  if (!isRecord(value) || !Array.isArray(value.fields)) throw invalid();
  const fields = value.fields.map(row => {
    if (!isRecord(row) || typeof row.source_name !== 'string' || typeof row.label !== 'string') throw invalid();
    return { source_name: row.source_name, label: row.label, type: row.type as FieldType, unit: typeof row.unit === 'string' ? row.unit : null, enum_values: Array.isArray(row.enum_values) ? row.enum_values.map(String) : [], classification: (row.classification as Classification) ?? 'Public', ...(row.classification_suggested === true ? { classification_suggested: true } : {}), row_permission: row.row_permission === true, role: (row.role as FieldRole) ?? 'none' };
  });
  const rest = isRecord(value.rest) ? { params: Array.isArray(value.rest.params) ? (value.rest.params as RestParameter[]) : [], list_path: String(value.rest.list_path ?? '') } : undefined;
  return { fetch_mode: value.fetch_mode === 'live' ? 'live' : 'synced', time_semantics: (value.time_semantics as DatasetDefinition['time_semantics']) ?? 'static', primary_key: Array.isArray(value.primary_key) ? value.primary_key.map(String) : [], time_field: typeof value.time_field === 'string' ? value.time_field : null, grain: (value.grain as DatasetDefinition['grain']) ?? null, fields, ...(rest ? { rest } : {}) };
}
export function decodeDataset(value: unknown): DatasetRecord {
  if (!isRecord(value) || typeof value.name !== 'string' || !['postgresql_relation', 'mysql_relation', 'rest_endpoint'].includes(String(value.kind)) || typeof value.current_revision !== 'number') throw invalid();
  return { id: platformId(value.id), tenant_id: platformId(value.tenant_id), name: value.name, description: String(value.description ?? ''), source_id: platformId(value.source_id), binding_id: platformId(value.binding_id), binding_revision: Number(value.binding_revision), kind: value.kind as DatasetKind, locator: isRecord(value.locator) ? value.locator : {}, current_revision: value.current_revision, updated_at: String(value.updated_at ?? '') };
}
export function decodeRevision(value: unknown): DatasetRevision {
  if (!isRecord(value) || typeof value.revision !== 'number' || !['draft', 'confirmed'].includes(String(value.state))) throw invalid();
  return { dataset_id: platformId(value.dataset_id), revision: value.revision, state: value.state as 'draft' | 'confirmed', definition: decodeDefinition(value.definition), created_at: String(value.created_at), confirmed_at: typeof value.confirmed_at === 'string' ? value.confirmed_at : null };
}
export function decodeJob(value: unknown): DatasetJob {
  if (!isRecord(value) || !['queued', 'running', 'completed', 'failed'].includes(String(value.state)) || !['list_relations', 'read_structure', 'analyze'].includes(String(value.kind))) throw invalid();
  return { id: platformId(value.id), dataset_id: typeof value.dataset_id === 'string' ? value.dataset_id : null, kind: value.kind as DatasetJob['kind'], state: value.state as JobState, result: isRecord(value.result) ? value.result : null, error_code: typeof value.error_code === 'string' ? value.error_code : null, created_at: String(value.created_at), finished_at: typeof value.finished_at === 'string' ? value.finished_at : null, validation_errors: Array.isArray(value.validation_errors) ? value.validation_errors : null };
}
export function decodeSnapshot(value: unknown): Snapshot {
  if (!isRecord(value) || !isRecord(value.content)) throw invalid();
  return { id: platformId(value.id), read_at: String(value.read_at), source: value.source as Snapshot['source'], content: value.content };
}
export function decodeProposal(job: DatasetJob): Proposal {
  const result = job.result;
  if (!result || !isRecord(result.items)) throw invalid();
  const items = result.items as Record<string, unknown>;
  return {
    items: { fields: Array.isArray(items.fields) ? (items.fields as Partial<DatasetField>[]) : [], dataset: isRecord(items.dataset) ? items.dataset : {}, candidate_metrics: Array.isArray(items.candidate_metrics) ? (items.candidate_metrics as Proposal['items']['candidate_metrics']) : [] },
    invalid: Array.isArray(result.invalid) ? (result.invalid as ProposalIssue[]).map(item => ({ ...item, errors: Array.isArray(item.errors) ? item.errors : item.error ? [item.error] : [] })) : [],
    model: isRecord(result.model) ? { registry_id: (result.model.registry_id as string | null) ?? null, revision: (result.model.revision as string | null) ?? null } : { registry_id: null, revision: null },
    analyzed_fields: Array.isArray(result.analyzed_fields) ? result.analyzed_fields.map(String) : [],
  };
}

export const listDatasets = async (port: Port = lazy()) => { const rows = await port.request('/datasets'); if (!Array.isArray(rows)) throw invalid(); return rows.map(decodeDataset); };
export const archiveDataset = async (id: string, port: Port = lazy()) => decodeDataset(await port.request('/datasets/' + platformId(id) + '/archive', 'POST', {}));
export const loadDataset = async (id: string, port: Port = lazy()) => decodeDataset(await port.request('/datasets/' + platformId(id)));
export const loadRevisions = async (id: string, port: Port = lazy()) => { const rows = await port.request('/datasets/' + platformId(id) + '/revisions'); if (!Array.isArray(rows)) throw invalid(); return rows.map(decodeRevision); };
export const createDataset = async (body: Record<string, unknown>, port: Port = lazy()) => decodeDataset(await port.request('/datasets', 'POST', body));
export const saveDraft = async (id: string, expected: number, definition: DatasetDefinition, port: Port = lazy()) => decodeRevision(await port.request('/datasets/' + platformId(id) + '/draft', 'PUT', { expected_revision: expected, definition }));
export const confirmRevision = async (id: string, expected: number, port: Port = lazy()) => decodeRevision(await port.request('/datasets/' + platformId(id) + '/confirm', 'POST', { expected_revision: expected }));
export const loadSnapshot = async (id: string, port: Port = lazy()): Promise<Snapshot | undefined> => { try { return decodeSnapshot(await port.request('/datasets/' + platformId(id) + '/snapshots/latest')); } catch (error) { if (error instanceof Error && /404|snapshot_not_found/.test(error.message)) return undefined; throw error; } };
export const readStructure = async (id: string, port: Port = lazy()) => decodeJob(await port.request('/datasets/' + platformId(id) + '/structure', 'POST', {}));
export const describeRest = async (id: string, body: { openapi?: unknown; sample?: unknown; endpoint?: string; list_path?: string }, port: Port = lazy()) => decodeSnapshot(await port.request('/datasets/' + platformId(id) + '/structure', 'POST', body));
export const loadLatestJob = async (id: string, kind: 'analyze' | 'read_structure', port: Port = lazy()): Promise<DatasetJob | undefined> => {
  const body = await port.request('/datasets/' + platformId(id) + '/jobs/latest?kind=' + kind);
  return body === null || body === undefined ? undefined : decodeJob(body);
};
export const startAnalysis = async (id: string, port: Port = lazy()) => decodeJob(await port.request('/datasets/' + platformId(id) + '/analyze', 'POST', {}));
export const listRelations = async (sourceId: string, bindingId: string, revision: number, port: Port = lazy()) => decodeJob(await port.request('/data-sources/' + platformId(sourceId) + '/relations', 'POST', { binding_id: bindingId, binding_revision: revision }));
export const loadJob = async (id: string, port: Port = lazy()) => decodeJob(await port.request('/dataset-jobs/' + platformId(id)));
export function relationsOf(job: DatasetJob): Relation[] { const rows = job.result?.relations; return Array.isArray(rows) ? (rows as Relation[]) : []; }

export function statusText(record: DatasetRecord, revisions: DatasetRevision[]): string {
  const latest = revisions[revisions.length - 1];
  if (!latest) return '尚无修订';
  return (latest.state === 'draft' ? '草稿' : '已确认') + ' 修订 ' + latest.revision;
}

/** The pre-analysis reminder: which fields will send value statistics to the model. */
export function analysisReminder(fields: Pick<DatasetField, 'label' | 'classification'>[]): string {
  const sent = fields.filter(field => field.classification === 'Public').map(field => field.label);
  if (!sent.length) return '不会发送任何取值统计；字段只发送名称、类型和注释。调用模型会产生费用。';
  return '以下字段将带取值统计发给模型：' + sent.join('、') + '；其余字段只发送名称、类型和注释。调用模型会产生费用。';
}

export type ProposalKey = string;
export const proposalKeys = (proposal: Proposal): ProposalKey[] => [...proposal.items.fields.map((f, i) => 'field:' + i + ':' + String(f.source_name)), ...Object.keys(proposal.items.dataset).map(key => 'dataset:' + key)];

/** Merge accepted proposal items into the (unsaved) draft; the server validates on save. */
export function mergeProposal(definition: DatasetDefinition, proposal: Proposal, accepted: ReadonlySet<ProposalKey>): DatasetDefinition {
  let next: DatasetDefinition = { ...definition, fields: definition.fields.map(field => ({ ...field })) };
  proposal.items.fields.forEach((change, index) => {
    if (!accepted.has('field:' + index + ':' + String(change.source_name))) return;
    next = { ...next, fields: next.fields.map(field => (field.source_name === change.source_name ? { ...field, ...stripSource(change), enum_values: change.enum_values ?? (change.type && change.type !== 'enum' ? [] : field.enum_values) } : field)) };
  });
  const dataset = proposal.items.dataset;
  for (const key of Object.keys(dataset)) {
    if (!accepted.has('dataset:' + key)) continue;
    next = { ...next, [key]: dataset[key] } as DatasetDefinition;
  }
  return next;
}
function stripSource(change: Partial<DatasetField>): Partial<DatasetField> { const rest = { ...change }; delete rest.source_name; return rest; }

/** Same rules as the server definition, so errors show before saving. */
export function definitionProblems(definition: DatasetDefinition): string[] {
  const problems: string[] = [];
  const names = definition.fields.map(field => field.source_name);
  if (!definition.fields.length) problems.push('至少需要一个字段');
  if (new Set(names).size !== names.length) problems.push('字段源名称重复');
  if (definition.primary_key.some(name => !names.includes(name))) problems.push('主键必须是已有字段');
  const time = definition.fields.find(field => field.source_name === definition.time_field);
  if (definition.time_field && (!time || !['date', 'datetime'].includes(time.type))) problems.push('时间字段必须是日期或时间类型的字段');
  if (!definition.time_field && definition.grain) problems.push('设置粒度需要先选择时间字段');
  for (const field of definition.fields) {
    if (!field.label.trim() || field.label.length > 80) problems.push('字段“' + field.source_name + '”的业务名称需为 1–80 个字符');
    if (field.enum_values.length && field.type !== 'enum') problems.push('字段“' + field.label + '”只有枚举类型可以有枚举值');
    if ((field.unit ?? '').length > 20) problems.push('字段“' + field.label + '”的单位过长');
  }
  return problems;
}

export const toWire = (definition: DatasetDefinition): DatasetDefinition => ({ ...definition, fields: definition.fields.map(field => ({ ...field, unit: field.unit || null })) });
export const parseEnumValues = (text: string): string[] => [...new Set(text.split(/[,，\n]/).map(part => part.trim()).filter(Boolean))].slice(0, 100);
export const parseJson = (text: string): unknown => { try { return JSON.parse(text); } catch { throw new DataError('validation', '内容不是有效的 JSON'); } };
export const bindingChoices = (bindings: { id: string; revision: number; kind: string; environment?: string }[], kind: DatasetKind) => bindings.filter(item => item.kind === sourceKindOf(kind) && (item.environment ?? 'TEST') === 'TEST');

const jobTime = (job: DatasetJob) => Date.parse(job.finished_at ?? job.created_at);
const later = (stamp: string | undefined, job: DatasetJob) => !!stamp && Date.parse(stamp) > jobTime(job);
export interface LatestAnalysis { state: 'none' | 'running' | 'proposal'; proposal?: Proposal; job?: DatasetJob; stale: boolean }

/** What the detail page shows for the dataset's most recent analyze job; stale once the draft or the structure changed after it. */
export function latestAnalysis(job: DatasetJob | undefined, dataset: Pick<DatasetRecord, 'updated_at'>, snapshot: Pick<Snapshot, 'read_at'> | undefined): LatestAnalysis {
  if (!job) return { state: 'none', stale: false };
  if (job.state === 'queued' || job.state === 'running') return { state: 'running', job, stale: false };
  const stale = later(dataset.updated_at, job) || later(snapshot?.read_at, job);
  if (job.state === 'completed' && job.result) return { state: 'proposal', job, proposal: decodeProposal(job), stale };
  if (job.validation_errors?.length) {
    const invalid = (job.validation_errors as ProposalIssue[]).map(item => ({ ...item, errors: Array.isArray(item.errors) ? item.errors : item.error ? [item.error] : [] }));
    return { state: 'proposal', job, proposal: { items: { fields: [], dataset: {}, candidate_metrics: [] }, invalid, model: { registry_id: null, revision: null }, analyzed_fields: [] }, stale };
  }
  return { state: 'none', job, stale: false };
}
export const analysisLabel = (job: DatasetJob, format: (value: string) => string) => '最近一次 AI 分析：' + format(job.finished_at ?? job.created_at).slice(0, 16);

export const attributeLabels: Record<string, string> = { label: '业务名称', type: '类型', unit: '单位', enum_values: '枚举值', classification: '分级', role: '维度或度量', row_permission: '行级权限字段' };
export const datasetKeyLabels: Record<string, string> = { fetch_mode: '取数方式', time_semantics: '时间含义', time_field: '时间字段', grain: '时间粒度', primary_key: '主键' };
export const shortTimeSemantics = { event: '事件', snapshot: '快照', cumulative: '累计', static: '维度' } as const;
export const metricKindLabels: Record<string, string> = { count: '计数', count_distinct: '去重计数', sum: '求和', avg: '平均', max: '最大', min: '最小', ratio: '比率' };
export const UNSET = '未设置';

const nameOf = (definition: Pick<DatasetDefinition, 'fields'>, source: unknown) => {
  const field = definition.fields.find(item => item.source_name === source);
  return field ? field.label : String(source);
};
const empty = (value: unknown) => value === null || value === undefined || value === '' || (Array.isArray(value) && value.length === 0);
const lookup = (labels: Record<string, string>, value: unknown) => labels[String(value)] ?? String(value);

/** One proposed field attribute value in Chinese; empty values read "未设置", never "null". */
export function fieldValueText(attribute: string, value: unknown): string {
  if (empty(value)) return UNSET;
  if (typeof value === 'boolean') return value ? '是' : '否';
  if (Array.isArray(value)) return value.map(String).join('、');
  if (attribute === 'type') return lookup(typeLabels, value);
  if (attribute === 'classification') return lookup(classificationLabels, value);
  if (attribute === 'role') return lookup(roleLabels, value);
  return String(value);
}
export const attributeLabel = (attribute: string) => attributeLabels[attribute] ?? attribute;
export const datasetKeyLabel = (key: string) => datasetKeyLabels[key] ?? key;

/** "分级：公开 → 受限" — the before value only when it differs. */
export function fieldChangeText(attribute: string, before: unknown, hasBefore: boolean, after: unknown): string {
  const next = fieldValueText(attribute, after);
  const previous = fieldValueText(attribute, before);
  return attributeLabel(attribute) + '：' + (hasBefore && previous !== next ? previous + ' → ' : '') + next;
}

export function datasetValueText(key: string, value: unknown, definition: Pick<DatasetDefinition, 'fields'>): string {
  if (empty(value)) return UNSET;
  if (key === 'fetch_mode') return lookup(fetchModeLabels, value);
  if (key === 'time_semantics') return lookup(shortTimeSemantics, value);
  if (key === 'grain') return lookup(grainLabels, value);
  if (key === 'time_field') return nameOf(definition, value);
  if (key === 'primary_key') return (Array.isArray(value) ? value : [value]).map(item => nameOf(definition, item)).join('、');
  return String(value);
}
export function datasetChangeText(key: string, value: unknown, definition: DatasetDefinition): string {
  const current = (definition as unknown as Record<string, unknown>)[key];
  const before = datasetValueText(key, current, definition);
  const after = datasetValueText(key, value, definition);
  return datasetKeyLabel(key) + '：' + (before !== after ? before + ' → ' : '') + after;
}
export function metricText(metric: { name: string; kind: string; field?: string; description?: string }, definition: Pick<DatasetDefinition, 'fields'>): string {
  const detail = [lookup(metricKindLabels, metric.kind), ...(metric.field ? [nameOf(definition, metric.field)] : [])].join(' · ');
  return metric.name + '（' + detail + '）' + (metric.description ? ' ' + metric.description : '');
}

/** Fields whose classification the structure read guessed from the column name; a person confirms them before analysis. */
export const suggestedFields = (definition: Pick<DatasetDefinition, 'fields'> | undefined): DatasetField[] => (definition?.fields ?? []).filter(field => field.classification_suggested === true);
export const confirmSuggestions = (definition: DatasetDefinition): DatasetDefinition => ({ ...definition, fields: definition.fields.map(field => (field.classification_suggested ? { ...field, classification_suggested: false } : field)) });

/** A person's name for a connection: where it goes and which table it reads, not its id. */
export const bindingLabel = (item: { id: string; revision: number; [key: string]: unknown }): string => {
  const text = (key: string) => (typeof item[key] === 'string' ? (item[key] as string) : '');
  const where = item.kind === 'rest'
    ? [text('method'), text('origin') + text('path')].filter(Boolean).join(' ')
    : [text('host') && text('host') + (item.port ? ':' + String(item.port) : ''), text('database'), text('table_name')].filter(Boolean).join(' / ');
  return (where || item.id.slice(0, 8)) + ' · 修订 ' + item.revision;
};
/** The dataset name offered after a table is chosen: its comment (e.g. 销售订单), else the table name. */
export const suggestedName = (relations: { schema: string; name: string; comment?: string }[], chosen: string): string => {
  const found = relations.find(item => item.schema + '.' + item.name === chosen);
  return found ? (found.comment?.trim() || found.name).slice(0, 120) : '';
};
