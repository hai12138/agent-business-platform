import { platformId } from './access';
import { DataError } from './contracts';
import type { DatasetDefinition, DatasetField } from './datasets';
import { platform } from './service';

interface Port { request(path: string, method?: string, body?: unknown): Promise<unknown> }
export type MetricKind = 'count' | 'count_distinct' | 'sum' | 'avg' | 'max' | 'min' | 'ratio';
export type FilterOp = 'eq' | 'ne' | 'lt' | 'lte' | 'gt' | 'gte' | 'in';
export interface QaDataset { alias: string; dataset_id: string; revision: number }
export interface QaRelation { from_alias: string; from_fields: string[]; to_alias: string }
export interface QaFilter { field: string; op: FilterOp; value: string | number | boolean | (string | number)[] }
export interface QaMetric { name: string; label: string; kind: MetricKind; dataset: string; field: string | null; numerator: string | null; denominator: string | null; filters: QaFilter[]; time_field: string | null; description: string }
export interface QaSynonym { term: string; target_kind: 'metric' | 'dimension'; target: string }
export interface QaExample { question: string; negative: boolean; expected?: ExpectedSelection }
export interface QaRowRule { subject: { kind: 'person' | 'org_unit' | 'unit_leader'; id: string; include_descendants: boolean }; field: string; values: (string | number)[] }
export interface QaProcessField { field_id: string; column: string; label: string; type: 'text' | 'integer' | 'decimal' | 'boolean' | 'date' | 'datetime' | 'enum'; classification: 'Public' | 'Internal' | 'Sensitive' | 'Restricted' }
/** Process data of a tenant business; columns, types, versions and fingerprint are re-pinned by the platform on save. */
export interface QaProcess { alias: string; business_id: string; grain: 'instance' | 'node'; version_ids: string[]; fingerprint: string; fields: QaProcessField[] }
export interface QaProcessSource { business_id: string; name: string; version_ids: string[]; fields: QaProcessField[] }
export interface QaContent { datasets: QaDataset[]; relations: QaRelation[]; metrics: QaMetric[]; synonyms: QaSynonym[]; examples: QaExample[]; row_rules: QaRowRule[]; /** Result cache seconds (0 = off); absent = the platform default of 60. */ cache_seconds?: number; processes?: QaProcess[] }
export interface QaModel { id: string; revision: number; name: string; purpose: string; content: QaContent; updated_at: string }
export interface QaVersion { id: string; revision: number; frozen_at: string }
export interface QaPublication { id: string; business_id: string | null; version_id: string; kind: string; published_by: string | null; published_at: string; retired_at: string | null }
export interface ReadinessFact { key: string; state: string; detail: string; mandatory: boolean }
export interface QaReadiness { facts: ReadinessFact[]; design_ready: boolean; test_ready: boolean }
export interface QaColumn { key: string; label: string; kind: 'dimension' | 'metric'; unit: string | null }
export interface QaResult { columns: QaColumn[]; rows: unknown[][]; masked_columns: string[]; row_count: number; caption: { data_as_of_text: string | null; preview: boolean; live?: boolean; cached?: boolean } }
export interface QaSelection { metrics: string[]; group_by: string[]; filters: QaFilter[]; start?: string; end?: string; limit?: number }
export interface RelationSuggestions { suggestions: QaRelation[]; problems: { from_alias: string; to_alias: string; codes: string[] }[] }

const invalid = () => new DataError('validation', '问数模型响应不符合公开合同，请重新读取核实');
const isRecord = (value: unknown): value is Record<string, unknown> => !!value && typeof value === 'object' && !Array.isArray(value);
const lazy = (): Port => platform.http;
const list = <T>(value: unknown): T[] => (Array.isArray(value) ? (value as T[]) : []);

export const metricKindLabels: Record<MetricKind, string> = { count: '计数', count_distinct: '去重计数', sum: '求和', avg: '平均', max: '最大', min: '最小', ratio: '比率' };
export const opLabels: Record<FilterOp, string> = { eq: '等于', ne: '不等于', lt: '小于', lte: '小于等于', gt: '大于', gte: '大于等于', in: '属于' };
export const grainLabels = { day: '日', week: '周', month: '月', quarter: '季', year: '年' } as const;
export const relationCodeLabels: Record<string, string> = {
  target_without_primary_key: '目标数据集没有主键', target_key_mismatch: '引用字段与目标数据集的主键不匹配（个数或类型）',
  target_keys_not_unique: '目标数据集最近一次同步的键不唯一', target_not_synced: '目标数据集还没有完成同步',
};
export const relationCodeText = (code: string) => relationCodeLabels[code] ?? code;
export const readinessLabels: Record<string, string> = {
  'data_qa/datasets': '引用的数据集有已确认的指定修订，且为同步型', 'data_qa/sync': '引用的数据集都已完成同步', 'data_qa/keys': '最近一次同步的主键均唯一',
  'data_qa/metrics': '至少有一个指标', 'data_qa/relations': '引用关系有效', 'data_qa/accuracy_evidence': '准确性证据（后续阶段产生，暂不阻止冻结）',
};
export const readinessText = (fact: ReadinessFact) => ({ label: readinessLabels[fact.key] ?? fact.key, met: fact.state === 'Confirmed', blocking: fact.mandatory });

export function decodeContent(value: unknown): QaContent {
  const body = isRecord(value) ? value : {};
  return {
    datasets: list<QaDataset>(body.datasets), relations: list<QaRelation>(body.relations),
    metrics: list<Record<string, unknown>>(body.metrics).map(m => ({ ...(m as unknown as QaMetric), field: (m.field as string | null) ?? null, numerator: (m.numerator as string | null) ?? null, denominator: (m.denominator as string | null) ?? null, time_field: (m.time_field as string | null) ?? null, filters: list<QaFilter>(m.filters), description: String(m.description ?? '') })),
    synonyms: list<QaSynonym>(body.synonyms), examples: list<QaExample>(body.examples), row_rules: list<QaRowRule>(body.row_rules),
    ...(typeof body.cache_seconds === 'number' ? { cache_seconds: body.cache_seconds } : {}),
    ...(Array.isArray(body.processes) && body.processes.length ? { processes: list<QaProcess>(body.processes) } : {}),
  };
}
export function decodeModel(value: unknown): QaModel {
  if (!isRecord(value) || typeof value.revision !== 'number' || !isRecord(value.blueprint) || !isRecord(value.blueprint.metadata)) throw invalid();
  const meta = value.blueprint.metadata;
  return { id: platformId(value.id), revision: value.revision, name: String(meta.name ?? ''), purpose: String(meta.purpose ?? ''), content: decodeContent(value.blueprint.data_qa), updated_at: String(value.updated_at ?? '') };
}
export function decodeResult(value: unknown): QaResult {
  if (!isRecord(value) || !Array.isArray(value.columns) || !Array.isArray(value.rows)) throw invalid();
  const caption = isRecord(value.caption) ? value.caption : {};
  return {
    columns: value.columns.filter(isRecord).map(c => ({ key: String(c.key), label: String(c.label ?? c.key), kind: c.kind === 'metric' ? 'metric' as const : 'dimension' as const, unit: typeof c.unit === 'string' && c.unit ? c.unit : null })),
    rows: value.rows.filter(Array.isArray) as unknown[][], masked_columns: list<string>(value.masked_columns), row_count: Number(value.row_count ?? value.rows.length),
    caption: { data_as_of_text: typeof caption.data_as_of_text === 'string' ? caption.data_as_of_text : null, preview: caption.preview === true, live: caption.live === true, cached: caption.cached === true },
  };
}

export const listModels = async (port: Port = lazy()) => { const rows = await port.request('/data-qa/models'); if (!Array.isArray(rows)) throw invalid(); return rows.map(decodeModel); };
export const createModel = async (name: string, purpose: string, port: Port = lazy()) => decodeModel(await port.request('/data-qa/models', 'POST', { name, purpose }));
export const loadModel = async (id: string, port: Port = lazy()) => decodeModel(await port.request('/data-qa/models/' + platformId(id)));
export const saveModel = async (id: string, expected: number, content: QaContent, name?: string, port: Port = lazy()) => decodeModel(await port.request('/data-qa/models/' + platformId(id) + '/draft', 'PUT', { expected_revision: expected, content, ...(name ? { name } : {}) }));
export const loadReadiness = async (id: string, port: Port = lazy()): Promise<QaReadiness> => { const body = await port.request('/data-qa/models/' + platformId(id) + '/readiness'); if (!isRecord(body)) throw invalid(); return { facts: list<ReadinessFact>(body.facts), design_ready: body.design_ready === true, test_ready: body.test_ready === true }; };
export const loadSuggestions = async (id: string, port: Port = lazy()): Promise<RelationSuggestions> => { const body = await port.request('/data-qa/models/' + platformId(id) + '/suggested-relations'); if (!isRecord(body)) throw invalid(); return { suggestions: list<QaRelation>(body.suggestions), problems: list(body.problems) }; };
export const freezeModel = async (id: string, expected: number, port: Port = lazy()) => port.request('/data-qa/models/' + platformId(id) + '/versions', 'POST', { expected_revision: expected });
export const decodeVersions = (value: unknown): QaVersion[] => list<Record<string, unknown>>(value).map(v => ({ id: platformId(v.id), revision: Number(v.revision), frozen_at: String(v.frozen_at ?? '') })).sort((a, b) => a.revision - b.revision);
export const loadVersions = async (id: string, port: Port = lazy()): Promise<QaVersion[]> => decodeVersions(await port.request('/data-qa/models/' + platformId(id) + '/versions'));
/** Frozen versions that can be published (not the one already published), newest first. */
export const publishCandidates = (versions: readonly QaVersion[], publication: QaPublication | undefined): QaVersion[] => [...versions].filter(v => v.id !== publication?.version_id).sort((a, b) => b.revision - a.revision);
export const publishVersion = async (id: string, versionId: string | undefined, port: Port = lazy()) => {
  if (!versionId) throw new DataError('validation', '请先选择要发布的已冻结版本');
  return port.request('/data-qa/models/' + platformId(id) + '/publish', 'POST', { version_id: platformId(versionId) });
};
export const loadPublication = async (id: string, port: Port = lazy()): Promise<QaPublication | undefined> => { const body = await port.request('/data-qa/models/' + platformId(id) + '/publication'); return decodePublication(body); };
export function decodePublication(body: unknown): QaPublication | undefined {
  if (!isRecord(body) || typeof body.version_id !== 'string') return undefined;
  return { id: String(body.id), business_id: typeof body.business_id === 'string' ? body.business_id : null, version_id: body.version_id, kind: String(body.kind ?? 'data_qa_capability'), published_by: typeof body.published_by === 'string' ? body.published_by : null, published_at: String(body.published_at ?? ''), retired_at: typeof body.retired_at === 'string' ? body.retired_at : null };
}
/** A `datetime-local` value (browser local time) as an instant for the API. */
export const toInstant = (local: string | undefined): string | undefined => { if (!local) return undefined; const date = new Date(local); return Number.isFinite(date.getTime()) ? date.toISOString() : undefined; };
export const runQuery = async (id: string, selection: QaSelection, published: boolean, port: Port = lazy()) => {
  const { start, end, ...rest } = selection;
  const body = { ...rest, ...(toInstant(start) ? { start: toInstant(start) } : {}), ...(toInstant(end) ? { end: toInstant(end) } : {}) };
  return decodeResult(await port.request('/data-qa/models/' + platformId(id) + (published ? '/query' : '/draft-query'), 'POST', body));
};

/** 草稿 / 已冻结 修订 N / 已发布 版本 N. */
export function qaStatus(model: Pick<QaModel, 'revision'>, versions: QaVersion[], publication: QaPublication | undefined): string {
  const published = publication ? versions.find(v => v.id === publication.version_id) : undefined;
  if (published) return '已发布 版本 ' + published.revision;
  return versions.some(v => v.revision === model.revision) ? '已冻结 修订 ' + model.revision : '草稿 修订 ' + model.revision;
}

const ALIAS = /^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$/;
export const validAlias = (value: string) => value.length <= 30 && ALIAS.test(value);
/** An auto alias from a dataset name (ASCII words only), unique among `taken`; Chinese names get `ds`. */
export function aliasFor(name: string, taken: readonly string[]): string {
  const words = name.toLowerCase().match(/[a-z0-9]+/g) ?? [];
  let base = words.join('_').slice(0, 24).replace(/_+$/, '') || 'ds';
  if (!/^[a-z]/.test(base)) base = 'd' + base;
  let candidate = base, n = 1;
  while (taken.includes(candidate)) { n += 1; candidate = base + '_' + n; }
  return candidate;
}
export const metricNameFor = (label: string, taken: readonly string[]): string => {
  const base = aliasFor(label.replace(/[^\x20-\x7e]/g, ' '), []);
  let candidate = base.length >= 2 ? base : base + '_m', n = 1;
  while (taken.includes(candidate)) { n += 1; candidate = base + '_' + n; }
  return candidate;
};

/** Aliases reachable from `alias` along the relations (itself first). */
export function reachableAliases(content: Pick<QaContent, 'relations'>, alias: string): string[] {
  const found = [alias];
  for (let i = 0; i < found.length; i += 1) for (const r of content.relations) if (r.from_alias === found[i] && !found.includes(r.to_alias)) found.push(r.to_alias);
  return found;
}
export interface FieldOption { reference: string; label: string; type: DatasetField['type']; alias: string; field: DatasetField }
/** Fields a metric of `alias` may use: its dataset and the datasets it references (transitively). */
export function reachableFields(content: QaContent, definitions: Record<string, DatasetDefinition | undefined>, alias: string): FieldOption[] {
  return reachableAliases(content, alias).flatMap(a => (definitions[a]?.fields ?? []).map(field => ({ reference: a + '.' + field.source_name, label: a + ' · ' + field.label, type: field.type, alias: a, field })));
}
export interface DimensionOption { reference: string; label: string; kind: 'category' | 'time'; grains: string[] }
export function queryDimensions(content: QaContent, definitions: Record<string, DatasetDefinition | undefined>, metrics: readonly string[]): DimensionOption[] {
  const aliases = metrics.map(name => content.metrics.find(m => m.name === name)?.dataset).filter((a): a is string => !!a);
  if (!aliases.length) return [];
  const sets = aliases.map(a => reachableFields(content, definitions, a));
  return sets[0].filter(option => sets.every(set => set.some(other => other.reference === option.reference)) && (option.type === 'date' || option.type === 'datetime' || option.field.role === 'dimension'))
    .map(option => (option.type === 'date' || option.type === 'datetime') ? { reference: option.reference, label: option.label, kind: 'time' as const, grains: Object.keys(grainLabels) } : { reference: option.reference, label: option.label, kind: 'category' as const, grains: [] });
}
export const dimensionReference = (option: DimensionOption, grain?: string) => option.reference + (option.kind === 'time' && grain ? '__' + grain : '');

/** Row-rule fields: row-permission fields of the referenced datasets. */
export function ruleFields(content: QaContent, definitions: Record<string, DatasetDefinition | undefined>): FieldOption[] {
  return content.datasets.flatMap(d => (definitions[d.alias]?.fields ?? []).filter(f => f.row_permission).map(field => ({ reference: d.alias + '.' + field.source_name, label: d.alias + ' · ' + field.label, type: field.type, alias: d.alias, field })));
}
/** Typed value list: integers / decimals become numbers, everything else stays text. */
export function parseValues(text: string, type: DatasetField['type']): (string | number)[] {
  const parts = [...new Set(text.split(/[,，\n]/).map(part => part.trim()).filter(Boolean))];
  if (type === 'integer' || type === 'decimal') return parts.map(Number).filter(n => Number.isFinite(n) && (type === 'decimal' || Number.isInteger(n)));
  return parts;
}
export const valuesText = (values: readonly (string | number)[]) => values.join('、');
export const ruleKindLabels = { person: '人员', org_unit: '部门', unit_leader: '部门负责人' } as const;

export function formatCell(value: unknown, column: Pick<QaColumn, 'unit' | 'kind'>, masked: boolean): string {
  if (masked) return '已屏蔽';
  if (value === null || value === undefined) return '—';
  if (typeof value === 'number') return (Number.isInteger(value) ? String(value) : value.toFixed(2)) + (column.unit ? ' ' + column.unit : '');
  if (typeof value === 'string' && column.kind === 'metric' && /^-?\d+(\.\d+)?$/.test(value)) return Number(value).toFixed(2).replace(/\.00$/, '') + (column.unit ? ' ' + column.unit : '');
  return String(value);
}
export function captionText(result: QaResult): string {
  const parts = ['共 ' + result.row_count + ' 行'];
  if (result.caption.data_as_of_text) parts.push('数据截至 ' + result.caption.data_as_of_text);
  if (result.caption.live) parts.push('实时取数');
  if (result.caption.cached) parts.push('来自结果缓存');
  if (result.caption.preview) parts.push('草稿试查询');
  if (result.masked_columns.length) parts.push('已屏蔽敏感列：' + result.masked_columns.length + ' 个');
  return parts.join(' · ');
}
export const exampleGate = (content: QaContent) => ({
  total: { have: content.examples.length, need: 10 },
  negative: { have: content.examples.filter(e => e.negative).length, need: 1 },
  uncovered: content.metrics.filter(m => !content.examples.some(e => e.question.includes(m.label) || e.question.includes(m.name))).map(m => m.label),
});
export const emptyContent = (): QaContent => ({ datasets: [], relations: [], metrics: [], synonyms: [], examples: [], row_rules: [] });
export const newMetric = (dataset: string, taken: readonly string[]): QaMetric => ({ name: metricNameFor('metric', taken), label: '新指标', kind: 'count', dataset, field: null, numerator: null, denominator: null, filters: [], time_field: null, description: '' });
export const removeDataset = (content: QaContent, alias: string): QaContent => ({
  ...content, datasets: content.datasets.filter(d => d.alias !== alias), ...(content.processes ? { processes: content.processes.filter(p => p.alias !== alias) } : {}), relations: content.relations.filter(r => r.from_alias !== alias && r.to_alias !== alias),
  metrics: content.metrics.filter(m => m.dataset !== alias), row_rules: content.row_rules.filter(r => !r.field.startsWith(alias + '.')),
});
export const candidateMetricsOf = (candidates: { name: string; kind: string; field?: string; description?: string }[], alias: string, existing: readonly string[]): QaMetric[] => {
  const taken = [...existing]; const made: QaMetric[] = [];
  for (const item of candidates) {
    if (!['count', 'count_distinct', 'sum', 'avg', 'max', 'min'].includes(item.kind)) continue;
    const name = metricNameFor(item.name, taken); taken.push(name);
    made.push({ name, label: item.name.slice(0, 80), kind: item.kind as MetricKind, dataset: alias, field: item.kind === 'count' || !item.field ? null : alias + '.' + item.field, numerator: null, denominator: null, filters: [], time_field: null, description: (item.description ?? '').slice(0, 200) });
  }
  return made;
};

export interface ExpectedSelection { metrics: string[]; group_by: string[]; filters: QaFilter[]; start?: string; end?: string }
export interface DraftInvalid { bucket: string; index: number; reasons: string[] }
export interface DraftItems { relations: QaRelation[]; metrics: QaMetric[]; synonyms: QaSynonym[]; examples: (QaExample & { expected?: ExpectedSelection })[] }
export interface DraftRequest { id: string; state: 'queued' | 'running' | 'completed' | 'failed'; error_code: string | null; items?: DraftItems; invalid: DraftInvalid[] }
export interface EvalCase { position: number; question: string; negative: boolean; selection_ok: boolean; numeric_ok: boolean | null; detail: string; chosen: Record<string, unknown> | null }
export interface EvalRun { id: string; state: 'queued' | 'running' | 'completed' | 'failed'; selection_accuracy: number | null; numeric_ok: boolean | null; permission_ok: boolean | null; permission_detail: string[]; error_code: string | null; cases: EvalCase[] }
export interface GateFact { key: string; ok: boolean; detail: string }
export interface Gate { passed: boolean; facts: GateFact[] }

export const bucketLabels = { relations: '关系', metrics: '指标', synonyms: '同义词', examples: '示例问答' } as const;
export const draftFailure = (code: string | null) => ({ proposal_invalid: 'AI 的提议里没有可用的内容', dataqa_model_unavailable: '未配置可用的分析模型', interrupted: '起草被中断，请重试' } as Record<string, string>)[code ?? ''] ?? 'AI 起草失败' + (code ? '（' + code + '）' : '');
export const evalFailure = (code: string | null) => ({ dataqa_model_unavailable: '未配置可用的分析模型', interrupted: '测试被中断，请重试' } as Record<string, string>)[code ?? ''] ?? '准确性测试失败' + (code ? '（' + code + '）' : '');

export function decodeDraft(body: unknown): DraftRequest | undefined {
  if (!isRecord(body) || !['queued', 'running', 'completed', 'failed'].includes(String(body.state))) return undefined;
  const result = isRecord(body.result) ? body.result : undefined;
  const items = result && isRecord(result.items) ? result.items : undefined;
  const invalid = list<DraftInvalid>(result?.invalid ?? body.validation_errors);
  return {
    id: platformId(body.id), state: body.state as DraftRequest['state'], error_code: typeof body.error_code === 'string' ? body.error_code : null, invalid,
    ...(items ? { items: { relations: list(items.relations), metrics: list<Record<string, unknown>>(items.metrics).map(m => decodeContent({ metrics: [m] }).metrics[0]), synonyms: list(items.synonyms), examples: list(items.examples) } } : {}),
  };
}
export const requestDraft = async (id: string, port: Port = lazy()) => decodeDraft(await port.request('/data-qa/models/' + platformId(id) + '/draft-requests', 'POST', {}));
export const loadDraft = async (id: string, port: Port = lazy()) => decodeDraft(await port.request('/data-qa/models/' + platformId(id) + '/draft-requests/latest'));
export const requestEvaluation = async (id: string, versionId: string, port: Port = lazy()) => { await port.request('/data-qa/models/' + platformId(id) + '/evaluations', 'POST', { version_id: platformId(versionId) }); };
export function decodeEvaluation(body: unknown): EvalRun | undefined {
  if (!isRecord(body) || !['queued', 'running', 'completed', 'failed'].includes(String(body.state))) return undefined;
  const flag = (v: unknown) => (typeof v === 'boolean' ? v : null);
  return { id: String(body.id), state: body.state as EvalRun['state'], selection_accuracy: typeof body.selection_accuracy === 'number' ? body.selection_accuracy : null, numeric_ok: flag(body.numeric_ok), permission_ok: flag(body.permission_ok), permission_detail: list<string>(body.permission_detail), error_code: typeof body.error_code === 'string' ? body.error_code : null, cases: list<EvalCase>(body.cases) };
}
export const loadEvaluation = async (id: string, versionId: string, port: Port = lazy()) => decodeEvaluation(await port.request('/data-qa/models/' + platformId(id) + '/evaluations/latest?version_id=' + platformId(versionId)));
export const loadGate = async (id: string, versionId: string, port: Port = lazy()): Promise<Gate> => { const body = await port.request('/data-qa/models/' + platformId(id) + '/gate?version_id=' + platformId(versionId)); if (!isRecord(body)) throw invalid(); return { passed: body.passed === true, facts: list<GateFact>(body.facts) }; };

export const gateLabels: Record<string, string> = { examples: '带期望选择的正例', metric_coverage: '指标覆盖', negative: '反例', evidence: '准确性测试', accuracy: '选择正确率', numeric: '数值一致', permission: '权限用例' };
export const gateBlockers = (gate: Gate | undefined): string[] => (gate ? gate.facts.filter(f => !f.ok).map(f => (gateLabels[f.key] ?? f.key) + '：' + f.detail) : ['尚未读取发布门槛']);
export const accuracyText = (run: Pick<EvalRun, 'selection_accuracy'>) => (run.selection_accuracy === null ? '—' : Math.round(run.selection_accuracy * 100) + '%');

const KEYS = ['relations', 'metrics', 'synonyms', 'examples'] as const;
export const draftKeys = (items: DraftItems): string[] => KEYS.flatMap(bucket => items[bucket].map((_, index) => bucket + ':' + index));
/** Accepted proposal items appended to the (unsaved) draft; names already present are skipped. */
export function mergeDraftItems(content: QaContent, items: DraftItems, accepted: ReadonlySet<string>): QaContent {
  const next: QaContent = { ...content };
  const taken = {
    relations: new Set(content.relations.map(r => r.from_alias + '>' + r.to_alias)), metrics: new Set(content.metrics.map(m => m.name)),
    synonyms: new Set(content.synonyms.map(s => s.term)), examples: new Set(content.examples.map(e => e.question)),
  };
  const keyOf = { relations: (r: QaRelation) => r.from_alias + '>' + r.to_alias, metrics: (m: QaMetric) => m.name, synonyms: (s: QaSynonym) => s.term, examples: (e: QaExample) => e.question };
  for (const bucket of KEYS) {
    const picked = (items[bucket] as unknown as { [k: string]: unknown }[]).filter((_, index) => accepted.has(bucket + ':' + index)).filter(item => !taken[bucket].has((keyOf[bucket] as (x: never) => string)(item as never)));
    (next as unknown as Record<string, unknown[]>)[bucket] = [...(content[bucket] as unknown[]), ...picked];
  }
  return next;
}
export const describeItem = (bucket: keyof typeof bucketLabels, item: Record<string, unknown>): string =>
  bucket === 'relations' ? String(item.from_alias) + '.' + list<string>(item.from_fields).join('、') + ' → ' + String(item.to_alias)
    : bucket === 'metrics' ? String(item.label) + '（' + (metricKindLabels[item.kind as MetricKind] ?? String(item.kind)) + ' · ' + String(item.dataset) + '）'
      : bucket === 'synonyms' ? String(item.term) + ' → ' + String(item.target)
        : String(item.question) + (item.negative ? '（反例）' : '');
export const caseLabel = (c: Pick<EvalCase, 'negative' | 'selection_ok' | 'numeric_ok'>) => (c.negative ? (c.selection_ok ? '通过（已拒答）' : '未通过（不应作答）') : c.selection_ok && c.numeric_ok ? '通过' : c.selection_ok ? '选择一致，数值不一致' : '未通过');
export const selectionText = (selection: Record<string, unknown> | null | undefined, labels: Record<string, string>): string => {
  if (!selection) return '拒答';
  const metrics = list<string>(selection.metrics).map(m => labels[m] ?? m).join('、');
  const groups = list<string>(selection.group_by).map(g => labels[g] ?? g).join('、');
  return [metrics, groups ? '按 ' + groups : ''].filter(Boolean).join(' ');
};

export interface PublishGateState { loading: boolean; error: string; gate: Gate | undefined }
/** What the publish dialog shows and whether 发布 is enabled for the selected version. */
export function publishGateState(state: PublishGateState, selected: string): { canPublish: boolean; message: string } {
  if (!selected) return { canPublish: false, message: '没有可发布的已冻结版本' };
  if (state.loading) return { canPublish: false, message: '正在读取发布门槛…' };
  if (state.error) return { canPublish: false, message: '读取发布门槛失败：' + state.error };
  if (!state.gate) return { canPublish: false, message: '尚未读取发布门槛' };
  if (state.gate.passed) return { canPublish: true, message: '' };
  return { canPublish: false, message: '该版本还没有通过发布门槛，请先到“准确性测试”页完成测试：' + gateBlockers(state.gate).join('；') };
}

export interface AssemblableModel { id: string; name: string; versionRevision: number | null; metricCount: number }
/** Published 问数 models of the tenant view that an agent can assemble (name, current version, metrics). */
export function assemblableModels(rows: readonly { model: QaModel; versions: readonly QaVersion[]; publication: QaPublication | undefined }[]): AssemblableModel[] {
  return rows.filter(row => !!row.publication).map(row => ({
    id: row.model.id, name: row.model.name, metricCount: row.model.content.metrics.length,
    versionRevision: row.versions.find(version => version.id === row.publication?.version_id)?.revision ?? null,
  })).sort((a, b) => a.name.localeCompare(b.name, 'zh-CN'));
}
export const toggleAssembled = (selected: readonly string[], id: string, on: boolean): string[] => (on ? [...new Set([...selected, id])] : selected.filter(item => item !== id));
export const isDataQaTool = (toolName: string): boolean => /^query_data_[0-9a-f]{8}$/.test(toolName);
/** The Chinese text of an agent 问数 tool error (`dataqa_<code>：<说明>`); other codes pass through. */
export const dataQaToolError = (code: string | null | undefined): string => {
  if (!code) return '问数查询未完成';
  const at = code.indexOf('：');
  return code.startsWith('dataqa_') && at > 0 ? code.slice(at + 1) : code;
};

export const DEFAULT_CACHE_SECONDS = 60;
export const cacheSeconds = (content: Pick<QaContent, 'cache_seconds'>): number => content.cache_seconds ?? DEFAULT_CACHE_SECONDS;
/** The content with the cache setting changed; the default is stored as absent so existing models stay unchanged. */
export function withCacheSeconds(content: QaContent, value: number): QaContent {
  const { cache_seconds: _drop, ...rest } = content;
  void _drop;
  const seconds = Math.max(0, Math.min(3600, Math.trunc(Number.isFinite(value) ? value : DEFAULT_CACHE_SECONDS)));
  return seconds === DEFAULT_CACHE_SECONDS ? rest : { ...rest, cache_seconds: seconds };
}
export const cacheLabel = (seconds: number): string => (seconds === 0 ? '关闭（每次取最新）' : seconds + ' 秒');

export const loadProcessSources = async (id: string, port: Port = lazy()): Promise<QaProcessSource[]> => {
  const body = await port.request('/data-qa/models/' + platformId(id) + '/process-sources');
  if (!isRecord(body)) throw invalid();
  return list<QaProcessSource>(body.sources);
};
export const processGrainLabels: Record<QaProcess['grain'], string> = { instance: '流程实例（每个流程一行）', node: '节点办理（每个待办一行）' };
const FIXED: Record<QaProcess['grain'], [string, string, QaProcessField['type']][]> = {
  instance: [['instance_id', '流程实例编号', 'text'], ['applicant_id', '发起人', 'text'], ['applicant_unit_name', '发起部门', 'text'], ['status_label', '业务状态', 'text'], ['workflow_state', '流程状态', 'text'], ['current_node_name', '当前节点', 'text'], ['source', '发起来源', 'text'], ['started_at', '发起时间', 'datetime'], ['completed_at', '结束时间', 'datetime'], ['duration_seconds', '耗时（秒）', 'decimal']],
  node: [['task_id', '待办编号', 'text'], ['instance_id', '流程实例编号', 'text'], ['node_id', '节点编号', 'text'], ['node_name', '节点', 'text'], ['state', '办理状态', 'text'], ['handler_id', '办理人', 'text'], ['started_at', '开始时间', 'datetime'], ['completed_at', '办结时间', 'datetime'], ['duration_seconds', '耗时（秒）', 'decimal'], ['return_count', '退回次数', 'integer'], ['transfer_count', '转交次数', 'integer']],
};
/** The virtual definition of a process alias: fixed process columns plus the pinned form fields. */
export function processDefinition(process: QaProcess): DatasetDefinition {
  const field = (source_name: string, label: string, type: QaProcessField['type'], classification: QaProcessField['classification'] = 'Internal') => ({ source_name, label, type, unit: null, enum_values: [], classification, row_permission: false, role: type === 'decimal' || type === 'integer' ? 'measure' as const : 'dimension' as const });
  return {
    fetch_mode: 'synced', time_semantics: 'event', primary_key: [process.grain === 'instance' ? 'instance_id' : 'task_id'], time_field: 'started_at', grain: null,
    fields: [...FIXED[process.grain].map(([n, l, t]) => field(n, l, t)), ...process.fields.map(f => field(f.column, f.label, f.type, f.classification))],
  };
}
export function addProcess(content: QaContent, source: QaProcessSource, grain: QaProcess['grain'], fieldIds: readonly string[]): QaContent {
  const taken = [...content.datasets.map(d => d.alias), ...(content.processes ?? []).map(p => p.alias)];
  const alias = aliasFor(grain === 'instance' ? 'p' : 'n', taken);
  const process: QaProcess = { alias, business_id: source.business_id, grain, version_ids: source.version_ids, fingerprint: '0'.repeat(64), fields: grain === 'node' ? [] : source.fields.filter(f => fieldIds.includes(f.field_id)) };
  return { ...content, processes: [...(content.processes ?? []), process] };
}

/** Every alias a model can reference: datasets, then process data. */
export const modelAliases = (content: QaContent): string[] => [...content.datasets.map(d => d.alias), ...(content.processes ?? []).map(p => p.alias)];
