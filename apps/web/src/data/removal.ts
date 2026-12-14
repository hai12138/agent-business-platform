import { HttpResponseError } from './contracts';
import { scopeIds, shape, type DirectoryData, type NodeKind } from './organization-tree';

export function personDeleteError(reason: unknown): string {
  if (reason instanceof HttpResponseError) {
    switch (reason.reasonCode) {
      case 'cannot_delete_self': return '不能删除自己。';
      case 'last_installation_admin': return '这是最后一位安装超级管理员，不能删除。';
      case 'person_has_open_tasks': return reason.openTasks ? '请先转交其 ' + reason.openTasks + ' 项待办。' : '该人员仍有未完成的待办，请先转交其待办。';
      case 'person_already_deleted': return '该人员已被删除。';
      case 'super_admin_required': return '只有超级管理员可以删除管理员账号。';
      case 'super_admin_protected': return '超级管理员账号不能删除。';
      case 'administrator_required': return '只有管理员可以删除人员。';
      default: break;
    }
    if (reason.status === 401 || reason.status === 403) return '没有权限删除该人员。';
    if (reason.status === 404) return '人员不存在，请刷新后重试。';
  }
  return '删除未完成，请稍后重试。';
}

/** Disable / account-type changes of a person's account. */
export function accountChangeError(reason: unknown, fallback: string): string {
  if (reason instanceof HttpResponseError) {
    switch (reason.reasonCode) {
      case 'super_admin_required': return '只有超级管理员可以停用管理员账号或把管理员改为普通用户。';
      case 'super_admin_protected': return '超级管理员账号不能停用、删除或降级。';
      case 'administrator_required': return '只有管理员可以修改账号类型。';
      case 'cannot_operate_on_self': return '不能对自己的账号执行该操作。';
      default: break;
    }
  }
  return fallback;
}

export function organizationRemovalError(reason: unknown): string {
  if (reason instanceof HttpResponseError) {
    switch (reason.reasonCode) {
      case 'unit_has_children': return '该部门还有未归档的下级部门，请先处理下级部门。';
      case 'unit_has_active_members': return '该部门还有有效成员，请先移除或调整成员。';
      case 'organization_has_units': return '该组织还有未归档的部门，请先处理部门。';
      default: break;
    }
    if (reason.status === 401 || reason.status === 403) return '没有权限执行该操作。';
    if (reason.status === 404) return '对象不存在，请刷新后重试。';
  }
  return '操作未完成，请稍后重试。';
}

/** Display text of the expectation; an empty-looking node may still have ended-membership history. */
export function forecastText(forecast: RemovalForecast, label: string): string {
  if (forecast.kind === 'blocked') return forecast.reason + '，暂时不能删除。';
  if (forecast.kind === 'deleted') return '无下级与在岗成员：将删除；如曾有成员记录，将改为归档（以服务器结果为准）。';
  return '预计将归档：已有历史成员或下级的' + label + '不会被物理删除，历史保留，默认不再显示。';
}

export type RemovalForecast = { kind: 'blocked'; reason: string } | { kind: 'deleted' | 'archived' };
/** Mirrors the server rules for display only; the returned outcome is authoritative. */
export function forecastRemoval(data: DirectoryData, node: { kind: NodeKind; id: string }): RemovalForecast {
  const { children } = shape(data);
  const archived = (id: string) => data.units.find(unit => unit.id === id)?.status === 'archived';
  if (node.kind === 'organization') {
    const units = data.units.filter(unit => unit.organization_id === node.id);
    if (units.some(unit => unit.status !== 'archived')) return { kind: 'blocked', reason: '组织下还有未归档的部门' };
    return { kind: units.length === 0 ? 'deleted' : 'archived' };
  }
  const kids = children.get(node.id) ?? [];
  if (kids.some(unit => !archived(unit.id))) return { kind: 'blocked', reason: '部门下还有未归档的下级部门' };
  const members = scopeIds(data, node, false);
  if (data.memberships.some(row => members.has(row.unitId))) return { kind: 'blocked', reason: '部门还有有效成员' };
  return { kind: kids.length === 0 ? 'deleted' : 'archived' };
}
