import { describe, expect, it } from 'vitest';
import { liveNote, liveStructureStatus } from './dataset-live';

const job = (extra: Record<string, unknown>) => ({ state: 'completed' as const, finished_at: '2026-12-04T10:00:00Z', created_at: '2026-12-04T09:59:00Z', error_code: null, ...extra });

describe('live dataset structure status', () => {
  it('words the last structure read', () => {
    expect(liveStructureStatus(undefined)).toEqual({ tone: 'amber', label: '尚未读取结构', at: null });
    expect(liveStructureStatus(job({}))).toEqual({ tone: 'green', label: '结构读取成功', at: '2026-12-04T10:00:00Z' });
    expect(liveStructureStatus(job({ state: 'failed', error_code: 'source_read_failed' }))).toEqual({ tone: 'red', label: '结构读取失败（source_read_failed）', at: '2026-12-04T10:00:00Z' });
    expect(liveStructureStatus(job({ state: 'failed', finished_at: null }))).toMatchObject({ label: '结构读取失败', at: '2026-12-04T09:59:00Z' });
    expect(liveStructureStatus(job({ state: 'running', finished_at: null }))).toEqual({ tone: 'amber', label: '结构读取进行中', at: '2026-12-04T09:59:00Z' });
  });
  it('states that nothing is stored and no consent is needed', () => {
    expect(liveNote).toContain('不落库');
    expect(liveNote).toContain('不需要存储许可');
  });
});
