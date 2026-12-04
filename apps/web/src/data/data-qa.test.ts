import { describe, expect, it } from 'vitest';
import {
  accuracyText, cacheLabel, cacheSeconds, withCacheSeconds, assemblableModels, dataQaToolError, isDataQaTool, toggleAssembled, publishGateState, caseLabel, decodeDraft, decodeEvaluation, describeItem, draftFailure, draftKeys, gateBlockers, mergeDraftItems, selectionText, type DraftItems,
  aliasFor, candidateMetricsOf, captionText, decodeContent, decodePublication, decodeVersions, publishCandidates, publishVersion, decodeModel, decodeResult, dimensionReference, emptyContent, exampleGate, formatCell, metricNameFor, parseValues, qaStatus, queryDimensions,
  reachableAliases, reachableFields, readinessText, relationCodeText, removeDataset, ruleFields, runQuery, toInstant, validAlias, type QaContent, type QaMetric,
} from './data-qa';
import type { DatasetDefinition, DatasetField } from './datasets';

const field = (name: string, type: DatasetField['type'], extra: Partial<DatasetField> = {}): DatasetField => ({ source_name: name, label: name + '名', type, unit: null, enum_values: [], classification: 'Public', row_permission: false, role: 'none', ...extra });
const def = (fields: DatasetField[], key: string[]): DatasetDefinition => ({ fetch_mode: 'synced', time_semantics: 'event', primary_key: key, time_field: null, grain: null, fields });
const definitions = {
  r: def([field('reading_id', 'integer'), field('equipment_id', 'text', { role: 'dimension' }), field('read_at', 'datetime'), field('temperature', 'decimal', { unit: '℃' })], ['reading_id']),
  e: def([field('equipment_id', 'text'), field('category', 'text', { role: 'dimension' }), field('location', 'text', { role: 'dimension', row_permission: true }), field('purchase_date', 'date')], ['equipment_id']),
  d: def([field('department', 'text'), field('manager', 'text', { role: 'dimension' })], ['department']),
};
const metric = (extra: Partial<QaMetric>): QaMetric => ({ name: 'm1', label: '指标', kind: 'count', dataset: 'r', field: null, numerator: null, denominator: null, filters: [], time_field: null, description: '', ...extra });
const content: QaContent = {
  ...emptyContent(),
  datasets: [{ alias: 'r', dataset_id: 'a', revision: 1 }, { alias: 'e', dataset_id: 'b', revision: 2 }, { alias: 'd', dataset_id: 'c', revision: 1 }],
  relations: [{ from_alias: 'r', from_fields: ['equipment_id'], to_alias: 'e' }],
  metrics: [metric({ name: 'avg_t', label: '平均温度', kind: 'avg', field: 'r.temperature' }), metric({ name: 'equip_n', label: '设备数', dataset: 'e' })],
};

describe('aliases and names', () => {
  it('generates valid unique aliases, ASCII words only', () => {
    expect(aliasFor('设备温度采集', [])).toBe('ds');
    expect(aliasFor('设备温度采集', ['ds'])).toBe('ds_2');
    expect(aliasFor('Sales Orders 2026', [])).toBe('sales_orders_2026');
    expect(aliasFor('2026 orders', [])).toBe('d2026_orders');
    for (const name of ['', '销售', 'A--B', 'x'.repeat(60), '1']) expect(validAlias(aliasFor(name, []))).toBe(true);
    expect(validAlias('r')).toBe(true);
    for (const bad of ['', 'R', 'a__b', 'a_', '_a', '1a', 'a'.repeat(31), 'a-b']) expect(validAlias(bad)).toBe(false);
  });
  it('generates metric names of at least two characters, unique', () => {
    expect(metricNameFor('x', [])).toBe('x_m');
    expect(metricNameFor('订单数', [])).toBe('ds');
    expect(metricNameFor('Total', ['total'])).toBe('total_2');
  });
});

describe('reachable fields and dimensions', () => {
  it('follows relations from the metric dataset only', () => {
    expect(reachableAliases(content, 'r')).toEqual(['r', 'e']);
    expect(reachableAliases(content, 'e')).toEqual(['e']);
    const refs = reachableFields(content, definitions, 'r').map(o => o.reference);
    expect(refs).toContain('e.category');
    expect(refs).not.toContain('d.manager');
    expect(reachableFields(content, definitions, 'e').map(o => o.reference)).not.toContain('r.temperature');
  });
  it('offers dimensions common to all selected metrics, with grains for time fields', () => {
    const forTemp = queryDimensions(content, definitions, ['avg_t']);
    expect(forTemp.map(d => d.reference)).toEqual(expect.arrayContaining(['r.equipment_id', 'r.read_at', 'e.category', 'e.location', 'e.purchase_date']));
    expect(forTemp.find(d => d.reference === 'r.read_at')).toMatchObject({ kind: 'time', grains: ['day', 'week', 'month', 'quarter', 'year'] });
    expect(forTemp.find(d => d.reference === 'e.category')?.kind).toBe('category');
    const both = queryDimensions(content, definitions, ['avg_t', 'equip_n']).map(d => d.reference);
    expect(both).toEqual(expect.arrayContaining(['e.category', 'e.location']));
    expect(both).not.toContain('r.read_at');
    expect(queryDimensions(content, definitions, [])).toEqual([]);
    expect(dimensionReference(forTemp.find(d => d.reference === 'r.read_at')!, 'month')).toBe('r.read_at__month');
    expect(dimensionReference(forTemp.find(d => d.reference === 'e.category')!, 'month')).toBe('e.category');
  });
});

describe('row rules', () => {
  it('offers only row-permission fields and types the values', () => {
    expect(ruleFields(content, definitions).map(f => f.reference)).toEqual(['e.location']);
    expect(parseValues('华东, 华北，华东\n西南', 'text')).toEqual(['华东', '华北', '西南']);
    expect(parseValues('1, 2, x, 3.5', 'integer')).toEqual([1, 2]);
    expect(parseValues('1.5, 2, y', 'decimal')).toEqual([1.5, 2]);
    expect(parseValues('', 'text')).toEqual([]);
  });
});

describe('model editing helpers', () => {
  it('removing a dataset removes what depends on it', () => {
    const next = removeDataset({ ...content, row_rules: [{ subject: { kind: 'person', id: 'p', include_descendants: true }, field: 'e.location', values: ['a'] }] }, 'e');
    expect(next.datasets.map(d => d.alias)).toEqual(['r', 'd']);
    expect(next.relations).toEqual([]);
    expect(next.metrics.map(m => m.name)).toEqual(['avg_t']);
    expect(next.row_rules).toEqual([]);
  });
  it('imports AI candidate metrics as valid, unique metrics of the dataset', () => {
    const made = candidateMetricsOf([
      { name: 'Total Amount', kind: 'sum', field: 'amount', description: '合计' }, { name: '行数', kind: 'count' }, { name: 'ratio one', kind: 'ratio' }, { name: 'Avg', kind: 'avg', field: 'x' },
    ], 'o', ['total_amount']);
    expect(made.map(m => [m.name, m.kind, m.field, m.dataset])).toEqual([['total_amount_2', 'sum', 'o.amount', 'o'], ['ds', 'count', null, 'o'], ['avg', 'avg', 'o.x', 'o']]);
    expect(made[0].label).toBe('Total Amount');
  });
  it('shows example counts against the future gate', () => {
    const gate = exampleGate({ ...content, examples: [{ question: '平均温度是多少', negative: false }, { question: '明天天气', negative: true }] });
    expect(gate.total).toEqual({ have: 2, need: 10 });
    expect(gate.negative).toEqual({ have: 1, need: 1 });
    expect(gate.uncovered).toEqual(['设备数']);
  });
});

describe('decoders and formatting', () => {
  it('decodes a model from the business shape', () => {
    const model = decodeModel({ id: 'a8900000-0000-4000-8000-000000000003', revision: 3, updated_at: 'u', blueprint: { metadata: { name: '设备问数', purpose: 'p' }, kind: 'data_qa', data_qa: { datasets: [{ alias: 'r', dataset_id: 'a', revision: 1 }], metrics: [{ name: 'm', label: 'M', kind: 'count', dataset: 'r' }] } } });
    expect(model).toMatchObject({ revision: 3, name: '设备问数' });
    expect(model.content.metrics[0]).toMatchObject({ field: null, filters: [], time_field: null });
    expect(() => decodeModel({ id: 'x' })).toThrow();
    expect(decodeContent(null)).toEqual(emptyContent());
  });
  it('decodes results with column labels and formats cells', () => {
    const result = decodeResult({ columns: [{ key: 'qa__e_category', label: '类别', kind: 'dimension', unit: null }, { key: 'avg_t', label: '平均温度', kind: 'metric', unit: '℃' }], rows: [['冷库', '-18.2500'], ['服务器', 24.5], ['空调', null]], masked_columns: ['qa__e_category'], row_count: 3, caption: { data_as_of_text: '2026年12月3日 10:00', preview: true } });
    expect(result.columns.map(c => c.label)).toEqual(['类别', '平均温度']);
    expect(formatCell('冷库', result.columns[0], false)).toBe('冷库');
    expect(formatCell('冷库', result.columns[0], true)).toBe('已屏蔽');
    expect(formatCell('-18.2500', result.columns[1], false)).toBe('-18.25 ℃');
    expect(formatCell(24.5, result.columns[1], false)).toBe('24.50 ℃');
    expect(formatCell(3, { unit: null, kind: 'metric' }, false)).toBe('3');
    expect(formatCell(null, result.columns[1], false)).toBe('—');
    expect(captionText(result)).toBe('共 3 行 · 数据截至 2026年12月3日 10:00 · 草稿试查询 · 已屏蔽敏感列：1 个');
    expect(() => decodeResult({})).toThrow();
  });
  it('words status, readiness facts and relation problems in Chinese', () => {
    const versions = [{ id: 'v1', revision: 2, frozen_at: 'x' }];
    expect(qaStatus({ revision: 1 }, [], undefined)).toBe('草稿 修订 1');
    expect(qaStatus({ revision: 2 }, versions, undefined)).toBe('已冻结 修订 2');
    expect(qaStatus({ revision: 3 }, versions, { id: 'p', business_id: null, version_id: 'v1', kind: 'data_qa_capability', published_by: null, published_at: 'x', retired_at: null })).toBe('已发布 版本 2');
    expect(readinessText({ key: 'data_qa/metrics', state: 'Confirmed', detail: '', mandatory: true })).toEqual({ label: '至少有一个指标', met: true, blocking: true });
    expect(readinessText({ key: 'data_qa/accuracy_evidence', state: 'NeedsConfirmation', detail: '', mandatory: false })).toMatchObject({ met: false, blocking: false });
    expect(relationCodeText('target_keys_not_unique')).toBe('目标数据集最近一次同步的键不唯一');
    expect(relationCodeText('weird')).toBe('weird');
  });
});

describe('query request', () => {
  it('converts local datetimes to instants and posts to the right route', async () => {
    expect(toInstant('')).toBeUndefined();
    expect(toInstant('not a date')).toBeUndefined();
    expect(toInstant('2026-12-03T08:00')).toMatch(/^2026-12-0[23]T\d\d:00:00\.000Z$/);
    const calls: [string, unknown][] = [];
    const port = { request: async (path: string, _method?: string, body?: unknown) => { calls.push([path, body]); return { columns: [], rows: [], caption: {} }; } };
    await runQuery('a8900000-0000-4000-8000-000000000003', { metrics: ['m'], group_by: [], filters: [], start: '2026-12-03T08:00' }, false, port);
    await runQuery('a8900000-0000-4000-8000-000000000003', { metrics: ['m'], group_by: [], filters: [] }, true, port);
    expect(calls[0][0]).toBe('/data-qa/models/a8900000-0000-4000-8000-000000000003/draft-query');
    expect((calls[0][1] as { start?: string }).start).toMatch(/Z$/);
    expect(calls[1][0]).toMatch(/\/query$/);
    expect('start' in (calls[1][1] as object)).toBe(false);
  });
});

describe('publishing', () => {
  const published = '7f4851e9-6c5a-4bef-9276-f5d2e6739e4c';
  const raw = [
    { id: published, business_id: 'a8900000-0000-4000-8000-000000000003', revision: 3, frozen_at: '2026-12-03T10:00:00Z', blueprint: {}, readiness: {} },
    { id: 'a8900000-0000-4000-8000-000000000009', revision: 5, frozen_at: '2026-12-04T10:00:00Z' },
    { id: '11111111-2222-4333-8444-555555555555', revision: 4, frozen_at: '2026-12-03T12:00:00Z' },
  ];
  it('decodes versions by their real ids, oldest first, and refuses non-ids', () => {
    expect(decodeVersions(raw).map(v => [v.revision, v.id])).toEqual([[3, published], [4, '11111111-2222-4333-8444-555555555555'], [5, 'a8900000-0000-4000-8000-000000000009']]);
    expect(() => decodeVersions([{ id: 'preview', revision: 1 }])).toThrow();
    expect(() => decodeVersions([{ revision: 1 }])).toThrow();
  });
  it('offers the newest unpublished frozen version first', () => {
    const versions = decodeVersions(raw);
    const publication = decodePublication({ id: 'p', business_id: 'b', version_id: published, kind: 'data_qa_capability', published_by: 'a8900000-0000-4000-8000-000000000001', published_at: '2026-12-03T11:00:00Z', retired_at: null });
    expect(publishCandidates(versions, publication).map(v => v.revision)).toEqual([5, 4]);
    expect(publishCandidates(versions, undefined).map(v => v.revision)).toEqual([5, 4, 3]);
    expect(publishCandidates([], undefined)).toEqual([]);
  });
  it('decodes the publication shape and sends the real version id', async () => {
    const publication = decodePublication({ id: 'p', business_id: 'b', version_id: published, kind: 'data_qa_capability', published_by: 'u', published_at: 'x', retired_at: null });
    expect(publication).toMatchObject({ version_id: published, published_by: 'u', kind: 'data_qa_capability', retired_at: null });
    expect(decodePublication(null)).toBeUndefined();
    expect(decodePublication({ id: 'p' })).toBeUndefined();
    const calls: [string, unknown][] = [];
    const port = { request: async (path: string, _m?: string, body?: unknown) => { calls.push([path, body]); return {}; } };
    await publishVersion('a8900000-0000-4000-8000-000000000003', published, port);
    expect(calls[0]).toEqual(['/data-qa/models/a8900000-0000-4000-8000-000000000003/publish', { version_id: published }]);
    await expect(publishVersion('a8900000-0000-4000-8000-000000000003', undefined, port)).rejects.toThrow('请先选择');
    await expect(publishVersion('a8900000-0000-4000-8000-000000000003', 'preview', port)).rejects.toThrow();
    expect(calls).toHaveLength(1);
    expect(qaStatus({ revision: 3 }, decodeVersions(raw), publication)).toBe('已发布 版本 3');
  });
});

describe('AI draft and accuracy test', () => {
  const items: DraftItems = {
    relations: [{ from_alias: 'r', from_fields: ['equipment_id'], to_alias: 'e' }],
    metrics: [metric({ name: 'max_t', label: '最高温度', kind: 'max', field: 'r.temperature' }), metric({ name: 'avg_t', label: '重复', kind: 'avg', field: 'r.temperature' })],
    synonyms: [{ term: '温度', target_kind: 'metric', target: 'max_t' }],
    examples: [{ question: '各类别设备数', negative: false, expected: { metrics: ['equip_n'], group_by: ['e.category'], filters: [] } }, { question: '天气', negative: true }],
  };
  it('lists keys and merges only accepted, not-yet-present items', () => {
    expect(draftKeys(items)).toEqual(['relations:0', 'metrics:0', 'metrics:1', 'synonyms:0', 'examples:0', 'examples:1']);
    const merged = mergeDraftItems({ ...content, relations: [] }, items, new Set(['relations:0', 'metrics:0', 'metrics:1', 'examples:0']));
    expect(merged.relations).toHaveLength(1);
    expect(merged.metrics.map(m => m.name)).toEqual(['avg_t', 'equip_n', 'max_t']); // avg_t already existed
    expect(merged.synonyms).toEqual([]);
    expect(merged.examples).toHaveLength(1);
    expect(merged.examples[0].expected?.metrics).toEqual(['equip_n']);
    expect(mergeDraftItems(content, items, new Set())).toEqual(content);
    expect(describeItem('metrics', items.metrics[0] as never)).toBe('最高温度（最大 · r）');
    expect(describeItem('examples', items.examples[1] as never)).toBe('天气（反例）');
    expect(describeItem('relations', items.relations[0] as never)).toBe('r.equipment_id → e');
  });
  it('decodes draft requests and evaluation runs', () => {
    const draft = decodeDraft({ id: 'a8900000-0000-4000-8000-000000000001', state: 'completed', error_code: null, result: { items: { relations: [], metrics: [{ name: 'm', label: 'M', kind: 'count', dataset: 'r' }], synonyms: [], examples: [] }, invalid: [{ bucket: 'metrics', index: 1, reasons: ['不存在'] }] } });
    expect(draft?.items?.metrics[0]).toMatchObject({ field: null, filters: [] });
    expect(draft?.invalid[0].reasons).toEqual(['不存在']);
    expect(decodeDraft({ id: 'a8900000-0000-4000-8000-000000000001', state: 'failed', error_code: 'proposal_invalid', validation_errors: [{ bucket: 'metrics', index: 0, reasons: ['x'] }] })?.invalid).toHaveLength(1);
    expect(decodeDraft(null)).toBeUndefined();
    expect(draftFailure('proposal_invalid')).toContain('没有可用');
    expect(draftFailure('weird')).toContain('weird');
    const run = decodeEvaluation({ id: 'x', state: 'completed', selection_accuracy: 0.9, numeric_ok: true, permission_ok: false, permission_detail: ['d'], cases: [{ position: 0, question: 'q', negative: false, selection_ok: true, numeric_ok: false, detail: '', chosen: null }] });
    expect(run).toMatchObject({ permission_ok: false, selection_accuracy: 0.9 });
    expect(accuracyText(run!)).toBe('90%');
    expect(accuracyText({ selection_accuracy: null })).toBe('—');
    expect(decodeEvaluation({ state: 'weird' })).toBeUndefined();
  });
  it('words cases, selections and gate blockers in Chinese', () => {
    expect(caseLabel({ negative: false, selection_ok: true, numeric_ok: true })).toBe('通过');
    expect(caseLabel({ negative: false, selection_ok: true, numeric_ok: false })).toBe('选择一致，数值不一致');
    expect(caseLabel({ negative: false, selection_ok: false, numeric_ok: null })).toBe('未通过');
    expect(caseLabel({ negative: true, selection_ok: true, numeric_ok: null })).toBe('通过（已拒答）');
    expect(caseLabel({ negative: true, selection_ok: false, numeric_ok: null })).toBe('未通过（不应作答）');
    expect(selectionText(null, {})).toBe('拒答');
    expect(selectionText({ metrics: ['avg_t'], group_by: ['e.category'] }, { avg_t: '平均温度', 'e.category': '类别' })).toBe('平均温度 按 类别');
    expect(gateBlockers(undefined)).toEqual(['尚未读取发布门槛']);
    expect(gateBlockers({ passed: false, facts: [{ key: 'accuracy', ok: false, detail: '选择正确率 50%（需 ≥ 90%）' }, { key: 'negative', ok: true, detail: '' }] })).toEqual(['选择正确率：选择正确率 50%（需 ≥ 90%）']);
    expect(gateBlockers({ passed: true, facts: [] })).toEqual([]);
  });
});

describe('publish dialog gate state', () => {
  const passed = { passed: true, facts: [] };
  const failed = { passed: false, facts: [{ key: 'evidence', ok: false, detail: '该版本还没有完成的准确性测试' }] };
  it('enables 发布 only for a selected version whose gate passed', () => {
    expect(publishGateState({ loading: false, error: '', gate: passed }, 'v1')).toEqual({ canPublish: true, message: '' });
    expect(publishGateState({ loading: false, error: '', gate: failed }, 'v1')).toEqual({ canPublish: false, message: '该版本还没有通过发布门槛，请先到“准确性测试”页完成测试：准确性测试：该版本还没有完成的准确性测试' });
  });
  it('words loading, error, unread and empty states in Chinese and never enables 发布', () => {
    expect(publishGateState({ loading: true, error: '', gate: undefined }, 'v1')).toEqual({ canPublish: false, message: '正在读取发布门槛…' });
    expect(publishGateState({ loading: false, error: '服务不可用', gate: undefined }, 'v1')).toEqual({ canPublish: false, message: '读取发布门槛失败：服务不可用' });
    expect(publishGateState({ loading: false, error: '', gate: undefined }, 'v1').canPublish).toBe(false);
    expect(publishGateState({ loading: false, error: '', gate: passed }, '')).toEqual({ canPublish: false, message: '没有可发布的已冻结版本' });
    expect(publishGateState({ loading: true, error: '', gate: passed }, 'v1').canPublish).toBe(false);
  });
});

describe('agent assembly helpers', () => {
  const model = (id: string, name: string, metrics: number) => ({ id, revision: 1, name, purpose: '', updated_at: '', content: { ...emptyContent(), metrics: Array.from({ length: metrics }, (_, i) => metric({ name: 'm' + i })) } });
  const version = (id: string, revision: number) => ({ id, revision, frozen_at: '' });
  const publication = (versionId: string) => ({ id: 'p', business_id: null, version_id: versionId, kind: 'data_qa_capability', published_by: null, published_at: '', retired_at: null });
  it('offers only published models with their current version and metric count, by name', () => {
    const rows = [
      { model: model('b', '设备问数', 3), versions: [version('v1', 2), version('v2', 4)], publication: publication('v2') },
      { model: model('a', '订单问数', 1), versions: [version('v9', 1)], publication: publication('v9') },
      { model: model('c', '草稿模型', 2), versions: [version('v3', 1)], publication: undefined },
      { model: model('d', '孤立发布', 1), versions: [], publication: publication('gone') },
    ];
    expect(assemblableModels(rows)).toEqual([
      { id: 'a', name: '订单问数', versionRevision: 1, metricCount: 1 },
      { id: 'd', name: '孤立发布', versionRevision: null, metricCount: 1 },
      { id: 'b', name: '设备问数', versionRevision: 4, metricCount: 3 },
    ]);
    expect(assemblableModels([])).toEqual([]);
  });
  it('toggles assembled models without duplicates', () => {
    expect(toggleAssembled(['a'], 'b', true)).toEqual(['a', 'b']);
    expect(toggleAssembled(['a', 'b'], 'b', true)).toEqual(['a', 'b']);
    expect(toggleAssembled(['a', 'b'], 'a', false)).toEqual(['b']);
  });
  it('recognises agent 问数 tools and words their errors in Chinese', () => {
    expect(isDataQaTool('query_data_aab41fe3')).toBe(true);
    for (const name of ['query_process_metrics', 'query_data_AAB41FE3', 'query_data_aab41fe', 'show_chart']) expect(isDataQaTool(name)).toBe(false);
    expect(dataQaToolError('dataqa_access_denied：你没有使用这个问数模型的权限')).toBe('你没有使用这个问数模型的权限');
    expect(dataQaToolError('dataqa_invalid_selection：选择了无效的过滤字段 r.read_at__year')).toBe('选择了无效的过滤字段 r.read_at__year');
    expect(dataQaToolError('analytics_call_limit')).toBe('analytics_call_limit');
    expect(dataQaToolError(null)).toBe('问数查询未完成');
  });
});

describe('live datasets and the result cache setting', () => {
  it('keeps the default cache setting absent so existing models do not change', () => {
    expect(cacheSeconds(content)).toBe(60);
    expect('cache_seconds' in withCacheSeconds(content, 60)).toBe(false);
    expect(withCacheSeconds(content, 0).cache_seconds).toBe(0);
    expect(withCacheSeconds(content, 120.9).cache_seconds).toBe(120);
    expect(withCacheSeconds(content, -5).cache_seconds).toBe(0);
    expect(withCacheSeconds(content, 99999).cache_seconds).toBe(3600);
    expect(withCacheSeconds(withCacheSeconds(content, 0), 60).cache_seconds).toBeUndefined();
    expect(withCacheSeconds(content, Number.NaN).cache_seconds).toBeUndefined();
    expect(cacheLabel(0)).toBe('关闭（每次取最新）');
    expect(cacheLabel(30)).toBe('30 秒');
    expect(decodeContent({ cache_seconds: 0 }).cache_seconds).toBe(0);
    expect(decodeContent({}).cache_seconds).toBeUndefined();
  });
  it('marks live and cached results in the caption', () => {
    const result = decodeResult({ columns: [], rows: [], row_count: 0, caption: { data_as_of_text: '2026年12月4日 10:00', preview: false, live: true, cached: true } });
    expect(result.caption).toMatchObject({ live: true, cached: true });
    expect(captionText(result)).toBe('共 0 行 · 数据截至 2026年12月4日 10:00 · 实时取数 · 来自结果缓存');
    expect(captionText(decodeResult({ columns: [], rows: [], caption: {} }))).toBe('共 0 行');
  });
});
