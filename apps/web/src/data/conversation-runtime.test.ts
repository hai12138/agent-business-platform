import { expect, it } from 'vitest';
import { HttpRepository } from './http';
import { completedActionReceipt, ConversationRuntimeClient } from './conversation-runtime';

const id = 'a1100000-0000-4000-8000-000000000001';
const conversation = { id, owner_id: id, agent_id: id, mode: 'runtime', channel: 'web', title: '采购', revision: 1 };

it('opens and lists only ordinary runtime conversations', async () => {
  const paths: string[] = [];
  const http = new HttpRepository('/api', async (input, init) => {
    paths.push(String(input));
    if (init?.method === 'POST') {
      expect(JSON.parse(String(init.body)).channel).toBe('h5');
      return Response.json({ ...conversation, channel: 'h5' });
    }
    return Response.json([conversation, { ...conversation, id: 'a1100000-0000-4000-8000-000000000002', mode: 'candidate_test' }]);
  });
  const client = new ConversationRuntimeClient(http);
  expect((await client.list()).map(row => row.mode)).toEqual(['runtime']);
  expect((await client.open({ configurationId: id, channel: 'h5', title: '采购', idempotencyKey: 'open-1' })).channel).toBe('h5');
  expect(paths.some(path => path.includes('agent-test-conversations'))).toBe(false);
  expect(paths.some(path => path.endsWith('/v1/conversations'))).toBe(true);
});

it('prepares an offer from the single current projection and confirms it separately', async () => {
  const paths: string[] = [];
  const http = new HttpRepository('/api', async (input, init) => {
    paths.push((init?.method ?? 'GET') + ' ' + String(input));
    const url = String(input);
    if (url.endsWith('/messages')) return Response.json({ id, conversation_id: id, conversation_revision: 2 });
    if (url.endsWith('/interaction')) return Response.json({ choices: [{ capability: { reference: { publication_id: id } }, projections: [{ deployment: { id }, fields: [{ id, label: '申请说明' }] }] }] });
    if (url.endsWith('/action-offers')) return Response.json({ id, integrity_hash: 'ab'.repeat(32), conversation_revision: 3 });
    if (url.endsWith('/confirm')) return Response.json({ id });
    return Response.json({ invocation_ref: id, result: { state: 'pending' } });
  });
  const client = new ConversationRuntimeClient(http);
  const turn = await client.send(id, { expectedRevision: 1, idempotencyKey: 'message-1', text: 'start-process' });
  const interaction = await client.interaction(id, turn.id);
  const offer = await client.prepareOffer(id, turn.id, interaction, { expectedRevision: 2, idempotencyKey: 'offer-1', fields: { [id]: '采购申请' } });
  await client.confirm(offer.id, { offerHash: offer.integrityHash, expectedConversationRevision: offer.conversationRevision, idempotencyKey: 'confirm-1' });
  expect(paths.map(path => path.slice(0, path.indexOf(' ')))).toEqual(['POST', 'GET', 'POST', 'POST']);
  expect(paths.map(path => path.replace(/.*\/v1/, ''))).toEqual([
    '/conversations/' + id + '/messages',
    '/conversations/' + id + '/turns/' + id + '/interaction',
    '/conversations/' + id + '/turns/' + id + '/action-offers',
    '/conversation-action-offers/' + id + '/confirm',
  ]);
  expect(paths.some(path => path.includes('agent-test-conversations') || path.includes('/human-tasks/'))).toBe(false);
});

it('keeps confirmation separate and does not treat a pending receipt as success', async () => {
  const bodies: unknown[] = [];
  const http = new HttpRepository('/api', async (input, init) => {
    bodies.push(init?.body ? JSON.parse(String(init.body)) : undefined);
    return Response.json(String(input).includes('/receipt') ? { invocation_ref: id, result: { state: 'pending' } } : { id, confirmed: true });
  });
  const client = new ConversationRuntimeClient(http);
  await client.confirm(id, { offerHash: 'a'.repeat(64), expectedConversationRevision: 2, idempotencyKey: 'confirm-1' });
  const receipt = await client.receipt(id);
  expect(receipt.state).toBe('pending');
  expect(() => completedActionReceipt(receipt)).toThrow(/尚未成功/);
  expect(bodies[0]).toMatchObject({ confirmed: true, expected_conversation_revision: 2 });
});
