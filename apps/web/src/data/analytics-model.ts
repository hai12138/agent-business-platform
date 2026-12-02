import { platformId } from './access';
import { DataError, HttpResponseError } from './contracts';
import { HttpRepository } from './http';

export type FieldRole = 'dimension' | 'measure' | 'forbidden';
export type MetricType = 'count' | 'count_distinct' | 'sum' | 'avg' | 'max' | 'min' | 'ratio';
export type TimeBasis = 'started' | 'completed';
export type RelativeRange = 'this_month' | 'last_month' | 'last_30_days' | 'this_year' | 'last_year';
export interface FieldAttribute { field_id: string; role: FieldRole; unit?: string | null }
export interface BusinessMetric { id: string; name: string; type: MetricType; measure_field_id?: string | null; numerator?: string | null; denominator?: string | null; filters: { field_id: string; op: string; value: unknown }[]; time_basis: TimeBasis }
export interface Synonym { term: string; target_kind: 'metric' | 'dimension'; target: string }
export interface ExpectedSelection { metrics: string[]; group_by: string[]; grain?: string | null; time_basis: TimeBasis; time_range?: { relative: RelativeRange } | { start: string; end: string } | null; filters: { field: string; op: string; value: unknown }[] }
export interface Example { id: string; question: string; expected?: ExpectedSelection | null; negative: boolean }
export interface ModelContent { attributes: FieldAttribute[]; default_time_basis: TimeBasis; metrics: BusinessMetric[]; synonyms: Synonym[]; examples: Example[] }
export interface ModelDraft { revision: number; content: ModelContent; published_version_id: string | null; coverage_issues: string[] }
export interface EvaluationRun { id: string; version_id: string; state: 'queued' | 'running' | 'completed' | 'failed'; selection_accuracy: number | null; numeric_ok: boolean | null; permission_ok: boolean | null; coverage_ok: boolean | null; passed: boolean | null; error_code: string | null; model_registry_version: string | null; created_at: string; threshold: number }
export interface EvaluationCase { example_id: string; negative: boolean; selection_ok: boolean; numeric_ok: boolean | null; detail: string }
export interface ModelVersion { id: string; number: number; content_hash: string; created_at: string; published: boolean; latest_run: EvaluationRun | null; evidence_valid: boolean; coverage_issues: string[]; content: ModelContent }
export interface InvalidProposalItem { kind: string; index: number; errors: string[]; item: unknown }
export interface Proposal { items: Partial<ModelContent>; note: string; invalid: InvalidProposalItem[] }
export interface ProposalStatus { id: string; state: 'queued' | 'running' | 'completed' | 'failed'; error_code: string | null; proposal?: Proposal }

export const emptyContent = (): ModelContent => ({ attributes: [], default_time_basis: 'started', metrics: [], synonyms: [], examples: [] });
export const ACCURACY_THRESHOLD = 0.9;
export const MIN_EXAMPLES = 10;

export const roleLabels: Record<FieldRole, string> = { dimension: '可作维度', measure: '可作度量', forbidden: '禁止分析' };
export const metricTypeLabels: Record<MetricType, string> = { count: '计数', count_distinct: '去重计数', sum: '求和', avg: '平均', max: '最大', min: '最小', ratio: '比率' };
export const basisLabels: Record<TimeBasis, string> = { started: '发起时间', completed: '完成时间' };
export const relativeLabels: Record<RelativeRange, string> = { this_month: '本月', last_month: '上月', last_30_days: '近30天', this_year: '今年', last_year: '去年' };
export const coverageLabels: Record<string, string> = { examples_fewer_than_10: '示例问答不足 10 条', no_negative_example: '至少需要 1 条无法回答的反例' };

export function coverageText(code: string): string {
  if (coverageLabels[code]) return coverageLabels[code];
  return code.startsWith('metric_without_example:') ? '业务指标“' + code.split(':')[1] + '”还没有示例问答' : code;
}

export function setAttribute(content: ModelContent, fieldId: string, role: FieldRole | '', unit?: string): ModelContent {
  const rest = content.attributes.filter(item => item.field_id !== fieldId);
  const previous = content.attributes.find(item => item.field_id === fieldId);
  const next = role ? [...rest, { field_id: fieldId, role, ...(unit !== undefined ? { unit: unit || null } : previous?.unit ? { unit: previous.unit } : {}) }] : rest;
  return { ...content, attributes: next };
}

export function removeAt<K extends 'metrics' | 'synonyms' | 'examples'>(content: ModelContent, key: K, index: number): ModelContent {
  return { ...content, [key]: content[key].filter((_, position) => position !== index) } as ModelContent;
}

/** Adopting one AI proposal item appends it to the draft; the service validates the whole draft on save. */
export function adoptProposal(content: ModelContent, kind: 'attributes' | 'metrics' | 'synonyms' | 'examples', item: unknown): ModelContent {
  if (kind === 'attributes') {
    const attribute = item as FieldAttribute;
    return { ...content, attributes: [...content.attributes.filter(row => row.field_id !== attribute.field_id), attribute] };
  }
  return { ...content, [kind]: [...content[kind], item] } as ModelContent;
}

export function describeExpected(example: Example): string {
  if (example.negative || !example.expected) return '无法回答（反例）';
  const expected = example.expected;
  const parts = [expected.metrics.join('、')];
  if (expected.group_by.length) parts.push('按 ' + expected.group_by.join('、'));
  if (expected.time_range && 'relative' in expected.time_range) parts.push(relativeLabels[expected.time_range.relative]);
  return parts.join(' · ');
}

/** Publishing needs a frozen version whose evidence passed for this exact content and model. */
export const canPublish = (version: ModelVersion): boolean => version.evidence_valid && !version.published && version.coverage_issues.length === 0;

export function runSummary(run: EvaluationRun): string {
  if (run.state === 'queued' || run.state === 'running') return '测试进行中…';
  if (run.state === 'failed') return '测试未能完成' + (run.error_code ? '（' + run.error_code + '）' : '');
  const accuracy = run.selection_accuracy === null ? '—' : Math.round(run.selection_accuracy * 100) + '%';
  return (run.passed ? '通过' : '未通过') + ' · 选择正确率 ' + accuracy + '（门槛 ' + Math.round(run.threshold * 100) + '%）· 数值' + (run.numeric_ok ? '一致' : '不一致') + ' · 权限用例' + (run.permission_ok ? '通过' : '未通过') + ' · 覆盖' + (run.coverage_ok ? '达标' : '不足');
}

export function conflictMessage(error: unknown): string {
  if (error instanceof HttpResponseError) {
    if (error.status === 409) return '分析模型已被他人修改或证据已失效，请刷新后重试';
    if (error.status === 422) return '分析模型校验未通过，请检查字段、指标和示例问答';
    if (error.status === 503) return '平台默认模型暂不可用';
  }
  return error instanceof Error ? error.message : '操作失败';
}

type Port = Pick<HttpRepository, 'request'>;
const http = new HttpRepository(import.meta.env.VITE_API_BASE_URL ?? '/api');
const base = (businessId: string) => '/businesses/' + platformId(businessId) + '/analytics-model';
const invalid = () => new DataError('validation', '分析模型响应不符合公开合同，请重新读取核实');
const isRecord = (value: unknown): value is Record<string, unknown> => !!value && typeof value === 'object' && !Array.isArray(value);

export function decodeContent(value: unknown): ModelContent {
  if (!isRecord(value)) throw invalid();
  const list = (key: string) => (Array.isArray(value[key]) ? value[key] : []);
  return { attributes: list('attributes') as FieldAttribute[], default_time_basis: value.default_time_basis === 'completed' ? 'completed' : 'started', metrics: list('metrics') as BusinessMetric[], synonyms: list('synonyms') as Synonym[], examples: list('examples') as Example[] };
}

export async function loadModel(businessId: string, port: Port = http): Promise<ModelDraft> {
  const body = await port.request(base(businessId));
  if (!isRecord(body) || typeof body.revision !== 'number') throw invalid();
  return { revision: body.revision, content: decodeContent(body.content), published_version_id: typeof body.published_version_id === 'string' ? body.published_version_id : null, coverage_issues: Array.isArray(body.coverage_issues) ? body.coverage_issues.map(String) : [] };
}
export async function saveModel(businessId: string, revision: number, content: ModelContent, port: Port = http): Promise<number> {
  const body = await port.request(base(businessId), 'PUT', { expected_revision: revision, content });
  if (!isRecord(body) || typeof body.revision !== 'number') throw invalid();
  return body.revision;
}
/** Queues an AI draft; a worker runs it, so the result is read by polling. */
export async function startProposal(businessId: string, port: Port = http): Promise<ProposalStatus> {
  return decodeProposal(await port.request(base(businessId) + '/proposals', 'POST', {}));
}
export async function loadProposal(businessId: string, requestId: string, port: Port = http): Promise<ProposalStatus> {
  return decodeProposal(await port.request(base(businessId) + '/proposals/' + platformId(requestId)));
}
export function decodeProposal(body: unknown): ProposalStatus {
  if (!isRecord(body) || typeof body.id !== 'string' || !['queued', 'running', 'completed', 'failed'].includes(String(body.state))) throw invalid();
  const state = body.state as ProposalStatus['state'];
  const rejected = Array.isArray(body.invalid) ? body.invalid.filter(isRecord).map(row => ({ kind: String(row.kind), index: Number(row.index), errors: Array.isArray(row.errors) ? row.errors.map(String) : [], item: row.item })) : [];
  const proposal = state === 'completed' && isRecord(body.items) ? { items: body.items as Partial<ModelContent>, note: String(body.note ?? ''), invalid: rejected } : undefined;
  if (state === 'completed' && !proposal) throw invalid();
  return { id: platformId(body.id), state, error_code: typeof body.error_code === 'string' ? body.error_code : null, ...(proposal ? { proposal } : {}) };
}
export const proposalFailure = (code: string | null) => code === 'interrupted' ? 'AI 起草被中断，请重试' : 'AI 起草失败' + (code ? '（' + code + '）' : '') + '，请稍后重试';
export async function freezeModel(businessId: string, revision: number, port: Port = http): Promise<void> {
  await port.request(base(businessId) + '/versions', 'POST', { expected_revision: revision });
}
export async function loadVersions(businessId: string, port: Port = http): Promise<ModelVersion[]> {
  const body = await port.request(base(businessId) + '/versions');
  if (!Array.isArray(body)) throw invalid();
  return body.map(row => {
    if (!isRecord(row) || typeof row.id !== 'string' || typeof row.number !== 'number') throw invalid();
    return { id: platformId(row.id), number: row.number, content_hash: String(row.content_hash), created_at: String(row.created_at), published: row.published === true, latest_run: (row.latest_run ?? null) as EvaluationRun | null, evidence_valid: row.evidence_valid === true, coverage_issues: Array.isArray(row.coverage_issues) ? row.coverage_issues.map(String) : [], content: decodeContent(row.content) };
  });
}
export async function startEvaluation(businessId: string, versionId: string, port: Port = http): Promise<EvaluationRun> {
  return await port.request(base(businessId) + '/versions/' + platformId(versionId) + '/evaluations', 'POST', {}) as EvaluationRun;
}
export async function loadEvaluation(businessId: string, runId: string, port: Port = http): Promise<EvaluationRun & { cases: EvaluationCase[] }> {
  const body = await port.request(base(businessId) + '/evaluations/' + platformId(runId));
  if (!isRecord(body) || !Array.isArray(body.cases)) throw invalid();
  return body as unknown as EvaluationRun & { cases: EvaluationCase[] };
}
export async function publishVersion(businessId: string, versionId: string, port: Port = http): Promise<void> {
  await port.request(base(businessId) + '/versions/' + platformId(versionId) + '/publish', 'POST', {});
}
