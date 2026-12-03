import { useCallback, useEffect, useRef, useState } from 'react';
import { chartData, displayCell, formatAsOf, formatDay, decodeChartSpec, loadCatalog, loadResult, projectionLabel, type AnalyticsResult, type ChartSpec } from '../data/process-analytics';
import type { BusinessField } from '../data/business-workspace';
import { Alert, Card, Empty, Skeleton, Table } from '../ui/components';
import { useRuntimeRead } from './RuntimeInteraction';

export const caption = (value: AnalyticsResult['caption']) => [
  value.model ? '问数模型：' + value.model : '',
  '指标：' + value.metrics.join('、'),
  value.dimensions.length ? '分组：' + value.dimensions.join('、') : '',
  value.time_range ? '时间范围：' + formatDay(value.time_range[0]) + ' 至 ' + formatDay(value.time_range[1]) + '（按' + value.time_basis + '）' : '',
  value.filters.length ? '条件：' + value.filters.join('；') : '',
  '数据截至：' + (value.data_as_of_text ?? formatAsOf(value.data_as_of) ?? '尚无同步记录'),
].filter(Boolean).join(' · ');

export function MetricsTable({ result }: { result: AnalyticsResult }) {
  const rows: { cells: unknown[]; index: number }[] = result.rows.map((cells, index) => ({ cells, index }));
  return <div>
    {rows.length ? <Table rows={rows} rowKey={row => String(row.index)} columns={result.columns.map((column, position) => ({
      key: column.key, title: column.label, render: (row: { cells: unknown[]; index: number }) => displayCell(column.key, row.cells[position]),
    }))} /> : <Empty title="当前权限范围内没有符合条件的数据" />}
    <p className="muted spaced">口径：{caption(result.caption)}</p>
  </div>;
}

/** The table of one query_process_metrics call; values are read again under the caller's own session. */
export function ProcessMetricsCard({ resultId }: { resultId: unknown }) {
  const id = typeof resultId === 'string' ? resultId : '';
  const read = useCallback(() => loadResult(id), [id]);
  const state = useRuntimeRead(read);
  if (!id) return <Alert tone="amber">查询结果不可用</Alert>;
  if (state.loading) return <Skeleton />;
  if (state.error || !state.data) return <Alert tone="amber">查询结果已过期或不可读取，请重新提问</Alert>;
  return <MetricsTable result={state.data} />;
}

/** A chart of a stored result; the chart module (echarts) is loaded only when one is shown. */
export function ProcessChartCard({ spec: raw }: { spec: unknown }) {
  const spec = decodeChartSpec(raw);
  const specResult = spec?.result_id;
  const read = useCallback(() => (specResult ? loadResult(specResult) : Promise.reject(new Error('chart'))), [specResult]);
  const state = useRuntimeRead(read);
  const element = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);
  const result = state.data;
  useEffect(() => {
    if (!spec || !result || !element.current) return undefined;
    const data = chartData(result, spec);
    if (!data) { setFailed(true); return undefined; }
    let dispose: (() => void) | undefined, live = true;
    void import('./process-chart').then(module => { if (live && element.current) dispose = module.drawChart(element.current, spec, data); }, () => setFailed(true));
    return () => { live = false; dispose?.(); };
  }, [spec, result]);
  if (!spec) return <Alert tone="amber">图表配置无效</Alert>;
  if (state.loading) return <Skeleton />;
  if (state.error || !result || failed) return <Alert tone="amber">图表数据已过期或不可绘制，请重新提问</Alert>;
  return <div><div ref={element} style={{ width: '100%', height: 320 }} role="img" aria-label="流程数据图表" /><p className="muted spaced">口径：{caption(result.caption)}</p></div>;
}

export type { ChartSpec };

/** Read-only 数据 tab: dictionary from the business definition, standard metrics, projection freshness. */
export function BusinessProcessData({ businessId, fields, live }: { businessId: string; fields: BusinessField[]; live: boolean }) {
  const read = useCallback(() => (live ? loadCatalog(businessId) : Promise.reject(new Error('unavailable'))), [businessId, live]);
  const state = useRuntimeRead(read);
  const catalog = state.data;
  return <div className="stack">
    <Card title="流程数据">
      {!live ? <Alert>仅真实业务提供流程数据分析。</Alert>
        : state.loading ? <Skeleton />
        : !catalog ? <Alert tone="amber">暂时无法读取流程数据状态</Alert>
        : <p>数据截至：{formatAsOf(catalog.data_as_of) ?? '尚无同步记录'} · 同步状态：{projectionLabel(catalog.projection_status)}{catalog.ready ? '' : ' · 分析视图尚未生成'}</p>}
    </Card>
    <Card title="数据字典">
      {fields.length ? <Table rows={fields} rowKey={field => field.id} columns={[
        { key: 'name', title: '字段', render: field => field.name },
        { key: 'type', title: '类型', render: field => field.type },
        { key: 'class', title: '分级', render: field => (field.sensitive ? '敏感' : '一般') },
        { key: 'nodes', title: '来源节点', render: field => (field.nodes.length ? field.nodes.join('、') : '发起时填写') },
        { key: 'options', title: '选项/校验', render: field => field.validation || '—' },
      ]} /> : <Empty title="业务尚未定义字段" />}
    </Card>
    <Card title="标准指标">
      {catalog?.metrics.length ? <Table rows={catalog.metrics} rowKey={metric => metric.name} columns={[
        { key: 'label', title: '指标', render: metric => metric.label },
        { key: 'description', title: '口径', render: metric => metric.description },
      ]} /> : <p className="muted">指标清单在分析视图生成后显示。</p>}
    </Card>
  </div>;
}
