import { platformId } from './access';
import { DataError } from './contracts';
import { reachableFields, type FieldOption, type QaContent } from './data-qa';
import type { DatasetDefinition } from './datasets';
import type { ChartData, ChartSpec } from './process-analytics';
import { platform } from './service';

interface Port { request(path: string, method?: string, body?: unknown): Promise<unknown> }
const invalid = () => new DataError('validation', '探索响应不符合公开合同，请重新读取核实');
const isRecord = (value: unknown): value is Record<string, unknown> => !!value && typeof value === 'object' && !Array.isArray(value);
const lazy = (): Port => platform.http;

export type ExploreKind = 'aggregate' | 'distribution' | 'detail' | 'pivot';
export type Aggregation = 'count' | 'count_distinct' | 'sum' | 'avg' | 'max' | 'min';
export type ExploreOp = 'eq' | 'ne' | 'lt' | 'lte' | 'gt' | 'gte' | 'in' | 'between';
export interface ExploreFilterForm { field: string; op: ExploreOp; value: string }
export interface ExploreSort { field: string; direction: 'asc' | 'desc' }
export interface ExploreForm {
  kind: ExploreKind; dataset: string; measure: string; aggregation: Aggregation; groupBy: string[]; grains: Record<string, string>;
  field: string; topN: number; buckets: number; fields: string[]; sort: ExploreSort[]; filters: ExploreFilterForm[];
  timeField: string; start: string; end: string; page: number; pageSize: number;
}
export interface ExploreColumn { key: string; label: string; kind: 'dimension' | 'measure'; unit: string | null }
export interface ExploreResult {
  kind: ExploreKind; columns: ExploreColumn[]; rows: unknown[][]; rowCount: number; hasMore: boolean; page: number;
  pivot?: { rows: string; columns: string; value: string };
  caption: { dataAsOfText: string | null; live: boolean; cached: boolean; draft: boolean; versionId: string | null };
  rowRulesApplied: boolean;
}
export interface AssistRequest { id: string; state: 'queued' | 'running' | 'completed' | 'failed'; question: string; draft: boolean; selection?: Record<string, unknown>; reasons: string[]; errorCode: string | null }

export const kindLabels: Record<ExploreKind, string> = { aggregate: '汇总', distribution: '分布', detail: '明细', pivot: '透视' };
export const aggregationLabels: Record<Aggregation, string> = { count: '计数', count_distinct: '去重计数', sum: '求和', avg: '平均', max: '最大', min: '最小' };
export const opLabels: Record<ExploreOp, string> = { eq: '等于', ne: '不等于', lt: '小于', lte: '小于等于', gt: '大于', gte: '大于等于', in: '包含于', between: '区间' };
export const grainLabels: Record<string, string> = { day: '日', week: '周', month: '月', quarter: '季', year: '年' };
export const MAX_PAGES = 10;

export const emptyForm = (dataset = ''): ExploreForm => ({ kind: 'aggregate', dataset, measure: '', aggregation: 'count', groupBy: [], grains: {}, field: '', topN: 20, buckets: 10, fields: [], sort: [], filters: [], timeField: '', start: '', end: '', page: 1, pageSize: 100 });

// -- field options: only what the base dataset can reach through many-to-one relations -----------------
type Definitions = Record<string, DatasetDefinition | undefined>;
const NUMERIC = ['integer', 'decimal'];
const ORDERED = ['integer', 'decimal', 'date', 'datetime'];
export const reachable = (content: QaContent, definitions: Definitions, dataset: string): FieldOption[] => (dataset ? reachableFields(content, definitions, dataset) : []);
export const baseOptions = (content: QaContent): { alias: string }[] => [...content.datasets.map(d => ({ alias: d.alias })), ...(content.processes ?? []).map(p => ({ alias: p.alias }))];
export const measureOptions = (options: FieldOption[], dataset: string, aggregation: Aggregation): FieldOption[] =>
  options.filter(o => o.alias === dataset && (aggregation === 'count' || aggregation === 'count_distinct' ? true : aggregation === 'sum' || aggregation === 'avg' ? NUMERIC.includes(o.type) : ORDERED.includes(o.type)));
export const timeOptions = (options: FieldOption[]): FieldOption[] => options.filter(o => o.type === 'date' || o.type === 'datetime');
export const groupGrains = (option: FieldOption | undefined): string[] => (option && (option.type === 'date' || option.type === 'datetime') ? Object.keys(grainLabels) : []);
export const aggregationChoices = (type: string | undefined): Aggregation[] => {
  if (!type) return ['count'];
  if (NUMERIC.includes(type)) return ['count', 'count_distinct', 'sum', 'avg', 'max', 'min'];
  if (type === 'date' || type === 'datetime') return ['count', 'count_distinct', 'max', 'min'];
  return ['count', 'count_distinct'];
};

// -- request body -------------------------------------------------------------------------------------
function typed(option: FieldOption | undefined, raw: string): string | number | boolean {
  const text = raw.trim();
  if (!option) return text;
  if (option.type === 'integer' || option.type === 'decimal') { const n = Number(text); return Number.isFinite(n) && text !== '' ? n : text; }
  if (option.type === 'boolean') return text === 'true' || text === '是';
  return text;
}
function filterValue(filter: ExploreFilterForm, option: FieldOption | undefined): unknown {
  if (filter.op === 'in' || filter.op === 'between') return filter.value.split(/[,，]/).map(part => typed(option, part)).filter(part => part !== '');
  return typed(option, filter.value);
}
export function filterProblem(filter: ExploreFilterForm): string | undefined {
  if (!filter.field) return '请选择过滤字段';
  if (!filter.value.trim()) return '请填写过滤值';
  const parts = filter.value.split(/[,，]/).filter(part => part.trim());
  if (filter.op === 'between' && parts.length !== 2) return '区间需要两个值，用逗号分隔：起，止';
  if (filter.op === 'in' && !parts.length) return '“包含于”至少填一个值';
  return undefined;
}
export function buildRequest(form: ExploreForm, options: FieldOption[]): Record<string, unknown> {
  const by = (reference: string) => options.find(o => o.reference === reference);
  const ref = (reference: string) => reference + (form.grains[reference] ? '__' + form.grains[reference] : '');
  const filters = form.filters.filter(f => f.field).map(f => ({ field: f.field, op: f.op, value: filterValue(f, by(f.field)) }));
  const body: Record<string, unknown> = { kind: form.kind, dataset: form.dataset };
  if (filters.length) body.filters = filters;
  if (form.timeField && (form.start || form.end)) { body.time_field = form.timeField; if (form.start) body.start = form.start; if (form.end) body.end = form.end; }
  if (form.kind === 'aggregate' || form.kind === 'pivot') {
    if (form.measure) body.measure = form.measure;
    body.aggregation = form.measure ? form.aggregation : 'count';
    body.group_by = form.groupBy.map(ref);
  } else if (form.kind === 'distribution') {
    body.field = ref(form.field); body.top_n = form.topN; body.buckets = form.buckets;
  } else {
    body.fields = form.fields; body.page = form.page; body.page_size = form.pageSize;
    if (form.sort.length) body.sort = form.sort;
  }
  return body;
}
export function formProblem(form: ExploreForm): string | undefined {
  if (!form.dataset) return '请先选择数据集';
  if ((form.kind === 'aggregate' || form.kind === 'pivot') && form.aggregation !== 'count' && !form.measure) return '请选择度量字段';
  if (form.kind === 'pivot' && form.groupBy.length !== 2) return '透视需要恰好两个维度：行和列';
  if (form.kind === 'distribution' && !form.field) return '请选择要看分布的字段';
  if (form.kind === 'detail' && !form.fields.length) return '请至少选择一个明细字段';
  if ((form.start || form.end) && !form.timeField) return '设置时间范围前请先选择时间字段';
  for (const filter of form.filters) { const problem = filterProblem(filter); if (problem) return problem; }
  return undefined;
}
export const sentRequest = (form: ExploreForm, options: FieldOption[], draft: boolean): Record<string, unknown> => ({ ...buildRequest(form, options), draft });

// -- decode ---------------------------------------------------------------------------------------------
export function decodeExploreResult(value: unknown): ExploreResult {
  if (!isRecord(value) || !Array.isArray(value.columns) || !Array.isArray(value.rows) || !['aggregate', 'distribution', 'detail', 'pivot'].includes(String(value.kind))) throw invalid();
  const caption = isRecord(value.caption) ? value.caption : {};
  const pivot = isRecord(value.pivot) ? { rows: String(value.pivot.rows ?? ''), columns: String(value.pivot.columns ?? ''), value: String(value.pivot.value ?? '') } : undefined;
  return {
    kind: value.kind as ExploreKind,
    columns: value.columns.filter(isRecord).map(c => ({ key: String(c.key), label: String(c.label ?? c.key), kind: c.kind === 'measure' ? 'measure' as const : 'dimension' as const, unit: typeof c.unit === 'string' && c.unit ? c.unit : null })),
    rows: value.rows.filter(Array.isArray) as unknown[][], rowCount: Number(value.row_count ?? value.rows.length), hasMore: value.has_more === true, page: Number(value.page ?? 1),
    ...(pivot ? { pivot } : {}),
    caption: { dataAsOfText: typeof caption.data_as_of_text === 'string' ? caption.data_as_of_text : null, live: caption.live === true, cached: caption.cached === true, draft: caption.preview === true, versionId: typeof caption.model_version_id === 'string' ? caption.model_version_id : null },
    rowRulesApplied: value.row_rules_applied === true,
  };
}
export function decodeAssist(value: unknown): AssistRequest | undefined {
  if (value === null || value === undefined) return undefined;
  if (!isRecord(value) || !['queued', 'running', 'completed', 'failed'].includes(String(value.state))) throw invalid();
  const result = isRecord(value.result) && isRecord(value.result.selection) ? value.result.selection : undefined;
  return {
    id: platformId(value.id), state: value.state as AssistRequest['state'], question: String(value.question ?? ''), draft: value.draft === true,
    ...(result ? { selection: result } : {}),
    reasons: Array.isArray(value.validation_errors) ? value.validation_errors.map(String) : [], errorCode: typeof value.error_code === 'string' ? value.error_code : null,
  };
}

// -- API ------------------------------------------------------------------------------------------------
const path = (id: string, tail: string) => '/data-qa/models/' + platformId(id) + tail;
export const runExplore = async (id: string, body: Record<string, unknown>, port: Port = lazy()) => decodeExploreResult(await port.request(path(id, '/explore'), 'POST', body));
export const suggestMetric = async (id: string, body: Record<string, unknown>, port: Port = lazy()): Promise<Record<string, unknown>> => {
  const spec = await port.request(path(id, '/explore/metric'), 'POST', body);
  if (!isRecord(spec) || typeof spec.name !== 'string' || typeof spec.label !== 'string') throw invalid();
  return spec;
};
export const requestAssist = async (id: string, question: string, draft: boolean, port: Port = lazy()) => decodeAssist(await port.request(path(id, '/explore/assist'), 'POST', { question, draft }));
export const latestAssist = async (id: string, port: Port = lazy()) => decodeAssist(await port.request(path(id, '/explore/assist/latest')));

// -- results ---------------------------------------------------------------------------------------------
export function cellText(value: unknown, column: Pick<ExploreColumn, 'kind' | 'unit'>): string {
  if (value === null || value === undefined) return '无数据';
  if (column.unit === 'ratio' && typeof value === 'number') return (value * 100).toFixed(1) + '%';
  if (typeof value === 'number') return (Number.isInteger(value) ? String(value) : value.toFixed(2)) + (column.unit ? ' ' + column.unit : '');
  if (typeof value === 'string' && column.kind === 'measure' && /^-?\d+(\.\d+)?$/.test(value)) return Number(value).toFixed(2).replace(/\.00$/, '') + (column.unit ? ' ' + column.unit : '');
  return String(value);
}
export function captionText(result: ExploreResult, model: string, version: string): string {
  const parts = [model, result.caption.draft ? '当前草稿' : version, '共 ' + result.rowCount + ' 行'];
  if (result.caption.dataAsOfText) parts.push('数据截至 ' + result.caption.dataAsOfText);
  if (result.caption.live) parts.push('实时取数');
  if (result.caption.cached) parts.push('来自结果缓存');
  if (result.rowRulesApplied) parts.push('已按你的数据权限过滤');
  return parts.filter(Boolean).join(' · ');
}
export const chartable = (result: ExploreResult): boolean => result.kind !== 'detail' && result.rows.length > 0;
/** Chart series come from the result rows only. */
export function chartOf(result: ExploreResult, type: ChartSpec['type']): { spec: ChartSpec; data: ChartData } | undefined {
  if (!chartable(result)) return undefined;
  const number = (value: unknown) => (value === null || value === undefined || Number.isNaN(Number(value)) ? null : Number(value));
  const spec: ChartSpec = { result_id: 'explore', type, x: result.columns[0].key, y: [] };
  if (result.kind === 'pivot') {
    const series = result.columns.slice(1).map((column, index) => ({ name: column.label || '无数据', values: result.rows.map(row => number(row[index + 1])) }));
    spec.y = result.columns.slice(1).map(c => c.key);
    return { spec, data: { categories: result.rows.map(row => String(row[0] ?? '无数据')), series } };
  }
  const valueIndex = result.kind === 'aggregate' ? result.columns.length - 1 : 1;
  if (result.kind === 'aggregate' && result.columns.length > 2) {
    const categories = [...new Set(result.rows.map(row => String(row[0] ?? '无数据')))];
    const names = [...new Set(result.rows.map(row => String(row[1] ?? '无数据')))];
    const cells = new Map(result.rows.map(row => [String(row[0] ?? '无数据') + '\u0000' + String(row[1] ?? '无数据'), number(row[valueIndex])]));
    spec.y = [result.columns[valueIndex].key];
    return { spec, data: { categories, series: names.map(name => ({ name, values: categories.map(category => cells.get(category + '\u0000' + name) ?? null) })) } };
  }
  spec.y = [result.columns[valueIndex].key];
  return { spec, data: { categories: result.rows.map(row => String(row[0] ?? '无数据')), series: [{ name: result.columns[valueIndex].label, values: result.rows.map(row => number(row[valueIndex])) }] } };
}

// -- 沉淀为指标 / assist ---------------------------------------------------------------------------------
export const droppedBetween = (form: ExploreForm): number => form.filters.filter(f => f.field && f.op === 'between').length;
export const metricNote = (form: ExploreForm): string => (droppedBetween(form) ? '区间过滤没有对应的指标过滤形式，沉淀时会被去掉（共 ' + droppedBetween(form) + ' 个）；其余过滤会保留。' : '');
export function mergeMetric(content: QaContent, spec: Record<string, unknown>): QaContent {
  const name = String(spec.name);
  if (content.metrics.some(metric => metric.name === name)) throw new DataError('validation', '指标名 ' + name + ' 已存在，请先改名');
  return { ...content, metrics: [...content.metrics, spec as unknown as QaContent['metrics'][number]] };
}
export function formFromSelection(selection: Record<string, unknown>): ExploreForm {
  const base = emptyForm(String(selection.dataset ?? ''));
  const strings = (value: unknown) => (Array.isArray(value) ? value.map(String) : []);
  const split = (reference: string) => { const [name, grain] = reference.split('__'); return { name, grain: grain ?? '' }; };
  const group = strings(selection.group_by).map(split);
  const grains: Record<string, string> = {};
  for (const item of group) if (item.grain) grains[item.name] = item.grain;
  const field = typeof selection.field === 'string' ? split(selection.field) : undefined;
  if (field?.grain) grains[field.name] = field.grain;
  const filters = Array.isArray(selection.filters) ? selection.filters.filter(isRecord).map(f => ({ field: String(f.field), op: String(f.op) as ExploreOp, value: Array.isArray(f.value) ? f.value.join('，') : String(f.value ?? '') })) : [];
  const sort = Array.isArray(selection.sort) ? selection.sort.filter(isRecord).map(s => ({ field: String(s.field), direction: s.direction === 'desc' ? 'desc' as const : 'asc' as const })) : [];
  return {
    ...base, kind: ['aggregate', 'distribution', 'detail', 'pivot'].includes(String(selection.kind)) ? (selection.kind as ExploreKind) : 'aggregate',
    measure: typeof selection.measure === 'string' ? selection.measure : '', aggregation: (typeof selection.aggregation === 'string' ? selection.aggregation : 'count') as Aggregation,
    groupBy: group.map(item => item.name), grains, field: field?.name ?? '', topN: Number(selection.top_n ?? 20), buckets: Number(selection.buckets ?? 10),
    fields: strings(selection.fields), sort, filters, timeField: typeof selection.time_field === 'string' ? selection.time_field : '',
    start: typeof selection.start === 'string' ? selection.start.slice(0, 16) : '', end: typeof selection.end === 'string' ? selection.end.slice(0, 16) : '', page: 1, pageSize: Number(selection.page_size ?? 100),
  };
}
export const assistText = (request: AssistRequest | undefined): string => {
  if (!request) return '';
  if (request.state === 'queued') return '已提交，等待处理…';
  if (request.state === 'running') return 'AI 正在把这句话翻译成探索选择…';
  if (request.state === 'completed') return '已翻译，选择已填入下面的表单，请核对后再执行。';
  return request.errorCode === 'not_translatable' ? '这句话没法用探索回答：' + (request.reasons[0] ?? '') : '翻译没有通过检查：' + (request.reasons.join('；') || request.errorCode || '未知原因');
};
export const pageLabel = (result: ExploreResult): string => '第 ' + result.page + ' 页' + (result.hasMore ? '，还有更多' : '');
export const canNextPage = (result: ExploreResult): boolean => result.kind === 'detail' && result.hasMore && result.page < MAX_PAGES;
