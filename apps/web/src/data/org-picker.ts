import { nodeKey, scopeIds, shape, type DirectoryData, type DirPerson, type DirUnit, type NodeKind } from './organization-tree';

export type PickerKind = NodeKind | 'group' | 'person';
export type CheckState = 'checked' | 'unchecked' | 'indeterminate';
export const UNASSIGNED_KEY = 'group:unassigned';
export interface PickerRow {
  key: string; kind: PickerKind; id: string; label: string; code: string; subtitle: string; status: string; depth: number;
  hasChildren: boolean; expanded: boolean; count: number; check: CheckState; selectable: boolean; personIds: string[]; disabledPerson: boolean;
}

const enabled = (person: DirPerson | undefined): person is DirPerson => !!person && person.status === 'enabled';
const collator = (a: string, b: string) => a.localeCompare(b, 'zh-CN');

/** Enabled people with at least one active membership inside the unit scope; the basis of a department's snapshot. */
export function nodeSelectionIds(data: DirectoryData, node: { kind: NodeKind; id: string }): string[] {
  const scope = scopeIds(data, node, true), byId = new Map(data.people.map(person => [person.id, person]));
  return [...new Set(data.memberships.filter(row => scope.has(row.unitId)).map(row => row.userId))].filter(id => enabled(byId.get(id)));
}
const withoutMembership = (data: DirectoryData): DirPerson[] => {
  const members = new Set(data.memberships.map(row => row.userId));
  return data.people.filter(person => !members.has(person.id));
};
/** Enabled people with no active membership; the selectable part of the 未分配部门 group. */
export const unassignedPeople = (data: DirectoryData): DirPerson[] => withoutMembership(data).filter(person => person.status === 'enabled');
export function checkState(ids: readonly string[], selected: ReadonlySet<string>): CheckState {
  const hit = ids.filter(id => selected.has(id)).length;
  return hit === 0 ? 'unchecked' : hit === ids.length ? 'checked' : 'indeterminate';
}
/** Checking selects every id of the node, unchecking clears them; other selections are untouched. */
export function toggleSelection(selected: ReadonlySet<string>, ids: readonly string[], next: boolean): Set<string> {
  const result = new Set(selected);
  for (const id of ids) { if (next) result.add(id); else result.delete(id); }
  return result;
}
export const initialSelection = (data: DirectoryData, node: { kind: NodeKind; id: string } | undefined): Set<string> =>
  new Set(node ? nodeSelectionIds(data, node) : []);

export function pickerRows(data: DirectoryData, query: string, collapsed: ReadonlySet<string>, selected: ReadonlySet<string>): PickerRow[] {
  const keyword = query.trim().toLocaleLowerCase(), searching = keyword !== '';
  const { children, roots } = shape(data), byId = new Map(data.people.map(person => [person.id, person]));
  const matches = (...parts: string[]) => searching && parts.join(' ').toLocaleLowerCase().includes(keyword);
  const direct = (unitId: string) => [...new Set(data.memberships.filter(row => row.unitId === unitId).map(row => row.userId))]
    .map(id => byId.get(id)).filter((person): person is DirPerson => !!person).sort((a, b) => collator(a.name, b.name) || collator(a.id, b.id));
  const personMatch = (person: DirPerson) => matches(person.name, person.account);
  const rows: PickerRow[] = [];
  const hasMatch = (unit: DirUnit, seen: Set<string>): boolean => {
    if (seen.has(unit.id)) return false;
    seen.add(unit.id);
    return matches(unit.name, unit.code) || direct(unit.id).some(personMatch) || (children.get(unit.id) ?? []).some(child => hasMatch(child, seen));
  };
  const emitted = new Set<string>();
  const personRow = (person: DirPerson, depth: number, parent: string): PickerRow => ({
    key: 'person:' + parent + ':' + person.id, kind: 'person', id: person.id, label: person.name, code: '', subtitle: (person.account || '—') + ' · ' + person.id, status: person.status, depth,
    hasChildren: false, expanded: false, count: 0, check: selected.has(person.id) ? 'checked' : 'unchecked', selectable: person.status === 'enabled', personIds: person.status === 'enabled' ? [person.id] : [], disabledPerson: person.status !== 'enabled',
  });
  const unitRows = (unit: DirUnit, depth: number, ancestorMatched: boolean) => {
    if (emitted.has(unit.id)) return;
    const selfMatched = ancestorMatched || matches(unit.name, unit.code);
    if (searching && !selfMatched && !hasMatch(unit, new Set())) return;
    emitted.add(unit.id);
    const ids = nodeSelectionIds(data, { kind: 'unit', id: unit.id });
    const people = direct(unit.id).filter(person => !searching || selfMatched || personMatch(person));
    const kids = (children.get(unit.id) ?? []).filter(child => !searching || selfMatched || hasMatch(child, new Set()));
    const key = nodeKey('unit', unit.id), expanded = searching || !collapsed.has(key);
    rows.push({ key, kind: 'unit', id: unit.id, label: unit.name, code: unit.code, subtitle: '', status: unit.status, depth, hasChildren: kids.length + people.length > 0, expanded, count: ids.length, check: checkState(ids, selected), selectable: ids.length > 0, personIds: ids, disabledPerson: false });
    if (!expanded) return;
    kids.forEach(child => unitRows(child, depth + 1, selfMatched));
    people.forEach(person => rows.push(personRow(person, depth + 1, unit.id)));
  };
  for (const organization of [...data.organizations].sort((a, b) => collator(a.name, b.name) || collator(a.id, b.id))) {
    const orgMatched = matches(organization.name, organization.code), list = roots.get(organization.id) ?? [];
    if (searching && !orgMatched && !list.some(unit => hasMatch(unit, new Set()))) continue;
    const ids = nodeSelectionIds(data, { kind: 'organization', id: organization.id });
    const key = nodeKey('organization', organization.id), expanded = searching || !collapsed.has(key);
    rows.push({ key, kind: 'organization', id: organization.id, label: organization.name, code: organization.code, subtitle: '', status: organization.status, depth: 0, hasChildren: list.length > 0, expanded, count: ids.length, check: checkState(ids, selected), selectable: ids.length > 0, personIds: ids, disabledPerson: false });
    if (expanded) list.forEach(unit => unitRows(unit, 1, orgMatched));
  }
  const loose = withoutMembership(data).filter(person => !searching || personMatch(person) || matches('未分配部门'));
  if (loose.length) {
    const ids = unassignedPeople(data).map(person => person.id), expanded = searching || !collapsed.has(UNASSIGNED_KEY);
    rows.push({ key: UNASSIGNED_KEY, kind: 'group', id: 'unassigned', label: '未分配部门', code: '', subtitle: '', status: 'enabled', depth: 0, hasChildren: true, expanded, count: ids.length, check: checkState(ids, selected), selectable: ids.length > 0, personIds: ids, disabledPerson: false });
    if (expanded) loose.forEach(person => rows.push(personRow(person, 1, 'unassigned')));
  }
  return rows;
}
