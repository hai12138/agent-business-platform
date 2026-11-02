import { expect, it, vi } from 'vitest';
import { PublicationPendingJournal } from './business-publication-pending';
import type { BusinessTestCandidate } from './business-test-publication';
const id = (n: number) => 'a6700000-0000-4000-8000-' + String(n).padStart(12, '0');
function fixture() {
  const values = new Map<string, string>();
  const storage = { getItem: vi.fn((key: string) => values.get(key) ?? null), setItem: vi.fn((key: string, value: string) => { values.set(key, value); }), removeItem: vi.fn((key: string) => { values.delete(key); }) };
  const candidate = { id: id(1), mapping: { business_id: id(2), business_version_id: id(3) }, digest: 'a'.repeat(64) } as BusinessTestCandidate;
  const pub = { id: id(5), candidate_id: candidate.id, test_id: id(6), revision: 1, enabled: true, published_by: id(4), published_at: 'now' };
  return { values, storage, candidate, pub, actor: id(4), journal: new PublicationPendingJournal(() => storage) };
}
it('stores only actor/exact candidate/digest/request and optional receipt metadata', () => {
  const f = fixture(), pending = f.journal.begin(f.actor, f.candidate, 'publish');
  expect(f.journal.read(f.actor, f.candidate)).toEqual(pending);
  expect(f.journal.read(id(99), f.candidate)).toBeUndefined();
  expect(() => f.journal.begin(f.actor, f.candidate, 'publish')).toThrow();
  const accepted = f.journal.accepted(pending, f.candidate, f.pub);
  expect(accepted.publication).toEqual({ id: f.pub.id, test_id: f.pub.test_id, revision: 1 });
  expect([...f.values.values()].join()).not.toContain('published_by');
  f.journal.clear(accepted, f.candidate); expect(f.values.size).toBe(0);
});
it('never clears or overwrites a different in-flight intent after a delayed response', () => {
  const f = fixture(), first = f.journal.begin(f.actor, f.candidate, 'publish');
  f.journal.clear(first, f.candidate);
  const second = f.journal.begin(f.actor, f.candidate, 'disable', f.pub);
  expect(() => f.journal.clear(first, f.candidate)).toThrow();
  expect(() => f.journal.accepted(first, f.candidate, f.pub)).toThrow();
  expect(f.journal.read(f.actor, f.candidate)).toEqual(second);
});
it.each(['digest', 'candidate', 'extra', 'malformed'] as const)('fails closed on %s recovery corruption', mutation => {
  const f = fixture(); f.journal.begin(f.actor, f.candidate, 'publish');
  const [key, raw] = [...f.values][0], row = JSON.parse(raw);
  if (mutation === 'digest') row.digest = 'b'.repeat(64);
  if (mutation === 'candidate') row.candidate_id = id(98);
  if (mutation === 'extra') row.token = 'forbidden';
  f.values.set(key, mutation === 'malformed' ? '[' : JSON.stringify(row));
  expect(() => f.journal.read(f.actor, f.candidate)).toThrow('禁止重新提交');
  expect(() => f.journal.begin(f.actor, f.candidate, 'publish')).toThrow();
});
it.each(['getItem', 'setItem', 'removeItem'] as const)('contains %s failure without exposing storage contents', method => {
  const f = fixture(), pending = method === 'removeItem' ? f.journal.begin(f.actor, f.candidate, 'publish') : undefined;
  f.storage[method].mockImplementation(() => { throw new Error('private contents'); });
  expect(() => pending ? f.journal.clear(pending, f.candidate) : f.journal.begin(f.actor, f.candidate, 'publish')).toThrow('无法安全核对');
});
it('checks write/readback before dispatch and preserves a marker if removal does not persist', () => {
  const f = fixture(); f.storage.setItem.mockImplementationOnce(() => {});
  expect(() => f.journal.begin(f.actor, f.candidate, 'publish')).toThrow();
  const pending = f.journal.begin(f.actor, f.candidate, 'publish');
  f.storage.removeItem.mockImplementationOnce(() => {});
  expect(() => f.journal.clear(pending, f.candidate)).toThrow(); expect(f.journal.read(f.actor, f.candidate)).toEqual(pending);
});
