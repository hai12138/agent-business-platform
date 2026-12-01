import { expect, it } from 'vitest';
import { departmentOptions, withoutArchived, type DirectoryData } from './organization-tree';

const unit = (id: string, organization_id: string, parent_id: string | null, name: string, sort_order: number, status = 'enabled') => ({ id, organization_id, parent_id, name, code: name, status, sort_order });
const data = (organizations: DirectoryData['organizations'], units: DirectoryData['units']): DirectoryData => ({ organizations, units, memberships: [], people: [] });
const org = (id: string, name: string, status = 'enabled') => ({ id, name, code: name, status });

it('lists 全部部门, 未分配部门, then units as an indented tree in sort order', () => {
  const options = departmentOptions(data([org('o1', '测试组织')], [
    unit('b', 'o1', null, '销售部', 2), unit('a', 'o1', null, '技术部', 1), unit('a1', 'o1', 'a', '后端组', 1), unit('a11', 'o1', 'a1', '平台小组', 1),
  ]));
  expect(options.map(row => row.value)).toEqual(['', 'unassigned', 'a', 'a1', 'a11', 'b']);
  expect(options.map(row => row.label)).toEqual(['全部部门', '未分配部门', '技术部', '\u00a0\u00a0后端组', '\u00a0\u00a0\u00a0\u00a0平台小组', '销售部']);
});

it('excludes archived units and prefixes the organization name when several are visible', () => {
  const live = withoutArchived(data([org('o1', '甲公司'), org('o2', '乙公司'), org('o3', '旧公司', 'archived')], [
    unit('a', 'o1', null, '技术部', 1), unit('x', 'o1', null, '已归档部', 2, 'archived'), unit('c', 'o2', null, '财务部', 1), unit('z', 'o3', null, '旧部门', 1),
  ]));
  const labels = departmentOptions(live).map(row => row.label);
  expect(labels).toEqual(['全部部门', '未分配部门', '甲公司 · 技术部', '乙公司 · 财务部']);
});
