import { describe, expect, it } from 'vitest';
import type { FieldOption, QaContent } from './data-qa';
import {
  aggregationChoices, assistText, buildRequest, canNextPage, captionText, cellText, chartOf, decodeAssist, decodeExploreResult, droppedBetween, emptyForm, filterProblem, formFromSelection, formProblem,
  latestAssist, measureOptions, mergeMetric, metricNote, reachable, requestAssist, runExplore, sentRequest, suggestMetric, timeOptions,
} from './data-qa-explore';

const id = 'a8900000-0000-4000-8000-000000000001';
const field = (alias: string, name: string, type: string): FieldOption => ({ reference: alias + '.' + name, label: alias + ' · ' + name, type: type as FieldOption['type'], alias, field: { source_name: name, label: name, type } as FieldOption['field'] });
const options = [field('o', 'amount', 'decimal'), field('o', 'region', 'text'), field('o', 'id', 'integer'), field('o', 'created_at', 'datetime'), field('g', 'manager', 'text')];
const content = { datasets: [{ alias: 'o', dataset_id: id, revision: 1 }, { alias: 'g', dataset_id: id, revision: 1 }], relations: [{ from_alias: 'o', from_fields: ['region'], to_alias: 'g' }], metrics: [{ name: 'total', label: '合计', kind: 'sum', dataset: 'o', field: 'o.amount' }], synonyms: [], examples: [], row_rules: [] } as unknown as QaContent;
const result = (extra: Record<string, unknown>) => decodeExploreResult({ kind: 'aggregate', columns: [{ key: 'd0', label: '区域', kind: 'dimension', unit: null }, { key: 'value', label: '金额（求和）', kind: 'measure', unit: '元' }], rows: [['north', '975.00'], ['south', 937.5]], row_count: 2, caption: { data_as_of_text: '2026年12月4日 10:00', preview: false, model_version_id: id }, row_rules_applied: false, ...extra });

describe('explore field options', () => {
  it('offers only reachable fields, and measures that fit the aggregation', () => {
    expect(reachable(content, {}, '')).toEqual([]);
    expect(reachable(content, {}, 'g')).toEqual([]); // regions has no outgoing relation: nothing of `o` is offered (one-to-many)
    expect(measureOptions(options, 'o', 'sum').map(o => o.reference)).toEqual(['o.amount', 'o.id']);
    expect(measureOptions(options, 'o', 'count').map(o => o.reference)).toEqual(['o.amount', 'o.region', 'o.id', 'o.created_at']);
    expect(measureOptions(options, 'o', 'max').map(o => o.reference)).toEqual(['o.amount', 'o.id', 'o.created_at']);
    expect(aggregationChoices('decimal')).toEqual(['count', 'count_distinct', 'sum', 'avg', 'max', 'min']);
    expect(aggregationChoices('text')).toEqual(['count', 'count_distinct']);
    expect(aggregationChoices('datetime')).toEqual(['count', 'count_distinct', 'max', 'min']);
    expect(timeOptions(options).map(o => o.reference)).toEqual(['o.created_at']);
  });
});

describe('explore request', () => {
  it('builds each kind and types the filter values', () => {
    const form = { ...emptyForm('o'), measure: 'o.amount', aggregation: 'sum' as const, groupBy: ['o.region', 'o.created_at'], grains: { 'o.created_at': 'month' }, filters: [{ field: 'o.id', op: 'between' as const, value: '10，20' }, { field: 'o.region', op: 'in' as const, value: 'north, south' }, { field: 'o.amount', op: 'gt' as const, value: '3.5' }], timeField: 'o.created_at', start: '2026-11-01T00:00', end: '2026-11-30T23:59' };
    expect(buildRequest(form, options)).toEqual({
      kind: 'aggregate', dataset: 'o', measure: 'o.amount', aggregation: 'sum', group_by: ['o.region', 'o.created_at__month'],
      filters: [{ field: 'o.id', op: 'between', value: [10, 20] }, { field: 'o.region', op: 'in', value: ['north', 'south'] }, { field: 'o.amount', op: 'gt', value: 3.5 }],
      time_field: 'o.created_at', start: '2026-11-01T00:00', end: '2026-11-30T23:59',
    });
    expect(buildRequest({ ...emptyForm('o'), aggregation: 'sum' }, options)).toMatchObject({ aggregation: 'count', group_by: [] }); // no measure counts rows
    expect(buildRequest({ ...emptyForm('o'), kind: 'distribution', field: 'o.amount', topN: 5, buckets: 4 }, options)).toEqual({ kind: 'distribution', dataset: 'o', field: 'o.amount', top_n: 5, buckets: 4 });
    expect(buildRequest({ ...emptyForm('o'), kind: 'detail', fields: ['o.id'], sort: [{ field: 'o.id', direction: 'desc' }], page: 2, pageSize: 20 }, options)).toEqual({ kind: 'detail', dataset: 'o', fields: ['o.id'], page: 2, page_size: 20, sort: [{ field: 'o.id', direction: 'desc' }] });
    expect(buildRequest({ ...emptyForm('o'), kind: 'pivot', groupBy: ['o.region', 'g.manager'] }, options)).toMatchObject({ kind: 'pivot', group_by: ['o.region', 'g.manager'] });
    expect(sentRequest(emptyForm('o'), options, true)).toMatchObject({ draft: true });
    expect(buildRequest({ ...emptyForm('o'), start: '2026-01-01' }, options)).not.toHaveProperty('start'); // a range needs its time field
  });
  it('explains what is missing before anything is sent', () => {
    expect(formProblem(emptyForm(''))).toBe('请先选择数据集');
    expect(formProblem({ ...emptyForm('o'), aggregation: 'sum' })).toBe('请选择度量字段');
    expect(formProblem({ ...emptyForm('o'), kind: 'pivot', groupBy: ['o.region'] })).toBe('透视需要恰好两个维度：行和列');
    expect(formProblem({ ...emptyForm('o'), kind: 'distribution' })).toBe('请选择要看分布的字段');
    expect(formProblem({ ...emptyForm('o'), kind: 'detail' })).toBe('请至少选择一个明细字段');
    expect(formProblem({ ...emptyForm('o'), start: '2026-01-01' })).toBe('设置时间范围前请先选择时间字段');
    expect(formProblem({ ...emptyForm('o'), filters: [{ field: 'o.id', op: 'between', value: '1' }] })).toBe('区间需要两个值，用逗号分隔：起，止');
    expect(filterProblem({ field: '', op: 'eq', value: 'x' })).toBe('请选择过滤字段');
    expect(filterProblem({ field: 'o.id', op: 'eq', value: ' ' })).toBe('请填写过滤值');
    expect(formProblem({ ...emptyForm('o'), measure: 'o.amount', aggregation: 'avg' })).toBeUndefined();
  });
});

describe('explore results', () => {
  it('decodes results and refuses malformed bodies', () => {
    expect(result({}).rowCount).toBe(2);
    expect(() => decodeExploreResult({ kind: 'sql', columns: [], rows: [] })).toThrow();
    expect(() => decodeExploreResult({ kind: 'detail', columns: 'x', rows: [] })).toThrow();
    const detail = decodeExploreResult({ kind: 'detail', columns: [], rows: [], has_more: true, page: 3 });
    expect(detail).toMatchObject({ hasMore: true, page: 3 });
    expect(canNextPage(detail)).toBe(true);
    expect(canNextPage({ ...detail, page: 10 })).toBe(false); // ten pages at most
    expect(canNextPage({ ...result({}), hasMore: true })).toBe(false);
  });
  it('words cells and the caption in Chinese, never "null"', () => {
    const [dimension, measure] = result({}).columns;
    expect(cellText(null, dimension)).toBe('无数据');
    expect(cellText(undefined, measure)).toBe('无数据');
    expect(cellText('975.00', measure)).toBe('975 元');
    expect(cellText(937.5, measure)).toBe('937.50 元');
    expect(cellText(3, { kind: 'measure', unit: null })).toBe('3');
    expect(cellText(0.256, { kind: 'measure', unit: 'ratio' })).toBe('25.6%');
    expect(cellText('north', dimension)).toBe('north');
    expect(captionText(result({}), '订单问数', '已发布版本 2')).toBe('订单问数 · 已发布版本 2 · 共 2 行 · 数据截至 2026年12月4日 10:00');
    const live = result({ caption: { data_as_of_text: null, live: true, cached: true, preview: true }, row_rules_applied: true });
    expect(captionText(live, '订单问数', '已发布版本 2')).toBe('订单问数 · 当前草稿 · 共 2 行 · 实时取数 · 来自结果缓存 · 已按你的数据权限过滤');
  });
  it('draws charts from result rows only', () => {
    const bar = chartOf(result({}), 'bar');
    expect(bar?.data).toEqual({ categories: ['north', 'south'], series: [{ name: '金额（求和）', values: [975, 937.5] }] });
    expect(chartOf(result({ kind: 'detail' }), 'bar')).toBeUndefined();
    expect(chartOf(result({ rows: [] }), 'bar')).toBeUndefined();
    const two = chartOf(result({ columns: [{ key: 'd0', label: '区域', kind: 'dimension' }, { key: 'd1', label: '月', kind: 'dimension' }, { key: 'value', label: '值', kind: 'measure' }], rows: [['n', 'm1', 1], ['n', 'm2', 2], ['s', 'm1', 3]] }), 'line');
    expect(two?.data.categories).toEqual(['n', 's']);
    expect(two?.data.series).toEqual([{ name: 'm1', values: [1, 3] }, { name: 'm2', values: [2, null] }]);
    const pivot = chartOf(decodeExploreResult({ kind: 'pivot', columns: [{ key: 'row', label: '区域', kind: 'dimension' }, { key: 'c0', label: '11月', kind: 'measure' }, { key: 'c1', label: '', kind: 'measure' }], rows: [['north', 1, null]], row_count: 1 }), 'bar');
    expect(pivot?.data.series).toEqual([{ name: '11月', values: [1] }, { name: '无数据', values: [null] }]);
    const share = chartOf(decodeExploreResult({ kind: 'distribution', columns: [{ key: 'value', label: '区域', kind: 'dimension' }, { key: 'n', label: '行数', kind: 'measure' }, { key: 'share', label: '占比', kind: 'measure' }], rows: [[null, 3, 0.5]], row_count: 1 }), 'pie');
    expect(share?.data).toEqual({ categories: ['无数据'], series: [{ name: '行数', values: [3] }] });
  });
});

describe('沉淀为指标 and AI assist', () => {
  it('merges the suggested metric into the draft and notes the dropped between filters', () => {
    const merged = mergeMetric(content, { name: 'avg_amount', label: '金额平均', kind: 'avg', dataset: 'o', field: 'o.amount', filters: [] });
    expect(merged.metrics.map(m => m.name)).toEqual(['total', 'avg_amount']);
    expect(content.metrics).toHaveLength(1);
    expect(() => mergeMetric(content, { name: 'total', label: 'x', kind: 'count', dataset: 'o' })).toThrow('指标名 total 已存在');
    const form = { ...emptyForm('o'), filters: [{ field: 'o.id', op: 'between' as const, value: '1，2' }, { field: 'o.region', op: 'eq' as const, value: 'x' }] };
    expect(droppedBetween(form)).toBe(1);
    expect(metricNote(form)).toContain('沉淀时会被去掉（共 1 个）');
    expect(metricNote(emptyForm('o'))).toBe('');
  });
  it('fills the form from a validated selection and words the request status', () => {
    const form = formFromSelection({ kind: 'pivot', dataset: 'o', measure: 'o.amount', aggregation: 'sum', group_by: ['o.region', 'o.created_at__month'], filters: [{ field: 'o.id', op: 'between', value: [1, 9] }], time_field: 'o.created_at', start: '2026-11-01T00:00:00+08:00', sort: [{ field: 'o.id', direction: 'desc' }], fields: ['o.id'], field: 'o.created_at__year', top_n: 5 });
    expect(form).toMatchObject({ kind: 'pivot', dataset: 'o', groupBy: ['o.region', 'o.created_at'], field: 'o.created_at', topN: 5, start: '2026-11-01T00:00' });
    expect(form.grains['o.created_at']).toBe('year'); // the later distribution grain wins for the same field
    expect(form.filters).toEqual([{ field: 'o.id', op: 'between', value: '1，9' }]);
    expect(formFromSelection({ kind: 'weird' }).kind).toBe('aggregate');
    expect(decodeAssist(null)).toBeUndefined();
    expect(() => decodeAssist({ state: 'odd' })).toThrow();
    const done = decodeAssist({ id, state: 'completed', question: '各区域', draft: true, result: { selection: { kind: 'aggregate' } } });
    expect(done).toMatchObject({ state: 'completed', selection: { kind: 'aggregate' }, draft: true });
    expect(assistText(done)).toContain('请核对后再执行');
    expect(assistText(undefined)).toBe('');
    expect(assistText(decodeAssist({ id, state: 'queued', question: 'q' }))).toBe('已提交，等待处理…');
    expect(assistText(decodeAssist({ id, state: 'running', question: 'q' }))).toContain('正在');
    expect(assistText(decodeAssist({ id, state: 'failed', question: 'q', error_code: 'not_translatable', validation_errors: ['无法回答'] }))).toBe('这句话没法用探索回答：无法回答');
    expect(assistText(decodeAssist({ id, state: 'failed', question: 'q', error_code: 'proposal_invalid', validation_errors: ['字段不存在', '另一个'] }))).toBe('翻译没有通过检查：字段不存在；另一个');
  });
  it('talks to the explore routes', async () => {
    const calls: [string, string | undefined, unknown][] = [];
    const port = { request: async (path: string, method?: string, body?: unknown) => { calls.push([path, method, body]); if (path.endsWith('/explore/metric')) return { name: 'n1', label: 'L' }; if (path.endsWith('assist/latest')) return null; if (path.endsWith('/explore/assist')) return { id, state: 'queued', question: 'q', draft: true }; return { kind: 'detail', columns: [], rows: [] }; } };
    expect((await runExplore(id, { kind: 'detail', draft: false }, port)).kind).toBe('detail');
    expect((await suggestMetric(id, { kind: 'aggregate' }, port)).name).toBe('n1');
    expect((await requestAssist(id, '问题', true, port))?.state).toBe('queued');
    expect(await latestAssist(id, port)).toBeUndefined();
    expect(calls.map(c => [c[0].replace('/data-qa/models/' + id, ''), c[1] ?? 'GET'])).toEqual([['/explore', 'POST'], ['/explore/metric', 'POST'], ['/explore/assist', 'POST'], ['/explore/assist/latest', 'GET']]);
    expect(calls[2][2]).toEqual({ question: '问题', draft: true });
    await expect(suggestMetric(id, {}, { request: async () => ({}) })).rejects.toThrow();
  });
});
