import { expect, it, vi } from 'vitest';
import { ConversationOpeningJournal, type PendingOpening } from './conversation-opening';
import { ConversationRuntimeClient } from './conversation-runtime';

const id = 'a1100000-0000-4000-8000-000000000001', other = 'a1100000-0000-4000-8000-000000000002';
const pending: PendingOpening = { owner: id, agent: other, channel: 'web', key: 'open-' + id };
const conversation = { id, ownerId: id, agentId: other, mode: 'runtime' as const, channel: 'web' as const, title: 'Synthetic', revision: 1 };
function setup() {
  const rows = new Map<string, string>();
  const storage = { getItem: (key: string) => rows.get(key) ?? null, setItem: (key: string, value: string) => { rows.set(key, value); }, removeItem: (key: string) => { rows.delete(key); } };
  return { journal: new ConversationOpeningJournal(storage), storage, rows };
}
it('retains only request identities and restores them across reload without a write', () => {
  const { journal, storage, rows } = setup(); journal.begin(pending);
  expect([...rows.values()]).toEqual([JSON.stringify(pending)]);
  expect(new ConversationOpeningJournal(storage).read(id, 'web')).toEqual(pending);
  expect(() => journal.begin({ ...pending, key: 'open-' + other })).toThrow('请先核实原会话');
  expect(journal.read(other, 'web')).toBeUndefined(); expect(journal.read(id, 'h5')).toBeUndefined();
  journal.verify(pending, conversation); journal.clear(pending); expect(rows.size).toBe(0);
});
it('does not clear a different or corrupted pending request', () => {
  const { journal, rows } = setup(); journal.begin(pending);
  expect(() => journal.clear({ ...pending, key: 'open-' + other })).toThrow();
  rows.set([...rows.keys()][0], JSON.stringify({ ...pending, owner: other }));
  expect(() => journal.read(id, 'web')).toThrow(); expect(rows.size).toBe(1);
});
it.each([{ ownerId: other }, { agentId: id }, { channel: 'h5' as const }])('rejects a mismatched original receipt %o', patch => {
  const { journal } = setup(); journal.begin(pending);
  expect(() => journal.verify(pending, { ...conversation, ...patch })).toThrow();
  expect(journal.read(id, 'web')).toEqual(pending);
});
it('fails before submitting if storage did not persist and retains failed clear', () => {
  const { journal, storage } = setup();
  const set = vi.spyOn(storage, 'setItem').mockImplementation(() => {});
  expect(() => journal.begin(pending)).toThrow(); set.mockRestore(); journal.begin(pending);
  vi.spyOn(storage, 'removeItem').mockImplementation(() => {});
  expect(() => journal.clear(pending)).toThrow(); expect(journal.read(id, 'web')).toEqual(pending);
});
it('uses the routed open transport and GET recovery without changing the original request', async () => {
  const request = vi.fn().mockResolvedValue({ id, owner_id: id, agent_id: other, mode: 'runtime', channel: 'web', title: 'Synthetic', revision: 1 });
  const client = new ConversationRuntimeClient({ request });
  await client.openReleased({ agentId: other, configurationId: id, channel: 'web', title: 'Synthetic', idempotencyKey: pending.key });
  await client.recoverOpening(pending.key);
  expect(request.mock.calls).toEqual([
    ['/release-center/conversations', 'POST', { agent_id: other, fallback_configuration_id: id, channel: 'web', title: 'Synthetic', idempotency_key: pending.key }],
    ['/release-center/conversation-receipts/' + pending.key],
  ]);
  await expect(client.recoverOpening('../another-route')).rejects.toThrow(); expect(request).toHaveBeenCalledTimes(2);
});
