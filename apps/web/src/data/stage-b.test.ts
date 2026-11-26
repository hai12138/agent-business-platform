import { describe, expect, it } from 'vitest';
import { accountTypeLabels } from './security-directory';
import { formOf, recipientsOf } from '../features/NodeNotificationEditor';
import { organizationTreeRows } from './organization-tree';

describe('stage B web helpers', () => {
  it('labels the three account types', () => {
    expect(accountTypeLabels).toEqual({ super_admin: '超级管理员', admin: '管理员', member: '普通用户' });
  });
  it('round-trips the applicant unit leader recipient', () => {
    const form = { ...formOf(null), leader: true };
    expect(recipientsOf(form)).toEqual([{ kind: 'applicant_unit_leader' }]);
    expect(formOf({ enabled: true, recipients: [{ kind: 'applicant_unit_leader' }] }).leader).toBe(true);
  });
  it('carries the unit leader into the tree rows', () => {
    const rows = organizationTreeRows({
      organizations: [{ id: 'o', name: '组织', code: 'O', status: 'enabled' }],
      units: [{ id: 'u', organization_id: 'o', parent_id: null, name: '销售部', code: 'S', status: 'enabled', sort_order: 0, leader_user_id: 'p1' }],
      memberships: [], people: [{ id: 'p1', name: '张三', account: 'zhangsan', status: 'enabled' }],
    }, '', new Set());
    expect(rows.find(row => row.kind === 'unit')?.leaderUserId).toBe('p1');
  });
});
