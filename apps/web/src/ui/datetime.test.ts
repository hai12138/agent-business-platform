import { describe, expect, it } from 'vitest';
import { formatDate, formatDateTime } from './datetime';

describe('product date formatting', () => {
  it('shows Asia/Shanghai wall time without T or zone suffix', () => {
    expect(formatDateTime('2026-11-11T08:54:17.841242Z')).toBe('2026-11-11 16:54:17');
    expect(formatDateTime('2026-11-11T16:30:00+00:00')).toBe('2026-11-12 00:30:00');
    expect(formatDateTime(new Date(Date.UTC(2026, 0, 2, 3, 4, 5)))).toBe('2026-01-02 11:04:05');
    expect(formatDateTime(Date.UTC(2026, 11, 31, 16, 0, 0))).toBe('2027-01-01 00:00:00');
  });

  it('is 24-hour and zero padded at midnight', () => {
    expect(formatDateTime('2026-03-04T16:00:00Z')).toBe('2026-03-05 00:00:00');
    expect(formatDateTime('2026-03-04T05:06:07Z')).toBe('2026-03-04 13:06:07');
  });

  it('formats dates only', () => {
    expect(formatDate('2026-11-11T17:00:00Z')).toBe('2026-11-12');
    expect(formatDate('2026-11-11')).toBe('2026-11-11');
  });

  it('shows a dash for invalid or missing values', () => {
    for (const value of ['', 'not a date', null, undefined, Number.NaN, new Date('x')]) {
      expect(formatDateTime(value as never)).toBe('—');
      expect(formatDate(value as never)).toBe('—');
    }
  });
});
