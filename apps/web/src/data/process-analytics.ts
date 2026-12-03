import { platformId } from './access';
import { DataError } from './contracts';
import { HttpRepository } from './http';

export interface AnalyticsColumn { key: string; label: string }
export interface AnalyticsCaption { model?: string; metrics: string[]; dimensions: string[]; time_range: string[] | null; time_basis: string; grain: string | null; grain_label?: string | null; filters: string[]; data_as_of: string | null; data_as_of_text?: string | null }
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

export type TimeGrain = 'day' | 'week' | 'month' | 'quarter' | 'year';

/** Time columns end in their grain (metric_time__month, instance__completed_at__quarter). */
export function columnGrain(key: string): TimeGrain | undefined {
  return /(?:^|__)(day|week|month|quarter|year)$/.exec(key)?.[1] as TimeGrain | undefined;
}

const ISO_DATE = /^(\d{4})-(\d{2})-(\d{2})/;

/** ISO-8601 week number (weeks start Monday; week 1 holds the year's first Thursday) and its year. */
function isoWeek(year: number, month: number, day: number): { year: number; week: number } {
  const date = new Date(Date.UTC(year, month - 1, day));
  const weekday = date.getUTCDay() || 7;
  date.setUTCDate(date.getUTCDate() + 4 - weekday);
  const first = Date.UTC(date.getUTCFullYear(), 0, 1);
  return { year: date.getUTCFullYear(), week: Math.ceil(((date.getTime() - first) / 86400000 + 1) / 7) };
}

/**
 * Chinese label of a bucket start by grain. The text already carries the platform-zone wall-clock
 * date (the query ran in that zone), so its date part is read as written, never via the browser zone.
 * An unrecognised value or missing grain falls back to the date part (or the raw text).
 */
export function formatTimeValue(value: unknown, grain: TimeGrain | undefined): string {
  if (typeof value !== 'string') return value === null || value === undefined ? '—' : String(value);
  const match = ISO_DATE.exec(value);
  if (!match) return value;
  const [year, month, day] = [Number(match[1]), Number(match[2]), Number(match[3])];
  if (grain === 'day') return year + '年' + month + '月' + day + '日';
  if (grain === 'week') { const iso = isoWeek(year, month, day); return iso.year + '年第' + iso.week + '周'; }
  if (grain === 'month') return year + '年' + month + '月';
  if (grain === 'quarter') return year + '年第' + (Math.floor((month - 1) / 3) + 1) + '季度';
  if (grain === 'year') return year + '年';
  return match[0];
}

/** 2026年12月2日 09:44 from a timestamp's written platform-zone wall clock (never the browser zone). */
export function formatAsOf(value: string | null | undefined): string | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})/.exec(value ?? '');
  return match ? Number(match[1]) + '年' + Number(match[2]) + '月' + Number(match[3]) + '日 ' + match[4] + ':' + match[5] : null;
}

export const formatDay = (value: string): string => formatTimeValue(value, 'day');

export const displayCell = (key: string, value: unknown): string => {
  const grain = columnGrain(key);
  if (grain) return formatTimeValue(value, grain);
  if (value === null || value === undefined) return '—';
  return typeof value === 'number' ? String(Math.round(value * 100) / 100) : String(value);
};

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
    const label = (value: unknown) => displayCell(spec.x, value);
    const categories = [...new Set(result.rows.map(row => label(row[x])))];
    const names = [...new Set(result.rows.map(row => String(row[s] ?? '—')))];
    return { categories, series: names.map(name => ({ name, values: categories.map(category => number(result.rows.find(row => label(row[x]) === category && String(row[s] ?? '—') === name)?.[ys[0]])) })) };
  }
  return { categories: result.rows.map(row => displayCell(spec.x, row[x])), series: ys.map((column, position) => ({ name: result.columns[column].label || spec.y[position], values: result.rows.map(row => number(row[column])) })) };
}

export const projectionLabel = (status: AnalyticsCatalog['projection_status']) => status === 'ok' ? '正常' : status === 'error' ? '同步出错' : '尚未同步';
