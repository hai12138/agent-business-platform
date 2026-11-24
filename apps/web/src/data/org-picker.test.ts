import { expect, it } from 'vitest';
import { checkState, initialSelection, nodeSelectionIds, pickerRows, toggleSelection, unassignedPeople, UNASSIGNED_KEY } from './org-picker';
import type { DirectoryData, DirUnit } from './organization-tree';

const unit = (id: string, name: string, parent: string | null): DirUnit => ({ id, name, organization_id: 'o', parent_id: parent, code: id.toUpperCase(), status: 'enabled', sort_order: 0 });
const person = (id: string, name: string, status = 'enabled') => ({ id, name, account: id + '-acct', status });
const data: DirectoryData = {
  organizations: [{ id: 'o', name: '测试组织', code: 'ORG', status: 'enabled' }],
  units: [unit('sales', '销售部', null), unit('east', '华东组', 'sales')],
  people: [person('a', '张三'), person('b', '李四'), person('c', '王五'), person('d', '停用者', 'disabled'), person('e', '游离'), person('f', '停用游离', 'disabled')],
  memberships: [{ userId: 'a', unitId: 'sales', primary: true }, { userId: 'a', unitId: 'east', primary: false }, { userId: 'b', unitId: 'east', primary: true }, { userId: 'd', unitId: 'east', primary: true }],
};

it('collects enabled subtree members once and excludes disabled people', () => {
  expect(nodeSelectionIds(data, { kind: 'unit', id: 'sales' }).sort()).toEqual(['a', 'b']);
  expect(nodeSelectionIds(data, { kind: 'unit', id: 'east' }).sort()).toEqual(['a', 'b']);
  expect(nodeSelectionIds(data, { kind: 'organization', id: 'o' }).sort()).toEqual(['a', 'b']);
  expect(unassignedPeople(data).map(row => row.id).sort()).toEqual(['c', 'e']);
  expect([...initialSelection(data, { kind: 'unit', id: 'east' })].sort()).toEqual(['a', 'b']);
  expect(initialSelection(data, undefined).size).toBe(0);
});
it('computes tri-state and toggles a subtree without touching other selections', () => {
  expect(checkState(['a', 'b'], new Set())).toBe('unchecked');
  expect(checkState(['a', 'b'], new Set(['a']))).toBe('indeterminate');
  expect(checkState(['a', 'b'], new Set(['a', 'b', 'c']))).toBe('checked');
  const picked = toggleSelection(new Set(['c']), ['a', 'b'], true);
  expect([...picked].sort()).toEqual(['a', 'b', 'c']);
  expect([...toggleSelection(picked, ['a', 'b'], false)]).toEqual(['c']);
});
it('shows people under their units, dedupes a multi-unit person across rows and lists the unassigned group', () => {
  const rows = pickerRows(data, '', new Set(), new Set(['a']));
  expect(rows.map(row => [row.kind, row.label, row.depth])).toEqual([
    ['organization', '测试组织', 0], ['unit', '销售部', 1], ['unit', '华东组', 2],
    ['person', '李四', 3], ['person', '停用者', 3], ['person', '张三', 3], ['person', '张三', 2], ['group', '未分配部门', 0], ['person', '王五', 1], ['person', '游离', 1], ['person', '停用游离', 1],
  ]);
  const sels = rows.filter(row => row.label === '张三').map(row => row.check);
  expect(sels).toEqual(['checked', 'checked']);
  expect(rows.find(row => row.label === '销售部')?.check).toBe('indeterminate');
  const disabled = rows.find(row => row.label === '停用者')!;
  expect(disabled).toMatchObject({ selectable: false, disabledPerson: true });
  expect(rows.find(row => row.kind === 'group')?.personIds.sort()).toEqual(['c', 'e']);
  expect(rows.find(row => row.label === '停用游离')).toMatchObject({ selectable: false, disabledPerson: true });
});
it('collapses nodes and keeps ancestors of search matches expanded', () => {
  expect(pickerRows(data, '', new Set(['unit:sales']), new Set()).map(row => row.label)).toEqual(['测试组织', '销售部', '未分配部门', '王五', '游离', '停用游离']);
  expect(pickerRows(data, '', new Set([UNASSIGNED_KEY]), new Set()).some(row => row.label === '王五')).toBe(false);
  const found = pickerRows(data, '李四', new Set(['unit:sales', 'organization:o']), new Set());
  expect(found.map(row => row.label)).toEqual(['测试组织', '销售部', '华东组', '李四']);
  expect(pickerRows(data, 'EAST', new Set(), new Set()).map(row => row.label)).toEqual(['测试组织', '销售部', '华东组', '李四', '停用者', '张三']);
  expect(pickerRows(data, '游离', new Set(), new Set()).map(row => row.label)).toEqual(['未分配部门', '游离', '停用游离']);
});
