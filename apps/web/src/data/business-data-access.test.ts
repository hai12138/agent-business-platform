import { describe, expect, it, vi } from 'vitest';
import { DataError } from './contracts';
import { duplicateSubject, duplicateSubjectMessage, loadDataAccess, saveDataAccess, type DataAccessRule } from './business-data-access';

const business = 'a9000000-0000-4000-8000-000000000001';
const person = { kind: 'person' as const, user_ids: ['a9000000-0000-4000-8000-000000000002'] };
const unit = { kind: 'org_unit' as const, unit_ids: ['a9000000-0000-4000-8000-000000000003'], include_descendants: true };
const rule = (subject: DataAccessRule['subject'], scope: DataAccessRule['scope'] = 'participants', fields: DataAccessRule['fields'] = 'own_nodes'): DataAccessRule => ({ subject, scope, fields });

describe('business data access rules (version-free)', () => {
  it('reads and saves through the data-access route with the expected version and plain rules', async () => {
    const rules = [rule(person), rule(unit, 'all', 'all_nodes')];
    const request = vi.fn().mockResolvedValueOnce({ version: 4, rules }).mockResolvedValueOnce({ version: 5, rules: [] }).mockResolvedValueOnce({ version: 6, rules });
    const state = await loadDataAccess(business, { request });
    expect(request).toHaveBeenCalledWith('/businesses/' + business + '/data-access');
    expect(state).toEqual({ version: 4, rules });
    const saved = await saveDataAccess(business, state, [], { request });
    expect(request).toHaveBeenLastCalledWith('/businesses/' + business + '/data-access', 'PUT', { expected_version: 4, rules: [] });
    expect(saved).toEqual({ version: 5, rules: [] });
    await saveDataAccess(business, state, rules, { request });
    expect(request).toHaveBeenLastCalledWith('/businesses/' + business + '/data-access', 'PUT', { expected_version: 4, rules });
  });

  it('refuses two rules for the same person or department before sending', async () => {
    expect(duplicateSubject([rule(person), rule(person, 'all', 'all_nodes')])).toBe(true);
    expect(duplicateSubject([rule(person), rule(unit)])).toBe(false);
    const request = vi.fn();
    await expect(saveDataAccess(business, { version: 1, rules: [] }, [rule(person), rule(person, 'all')], { request })).rejects.toThrow(duplicateSubjectMessage);
    expect(request).not.toHaveBeenCalled();
  });

  it('rejects a response that breaks the contract and surfaces version conflicts', async () => {
    await expect(loadDataAccess(business, { request: vi.fn().mockResolvedValue({ rules: [] }) })).rejects.toThrow('数据权限响应');
    const conflict = new DataError('conflict', '版本冲突');
    await expect(saveDataAccess(business, { version: 1, rules: [] }, [], { request: vi.fn().mockRejectedValue(conflict) })).rejects.toBe(conflict);
  });
});

it('explains that data access needs a frozen version instead of a silent empty save', async () => {
  const { saveDataAccess, frozenVersionRequiredMessage } = await import('./business-data-access');
  const { HttpResponseError } = await import('./contracts');
  const port = { request: async () => { throw new HttpResponseError(409, 'conflict', '服务请求失败（409）', 'data_access_requires_frozen_version'); } };
  const rule = { subject: { kind: 'person', user_ids: ['11111111-1111-4111-8111-111111111111'] }, scope: 'all', fields: 'all_nodes' } as never;
  await expect(saveDataAccess('22222222-2222-4222-8222-222222222222', { version: 1, rules: [] }, [rule], port as never)).rejects.toThrow(frozenVersionRequiredMessage);
});
