import { HttpResponseError } from './contracts';

export interface DirOrganization { id: string; name: string; code: string; status: string }
export interface DirUnit { id: string; organization_id: string; parent_id: string | null; name: string; code: string; status: string; sort_order: number; leader_user_id?: string | null }
export interface DirMembership { userId: string; unitId: string; primary: boolean }
export interface DirPerson { id: string; name: string; account: string; status: string; hasName?: boolean }
/** Neutral input of every helper here; the live loader builds it from the directory APIs. */
export interface DirectoryData { organizations: DirOrganization[]; units: DirUnit[]; memberships: DirMembership[]; people: DirPerson[]; partial?: boolean }

export type NodeKind = 'organization' | 'unit';
export interface TreeNode { key: string; kind: NodeKind; id: string; name: string; code: string; status: string; leaderUserId?: string | null; depth: number; memberCount: number; hasChildren: boolean; expanded: boolean }
export const nodeKey = (kind: NodeKind, id: string) => kind + ':' + id;
const collator = (a: string, b: string) => a.localeCompare(b, 'zh-CN');
const sortUnits = (a: DirUnit, b: DirUnit) => a.sort_order - b.sort_order || collator(a.name, b.name) || collator(a.id, b.id);

export interface Shape { children: Map<string, DirUnit[]>; roots: Map<string, DirUnit[]> }
/** Units under their organization by parent_id; orphans and cycles are attached at the root, never looped. */
export function shape(data: DirectoryData): Shape {
  const byId = new Map(data.units.map(unit => [unit.id, unit]));
  const children = new Map<string, DirUnit[]>(), roots = new Map<string, DirUnit[]>();
  const push = (map: Map<string, DirUnit[]>, key: string, unit: DirUnit) => map.set(key, [...(map.get(key) ?? []), unit]);
  for (const unit of [...data.units].sort(sortUnits)) {
    const parent = unit.parent_id ? byId.get(unit.parent_id) : undefined;
    if (!parent || parent.organization_id !== unit.organization_id) push(roots, unit.organization_id, unit);
    else push(children, parent.id, unit);
  }
  const reachable = new Set<string>();
  const walk = (unit: DirUnit) => { if (reachable.has(unit.id)) return; reachable.add(unit.id); (children.get(unit.id) ?? []).forEach(walk); };
  [...roots.values()].flat().forEach(walk);
  for (const unit of [...data.units].sort(sortUnits)) if (!reachable.has(unit.id)) { push(roots, unit.organization_id, unit); walk(unit); }
  return { children, roots };
}

export function scopeIds(data: DirectoryData, node: { kind: NodeKind; id: string }, includeDescendants = true): Set<string> {
  const { children, roots } = shape(data), ids = new Set<string>();
  const queue = node.kind === 'organization' ? (roots.get(node.id) ?? []).map(unit => unit.id) : [node.id];
  for (let index = 0; index < queue.length; index++) {
    const current = queue[index];
    if (ids.has(current)) continue;
    ids.add(current);
    if (includeDescendants) (children.get(current) ?? []).forEach(child => { if (!ids.has(child.id)) queue.push(child.id); });
  }
  return ids;
}
const members = (data: DirectoryData, scope: Set<string>) => new Set(data.memberships.filter(row => scope.has(row.unitId)).map(row => row.userId));

export function unitPath(data: DirectoryData, unitId: string): string {
  const names: string[] = [], seen = new Set<string>();
  let current = data.units.find(unit => unit.id === unitId);
  const organization = data.organizations.find(row => row.id === current?.organization_id);
  while (current && !seen.has(current.id)) {
    seen.add(current.id); names.unshift(current.name);
    const parentId: string | null = current.parent_id, organizationId: string = current.organization_id;
    current = parentId ? data.units.find(unit => unit.id === parentId && unit.organization_id === organizationId) : undefined;
  }
  return [organization?.name, ...names].filter(Boolean).join(' / ');
}

export function organizationTreeRows(data: DirectoryData, query: string, collapsed: ReadonlySet<string>): TreeNode[] {
  const keyword = query.trim().toLocaleLowerCase();
  const { children, roots } = shape(data);
  const matches = (name: string, code: string) => (name + ' ' + code).toLocaleLowerCase().includes(keyword);
  const visible = new Set<string>();
  if (keyword) {
    const parents = new Map<string, string>();
    for (const [parent, list] of children) list.forEach(unit => parents.set(nodeKey('unit', unit.id), nodeKey('unit', parent)));
    for (const [organization, list] of roots) list.forEach(unit => parents.set(nodeKey('unit', unit.id), nodeKey('organization', organization)));
    const mark = (key: string) => { const seen = new Set<string>(); for (let at: string | undefined = key; at && !seen.has(at); at = parents.get(at)) { seen.add(at); visible.add(at); } };
    data.organizations.filter(row => matches(row.name, row.code)).forEach(row => mark(nodeKey('organization', row.id)));
    data.units.filter(row => matches(row.name, row.code)).forEach(row => mark(nodeKey('unit', row.id)));
  }
  const rows: TreeNode[] = [], emitted = new Set<string>();
  const count = (kind: NodeKind, id: string) => members(data, scopeIds(data, { kind, id })).size;
  const unitRow = (unit: DirUnit, depth: number) => {
    const key = nodeKey('unit', unit.id);
    if (emitted.has(key) || (keyword && !visible.has(key))) return;
    emitted.add(key);
    const kids = (children.get(unit.id) ?? []).filter(child => !keyword || visible.has(nodeKey('unit', child.id)));
    const expanded = !!keyword || !collapsed.has(key);
    rows.push({ key, kind: 'unit', id: unit.id, name: unit.name, code: unit.code, status: unit.status, leaderUserId: unit.leader_user_id ?? null, depth, memberCount: count('unit', unit.id), hasChildren: kids.length > 0, expanded });
    if (expanded) kids.forEach(child => unitRow(child, depth + 1));
  };
  for (const organization of [...data.organizations].sort((a, b) => collator(a.name, b.name) || collator(a.id, b.id))) {
    const key = nodeKey('organization', organization.id);
    if (keyword && !visible.has(key)) continue;
    const kids = (roots.get(organization.id) ?? []).filter(unit => !keyword || visible.has(nodeKey('unit', unit.id)));
    const expanded = !!keyword || !collapsed.has(key);
    rows.push({ key, kind: 'organization', id: organization.id, name: organization.name, code: organization.code, status: organization.status, depth: 0, memberCount: count('organization', organization.id), hasChildren: kids.length > 0, expanded });
    if (expanded) kids.forEach(unit => unitRow(unit, 1));
  }
  return rows;
}

export interface Placement { unitId: string; path: string; primary: boolean }
export interface NodeMemberRow { person: DirPerson; placements: Placement[] }
export function nodeMembers(data: DirectoryData, node: { kind: NodeKind; id: string }, includeDescendants: boolean, query: string) {
  // An organization root has no direct members: its scope is always every unit under it.
  const scope = scopeIds(data, node, includeDescendants || node.kind === 'organization');
  const ids = members(data, scope);
  const keyword = query.trim().toLocaleLowerCase();
  const all = data.people.filter(person => ids.has(person.id));
  const rows: NodeMemberRow[] = all
    .filter(person => !keyword || (person.name + ' ' + person.account).toLocaleLowerCase().includes(keyword))
    .map(person => ({ person, placements: data.memberships.filter(row => row.userId === person.id && scope.has(row.unitId)).map(row => ({ unitId: row.unitId, path: unitPath(data, row.unitId), primary: row.primary })) }));
  return { rows, total: all.length, enabled: all.filter(person => person.status === 'enabled').length, disabled: all.filter(person => person.status === 'disabled').length };
}

export function userPlacements(data: DirectoryData, userId: string): Placement[] {
  return data.memberships.filter(row => row.userId === userId).map(row => ({ unitId: row.unitId, path: unitPath(data, row.unitId), primary: row.primary }));
}
const unitEnabled = (data: DirectoryData, unit: DirUnit) => unit.status === 'enabled' && data.organizations.find(row => row.id === unit.organization_id)?.status === 'enabled';

export interface Candidate { userId: string; name: string; account: string; hasPrimary: boolean; hasAnyMembership: boolean; defaultPrimary: boolean }
/** Enabled people who are not yet active members of the unit. */
export function assignableUsers(data: DirectoryData, unitId: string): Candidate[] {
  const unit = data.units.find(row => row.id === unitId);
  if (!unit || !unitEnabled(data, unit)) return [];
  return data.people.filter(person => person.status === 'enabled' && !data.memberships.some(row => row.userId === person.id && row.unitId === unitId))
    .map(person => { const placements = userPlacements(data, person.id); return { userId: person.id, name: person.name, account: person.account, hasPrimary: placements.some(place => place.primary), hasAnyMembership: placements.length > 0, defaultPrimary: placements.length === 0 }; });
}
export interface UnitChoice { unitId: string; path: string }
/** Every enabled unit as a full path, minus the units the person already belongs to. */
export function assignableUnits(data: DirectoryData, userId: string): UnitChoice[] {
  const joined = new Set(data.memberships.filter(row => row.userId === userId).map(row => row.unitId));
  return data.units.filter(unit => unitEnabled(data, unit) && !joined.has(unit.id))
    .map(unit => ({ unitId: unit.id, path: unitPath(data, unit.id) })).sort((a, b) => collator(a.path, b.path));
}
export const transferTargets = (data: DirectoryData, userId: string, currentUnitId: string): UnitChoice[] =>
  assignableUnits(data, userId).filter(choice => choice.unitId !== currentUnitId);
/** Archived organizations and units are hidden from trees and pickers; their history stays in the data. */
export interface DepartmentOption { value: string; label: string }
export const ALL_DEPARTMENTS = '', UNASSIGNED_DEPARTMENT = 'unassigned';
/** People-filter choices: 全部部门, 未分配部门, then every unit as an indented tree in sort order (organization prefix when several). */
export function departmentOptions(data: DirectoryData): DepartmentOption[] {
  const options: DepartmentOption[] = [{ value: ALL_DEPARTMENTS, label: '全部部门' }, { value: UNASSIGNED_DEPARTMENT, label: '未分配部门' }];
  const organizations = new Map(data.organizations.map(row => [row.id, row.name]));
  const unitOrganization = new Map(data.units.map(unit => [unit.id, unit.organization_id]));
  const several = data.organizations.length > 1;
  for (const node of organizationTreeRows(data, '', new Set())) {
    if (node.kind !== 'unit') continue;
    const prefix = several ? (organizations.get(unitOrganization.get(node.id) ?? '') ?? '') + ' · ' : '';
    options.push({ value: node.id, label: '\u00a0\u00a0'.repeat(Math.max(0, node.depth - 1)) + prefix + node.name });
  }
  return options;
}

export function withoutArchived<T extends DirectoryData>(data: T): T {
  const organizations = data.organizations.filter(row => row.status !== 'archived');
  const live = new Set(organizations.map(row => row.id));
  const units = data.units.filter(unit => unit.status !== 'archived' && live.has(unit.organization_id));
  const unitIds = new Set(units.map(unit => unit.id));
  return { ...data, organizations, units, memberships: data.memberships.filter(row => unitIds.has(row.unitId)) };
}
export const primaryAllowed = (data: DirectoryData, userId: string) => !data.memberships.some(row => row.userId === userId && row.primary);

export interface MembershipBody { platform_user_id: string; organization_unit_id: string; membership_type: 'employee'; is_primary: boolean }
export const membershipBody = (userId: string, unitId: string, primary: boolean): MembershipBody => ({ platform_user_id: userId, organization_unit_id: unitId, membership_type: 'employee', is_primary: primary });
export function membershipError(reason: unknown): string {
  if (reason instanceof HttpResponseError && reason.reasonCode === 'membership_not_active') return '该归属已结束，请刷新后重试。';
  if (reason instanceof HttpResponseError && reason.reasonCode === 'primary_membership_changed') return '主归属已被他人变更，请刷新后重试。';
  const text = reason instanceof Error ? reason.message : String(reason);
  if (/primary membership already exists/i.test(text)) return '该人员已有主归属，请取消“设为主归属”。';
  if (/active membership already exists/i.test(text)) return '该人员已在此部门。';
  if (/not enabled/i.test(text)) return '部门或组织未启用，不能添加成员。';
  if (reason instanceof HttpResponseError) {
    if (reason.status === 401 || reason.status === 403) return '没有权限维护组织归属。';
    if (reason.status === 409) return '归属与当前组织状态冲突（已在该部门、已有主归属或部门未启用）。';
    if (reason.status === 404) return '人员或部门不存在，请刷新后重试。';
  }
  return '添加未完成，请稍后重试。';
}
