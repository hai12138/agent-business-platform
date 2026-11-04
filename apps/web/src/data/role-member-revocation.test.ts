import { describe, expect, it, vi } from 'vitest';
import type { RecordModel } from './contracts';
import type { RoleAssignmentDto } from './http';
import { RoleMemberRevocation } from './role-member-revocation';

const role: RecordModel = { id: 'role', module: 'business-roles', name: 'Test', status: 'enabled', source: 'api', revision: 1, updatedAt: '', description: '', fields: {}, links: [] };
const row: RoleAssignmentDto = { id: 'assignment', role_id: role.id, role_kind: 'business', platform_user_id: 'human', status: 'active', created_at: '', updated_at: '', revoked_at: null };
const terminal: RoleAssignmentDto = { ...row, status: 'disabled', revoked_at: '2026-11-04T00:00:00Z' };
function fixture() {
  const values = new Map<string, string>();
  const storage = { getItem: (key: string) => values.get(key) ?? null, setItem: (key: string, value: string) => { values.set(key, value); }, removeItem: (key: string) => { values.delete(key); } };
  const port = { revoke: vi.fn().mockResolvedValue(terminal), assignments: vi.fn().mockResolvedValue([terminal]) };
  return { values, storage, port, controller: new RoleMemberRevocation(role, port, storage) };
}
describe('exact role membership revocation', () => {
  it('requires a current active relationship, explicit confirmation and one command even on double click', async () => {
    const f = fixture();await f.controller.submit();expect(f.port.revoke).not.toHaveBeenCalled();
    expect(() => f.controller.select({ ...row, role_id: 'other' })).toThrow();
    expect(() => f.controller.select(terminal)).toThrow();
    f.controller.select(row);await Promise.all([f.controller.submit(), f.controller.submit()]);
    expect(f.port.revoke).toHaveBeenCalledExactlyOnceWith(role, row.id);
    expect(f.controller.snapshot()).toMatchObject({ phase: 'done', assignmentId: row.id });expect(f.values.size).toBe(0);
  });
  it('retains a lost reply through reload and recovers by GET without repeating DELETE', async () => {
    const f = fixture();f.port.revoke.mockRejectedValue(new Error('connection lost'));
    f.controller.select(row);await f.controller.submit();expect(f.controller.snapshot().phase).toBe('unknown');
    const reopened = new RoleMemberRevocation(role, f.port, f.storage);
    expect(reopened.snapshot()).toMatchObject({ phase: 'unknown', assignmentId: row.id });
    reopened.select({ ...row, id: 'new-assignment' });await reopened.submit();await reopened.recover();
    expect(f.port.revoke).toHaveBeenCalledTimes(1);expect(f.port.assignments).toHaveBeenCalledExactlyOnceWith(role);
    expect(reopened.snapshot().phase).toBe('done');expect(f.values.size).toBe(0);
  });
  it.each(['missing', 'other-role', 'read-failed', 'reassigned'])('keeps %s evidence unresolved and never confuses a new relationship with the original', async kind => {
    const f = fixture();f.port.revoke.mockRejectedValue(new Error('lost'));f.controller.select(row);await f.controller.submit();
    f.port.assignments.mockResolvedValue(kind === 'missing' ? [] : kind === 'other-role' ? [{ ...terminal, role_id: 'other' }] : [{ ...terminal, id: 'different' }]);
    if (kind === 'read-failed') f.port.assignments.mockRejectedValue(new Error('403'));
    await f.controller.recover();await f.controller.submit();
    expect(f.controller.snapshot().phase).toBe('unknown');expect(f.port.revoke).toHaveBeenCalledTimes(1);expect(f.values.size).toBe(1);
  });
  it('reports an active readback without claiming revocation or automatically repeating the idempotent command', async () => {
    const f = fixture();f.port.revoke.mockRejectedValue(new Error('denied'));f.controller.select(row);await f.controller.submit();
    f.port.assignments.mockResolvedValue([row]);await f.controller.recover();await f.controller.submit();
    expect(f.controller.snapshot()).toMatchObject({ phase: 'done', message: '读取时该成员关系仍有效。' });
    expect(f.port.revoke).toHaveBeenCalledTimes(1);expect(f.values.size).toBe(0);
  });
  it('cancel does not revoke or create a recovery marker', async () => {
    const f = fixture();f.controller.select(row);f.controller.cancel();await f.controller.submit();
    expect(f.port.revoke).not.toHaveBeenCalled();expect(f.values.size).toBe(0);
  });
});
