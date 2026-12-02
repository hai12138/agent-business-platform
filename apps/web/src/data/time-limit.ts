export type TimeLimitUnit = 'minute' | 'hour' | 'day' | 'week';
export interface TimeLimit { amount: number; unit: TimeLimitUnit }
/** The limit with its due time as read-only runtime state; shown, never acted on. */
export interface TimeLimitStatus extends TimeLimit { due_at: string; overdue: boolean }

export const timeLimitUnits: readonly TimeLimitUnit[] = ['minute', 'hour', 'day', 'week'];
export const timeLimitUnitLabels: Record<TimeLimitUnit, string> = { minute: '分钟', hour: '小时', day: '天', week: '周' };

/** Same rule as the server definition: an integer 1–9999 and one of the four natural units. */
export function isTimeLimit(value: unknown): value is TimeLimit {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return false;
  const row = value as Record<string, unknown>;
  return Object.keys(row).length === 2 && typeof row.amount === 'number' && Number.isInteger(row.amount) && row.amount >= 1 && row.amount <= 9999
    && typeof row.unit === 'string' && (timeLimitUnits as readonly string[]).includes(row.unit);
}

export function timeLimitText(limit: TimeLimit | null | undefined): string {
  return limit ? limit.amount + ' ' + timeLimitUnitLabels[limit.unit] : '无时限';
}

export function decodeTimeLimitStatus(value: unknown): TimeLimitStatus | undefined {
  if (value === undefined || value === null) return undefined;
  const row = value as Record<string, unknown>;
  if (!isTimeLimit({ amount: row.amount, unit: row.unit }) || typeof row.due_at !== 'string' || typeof row.overdue !== 'boolean') throw new Error('办理时限响应无效');
  return { amount: row.amount as number, unit: row.unit as TimeLimitUnit, due_at: row.due_at, overdue: row.overdue };
}
