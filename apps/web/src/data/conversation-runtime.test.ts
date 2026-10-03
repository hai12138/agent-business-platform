import { expect, it } from 'vitest';
import { HttpRepository } from './http';
import { completedActionReceipt, ConversationRuntimeClient, ConversationActionSubmission } from './conversation-runtime';
import type { RuntimeField } from './workflow-runtime-contract';

const id = 'a1100000-0000-4000-8000-000000000001';
const conversation = { id, owner_id: id, agent_id: id, mode: 'runtime', channel: 'web', title: '采购', revision: 1 };
const validation = { minimum: null, maximum: null, min_length: null, max_length: null, choices: [] };
const textField: RuntimeField = { id, label: '申请说明', section: '申请', field_type: 'text', required: true, readonly: false, validation, value: null };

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

it('rejects foreign Conversation, accepted Turn and Action receipt responses before displaying their facts', async () => {
  const foreignId = 'a1100000-0000-4000-8000-000000000099';
  const client = new ConversationRuntimeClient(new HttpRepository('/api', async input => {
    if (String(input).endsWith('/messages')) return Response.json({ id, conversation_id: foreignId, conversation_revision: 2 });
    if (String(input).endsWith('/receipt')) return Response.json({ invocation_ref: foreignId, result: { state: 'succeeded' } });
    return Response.json({ ...conversation, id: foreignId });
  }));
  await expect(client.get(id)).rejects.toMatchObject({ code: 'validation' });
  await expect(client.send(id, { expectedRevision: 2, idempotencyKey: 'same-turn', text: '当前会话输入' })).rejects.toMatchObject({ code: 'validation' });
  await expect(client.receipt(id)).rejects.toMatchObject({ code: 'validation' });
});

it('prepares an offer from the single current projection and confirms it separately', async () => {
  const paths: string[] = [];
  const http = new HttpRepository('/api', async (input, init) => {
    paths.push((init?.method ?? 'GET') + ' ' + String(input));
    const url = String(input);
    if (url.endsWith('/messages')) return Response.json({ id, conversation_id: id, conversation_revision: 2 });
    if (url.endsWith('/interaction')) return Response.json({ choices: [{ capability: { reference: { publication_id: id } }, projections: [{ deployment: { id }, fields: [textField] }] }] });
    if (url.endsWith('/action-offers')) return Response.json({ id, conversation_id: id, turn_id: id, integrity_hash: 'ab'.repeat(32), conversation_revision: 2, request: JSON.parse(String(init?.body)) });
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

it('preserves declared field types, values and validation in ordinary action projections', async () => {
  const fields = [
    { ...textField, field_type: 'integer', value: 4, validation: { ...validation, minimum: 1, maximum: 8 } },
    { ...textField, id: 'a1100000-0000-4000-8000-000000000002', field_type: 'boolean', value: false, readonly: true },
  ];
  const client = new ConversationRuntimeClient(new HttpRepository('/api', async () => Response.json({
    choices: [{ capability: { reference: { publication_id: id } }, projections: [{ deployment: { id }, fields }] }],
  })));
  expect((await client.interaction(id, id)).fields).toEqual(fields);
});

it('prepares typed Task input with the declared reason and target and retains the server snapshot', async () => {
  const targetId = 'a1100000-0000-4000-8000-000000000003';
  const fields = [{ ...textField, field_type: 'integer', value: 2 }];
  const prepared = {
    publication_id: id, target: { kind: 'task_action', task_id: id }, expected_task_revision: 4,
    fields: { [id]: 6 }, target_user_id: targetId, comment: '交给当前允许的处理人',
    expected_conversation_revision: 2, idempotency_key: 'task-offer-1',
  };
  let submitted: unknown;
  const client = new ConversationRuntimeClient(new HttpRepository('/api', async (input, init) => {
    if (String(input).endsWith('/interaction')) return Response.json({ choices: [{
      capability: { reference: { publication_id: id } }, projections: [{
        task: { id, instance_id: id, revision: 4 }, fields,
        actions: [{ action: 'transfer', enabled: true, confirmation: true, requires_reason: true, requires_input: false, eligible_target_ids: [targetId], failure: null }],
      }],
    }] });
    submitted = JSON.parse(String(init?.body));
    return Response.json({ id, conversation_id: id, turn_id: id, integrity_hash: 'ab'.repeat(32), conversation_revision: 2, request: prepared });
  }));
  const view = await client.interaction(id, id);
  const offer = await client.prepareOffer(id, id, view, {
    expectedRevision: 2, idempotencyKey: 'task-offer-1', fields: { [id]: 6 },
    comment: '交给当前允许的处理人', targetUserId: targetId,
  });
  expect(submitted).toEqual(prepared);
  expect(offer.request).toEqual(prepared);
  expect(offer.conversationId).toBe(id);
  expect(offer.turnId).toBe(id);
});

it('does not submit readonly or undeclared action fields', async () => {
  let writes = 0;
  const readonlyId = 'a1100000-0000-4000-8000-000000000002';
  const client = new ConversationRuntimeClient(new HttpRepository('/api', async (input, init) => {
    if (String(input).endsWith('/interaction')) return Response.json({ choices: [{ capability: { reference: { publication_id: id } }, projections: [{ deployment: { id }, fields: [textField, { ...textField, id: readonlyId, readonly: true, value: '保留事实' }] }] }] });
    writes++;
    return Response.json({ id, conversation_id: id, turn_id: id, integrity_hash: 'ab'.repeat(32), conversation_revision: 2, request: JSON.parse(String(init?.body)) });
  }));
  const view = await client.interaction(id, id);
  await expect(client.prepareOffer(id, id, view, { expectedRevision: 2, idempotencyKey: 'readonly', fields: { [id]: '申请', [readonlyId]: '改写' } })).rejects.toThrow(/可编辑/);
  await expect(client.prepareOffer(id, id, view, { expectedRevision: 2, idempotencyKey: 'unknown', fields: { [id]: '申请', other: '改写' } })).rejects.toThrow(/可编辑/);
  expect(writes).toBe(0);
});

it.each([
  ['integer', '6'], ['integer', 1.5], ['integer', 9], ['boolean', 'false'],
  ['text', ''], ['text', null], ['choice', '未声明选项'], ['date', '2026-02-30'],
  ['datetime', '2026-10-03T08:30:00'], ['decimal', Number.NaN],
] as const)('rejects invalid %s input before offering confirmation', async (fieldType, value) => {
  let writes = 0;
  const field = { ...textField, field_type: fieldType, validation: { ...validation, maximum: 8, choices: ['允许选项'] } };
  const client = new ConversationRuntimeClient(new HttpRepository('/api', async (input, init) => {
    if (String(input).endsWith('/interaction')) return Response.json({ choices: [{ capability: { reference: { publication_id: id } }, projections: [{ deployment: { id }, fields: [field] }] }] });
    writes++;
    return Response.json({ id, conversation_id: id, turn_id: id, integrity_hash: 'ab'.repeat(32), conversation_revision: 2, request: JSON.parse(String(init?.body)) });
  }));
  const view = await client.interaction(id, id);
  await expect(client.prepareOffer(id, id, view, { expectedRevision: 2, idempotencyKey: 'invalid-input', fields: { [id]: value } })).rejects.toThrow();
  expect(writes).toBe(0);
});

it('submits the displayed editable defaults including false, but never readonly facts', async () => {
  let submitted: unknown;
  const client = new ConversationRuntimeClient(new HttpRepository('/api', async (input, init) => {
    if (String(input).endsWith('/interaction')) return Response.json({ choices: [{ capability: { reference: { publication_id: id } }, projections: [{ deployment: { id }, fields: [
      { ...textField, field_type: 'boolean', value: false },
      { ...textField, id: 'a1100000-0000-4000-8000-000000000002', readonly: true, value: '保留事实' },
    ] }] }] });
    submitted = JSON.parse(String(init?.body));
    return Response.json({ id, conversation_id: id, turn_id: id, integrity_hash: 'ab'.repeat(32), conversation_revision: 2, request: submitted });
  }));
  const view = await client.interaction(id, id);
  await client.prepareOffer(id, id, view, { expectedRevision: 2, idempotencyKey: 'defaults', fields: {} });
  expect(submitted).toMatchObject({ fields: { [id]: false } });
});

it('reuses one confirmation key after a lost response, concurrent clicks and client restoration', async () => {
  const confirmations: unknown[] = [];
  let fail = true;
  const client = new ConversationRuntimeClient(new HttpRepository('/api', async (input, init) => {
    const body = JSON.parse(String(init?.body));
    if (String(input).endsWith('/action-offers')) return Response.json({ id, conversation_id: id, turn_id: id, integrity_hash: 'ab'.repeat(32), conversation_revision: 2, request: body });
    confirmations.push(body);
    if (fail) { fail = false; throw new Error('response lost after server commit'); }
    return Response.json({ id });
  }));
  const offer = await client.prepareOffer(id, id, { kind: 'start', publicationId: id, deploymentId: id, fields: [textField] }, { expectedRevision: 2, idempotencyKey: 'offer-stable', fields: { [id]: 'A' } });
  const submission = new ConversationActionSubmission(client, offer);
  await expect(submission.submit()).rejects.toThrow(/连接失败/);
  const restored = new ConversationActionSubmission(client, offer);
  const [first, second] = await Promise.all([restored.submit(), restored.submit()]);
  expect(first.id).toBe(id);
  expect(second).toEqual(first);
  expect(confirmations).toHaveLength(2);
  expect(confirmations[1]).toEqual(confirmations[0]);
  expect(confirmations[0]).toMatchObject({ confirmed: true, offer_hash: 'ab'.repeat(32), expected_conversation_revision: 2 });
});

it('confirms the detached prepared A snapshot even if caller state changes to B', async () => {
  let confirmed: unknown;
  const client = new ConversationRuntimeClient(new HttpRepository('/api', async (input, init) => {
    const body = JSON.parse(String(init?.body));
    if (String(input).endsWith('/action-offers')) return Response.json({ id, conversation_id: id, turn_id: id, integrity_hash: 'ab'.repeat(32), conversation_revision: 2, request: body });
    confirmed = body;
    return Response.json({ id });
  }));
  const offer = await client.prepareOffer(id, id, { kind: 'start', publicationId: id, deploymentId: id, fields: [textField] }, { expectedRevision: 2, idempotencyKey: 'snapshot-A', fields: { [id]: 'A' } });
  const submission = new ConversationActionSubmission(client, offer);
  offer.request.fields[id] = 'B'; offer.integrityHash = 'cd'.repeat(32); offer.conversationRevision = 9;
  expect(submission.snapshot.request.fields[id]).toBe('A');
  await submission.submit();
  expect(confirmed).toMatchObject({ offer_hash: 'ab'.repeat(32), expected_conversation_revision: 2 });
});

it('does not confirm a closed conversation context or publish its late confirmation result', async () => {
  let writes = 0;
  let respond: ((value: Response) => void) | undefined;
  const client = new ConversationRuntimeClient(new HttpRepository('/api', async (input, init) => {
    if (String(input).endsWith('/action-offers')) return Response.json({ id, conversation_id: id, turn_id: id, integrity_hash: 'ab'.repeat(32), conversation_revision: 2, request: JSON.parse(String(init?.body)) });
    writes++;
    return new Promise<Response>(resolve => { respond = resolve; });
  }));
  const offer = await client.prepareOffer(id, id, { kind: 'start', publicationId: id, deploymentId: id, fields: [textField] }, { expectedRevision: 2, idempotencyKey: 'context-A', fields: { [id]: 'A' } });
  const closed = new ConversationActionSubmission(client, offer);
  closed.close();
  await expect(closed.submit()).rejects.toThrow(/会话已变化/);
  expect(writes).toBe(0);
  const inFlight = new ConversationActionSubmission(client, offer);
  const result = inFlight.submit();
  inFlight.close(); respond?.(Response.json({ id }));
  await expect(result).rejects.toThrow(/会话已变化/);
  await expect(inFlight.submit()).rejects.toThrow(/会话已变化/);
  expect(writes).toBe(1);
});

it('requires the declared Task reason and an eligible Human target before preparation', async () => {
  let writes = 0;
  const client = new ConversationRuntimeClient(new HttpRepository('/api', async (input, init) => {
    if (String(input).endsWith('/interaction')) return Response.json({ choices: [{ capability: { reference: { publication_id: id } }, projections: [{ task: { id, instance_id: id, revision: 4 }, fields: [], actions: [{ action: 'transfer', enabled: true, confirmation: true, requires_reason: true, requires_input: false, eligible_target_ids: [id], failure: null }] }] }] });
    writes++;
    return Response.json({ id, conversation_id: id, turn_id: id, integrity_hash: 'ab'.repeat(32), conversation_revision: 2, request: JSON.parse(String(init?.body)) });
  }));
  const view = await client.interaction(id, id);
  await expect(client.prepareOffer(id, id, view, { expectedRevision: 2, idempotencyKey: 'no-reason', fields: {}, targetUserId: id })).rejects.toThrow(/原因/);
  await expect(client.prepareOffer(id, id, view, { expectedRevision: 2, idempotencyKey: 'no-target', fields: {}, comment: '处理原因' })).rejects.toThrow(/处理人/);
  await expect(client.prepareOffer(id, id, view, { expectedRevision: 2, idempotencyKey: 'wrong-target', fields: {}, comment: '处理原因', targetUserId: 'a1100000-0000-4000-8000-000000000009' })).rejects.toThrow(/处理人/);
  expect(writes).toBe(0);
});

it('reads terminal Turn facts only for the requested Conversation and Turn', async () => {
  const client = new ConversationRuntimeClient(new HttpRepository('/api', async () => Response.json({ id, conversation_id: id, conversation_revision: 2, revision: 3, status: 'failed' })));
  expect(await client.turnStatus(id, id)).toEqual({ id, conversationId: id, revision: 2, turnRevision: 3, status: 'failed' });
  const foreign = new ConversationRuntimeClient(new HttpRepository('/api', async () => Response.json({ id, conversation_id: 'a1100000-0000-4000-8000-000000000099', conversation_revision: 2, revision: 3, status: 'completed' })));
  await expect(foreign.turnStatus(id, id)).rejects.toMatchObject({ code: 'validation' });
});
