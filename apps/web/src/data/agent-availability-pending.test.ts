import { expect, it } from 'vitest';
import { AgentAvailabilityJournal } from './agent-availability-pending';
import type { AgentTestConfiguration } from './agent-runtime-test';

const id = (n: number) => 'a8620000-0000-4000-8000-' + String(n).padStart(12, '0');
const config = { id: id(1), revision: 2, digest: 'a'.repeat(64), version: { id: id(2), integrity_hash: 'b'.repeat(64) } } as AgentTestConfiguration;
const reference = { resultId: id(3), lineage: null };
function setup() {
  const rows = new Map<string, string>();
  const storage = { getItem: (key: string) => rows.get(key) ?? null, setItem: (key: string, value: string) => { rows.set(key, value); }, removeItem: (key: string) => { rows.delete(key); } };
  return { rows, storage, journal: new AgentAvailabilityJournal(() => storage) };
}
it('retains only bounded provenance across reopen and isolates actor/version', () => {
  const { rows, storage, journal } = setup(), pending = journal.begin(id(4), config, 'deploy', null, reference);
  expect(new AgentAvailabilityJournal(() => storage).read(id(4), config)).toEqual(pending);
  expect(journal.read(id(5), config)).toBeUndefined();
  expect(journal.read(id(4), { ...config, version: { ...config.version, id: id(6) } })).toBeUndefined();
  expect([...rows.values()][0]).not.toMatch(/input|credential|token|instruction/);
  expect(() => journal.begin(id(4), config, 'deploy', null, reference)).toThrow();
});
it('configuration drift retains the old operation rather than releasing it', () => {
  const { journal } = setup(), pending = journal.begin(id(4), config, 'deploy', null, reference);
  expect(journal.read(id(4), { ...config, revision: 3, digest: 'c'.repeat(64) })).toEqual(pending);
});
it('a late controller cannot clear a newer submitted operation', () => {
  const { journal } = setup(), first = journal.begin(id(4), config, 'deploy', null, reference);
  journal.clear(first, config);
  const second = journal.begin(id(4), config, 'deploy', null, reference);
  expect(second.requestId).not.toBe(first.requestId);
  expect(() => journal.clear(first, config)).toThrow();
  expect(journal.read(id(4), config)).toEqual(second);
});
it.each(['extra', 'digest', 'actor', 'result', 'large'])('rejects corrupt journal %s without overwriting it', scenario => {
  const { rows, journal } = setup(); journal.begin(id(4), config, 'deploy', null, reference);
  const key = [...rows.keys()][0], row = JSON.parse(rows.get(key)!) as Record<string, unknown>;
  if (scenario === 'extra') row.input = 'not permitted';
  if (scenario === 'digest') row.digest = 'invalid';
  if (scenario === 'actor') row.actorId = id(5);
  if (scenario === 'result') row.reference = { resultId: 'invalid', lineage: null };
  rows.set(key, scenario === 'large' ? 'x'.repeat(4097) : JSON.stringify(row));
  const before = rows.get(key);
  expect(() => journal.read(id(4), config)).toThrow();
  expect(() => journal.begin(id(4), config, 'deploy', null, reference)).toThrow();
  expect(rows.get(key)).toBe(before);
});
it.each(['read', 'write', 'verify'])('storage %s failure refuses submission metadata', scenario => {
  const { storage } = setup();
  if (scenario === 'read') storage.getItem = () => { throw new Error('denied'); };
  if (scenario === 'write') storage.setItem = () => { throw new Error('denied'); };
  if (scenario === 'verify') storage.setItem = () => {};
  expect(() => new AgentAvailabilityJournal(() => storage).begin(id(4), config, 'deploy', null, reference)).toThrow();
});
