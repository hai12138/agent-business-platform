import { expect, it, vi } from 'vitest';
import { HttpResponseError } from './contracts';
import { activeMembership, changeMembership, currentPrimaryId } from './organization-membership';
import { membershipError, transferTargets, type DirectoryData } from './organization-tree';
import type { HumanMembership } from './security-directory';

const row = (id: string, unit: string, over: Partial<HumanMembership> = {}): HumanMembership => ({ id, platform_user_id: 'u', organization_unit_id: unit, membership_type: 'employee', status: 'active', is_primary: false, effective_from: '', effective_to: null, created_at: '', updated_at: '', ...over });
const rows = [row('m1', 'a', { is_primary: true }), row('m2', 'b'), row('m3', 'c', { status: 'inactive', is_primary: true })];
const setup = () => ({ source: { memberships: vi.fn(async () => rows) }, transport: { request: vi.fn(async () => ({})) } });

it('finds only the active membership of a unit and the current primary', () => {
  expect(activeMembership(rows, 'b')?.id).toBe('m2');
  expect(activeMembership(rows, 'c')).toBeUndefined();
  expect(currentPrimaryId(rows)).toBe('m1');
  expect(currentPrimaryId([row('x', 'a')])).toBeNull();
});
it('posts end, transfer and primary to the resolved membership with the exact bodies', async () => {
  const { source, transport } = setup();
  await changeMembership('u', 'b', { kind: 'end' }, source, transport);
  await changeMembership('u', 'b', { kind: 'transfer', targetUnitId: 'z' }, source, transport);
  await changeMembership('u', 'b', { kind: 'primary' }, source, transport);
  expect(transport.request.mock.calls).toEqual([
    ['/organization-memberships/m2/end', 'POST', {}],
    ['/organization-memberships/m2/transfer', 'POST', { organization_unit_id: 'z' }],
    ['/organization-memberships/m2/primary', 'POST', { replaces_primary_membership_id: 'm1' }],
  ]);
});
it('refuses an inactive or missing membership without writing', async () => {
  const { source, transport } = setup();
  await expect(changeMembership('u', 'c', { kind: 'end' }, source, transport)).rejects.toThrow('不再有效');
  expect(transport.request).not.toHaveBeenCalled();
});
it('excludes the current and joined units from the transfer targets and maps the new conflict codes', () => {
  const data: DirectoryData = {
    organizations: [{ id: 'o', name: 'O', code: 'O', status: 'enabled' }],
    units: ['a', 'b', 'c'].map(id => ({ id, organization_id: 'o', parent_id: null, name: id, code: id, status: 'enabled', sort_order: 0 })),
    memberships: [{ userId: 'u', unitId: 'a', primary: true }], people: [{ id: 'u', name: 'U', account: 'u', status: 'enabled' }],
  };
  expect(transferTargets(data, 'u', 'a').map(choice => choice.unitId)).toEqual(['b', 'c']);
  expect(membershipError(new HttpResponseError(409, 'conflict', 'x', 'membership_not_active'))).toContain('已结束');
  expect(membershipError(new HttpResponseError(409, 'conflict', 'x', 'primary_membership_changed'))).toContain('主归属已被');
});
