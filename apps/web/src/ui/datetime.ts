const ZONE = 'Asia/Shanghai';
const parts = new Intl.DateTimeFormat('en-US', {
  timeZone: ZONE, hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit',
});

function fields(value: string | Date | number | null | undefined): Record<string, string> | null {
  if (value === null || value === undefined || value === '') return null;
  const date = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  return Object.fromEntries(parts.formatToParts(date).map(part => [part.type, part.value]));
}

/** Display time in the product time zone: YYYY-MM-DD HH:mm:ss, never an ISO "T" or zone suffix. */
export function formatDateTime(value: string | Date | number | null | undefined): string {
  const p = fields(value);
  return p ? `${p.year}-${p.month}-${p.day} ${p.hour}:${p.minute}:${p.second}` : '—';
}

export function formatDate(value: string | Date | number | null | undefined): string {
  const p = fields(value);
  return p ? `${p.year}-${p.month}-${p.day}` : '—';
}
