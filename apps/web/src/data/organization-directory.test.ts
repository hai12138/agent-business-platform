import { expect, it, vi } from 'vitest';
import { loadDirectoryData } from './organization-directory';

const row = (id: string, extra: Record<string, unknown> = {}) => ({ id, name: id, code: id, status: 'enabled', created_at: '', updated_at: '', ...extra });
const unit = (id: string, parent: string | null) => row(id, { organization_id: 'org', parent_id: parent, sort_order: 0 });
const person = (id: string, organizations: unknown[] = []) => ({ platform_user_id: id, name: id, username: id, phone: null, email: null, status: 'enabled', created_at: '', organizations });
const source = (over: Record<string, unknown> = {}) => ({
  organizations: vi.fn(async () => ({ items: [row('org')], next_offset: null })),
  roots: vi.fn(async () => ({ items: [unit('sales', null)], next_offset: null })),
  descendants: vi.fn(async () => [unit('sales', null), unit('east', 'sales')]),
  people: vi.fn(async () => ({ items: [person('a', [{ organization_unit_id: 'east', unit_name: 'east', organization_name: 'org', is_primary: true }]), person('b')], total: 2, limit: 100, offset: 0 })),
  ...over,
}) as never;

it('builds the neutral directory data from organizations, units and people', async () => {
  const data = await loadDirectoryData(source());
  expect(data.partial).toBe(false);
  expect(data.units.map(unit => unit.id).sort()).toEqual(['east', 'sales']);
  expect(data.memberships).toEqual([{ userId: 'a', unitId: 'east', primary: true }]);
  expect(data.people.map(item => item.id)).toEqual(['a', 'b']);
});
it('loops pages and marks the result partial when the read horizon or the people cap is hit', async () => {
  const people = vi.fn(async (query: { offset: number }) => ({ items: [person('p' + query.offset)], total: 5000, limit: 100, offset: query.offset }));
  const data = await loadDirectoryData(source({ people }));
  expect(data.partial).toBe(true);
  expect(people.mock.calls.length).toBeGreaterThan(1);
  const horizon = await loadDirectoryData(source({ organizations: vi.fn(async () => ({ items: [row('org')], next_offset: 20000 })) }));
  expect(horizon.partial).toBe(true);
});
