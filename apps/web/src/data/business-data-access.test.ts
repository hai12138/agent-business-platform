import { describe, expect, it, vi } from 'vitest';
import { DataError } from './contracts';
import { loadDataAccess, policiesOf, saveDataAccess, stateOf, type SubjectPolicyRow } from './business-data-access';

const business = 'a9000000-0000-4000-8000-000000000001';
const person = { kind: 'person' as const, user_ids: ['a9000000-0000-4000-8000-000000000002'] };
const unit = { kind: 'org_unit' as const, unit_ids: ['a9000000-0000-4000-8000-000000000003'], include_descendants: true };
const row = (extra: Partial<SubjectPolicyRow>): SubjectPolicyRow => ({ id: crypto.randomUUID(), subject: person, action: 'read', resource_type: 'business_resource', effect: 'allow', data_scope: 'instance_participant', field_scope: 'own_nodes', resource_ids: [], environment: 'TEST', business_version_id: null, valid_from_version: 1, ...extra });

describe('business data access rules', () => {
  it('splits managed read rules from every other policy row', () => {
    const other = row({ effect: 'deny' }), org = row({ data_scope: 'organization' }), tasks = row({ resource_type: 'human_task' });
    const state = stateOf(7, [row({}), row({ subject: unit, data_scope: 'all', field_scope: 'all_nodes' }), other, org, tasks]);
    expect(state.version).toBe(7);
    expect(state.rules).toEqual([{ subject: person, scope: 'participant', fields: 'own_nodes' }, { subject: unit, scope: 'all', fields: 'all_nodes' }]);
    expect(state.foreign).toEqual([other, org, tasks]);
  });

  it('writes foreign rows unchanged plus one allow-read row per rule', () => {
    const other = row({ effect: 'deny', business_version_id: 'a9000000-0000-4000-8000-000000000009' });
    const policies = policiesOf([{ subject: unit, scope: 'all', fields: 'all_nodes' }, { subject: person, scope: 'participant', fields: 'own_nodes' }], [other]);
    expect(policies).toHaveLength(3);
    expect(policies[0]).toMatchObject({ effect: 'deny', business_version_id: 'a9000000-0000-4000-8000-000000000009' });
    expect(policies[1]).toEqual({ subject: unit, action: 'read', resource_type: 'business_resource', effect: 'allow', data_scope: 'all', field_scope: 'all_nodes', resource_ids: [], environment: 'TEST', business_version_id: null });
    expect(policies[2]).toMatchObject({ data_scope: 'instance_participant', field_scope: 'own_nodes' });
    expect(JSON.stringify(policies)).not.toContain('"id"');
  });

  it('reads and saves through the subject-policies route with the expected version', async () => {
    const request = vi.fn().mockResolvedValueOnce({ policy_version: 4, policies: [row({})] }).mockResolvedValueOnce({ policy_version: 5, policies: [] });
    const state = await loadDataAccess(business, { request });
    expect(request).toHaveBeenCalledWith('/access/subject-policies/' + business);
    const saved = await saveDataAccess(business, state, [], { request });
    expect(request).toHaveBeenLastCalledWith('/access/subject-policies/' + business, 'PUT', { expected_version: 4, policies: [] });
    expect(saved.version).toBe(5);
  });

  it('rejects a response that breaks the contract and surfaces version conflicts', async () => {
    await expect(loadDataAccess(business, { request: vi.fn().mockResolvedValue({ policies: [] }) })).rejects.toThrow('数据权限响应');
    const conflict = new DataError('conflict', '版本冲突');
    await expect(saveDataAccess(business, { version: 1, rules: [], foreign: [] }, [], { request: vi.fn().mockRejectedValue(conflict) })).rejects.toBe(conflict);
  });
});
