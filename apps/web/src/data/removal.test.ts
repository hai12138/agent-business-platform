import { expect, it, vi } from 'vitest';
import { HttpResponseError } from './contracts';
import { accountChangeError, forecastRemoval, organizationRemovalError, personDeleteError } from './removal';
import { withoutArchived, organizationTreeRows, type DirectoryData, type DirUnit } from './organization-tree';
import { SecurityDirectoryClient } from './security-directory';

const unit = (id: string, parent: string | null, status = 'enabled'): DirUnit => ({ id, name: id, organization_id: 'o', parent_id: parent, code: id, status, sort_order: 0 });
const data: DirectoryData = {
  organizations: [{ id: 'o', name: 'O', code: 'O', status: 'enabled' }, { id: 'old', name: 'Old', code: 'OLD', status: 'archived' }],
  units: [unit('root', null), unit('kid', 'root'), unit('gone', 'root', 'archived'), unit('empty', null), { ...unit('x', null), organization_id: 'old' }],
  people: [{ id: 'p', name: 'P', account: 'p', status: 'enabled' }],
  memberships: [{ userId: 'p', unitId: 'kid', primary: true }, { userId: 'p', unitId: 'gone', primary: false }],
};
const code = (reasonCode: string) => new HttpResponseError(409, 'conflict', 'x', reasonCode as never);

it('maps the person-delete conflicts to Chinese messages', () => {
  expect(personDeleteError(code('cannot_delete_self'))).toContain('自己');
  expect(personDeleteError(code('last_installation_admin'))).toContain('最后一位');
  expect(personDeleteError(code('person_has_open_tasks'))).toContain('待办');
  expect(personDeleteError(code('person_already_deleted'))).toContain('已被删除');
  expect(personDeleteError(new HttpResponseError(403, 'permission', 'x'))).toContain('权限');
  expect(personDeleteError(new Error('x'))).toContain('稍后重试');
});
it('names the super administrator rules instead of a generic denial', () => {
  expect(personDeleteError(code('super_admin_required'))).toBe('只有超级管理员可以删除管理员账号。');
  expect(personDeleteError(code('super_admin_protected'))).toContain('超级管理员账号不能删除');
  expect(accountChangeError(code('super_admin_required'), 'x')).toContain('只有超级管理员');
  expect(accountChangeError(code('super_admin_protected'), 'x')).toContain('不能停用、删除或降级');
  expect(accountChangeError(new Error('x'), 'fallback')).toBe('fallback');
});
it('maps the organization removal conflicts', () => {
  expect(organizationRemovalError(code('unit_has_children'))).toContain('下级部门');
  expect(organizationRemovalError(code('unit_has_active_members'))).toContain('成员');
  expect(organizationRemovalError(code('organization_has_units'))).toContain('部门');
});
it('forecasts blocked, deleted and archived outcomes from the loaded data', () => {
  expect(forecastRemoval(data, { kind: 'unit', id: 'root' }).kind).toBe('blocked');
  expect(forecastRemoval(data, { kind: 'unit', id: 'kid' }).kind).toBe('blocked');
  expect(forecastRemoval(data, { kind: 'unit', id: 'empty' }).kind).toBe('deleted');
  expect(forecastRemoval(data, { kind: 'organization', id: 'o' }).kind).toBe('blocked');
  expect(forecastRemoval({ ...data, units: [unit('gone', null, 'archived')], memberships: [] }, { kind: 'organization', id: 'o' }).kind).toBe('archived');
  expect(forecastRemoval({ ...data, units: [] }, { kind: 'organization', id: 'o' }).kind).toBe('deleted');
});
it('hides archived organizations and units from the tree unless asked', () => {
  const hidden = withoutArchived(data);
  expect(hidden.units.map(row => row.id).sort()).toEqual(['empty', 'kid', 'root']);
  expect(hidden.organizations.map(row => row.id)).toEqual(['o']);
  expect(hidden.memberships.map(row => row.unitId)).toEqual(['kid']);
  expect(organizationTreeRows(hidden, '', new Set()).map(row => row.name)).not.toContain('gone');
  expect(organizationTreeRows(data, '', new Set()).map(row => row.name)).toEqual(expect.arrayContaining(['gone', 'Old']));
});
it('validates the delete and remove responses of the directory client', async () => {
  const request = vi.fn(async (path: string, method?: string) => {
    if (method === 'DELETE') return { status: 'deleted', keycloak_synced: true, ended_memberships: 1, revoked_business_roles: 2, revoked_platform_roles: 0 };
    return { outcome: path.endsWith('/remove') ? 'archived' : 'deleted' };
  });
  const id = '11111111-1111-4111-8111-111111111111';
  const client = new SecurityDirectoryClient({ request } as never, { sessionSnapshot: () => 1, read: () => 'token', recheck: () => undefined } as never);
  expect(await client.deletePerson(id)).toMatchObject({ ended_memberships: 1, revoked_business_roles: 2 });
  expect(request).toHaveBeenCalledWith('/platform-users/' + id, 'DELETE', undefined);
  expect(await client.removeUnit(id)).toEqual({ outcome: 'archived' });
  expect(request).toHaveBeenLastCalledWith('/organization-units/' + id + '/remove', 'POST', {});
  expect(await client.removeOrganization(id)).toEqual({ outcome: 'archived' });
});

import { HttpRepository } from './http';
import { forecastText } from './removal';

it('keeps the open-task count of the 409 body and shows it in the delete message', async () => {
  const id = '11111111-1111-4111-8111-111111111111';
  const fetcher = vi.fn<typeof fetch>().mockImplementation(async () => Response.json({ code: 'person_has_open_tasks', open_tasks: 3 }, { status: 409 }));
  const error = await new HttpRepository('/api', fetcher).request('/platform-users/' + id, 'DELETE').catch(reason => reason);
  expect(error).toBeInstanceOf(HttpResponseError);
  expect(error).toMatchObject({ status: 409, reasonCode: 'person_has_open_tasks', openTasks: 3 });
  expect(personDeleteError(error)).toBe('请先转交其 3 项待办。');
});

it('never promises a definitive delete when only ended-membership history is invisible', () => {
  expect(forecastText({ kind: 'deleted' }, '部门')).toBe('无下级与在岗成员：将删除；如曾有成员记录，将改为归档（以服务器结果为准）。');
  expect(forecastText({ kind: 'blocked', reason: '部门还有有效成员' }, '部门')).toContain('暂时不能删除');
  expect(forecastText({ kind: 'archived' }, '组织')).toContain('预计将归档');
});
