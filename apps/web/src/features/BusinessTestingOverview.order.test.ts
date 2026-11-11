import { afterEach, expect, it, vi } from 'vitest';
import { platform } from '../data/service';

vi.mock('../data/business-api', async original => ({ ...await original<typeof import('../data/business-api')>(), adaptBusiness: (raw: { id: string; blueprint: { metadata: { name: string } } }) => ({ id: raw.id, name: raw.blueprint.metadata.name }) }));
import { loadBusinessesNewestFirst } from './BusinessTestingOverview';

afterEach(() => vi.restoreAllMocks());

const blueprint = (name: string) => ({ metadata: { name, purpose: '用途' }, fields: [], ui_fields: [], capabilities: [], requirements: [], bindings: [], rules: [], statuses: [], transitions: [], schema_version: '1', workflow: null, permission_policies: [] });
const business = (n: number, createdAt: string) => ({ id: 'a0000000-0000-4000-8000-' + String(n).padStart(12, '0'), draft_id: 'a1000000-0000-4000-8000-' + String(n).padStart(12, '0'), owner_id: 'a2000000-0000-4000-8000-000000000001', revision: 1, blueprint: blueprint('业务' + n), created_at: createdAt, updated_at: createdAt });

it('reads every page of the oldest-first API and shows the newest business first', async () => {
  const first = Array.from({ length: 100 }, (_, index) => business(index + 1, new Date(Date.UTC(2026, 0, 1, 0, index)).toISOString()));
  const second = [business(101, '2026-11-11T08:00:00.000Z')];
  const request = vi.spyOn(platform.http, 'request').mockResolvedValueOnce(first as never).mockResolvedValueOnce(second as never);
  const result = await loadBusinessesNewestFirst();
  expect(request.mock.calls.map(call => call[0])).toEqual(['/businesses?limit=100&offset=0', '/businesses?limit=100&offset=100']);
  expect(result).toHaveLength(101);
  expect(result[0].name).toBe('业务101');
  expect(result[1].name).toBe('业务100');
  expect(result.at(-1)!.name).toBe('业务1');
});
