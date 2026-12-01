import { describe, expect, it, vi } from 'vitest';
import { chartData, decodeChartSpec, decodeResult, loadCatalog, loadResult, projectionLabel, type AnalyticsResult } from './process-analytics';

const id = 'a9000000-0000-4000-8000-000000000001';
const caption = { metrics: ['流程数量'], dimensions: ['发起人部门'], time_range: null, time_basis: '发起时间', grain: null, filters: [], data_as_of: '2026-12-01T08:00:00Z' };
const result: AnalyticsResult = decodeResult({
  result_id: id,
  columns: [{ key: 'dept', label: '部门' }, { key: 'kind', label: '类别' }, { key: 'n', label: '数量' }],
  rows: [['销售', 'A', 3], ['销售', 'B', 1], ['技术', 'A', 2], ['技术', null, 'x']],
  caption,
});

describe('process analytics client', () => {
  it('decodes a result and refuses a malformed one', () => {
    expect(result.columns.map(column => column.label)).toEqual(['部门', '类别', '数量']);
    expect(() => decodeResult({ result_id: id, columns: [{ key: 'a', label: 'A' }], rows: [[1, 2]], caption })).toThrow('流程数据响应');
    expect(() => decodeResult({ result_id: 'nope', columns: [], rows: [], caption })).toThrow();
    expect(() => decodeResult(null)).toThrow();
  });

  it('reads the result and the catalog through the analytics routes', async () => {
    const request = vi.fn().mockResolvedValueOnce({ result_id: id, columns: [], rows: [], caption })
      .mockResolvedValueOnce({ ready: true, metrics: [{ name: 'instance_count', label: '流程数量', description: 'd', node: false }], data_as_of: null, projection_status: 'ok' });
    await loadResult(id, { request });
    expect(request).toHaveBeenLastCalledWith('/analytics/results/' + id);
    const catalog = await loadCatalog(id, { request });
    expect(request).toHaveBeenLastCalledWith('/analytics/process/' + id + '/catalog');
    expect(catalog.metrics[0].label).toBe('流程数量');
    expect(projectionLabel('ok')).toBe('正常');
    expect(projectionLabel('pending')).toBe('尚未同步');
  });

  it('accepts only a well formed chart spec', () => {
    expect(decodeChartSpec({ result_id: id, type: 'bar', x: 'dept', y: ['n'] })).toEqual({ result_id: id, type: 'bar', x: 'dept', y: ['n'] });
    expect(decodeChartSpec({ result_id: id, type: 'radar', x: 'dept', y: ['n'] })).toBeUndefined();
    expect(decodeChartSpec({ result_id: id, type: 'pie', x: 'dept', y: [] })).toBeUndefined();
    expect(decodeChartSpec({ rows: 1 })).toBeUndefined();
  });

  it('builds chart series from result columns only', () => {
    expect(chartData(result, { result_id: id, type: 'bar', x: 'dept', y: ['n'] })).toEqual({
      categories: ['销售', '销售', '技术', '技术'], series: [{ name: '数量', values: [3, 1, 2, null] }],
    });
    const grouped = chartData(result, { result_id: id, type: 'line', x: 'dept', y: ['n'], series: 'kind' });
    expect(grouped?.categories).toEqual(['销售', '技术']);
    expect(grouped?.series.map(item => [item.name, item.values])).toEqual([['A', [3, 2]], ['B', [1, null]], ['—', [null, null]]]);
    expect(chartData(result, { result_id: id, type: 'bar', x: 'missing', y: ['n'] })).toBeUndefined();
    expect(chartData(result, { result_id: id, type: 'bar', x: 'dept', y: ['missing'] })).toBeUndefined();
  });
});
