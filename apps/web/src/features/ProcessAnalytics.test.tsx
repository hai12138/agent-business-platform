import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it, vi } from 'vitest';
import type { AnalyticsResult } from '../data/process-analytics';

const state = vi.hoisted(() => ({ read: { loading: false, data: undefined as unknown, error: undefined as string | undefined } }));
vi.mock('./RuntimeInteraction', () => ({ useRuntimeRead: () => ({ ...state.read, reload: vi.fn() }) }));

import { BusinessProcessData, MetricsTable, ProcessChartCard, ProcessMetricsCard, caption } from './ProcessAnalytics';

const result: AnalyticsResult = {
  result_id: 'a9000000-0000-4000-8000-000000000001',
  columns: [{ key: 'dept', label: '发起人部门' }, { key: 'n', label: '流程数量' }],
  rows: [['销售部', 3.456], [null, 1]],
  caption: { metrics: ['流程数量'], dimensions: ['发起人部门'], time_range: ['2026-11-01', '2026-11-30'], time_basis: '发起时间', grain: null, filters: ['status eq 处理中'], data_as_of: '2026-12-01T08:00:00Z' },
};

it('renders the table with the 口径 line', () => {
  const html = renderToStaticMarkup(<MetricsTable result={result} />);
  expect(html).toContain('发起人部门');
  expect(html).toContain('销售部');
  expect(html).toContain('3.46');
  expect(html).toContain('—');
  expect(html).toContain('口径：');
  expect(caption(result.caption)).toBe('指标：流程数量 · 分组：发起人部门 · 时间范围：2026年11月1日 至 2026年11月30日（按发起时间） · 条件：status eq 处理中 · 数据截至：2026年12月1日 08:00');
  expect(renderToStaticMarkup(<MetricsTable result={{ ...result, rows: [] }} />)).toContain('没有符合条件的数据');
});

it('renders time columns as Chinese labels by grain', () => {
  const timed: AnalyticsResult = { ...result, columns: [{ key: 'metric_time__quarter', label: '时间' }, { key: 'n', label: '流程数量' }], rows: [['2026-10-01T00:00:00+08:00', 5]] };
  const html = renderToStaticMarkup(<MetricsTable result={timed} />);
  expect(html).toContain('2026年第4季度');
  expect(html).not.toContain('T00:00:00');
});

it('prefers the backend caption text for the data time', () => {
  expect(caption({ ...result.caption, data_as_of_text: '2026年12月2日 09:44', time_range: null, filters: [] })).toContain('数据截至：2026年12月2日 09:44');
  expect(caption({ ...result.caption, data_as_of: null, data_as_of_text: null, time_range: null, filters: [] })).toContain('尚无同步记录');
});

it('shows the stored query result, an unavailable notice, or nothing to draw', () => {
  state.read = { loading: false, data: result, error: undefined };
  expect(renderToStaticMarkup(<ProcessMetricsCard resultId={result.result_id} />)).toContain('销售部');
  state.read = { loading: false, data: undefined, error: '过期' };
  expect(renderToStaticMarkup(<ProcessMetricsCard resultId={result.result_id} />)).toContain('已过期或不可读取');
  expect(renderToStaticMarkup(<ProcessMetricsCard resultId={undefined} />)).toContain('查询结果不可用');
});

it('renders the chart container from a valid spec and refuses an invalid one', () => {
  state.read = { loading: false, data: result, error: undefined };
  const spec = { result_id: result.result_id, type: 'bar', x: 'dept', y: ['n'] };
  const html = renderToStaticMarkup(<ProcessChartCard spec={spec} />);
  expect(html).toContain('流程数据图表');
  expect(html).toContain('口径：');
  expect(renderToStaticMarkup(<ProcessChartCard spec={{ type: 'bar' }} />)).toContain('图表配置无效');
});

it('shows the data dictionary, projection status and standard metrics on the 数据 tab', () => {
  state.read = { loading: false, error: undefined, data: { ready: true, metrics: [{ name: 'instance_count', label: '流程数量', description: '按发起时间统计', node: false }], data_as_of: '2026-12-01T08:00:00Z', projection_status: 'ok' } };
  const fields = [
    { id: 'f1', name: '姓名', code: 'name', type: 'text', required: true, sensitive: false, nodes: [], validation: '' },
    { id: 'f2', name: '薪资', code: 'pay', type: 'decimal', required: false, sensitive: true, nodes: ['offer'], validation: '' },
  ];
  const html = renderToStaticMarkup(<BusinessProcessData businessId="a9000000-0000-4000-8000-000000000001" fields={fields} live />);
  expect(html).toContain('数据截至：2026年12月1日 08:00');
  expect(html).toContain('同步状态：正常');
  expect(html).toContain('数据字典');
  expect(html).toContain('发起时填写');
  expect(html).toContain('敏感');
  expect(html).toContain('offer');
  expect(html).toContain('流程数量');
  expect(renderToStaticMarkup(<BusinessProcessData businessId="x" fields={[]} live={false} />)).toContain('仅真实业务提供流程数据分析');
});
