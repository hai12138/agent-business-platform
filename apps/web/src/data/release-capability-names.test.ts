import { describe, expect, it } from 'vitest';
import type { BusinessVersion } from './business-modeling-contract';
import { resolveCapabilityNames } from './release-capability-names';

const caps = [
  { publication_id: 'p1', business_id: 'b1', business_version_id: 'v1' },
  { publication_id: 'p2', business_id: 'b1', business_version_id: 'v1' },
  { publication_id: 'p3', business_id: 'b2', business_version_id: 'v2' },
];
const version = (id: string) => ({ id }) as unknown as BusinessVersion;

describe('capability names for the release page', () => {
  it('resolves each exact business version once and keeps only wanted publications', async () => {
    const reads: string[] = [];
    const names = await resolveCapabilityNames(caps, {
      versions: async business => { reads.push(business); return business === 'b1' ? [version('v0'), version('v1')] : [version('v2')]; },
      publications: async current => current.id === 'v1' ? [{ id: 'p1', name: '发起招聘' }, { id: 'other', name: '无关' }] : [{ id: 'p3', name: '查询进度' }],
    });
    expect(reads).toEqual(['b1', 'b2']);
    expect([...names]).toEqual([['p1', '发起招聘'], ['p3', '查询进度']]);
    expect(names.has('p2')).toBe(false);
  });

  it('leaves ids unresolved when a version is missing or a read fails', async () => {
    const names = await resolveCapabilityNames(caps, {
      versions: async business => { if (business === 'b2') throw new Error('denied'); return [version('v9')]; },
      publications: async () => [{ id: 'p1', name: 'x' }],
    });
    expect(names.size).toBe(0);
  });
});
