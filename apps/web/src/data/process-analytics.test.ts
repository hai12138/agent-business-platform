import { describe, expect, it, vi } from 'vitest';
import { chartData, columnGrain, displayCell, formatTimeValue, decodeChartSpec, decodeResult, loadCatalog, loadResult, projectionLabel, type AnalyticsResult } from './process-analytics';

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

describe('time labels by grain', () => {
  const at = '2026-11-01T00:00:00+08:00';
  it('formats every grain in Chinese from the written platform-zone date', () => {
    expect(formatTimeValue(at, 'day')).toBe('2026年11月1日');
    expect(formatTimeValue(at, 'month')).toBe('2026年11月');
    expect(formatTimeValue(at, 'quarter')).toBe('2026年第4季度');
    expect(formatTimeValue('2026-03-31T00:00:00+08:00', 'quarter')).toBe('2026年第1季度');
    expect(formatTimeValue(at, 'year')).toBe('2026年');
    expect(formatTimeValue('2026-11-02T00:00:00+08:00', 'week')).toBe('2026年第45周');
  });

  it('uses ISO weeks across year boundaries and ignores the browser zone', () => {
    expect(formatTimeValue('2026-01-01T00:00:00+08:00', 'week')).toBe('2026年第1周');
    expect(formatTimeValue('2027-01-01T00:00:00+08:00', 'week')).toBe('2026年第53周');
    expect(formatTimeValue('2024-12-30T00:00:00+08:00', 'week')).toBe('2025年第1周');
    expect(formatTimeValue('2026-12-01T00:00:00+08:00', 'day')).toBe('2026年12月1日');
  });

  it('falls back to the date part, the raw text or a dash', () => {
    expect(formatTimeValue(at, undefined)).toBe('2026-11-01');
    expect(formatTimeValue('not a date', 'month')).toBe('not a date');
    expect(formatTimeValue(null, 'month')).toBe('—');
  });

  it('finds the grain from the column key and applies it to cells and chart axes', () => {
    expect(columnGrain('metric_time__month')).toBe('month');
    expect(columnGrain('instance__completed_at__quarter')).toBe('quarter');
    expect(columnGrain('instance_count')).toBeUndefined();
    expect(displayCell('metric_time__month', at)).toBe('2026年11月');
    expect(displayCell('n', 3.456)).toBe('3.46');
    const timed = decodeResult({ result_id: id, columns: [{ key: 'metric_time__month', label: '时间' }, { key: 'instance_count', label: '流程数量' }], rows: [[at, 170], ['2026-12-01T00:00:00+08:00', 1]], caption });
    expect(chartData(timed, { result_id: id, type: 'bar', x: 'metric_time__month', y: ['instance_count'] })?.categories).toEqual(['2026年11月', '2026年12月']);
  });
});
