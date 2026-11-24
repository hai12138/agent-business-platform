import { expect, it } from 'vitest';
import { HttpResponseError } from './contracts';
import { assignableUnits, assignableUsers, membershipBody, membershipError, nodeMembers, organizationTreeRows, primaryAllowed, unitPath, userPlacements, type DirectoryData, type DirUnit } from './organization-tree';

const unit = (id: string, name: string, organization_id: string, parent_id: string | null, status = 'enabled', sort_order = 0): DirUnit => ({ id, name, organization_id, parent_id, code: id.toUpperCase(), status, sort_order });
const person = (id: string, name: string, status = 'enabled') => ({ id, name, account: id, status });
const base: DirectoryData = {
  organizations: [{ id: 'org', name: '测试组织', code: 'ORG', status: 'enabled' }, { id: 'org2', name: '另一组织', code: 'O2', status: 'enabled' }],
  units: [unit('sales', '销售部', 'org', null, 'enabled', 1), unit('east', '华东组', 'org', 'sales'), unit('off', '停用部', 'org', null, 'disabled', 2), unit('solo', '独立部', 'org2', null)],
  people: [person('a', '张三'), person('b', '李四'), person('c', '王五'), person('d', '停用者', 'disabled')],
  memberships: [{ userId: 'a', unitId: 'sales', primary: true }, { userId: 'b', unitId: 'east', primary: true }, { userId: 'a', unitId: 'east', primary: false }],
};

it('nests units under their organization with distinct member counts including descendants', () => {
  expect(organizationTreeRows(base, '', new Set()).map(row => [row.name, row.depth, row.memberCount, row.hasChildren])).toEqual([
    ['测试组织', 0, 2, true], ['销售部', 1, 2, true], ['华东组', 2, 2, false], ['停用部', 1, 0, false],
    ['另一组织', 0, 0, true], ['独立部', 1, 0, false],
  ]);
});
it('collapses a node and hides its descendants, and keeps ancestors of search matches expanded', () => {
  expect(organizationTreeRows(base, '', new Set(['unit:sales'])).map(row => row.name)).not.toContain('华东组');
  const collapsedOrg = organizationTreeRows(base, '', new Set(['organization:org']));
  expect(collapsedOrg.find(row => row.id === 'org')).toMatchObject({ expanded: false, hasChildren: true });
  expect(collapsedOrg.map(row => row.name)).not.toContain('销售部');
  expect(organizationTreeRows(base, 'east', new Set(['organization:org', 'unit:sales'])).map(row => row.name)).toEqual(['测试组织', '销售部', '华东组']);
  expect(organizationTreeRows(base, 'SOLO', new Set()).map(row => row.name)).toEqual(['另一组织', '独立部']);
});
it('never loops on cyclic or orphaned parents', () => {
  const cyclic: DirectoryData = { ...base, units: [...base.units, unit('x', 'X', 'org', 'y'), unit('y', 'Y', 'org', 'x'), unit('o', '孤儿', 'org', 'missing')] };
  const rows = organizationTreeRows(cyclic, '', new Set());
  expect(new Set(rows.map(row => row.key)).size).toBe(rows.length);
  expect(rows.map(row => row.name)).toEqual(expect.arrayContaining(['X', 'Y', '孤儿']));
  expect(unitPath(cyclic, 'x').length).toBeGreaterThan(0);
});
it('lists direct or subtree members with their unit paths and primary marks', () => {
  const subtree = nodeMembers(base, { kind: 'unit', id: 'sales' }, true, '');
  expect(subtree.rows.map(row => row.person.id).sort()).toEqual(['a', 'b']);
  expect(subtree.rows.find(row => row.person.id === 'a')?.placements).toEqual(expect.arrayContaining([
    { unitId: 'sales', path: '测试组织 / 销售部', primary: true }, { unitId: 'east', path: '测试组织 / 销售部 / 华东组', primary: false }]));
  expect(nodeMembers(base, { kind: 'unit', id: 'sales' }, false, '').rows.map(row => row.person.id)).toEqual(['a']);
  expect(nodeMembers(base, { kind: 'organization', id: 'org' }, false, '').total).toBe(2);
  expect(nodeMembers(base, { kind: 'unit', id: 'sales' }, true, '李').rows.map(row => row.person.id)).toEqual(['b']);
});
it('offers only enabled people who are not members, with primary only for people without one', () => {
  const candidates = assignableUsers(base, 'east');
  expect(candidates.map(row => row.userId)).toEqual(['c']);
  expect(candidates[0]).toMatchObject({ hasPrimary: false, defaultPrimary: true });
  expect(assignableUsers(base, 'sales').find(row => row.userId === 'b')).toMatchObject({ hasPrimary: true, defaultPrimary: false });
  expect(assignableUsers(base, 'off')).toEqual([]);
});
it('offers every enabled unit as a full path minus the units the person already belongs to', () => {
  expect(assignableUnits(base, 'a').map(row => row.path)).toEqual(['另一组织 / 独立部']);
  expect(assignableUnits(base, 'c').map(row => row.path)).toEqual(['测试组织 / 销售部', '测试组织 / 销售部 / 华东组', '另一组织 / 独立部']);
  expect(primaryAllowed(base, 'a')).toBe(false);
  expect(primaryAllowed(base, 'c')).toBe(true);
  expect(userPlacements(base, 'a').map(row => row.path).sort()).toEqual(['测试组织 / 销售部', '测试组织 / 销售部 / 华东组']);
});
it('builds the exact membership request body and maps server conflicts to Chinese messages', () => {
  expect(membershipBody('c', 'east', true)).toEqual({ platform_user_id: 'c', organization_unit_id: 'east', membership_type: 'employee', is_primary: true });
  expect(membershipError(new Error('primary membership already exists'))).toContain('主归属');
  expect(membershipError(new Error('active membership already exists'))).toContain('已在此部门');
  expect(membershipError(new Error('organization unit is not enabled'))).toContain('未启用');
  expect(membershipError(new HttpResponseError(403, 'permission', 'x'))).toContain('权限');
  expect(membershipError(new HttpResponseError(500, 'network', 'x'))).toContain('稍后重试');
});
