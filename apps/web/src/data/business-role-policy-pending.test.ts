import { describe, expect, it, vi } from 'vitest';
import { BusinessPolicyPendingJournal, type BusinessPolicyPending, type BusinessPolicyStorage } from './business-role-policy-pending';
const actor = '00000000-0000-4000-8000-000000000001', role = '00000000-0000-4000-8000-000000000002';
const pending: BusinessPolicyPending = { schema_version: 'business-role-policy-pending/1', actor_id: actor, role_id: role, base_version: 7, proposed_digest: 'a'.repeat(64) };
function setup() {
  const values = new Map<string, string>();
  const storage: BusinessPolicyStorage = { getItem: key => values.get(key) ?? null, setItem: (key, value) => { values.set(key, value); }, removeItem: key => { values.delete(key); } };
  return { values, storage, journal: new BusinessPolicyPendingJournal(() => storage) };
}
describe('minimal durable Business policy pending journal', () => {
  it('persists exactly five closed fields and never stores rule bodies or ordinary input', () => {
    const f = setup(); f.journal.write(pending);
    expect(f.journal.read(actor, role)).toEqual(pending);
    expect([...f.values.values()]).toEqual([JSON.stringify(pending)]);
    expect(Object.keys(JSON.parse([...f.values.values()][0]))).toEqual(['schema_version', 'actor_id', 'role_id', 'base_version', 'proposed_digest']);
    expect(() => f.journal.write(pending)).toThrow('不能发出');
    f.journal.clear(pending); expect(f.values.size).toBe(0);
  });
  it.each([
    '{', 'null', '[]', JSON.stringify({ ...pending, credential: 'forbidden' }), JSON.stringify({ ...pending, schema_version: 'wrong' }),
    JSON.stringify({ ...pending, actor_id: role }), JSON.stringify({ ...pending, role_id: actor }),
    JSON.stringify({ ...pending, base_version: -1 }), JSON.stringify({ ...pending, base_version: Number.MAX_SAFE_INTEGER }),
    JSON.stringify({ ...pending, base_version: 1.1 }), JSON.stringify({ ...pending, proposed_digest: 'a' }), ' '.repeat(1025),
  ])('keeps malformed storage locked instead of dropping it (%#)', raw => {
    const f = setup(); f.journal.write(pending); const key = [...f.values.keys()][0]; f.values.set(key, raw);
    expect(() => f.journal.read(actor, role)).toThrow('不能发出'); expect(() => f.journal.write(pending)).toThrow('不能发出');
    expect(f.values.get(key)).toBe(raw);
  });
  it('isolates stable actor and role keys and never removes another owner pending', () => {
    const f = setup(); f.journal.write(pending);
    const other = { ...pending, actor_id: role, role_id: actor }; f.journal.write(other);
    f.journal.clear(other); expect(f.journal.read(actor, role)).toEqual(pending);
  });
  it.each(['get', 'set', 'silent set', 'readback'])('fails closed when storage %s is unavailable or ineffective', kind => {
    const f = setup();
    if (kind === 'get') vi.spyOn(f.storage, 'getItem').mockImplementation(() => { throw new Error(); });
    if (kind === 'set') vi.spyOn(f.storage, 'setItem').mockImplementation(() => { throw new Error(); });
    if (kind === 'silent set') vi.spyOn(f.storage, 'setItem').mockImplementation(() => {});
    if (kind === 'readback') vi.spyOn(f.storage, 'getItem').mockReturnValueOnce(null).mockReturnValue('mismatch');
    expect(() => f.journal.write(pending)).toThrow('不能发出');
  });
  it('retains an unremovable or replaced pending record', () => {
    const f = setup(); f.journal.write(pending);
    vi.spyOn(f.storage, 'removeItem').mockImplementation(() => {});
    expect(() => f.journal.clear(pending)).toThrow('不能发出');
    expect(f.journal.read(actor, role)).toEqual(pending);
    expect(() => f.journal.clear({ ...pending, proposed_digest: 'b'.repeat(64) })).toThrow('不能发出');
  });
});
