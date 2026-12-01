import { platformId } from './access';
import { DataError } from './contracts';
import { HttpRepository } from './http';

export interface AnalyticsColumn { key: string; label: string }
export interface AnalyticsCaption { metrics: string[]; dimensions: string[]; time_range: string[] | null; time_basis: string; grain: string | null; filters: string[]; data_as_of: string | null }
export interface AnalyticsResult { result_id: string; columns: AnalyticsColumn[]; rows: unknown[][]; caption: AnalyticsCaption }
export interface ChartSpec { result_id: string; type: 'bar' | 'line' | 'pie'; x: string; y: string[]; series?: string }
export interface AnalyticsMetric { name: string; label: string; description: string; node: boolean }
export interface AnalyticsCatalog { ready: boolean; metrics: AnalyticsMetric[]; data_as_of: string | null; projection_status: 'ok' | 'pending' | 'error' }

type Port = Pick<HttpRepository, 'request'>;
const http = new HttpRepository(import.meta.env.VITE_API_BASE_URL ?? '/api');
const invalid = () => new DataError('validation', '流程数据响应不符合公开合同，请重新读取核实');
const isRecord = (value: unknown): value is Record<string, unknown> => !!value && typeof value === 'object' && !Array.isArray(value);

export function decodeResult(value: unknown): AnalyticsResult {
  if (!isRecord(value) || typeof value.result_id !== 'string' || !Array.isArray(value.columns) || !Array.isArray(value.rows) || !isRecord(value.caption)) throw invalid();
  const columns = value.columns.map(column => {
    if (!isRecord(column) || typeof column.key !== 'string' || typeof column.label !== 'string') throw invalid();
    return { key: column.key, label: column.label };
  });
  if (value.rows.some(row => !Array.isArray(row) || row.length !== columns.length)) throw invalid();
  return { result_id: platformId(value.result_id), columns, rows: value.rows as unknown[][], caption: value.caption as unknown as AnalyticsCaption };
}

export const loadResult = async (resultId: string, port: Port = http): Promise<AnalyticsResult> =>
  decodeResult(await port.request('/analytics/results/' + platformId(resultId)));

export async function loadCatalog(businessId: string, port: Port = http): Promise<AnalyticsCatalog> {
  const value = await port.request('/analytics/process/' + platformId(businessId) + '/catalog');
  if (!isRecord(value) || typeof value.ready !== 'boolean' || !Array.isArray(value.metrics)) throw invalid();
  const status = value.projection_status;
  return {
    ready: value.ready,
    metrics: value.metrics.map(metric => {
      if (!isRecord(metric) || typeof metric.name !== 'string' || typeof metric.label !== 'string') throw invalid();
      return { name: metric.name, label: metric.label, description: String(metric.description ?? ''), node: metric.node === true };
    }),
    data_as_of: typeof value.data_as_of === 'string' ? value.data_as_of : null,
    projection_status: status === 'ok' || status === 'error' ? status : 'pending',
  };
}

/** The ledger summary of a show_chart call; anything else is not a chart. */
export function decodeChartSpec(value: unknown): ChartSpec | undefined {
  if (!isRecord(value) || typeof value.result_id !== 'string' || typeof value.x !== 'string' || !Array.isArray(value.y)) return undefined;
  if (value.type !== 'bar' && value.type !== 'line' && value.type !== 'pie') return undefined;
  if (value.y.length === 0 || value.y.some(item => typeof item !== 'string')) return undefined;
  return { result_id: value.result_id, type: value.type, x: value.x, y: value.y as string[], ...(typeof value.series === 'string' ? { series: value.series } : {}) };
}

export interface ChartData { categories: string[]; series: { name: string; values: (number | null)[] }[] }

/** Chart series come from result columns only: the model never supplies numbers. */
export function chartData(result: AnalyticsResult, spec: ChartSpec): ChartData | undefined {
  const index = (key: string) => result.columns.findIndex(column => column.key === key);
  const x = index(spec.x), ys = spec.y.map(index);
  if (x < 0 || ys.some(item => item < 0)) return undefined;
  const number = (value: unknown) => (typeof value === 'number' && Number.isFinite(value) ? value : null);
  if (spec.series) {
    const s = index(spec.series);
    if (s < 0) return undefined;
    const categories = [...new Set(result.rows.map(row => String(row[x] ?? '—')))];
    const names = [...new Set(result.rows.map(row => String(row[s] ?? '—')))];
    return { categories, series: names.map(name => ({ name, values: categories.map(category => number(result.rows.find(row => String(row[x] ?? '—') === category && String(row[s] ?? '—') === name)?.[ys[0]])) })) };
  }
  return { categories: result.rows.map(row => String(row[x] ?? '—')), series: ys.map((column, position) => ({ name: result.columns[column].label || spec.y[position], values: result.rows.map(row => number(row[column])) })) };
}

export const projectionLabel = (status: AnalyticsCatalog['projection_status']) => status === 'ok' ? '正常' : status === 'error' ? '同步出错' : '尚未同步';
