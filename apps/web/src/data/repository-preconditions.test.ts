import { expect, it } from 'vitest';
import { MockRepository } from './mock';

it('rejects an atomic command after a read-only dependency changes in another workspace, without applying its writes', async () => {
  const values = new Map<string, string>();
  const storage = { getItem: (key: string) => values.get(key) ?? null, setItem: (key: string, value: string) => { values.set(key, value); } };
  const first = new MockRepository(storage), second = new MockRepository(storage);
  const actor = await first.get('users', 'u1'), channel = await first.get('channels', 'channel1');
  await second.update({ ...actor, status: 'disabled' });
  const command = {
    checks: [{ module: actor.module, id: actor.id, revision: actor.revision }],
    updates: [{ ...channel, name: 'must not be saved' }],
    creates: [{ module: 'audit' as const, id: 'precondition-receipt', input: { name: 'receipt', description: '', fields: {} } }],
  };
  await expect(first.commit(command)).rejects.toThrow('修订');
  expect(await first.get('channels', channel.id)).toEqual(channel);
  await expect(first.get('audit', 'precondition-receipt')).rejects.toThrow('不存在');
  expect((await first.get('users', actor.id)).status).toBe('disabled');
});

it('keeps read-only dependency revisions unchanged on a successful checked commit', async () => {
  const repository = new MockRepository();
  const actor = await repository.get('users', 'u1');
  const result = await repository.commit({
    checks: [{ module: actor.module, id: actor.id, revision: actor.revision }], updates: [],
    creates: [{ module: 'audit', id: 'checked-receipt', input: { name: 'receipt', description: '', fields: {} } }],
  });
  expect(result.updated).toEqual([]);
  expect(result.created.map(row => row.id)).toEqual(['checked-receipt']);
  expect(await repository.get('users', actor.id)).toEqual(actor);
});

it('fails closed when a checked dependency no longer exists, retaining all other facts', async () => {
  const repository = new MockRepository();
  const dependency = await repository.get('users', 'u4'), channel = await repository.get('channels', 'channel1');
  await repository.remove(dependency);
  await expect(repository.commit({
    checks: [{ module: dependency.module, id: dependency.id, revision: dependency.revision }],
    updates: [{ ...channel, name: 'must not be saved' }], creates: [],
  })).rejects.toThrow('不存在');
  expect(await repository.get('channels', channel.id)).toEqual(channel);
});
