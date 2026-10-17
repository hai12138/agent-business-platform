import { expect, it } from 'vitest';
import { AgentTestPendingStore } from './agent-test-pending';
import type { AgentTestConfiguration } from './agent-runtime-test';

const id = 'a2200000-0000-4000-8000-000000000001', other = 'a2200000-0000-4000-8000-000000000002', digest = 'ab'.repeat(32);
const configuration: AgentTestConfiguration = { id, revision: 2, digest, channels: ['web'], policy: { access: { kind: 'users', user_ids: [id] }, test_audience_user_ids: [id], channels: ['web'] },
  version: { id, agent_id: id, revision: 1, integrity_hash: digest, capabilities: [], actor_id: id, trace_id: id, frozen_at: '2026-10-10T00:00:00Z',
    configuration: { name: 'Synthetic', description: '', instruction: '', model_policy: { resource_id: id, version: '1' }, publication_ids: [], extra_knowledge: [], channel_intent: ['web', 'h5'], router: { mode: 'authorized_intent', ambiguous: 'clarify', no_match: 'clarify' } } } };
function fixture() {
  const rows = new Map<string, string>();
  const storage = { getItem: (key: string) => rows.get(key) ?? null, setItem: (key: string, value: string) => { rows.set(key, value); }, removeItem: (key: string) => { rows.delete(key); } };
  return { rows, storage, store: new AgentTestPendingStore(storage) };
}

it('retains original key across remount without persisting input or authentication material', async () => {
  const { rows, storage, store } = fixture(), input = ' synthetic original input ';
  const first = await store.prepare(configuration, id, 'web', input);
  expect(first.key).toMatch(/^agent-test-/);
  expect([...rows.values()].join()).not.toContain(input.trim());
  expect(Object.keys(first).sort()).toEqual(['channel', 'configurationId', 'digest', 'inputHash', 'key', 'ownerId', 'revision', 'versionId'].sort());
  expect(await new AgentTestPendingStore(storage).prepare(configuration, id, 'web', input.trim())).toEqual(first);
});

it.each(['input', 'revision', 'digest', 'channel'])('rejects a changed %s rather than replacing the retained key', async field => {
  const { store } = fixture(), first = await store.prepare(configuration, id, 'web', 'original');
  const changed = { ...configuration, channels: ['web', 'h5'] as ('web' | 'h5')[], ...(field === 'revision' ? { revision: 3 } : field === 'digest' ? { digest: 'cd'.repeat(32) } : {}) };
  await expect(store.prepare(changed, id, field === 'channel' ? 'h5' : 'web', field === 'input' ? 'replacement' : 'original')).rejects.toMatchObject({ code: 'conflict' });
  expect(store.load(id, configuration.version.id)).toEqual(first);
});

it('partitions by Human and exact Agent version and restores accepted claim readback', async () => {
  const { store } = fixture(), first = await store.prepare(configuration, id, 'web', 'original');
  expect(store.load(other, configuration.version.id)).toBeNull();
  expect(store.load(id, other)).toBeNull();
  store.accepted(first, other);
  expect(store.load(id, configuration.version.id)).toMatchObject({ key: first.key, claimId: other });
  await expect(store.prepare(configuration, id, 'web', 'original')).rejects.toMatchObject({ code: 'conflict' });
  store.clear(id, configuration.version.id);
  expect(store.load(id, configuration.version.id)).toBeNull();
});

it('fails closed when marker cannot be retained or was corrupted', async () => {
  const broken = new AgentTestPendingStore({ getItem: () => null, setItem: () => { throw new Error('storage denied'); }, removeItem: () => undefined });
  await expect(broken.prepare(configuration, id, 'web', 'original')).rejects.toThrow('storage denied');
  const { rows, store } = fixture(), key = 'abp.agent-test.pending.v1:' + id + ':' + id;
  rows.set(key, '{invalid');
  expect(() => store.load(id, id)).toThrowError(expect.objectContaining({ code: 'validation', message: '保留的智能体测试申请无效，不能创建替代申请' }));
  expect([...rows]).toEqual([[key, '{invalid']]);
});

it('two simultaneous prepares cannot replace each other after asynchronous fingerprinting', async () => {
  const { store } = fixture();
  const results = await Promise.allSettled([store.prepare(configuration, id, 'web', 'one'), store.prepare(configuration, id, 'web', 'two')]);
  expect(results.filter(result => result.status === 'fulfilled')).toHaveLength(1);
  expect(results.filter(result => result.status === 'rejected')).toHaveLength(1);
  expect(results.find(result => result.status === 'rejected')).toMatchObject({ status: 'rejected', reason: { code: 'conflict', message: '待核对的测试申请已变化，请重新读取' } });
  expect(store.load(id, configuration.version.id)).toEqual(results.find(result => result.status === 'fulfilled')?.value);
});

it('explicit new-configuration testing retains the old unknown envelope without reusing its evidence', async () => {
  const { store, rows } = fixture(), old = await store.prepare(configuration, id, 'web', 'old input');
  expect(() => store.retainForNewConfiguration(configuration, id)).toThrow('不能替换当前申请');
  const next = { ...configuration, revision: 3, digest: 'cd'.repeat(32) };
  store.retainForNewConfiguration(next, id);
  expect(store.load(id, configuration.version.id)).toBeNull();
  expect([...rows.values()].map(row => JSON.parse(row))).toContainEqual(old);
  const fresh = await store.prepare(next, id, 'web', 'new input');
  expect(fresh.key).not.toBe(old.key); expect(fresh.revision).toBe(3);
  expect([...rows.values()].join()).not.toContain('old input'); expect([...rows.values()].join()).not.toContain('new input');
});
