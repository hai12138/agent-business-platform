import { expect, it } from 'vitest';
import { ConversationRuntimeClient } from './conversation-runtime';
import { HttpRepository } from './http';

const id = 'a1100000-0000-4000-8000-000000000001';
const other = 'a1100000-0000-4000-8000-000000000002';
const digest = 'ab'.repeat(32);
const offer = { id, integrity_hash: digest, conversation_id: id, turn_id: id, owner_id: id, conversation_revision: 2,
  request: { publication_id: id, target: { kind: 'start', deployment_id: id }, fields: { [id]: false }, expected_conversation_revision: 2, idempotency_key: 'offered-once' } };
const confirmation = { id, offer_id: id, offer_hash: digest, conversation_id: id, turn_id: id, owner_id: id, execution_id: id,
  request: { offer_hash: digest, expected_conversation_revision: 2, confirmed: true, idempotency_key: 'retained-confirm-key' } };
const receipt = { invocation_ref: id, execution_id: id, mode: 'action', result: { kind: 'action', state: 'succeeded' } };

it('recovers persisted messages, exact confirmation and completed receipt with GET only', async () => {
  const methods: string[] = [];
  const client = new ConversationRuntimeClient(new HttpRepository('/api', async (input, init) => {
    methods.push(init?.method ?? 'GET');
    if (String(input).includes('/messages?')) return Response.json([{ id, conversation_id: id, turn_id: id, owner_id: id, role: 'user', text: '已发送的真实请求' }]);
    return Response.json({ conversation_id: id, turn_id: id, next_offset: null, items: [{ kind: 'action', offer, confirmation, receipt }] });
  }));
  expect(await client.messages(id, id)).toEqual([{ id, turnId: id, text: '已发送的真实请求' }]);
  const operations = await client.operations(id, id, id);
  expect(operations).toHaveLength(1);
  expect(operations[0]).toMatchObject({ kind: 'action', confirmationId: id, confirmationKey: 'retained-confirm-key', receipt: { invocationId: id, state: 'succeeded' }, offer: { integrityHash: digest, request: { fields: { [id]: false } } } });
  expect(methods).toEqual(['GET', 'GET']);
});

it('follows sparse operation pages and never invents a confirmation for an unconfirmed offer', async () => {
  const paths: string[] = [];
  const client = new ConversationRuntimeClient({ request: async path => {
    paths.push(path);
    return { conversation_id: id, turn_id: id, next_offset: paths.length === 1 ? 100 : null,
      items: paths.length === 1 ? [] : [{ kind: 'action', offer, confirmation: null, receipt: null }] };
  } });
  const operations = await client.operations(id, id, id);
  expect(paths).toHaveLength(2);
  expect(paths[1]).toContain('offset=100');
  expect(operations[0]).not.toHaveProperty('confirmationId');
});

it.each(['owner', 'turn', 'offer_hash', 'receipt'])('rejects foreign %s associations during recovery', async mismatch => {
  const item = { kind: 'action', offer: structuredClone(offer), confirmation: structuredClone(confirmation), receipt: structuredClone(receipt) };
  if (mismatch === 'owner') item.offer.owner_id = other;
  if (mismatch === 'turn') item.offer.turn_id = other;
  if (mismatch === 'offer_hash') item.confirmation.offer_hash = 'cd'.repeat(32);
  if (mismatch === 'receipt') item.receipt.invocation_ref = other;
  const client = new ConversationRuntimeClient({ request: async () => ({ conversation_id: id, turn_id: id, next_offset: null, items: [item] }) });
  await expect(client.operations(id, id, id)).rejects.toMatchObject({ code: 'validation' });
});

it('rejects another owner message and repeating pagination instead of partial recovery', async () => {
  const client = new ConversationRuntimeClient({ request: async path => path.includes('/messages?')
    ? [{ id, conversation_id: id, turn_id: id, owner_id: other, role: 'user', text: '不可显示' }]
    : { conversation_id: id, turn_id: id, items: [], next_offset: 0 } });
  await expect(client.messages(id, id)).rejects.toMatchObject({ code: 'validation' });
  await expect(client.operations(id, id, id)).rejects.toMatchObject({ code: 'validation' });
});
