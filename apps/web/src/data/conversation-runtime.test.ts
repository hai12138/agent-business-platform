import { expect, it } from 'vitest';
import { HttpRepository } from './http';
import { completedActionReceipt, ConversationRuntimeClient, ConversationActionSubmission, type ActionPreparation, type OrdinaryInteraction } from './conversation-runtime';
import type { RuntimeField, RuntimeValue } from './workflow-runtime-contract';
import { DataError } from './contracts';
import type { ConversationInteractionChoice } from './conversation-interaction';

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
  expect(() => completedActionReceipt(receipt)).toThrow('当前回执尚未成功：等待处理');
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

const taskView: OrdinaryInteraction = {
  kind: 'task', publicationId: id, taskId: id, expectedTaskRevision: 4, fields: [textField],
  action: { action: 'approve', enabled: true, confirmation: true, requires_reason: true, requires_input: false, eligible_target_ids: [], failure: null },
};
function offerResponse(request: unknown) {
  return { id, conversation_id: id, turn_id: id, integrity_hash: 'ab'.repeat(32), conversation_revision: 2, request };
}

// This explicit set was verified against the repository's Pydantic 2.13.5 Action DTOs.
const actionWhitespace = [0x09, 0x0a, 0x0b, 0x0c, 0x0d, 0x20, 0x85, 0xa0, 0x1680,
  0x2000, 0x2001, 0x2002, 0x2003, 0x2004, 0x2005, 0x2006, 0x2007, 0x2008, 0x2009, 0x200a,
  0x2028, 0x2029, 0x202f, 0x205f, 0x3000];

it.each(actionWhitespace)('normalizes Action field, comment and key edges for Unicode whitespace %i before posting', async codepoint => {
  const edge = String.fromCodePoint(codepoint);
  const expected = {
    publication_id: id, target: { kind: 'task_action', task_id: id }, expected_task_revision: 4,
    fields: { [id]: '申请\u0085内容' }, target_user_id: null, comment: '审批\u3000通过',
    expected_conversation_revision: 2, idempotency_key: 'normalized-offer',
  };
  let submitted: unknown;
  const client = new ConversationRuntimeClient({ request: async (_path, _method, body) => {
    submitted = body;
    return offerResponse(expected);
  } });
  const input = { expectedRevision: 2, idempotencyKey: edge + 'normalized-offer' + edge,
    fields: { [id]: edge + '申请\u0085内容' + edge }, comment: edge + '审批\u3000通过' + edge };
  const original = structuredClone(input);
  const offer = await client.prepareOffer(id, id, taskView, input);
  expect(submitted).toEqual(expected);
  expect(offer.request).toEqual(expected);
  expect(input).toEqual(original);
});

it.each([0xfeff, 0x1c, 0x1d, 0x1e, 0x1f, 0x200b])('does not strip non-White_Space codepoint %i from Action values', async codepoint => {
  const edge = String.fromCodePoint(codepoint), value = edge + '保留' + edge;
  const client = new ConversationRuntimeClient({ request: async (_path, _method, body) => offerResponse(body) });
  const offer = await client.prepareOffer(id, id, taskView, { expectedRevision: 2, idempotencyKey: 'preserved', fields: { [id]: value }, comment: value });
  expect(offer.request.fields[id]).toBe(value);
  expect(offer.request.comment).toBe(value);
});

it('accepts FEFF as nonblank field/reason content without applying JavaScript trim', async () => {
  const client = new ConversationRuntimeClient({ request: async (_path, _method, body) => offerResponse(body) });
  const offer = await client.prepareOffer(id, id, taskView, { expectedRevision: 2, idempotencyKey: 'feff', fields: { [id]: '\ufeff' }, comment: '\ufeff' });
  expect(offer.request.fields[id]).toBe('\ufeff');
  expect(offer.request.comment).toBe('\ufeff');
});

it.each(['\u0085\u3000', '\u001c\u001d\u001e\u001f'])('rejects S3-blank required fields and reasons without posting: %j', async blank => {
  let writes = 0;
  const client = new ConversationRuntimeClient({ request: async () => { writes++; throw new Error('must not post'); } });
  await expect(client.prepareOffer(id, id, taskView, { expectedRevision: 2, idempotencyKey: 'blank-field', fields: { [id]: blank }, comment: '已核对' })).rejects.toMatchObject({ code: 'validation' });
  await expect(client.prepareOffer(id, id, taskView, { expectedRevision: 2, idempotencyKey: 'blank-reason', fields: { [id]: '申请' }, comment: blank })).rejects.toMatchObject({ code: 'validation' });
  expect(writes).toBe(0);
});

it('normalizes merged Start defaults without changing scalar types, omissions, readonly facts or caller data', async () => {
  const fieldId = (suffix: number) => 'a1100000-0000-4000-8000-' + String(suffix).padStart(12, '0');
  const fields: RuntimeField[] = [
    { ...textField, value: '\u0085 默认值 \u3000' },
    { ...textField, id: fieldId(2), field_type: 'integer', value: 0 },
    { ...textField, id: fieldId(3), field_type: 'boolean', value: false },
    { ...textField, id: fieldId(4), field_type: 'decimal', value: 2.5 },
    { ...textField, id: fieldId(5), required: false, value: ' 被显式null覆盖 ' },
    { ...textField, id: fieldId(6), required: false, value: null },
    { ...textField, id: fieldId(7), readonly: true, value: ' 原只读事实 ' },
    { ...textField, id: fieldId(8), value: ' 被显式字段覆盖 ' },
  ];
  const before = structuredClone(fields);
  const request = { expectedRevision: 2, idempotencyKey: '\u0085 start-defaults \u3000', fields: { [fieldId(5)]: null, [fieldId(8)]: '\u3000 当前输入 \u0085' } };
  let submitted: unknown;
  const client = new ConversationRuntimeClient({ request: async (_path, _method, body) => { submitted = body; return offerResponse(body); } });
  const offer = await client.prepareOffer(id, id, { kind: 'start', publicationId: id, deploymentId: id, fields }, request);
  expect(offer.request).toEqual({ publication_id: id, target: { kind: 'start', deployment_id: id },
    fields: { [id]: '默认值', [fieldId(2)]: 0, [fieldId(3)]: false, [fieldId(4)]: 2.5, [fieldId(5)]: null, [fieldId(8)]: '当前输入' },
    expected_conversation_revision: 2, idempotency_key: 'start-defaults' });
  expect(submitted).toEqual(offer.request);
  expect(fields).toEqual(before);
  expect(request.fields[fieldId(8)]).toBe('\u3000 当前输入 \u0085');
});

it('validates declared length bounds against the normalized Action input', async () => {
  let writes = 0;
  const client = new ConversationRuntimeClient({ request: async (_path, _method, body) => { writes++; return offerResponse(body); } });
  const bounded = { ...textField, validation: { ...validation, min_length: 3, max_length: 3 } };
  const view: OrdinaryInteraction = { kind: 'start', publicationId: id, deploymentId: id, fields: [bounded] };
  const offer = await client.prepareOffer(id, id, view, { expectedRevision: 2, idempotencyKey: 'length-ok', fields: { [id]: '\u0085 abc \u3000' } });
  expect(offer.request.fields[id]).toBe('abc');
  await expect(client.prepareOffer(id, id, view, { expectedRevision: 2, idempotencyKey: 'length-short', fields: { [id]: ' a ' } })).rejects.toMatchObject({ code: 'validation' });
  expect(writes).toBe(1);
});

it.each([
  ['choice', '批准'], ['date', '2026-10-10'], ['datetime', '2026-10-10T10:00:00+00:00'],
] as const)('normalizes %s input before its declared format validation', async (fieldType, value) => {
  const client = new ConversationRuntimeClient({ request: async (_path, _method, body) => offerResponse(body) });
  const field = { ...textField, field_type: fieldType, validation: { ...validation, choices: ['批准'] } };
  const offer = await client.prepareOffer(id, id, { kind: 'start', publicationId: id, deploymentId: id, fields: [field] },
    { expectedRevision: 2, idempotencyKey: 'typed-normalization', fields: { [id]: '\u0085 ' + value + ' \u3000' } });
  expect(offer.request.fields[id]).toBe(value);
});

it('keeps Unicode composition and internal newlines and defaults an omitted optional comment to empty', async () => {
  const client = new ConversationRuntimeClient({ request: async (_path, _method, body) => offerResponse(body) });
  const view = { ...taskView, action: { ...taskView.action!, requires_reason: false } };
  const offer = await client.prepareOffer(id, id, view, { expectedRevision: 2, idempotencyKey: 'literal-content', fields: { [id]: ' e\u0301\n第二行 ' } });
  expect(offer.request.fields[id]).toBe('e\u0301\n第二行');
  expect(offer.request.comment).toBe('');
});

it.each(['conversation', 'turn', 'revision', 'fields', 'comment', 'key', 'target', 'extra'] as const)('still rejects a mismatched %s in the returned normalized offer', async mismatch => {
  const foreign = 'a1100000-0000-4000-8000-000000000099';
  const client = new ConversationRuntimeClient({ request: async (_path, _method, body) => {
    const response = offerResponse(structuredClone(body));
    const request = response.request as ActionPreparation;
    if (mismatch === 'conversation') response.conversation_id = foreign;
    else if (mismatch === 'turn') response.turn_id = foreign;
    else if (mismatch === 'revision') response.conversation_revision = 3;
    else if (mismatch === 'fields') request.fields[id] = '改写';
    else if (mismatch === 'comment') request.comment = '改写';
    else if (mismatch === 'key') request.idempotency_key = 'different';
    else if (mismatch === 'target') request.target = { kind: 'task_action', task_id: foreign };
    else Object.assign(request, { authority: true });
    return response;
  } });
  await expect(client.prepareOffer(id, id, taskView, { expectedRevision: 2, idempotencyKey: '\u0085 exact-offer ', fields: { [id]: ' 申请 ' }, comment: ' 通过 ' })).rejects.toMatchObject({ code: 'validation' });
});

it('does not normalize an unknown or readonly field ID into an editable field', async () => {
  let writes = 0;
  const client = new ConversationRuntimeClient({ request: async () => { writes++; throw new Error('must not post'); } });
  const readonlyId = 'a1100000-0000-4000-8000-000000000002';
  const view: OrdinaryInteraction = { kind: 'start', publicationId: id, deploymentId: id, fields: [textField, { ...textField, id: readonlyId, readonly: true }] };
  for (const fieldId of ['\u0085' + id, readonlyId, 'unknown']) {
    await expect(client.prepareOffer(id, id, view, { expectedRevision: 2, idempotencyKey: 'unknown-field', fields: { [id]: '正常', [fieldId]: ' 非法 ' } })).rejects.toMatchObject({ code: 'validation' });
  }
  expect(writes).toBe(0);
});

it('keeps normalized preparation stable on retry and does not rewrite an already retained request', async () => {
  const posted: unknown[] = [];
  const client = new ConversationRuntimeClient({ request: async (path, _method, body) => {
    posted.push(structuredClone(body));
    return path.endsWith('/action-offers') ? offerResponse(body) : { id };
  } });
  const request = { expectedRevision: 2, idempotencyKey: '\u0085 original-offer ', fields: { [id]: ' 原始输入 ' }, comment: '\u3000 原始意见 ' };
  const first = await client.prepareOffer(id, id, taskView, request);
  const second = await client.prepareOffer(id, id, taskView, request);
  expect(posted[1]).toEqual(posted[0]);
  expect(second.request).toEqual(first.request);
  const retained = { ...first, request: { ...first.request, fields: { [id]: ' 已保留输入 ' }, comment: '\u0085已保留意见 ' } };
  const submission = new ConversationActionSubmission(client, retained);
  await submission.submit();
  expect(submission.snapshot.request).toEqual(retained.request);
  expect(posted[2]).toEqual({ offer_hash: retained.integrityHash, expected_conversation_revision: retained.conversationRevision, confirmed: true, idempotency_key: 'confirm-' + retained.id + '-' + retained.integrityHash });
});

// S3 uses Python len and the public DTOs use Unicode code points, not UTF-16 units or graphemes.
it.each(['😀', '𠀀'])('counts non-BMP %s once for normalized Action field bounds', async value => {
  const posted: ActionPreparation[] = [];
  const client = new ConversationRuntimeClient({ request: async (_path, _method, body) => { posted.push(body as ActionPreparation); return offerResponse(body); } });
  const view: OrdinaryInteraction = { kind: 'start', publicationId: id, deploymentId: id,
    fields: [{ ...textField, validation: { ...validation, min_length: 1, max_length: 1 } }] };
  const request = { expectedRevision: 2, idempotencyKey: 'unicode-field', fields: { [id]: '\u0085' + value + '\u3000' } };
  const offer = await client.prepareOffer(id, id, view, request);
  expect(offer.request.fields[id]).toBe(value);
  const minimumTwo = { ...view, fields: [{ ...textField, validation: { ...validation, min_length: 2 } }] };
  await expect(client.prepareOffer(id, id, minimumTwo, request)).rejects.toMatchObject({ code: 'validation' });
  await expect(client.prepareOffer(id, id, view, { ...request, fields: { [id]: value.repeat(2) } })).rejects.toMatchObject({ code: 'validation' });
  expect(posted).toHaveLength(1);
});

it('counts combining sequences as distinct code points without rewriting their composition', async () => {
  const client = new ConversationRuntimeClient({ request: async (_path, _method, body) => offerResponse(body) });
  const view: OrdinaryInteraction = { kind: 'start', publicationId: id, deploymentId: id,
    fields: [{ ...textField, validation: { ...validation, min_length: 2, max_length: 2 } }] };
  const request = { expectedRevision: 2, idempotencyKey: 'combining-field', fields: { [id]: ' e\u0301 ' } };
  expect((await client.prepareOffer(id, id, view, request)).request.fields[id]).toBe('e\u0301');
  await expect(client.prepareOffer(id, id, view, { ...request, fields: { [id]: 'é' } })).rejects.toMatchObject({ code: 'validation' });
});

it('keeps the S3 global field cap and NUL rejection with non-BMP input', async () => {
  let writes = 0;
  const client = new ConversationRuntimeClient({ request: async (_path, _method, body) => { writes++; return offerResponse(body); } });
  const view: OrdinaryInteraction = { kind: 'start', publicationId: id, deploymentId: id, fields: [textField] };
  const request = { expectedRevision: 2, idempotencyKey: 'global-length', fields: { [id]: '😀'.repeat(100000) } };
  expect((await client.prepareOffer(id, id, view, request)).request.fields[id]).toBe(request.fields[id]);
  for (const value of ['😀'.repeat(100001), '😀\0𠀀']) {
    await expect(client.prepareOffer(id, id, view, { ...request, fields: { [id]: value } })).rejects.toMatchObject({ code: 'validation' });
  }
  expect(writes).toBe(1);
});

it.each([251, 500])('prepares and recovers a %i-codepoint Task comment without changing the original request', async count => {
  const comment = '😀'.repeat(count), offerKey = 'k'.repeat(160);
  const writes: unknown[] = [];
  let retained: ReturnType<typeof offerResponse>;
  const client = new ConversationRuntimeClient({ request: async (path, method, body) => {
    if (!method) return { conversation_id: id, turn_id: id, next_offset: null,
      items: [{ kind: 'action', offer: { ...retained, owner_id: id }, confirmation: null, receipt: null }] };
    writes.push(structuredClone(body));
    if (path.endsWith('/action-offers')) { retained = offerResponse(body); return retained; }
    if (writes.length === 2) throw new Error('response lost');
    return { id };
  } });
  const offer = await client.prepareOffer(id, id, taskView, { expectedRevision: 2, idempotencyKey: '\u0085' + offerKey + '\u3000', fields: { [id]: '𠀀' }, comment: '\u0085' + comment + '\u3000' });
  expect(offer.request.comment).toBe(comment); expect(offer.request.idempotency_key).toBe(offerKey);
  const [operation] = await client.operations(id, id, id);
  if (operation.kind !== 'action') throw new Error('expected retained Action');
  expect(operation.offer).toEqual(offer);
  const unknown = new ConversationActionSubmission(client, operation.offer);
  await expect(unknown.submit()).rejects.toThrow('response lost');
  const [reloaded] = await client.operations(id, id, id);
  if (reloaded.kind !== 'action') throw new Error('expected retained Action');
  const restored = new ConversationActionSubmission(client, reloaded.offer);
  await expect(restored.submit()).resolves.toEqual({ id });
  expect(writes).toHaveLength(3); expect(writes[2]).toEqual(writes[1]);
  expect(restored.snapshot).toEqual(offer);
});

it('counts original retained comment code points without applying new-offer normalization', async () => {
  const request: ActionPreparation = { publication_id: id, target: { kind: 'task_action', task_id: id }, expected_task_revision: 4,
    fields: { [id]: '\u0085 original field \ufeff' }, target_user_id: null, comment: '\u0085' + '😀'.repeat(498) + '\ufeff',
    expected_conversation_revision: 2, idempotency_key: 'original.offer' };
  const client = new ConversationRuntimeClient({ request: async () => ({ conversation_id: id, turn_id: id, next_offset: null,
    items: [{ kind: 'action', offer: { ...offerResponse(request), owner_id: id }, confirmation: null, receipt: null }] }) });
  const [operation] = await client.operations(id, id, id);
  expect(operation).toMatchObject({ kind: 'action', offer: { integrityHash: 'ab'.repeat(32), request } });
  request.comment += '😀';
  await expect(client.operations(id, id, id)).rejects.toMatchObject({ code: 'validation' });
});

it.each(['😀', 'k'.repeat(161), 'key\ncontrol', ''])('still rejects an invalid retained Action key %j', async key => {
  const request: ActionPreparation = { publication_id: id, target: { kind: 'task_action', task_id: id }, expected_task_revision: 4,
    fields: {}, target_user_id: null, comment: '😀'.repeat(251), expected_conversation_revision: 2, idempotency_key: key };
  const client = new ConversationRuntimeClient({ request: async () => ({ conversation_id: id, turn_id: id, next_offset: null,
    items: [{ kind: 'action', offer: { ...offerResponse(request), owner_id: id }, confirmation: null, receipt: null }] }) });
  await expect(client.operations(id, id, id)).rejects.toMatchObject({ code: 'validation' });
});

it('recovers the maximum Unicode message unchanged and still rejects an overlong or foreign message', async () => {
  const text = '😀'.repeat(15999) + '𠀀';
  const message = { id, conversation_id: id, owner_id: id, turn_id: id, role: 'user', text };
  let sent: unknown;
  const client = new ConversationRuntimeClient({ request: async (_path, method, body) => {
    if (method === 'POST') { sent = body; return { id, conversation_id: id, conversation_revision: 2 }; }
    return [message];
  } });
  await client.send(id, { expectedRevision: 1, idempotencyKey: 'm'.repeat(160), text });
  expect(sent).toEqual({ expected_conversation_revision: 1, idempotency_key: 'm'.repeat(160), text });
  expect(await client.messages(id, id)).toEqual([{ id, turnId: id, text }]);
  message.text += '😀';
  await expect(client.messages(id, id)).rejects.toMatchObject({ code: 'validation' });
  message.text = text; message.owner_id = 'a1100000-0000-4000-8000-000000000099';
  await expect(client.messages(id, id)).rejects.toMatchObject({ code: 'validation' });
});

it.each([
  ['pending', '等待处理'], ['dispatching', '正在核实'], ['failed', '失败'], ['outcome_unknown', '结果待核实'],
] as const)('localizes %s receipt rejection without changing the original state', (state, label) => {
  const receipt = { invocationId: id, state };
  expect(() => completedActionReceipt(receipt)).toThrow('当前回执尚未成功：' + label);
  expect(receipt).toEqual({ invocationId: id, state });
  const succeeded = { invocationId: id, state: 'succeeded' as const };
  expect(completedActionReceipt(succeeded)).toBe(succeeded);
});
it('keeps subject and candidate entry barriers with Chinese explanations', async () => {
  const reads: string[] = [];
  const client = new ConversationRuntimeClient({ request: async path => {
    reads.push(path); return path === '/access/session' ? { subject_type: 'service' } : { ...conversation, mode: 'candidate_test' };
  } });
  await expect(client.subject()).rejects.toMatchObject({ code: 'permission', message: '普通入口仅接受当前已认证人员' });
  await expect(client.get(id)).rejects.toMatchObject({ code: 'permission', message: '候选测试会话不能作为普通入口' });
  expect(reads).toEqual(['/access/session', '/conversations/' + id]);
});
it('keeps invalid turn sources and absent action/query targets rejected before any writes', async () => {
  const reads: string[] = [];
  const client = new ConversationRuntimeClient({ request: async path => { reads.push(path); return {}; } });
  const choice: ConversationInteractionChoice = { publicationId: id, name: 'Original capability（虚构）', description: '', kind: 'Query', projections: [] };
  await expect(client.turnStatus(id, id)).rejects.toMatchObject({ code: 'validation', message: '当前会话轮次状态来源无效' });
  expect(() => client.actionSelection(choice, 0)).toThrow('请选择当前操作与明确目标');
  await expect(client.prepareQuery(id, id, choice, 0, 'original-key')).rejects.toThrow('请选择当前查询与明确目标');
  expect(reads).toEqual(['/conversations/' + id + '/turns/' + id]);
  expect(choice.kind).toBe('Query');
});
it('retains only receipt GETs through query exhaustion and cancellation with Chinese guidance', async () => {
  const calls: [string, string | undefined][] = [];
  const client = new ConversationRuntimeClient({ request: async (path, method) => { calls.push([path, method]); throw new DataError('conflict', 'pending'); } });
  await expect(client.awaitQueryReceipt({ id, executionId: id }, () => true, async () => {})).rejects.toMatchObject({ code: 'conflict', message: '查询结果仍待核实，请重新选择以读取同一回执；不会重新提交查询' });
  expect(calls).toHaveLength(30);
  expect(calls.every(([path, method]) => path === '/agent-invocations/' + id + '/receipt' && method === undefined)).toBe(true);
  await expect(client.awaitQueryReceipt({ id, executionId: id }, () => false, async () => {})).rejects.toThrow('查询结果读取已取消');
  expect(calls).toHaveLength(31);
});
it('rejects mismatched query receipt sources with Chinese diagnostics', async () => {
  const reads: string[] = [];
  const client = new ConversationRuntimeClient({ request: async path => { reads.push(path); return { result: {} }; } });
  await expect(client.queryReceipt({ id, executionId: id })).rejects.toMatchObject({ code: 'validation', message: '查询结果来源不匹配' });
  expect(reads).toEqual(['/agent-invocations/' + id + '/receipt']);
});

// Synthetic HTTP proves the ordinary client honors server phase projections, not real runtime E2E.
function phaseProjectionClient(projection: unknown, loseOfferResponse = false) {
  const calls: { path: string; method: string; body: unknown }[] = [];
  const client = new ConversationRuntimeClient(new HttpRepository('/api', async (input, init) => {
    const path = String(input).replace('/api/v1', '');
    const method = init?.method ?? 'GET';
    const body: unknown = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ path, method, body });
    if (method === 'GET' && path.endsWith('/interaction')) return Response.json({
      choices: [{ capability: { reference: { publication_id: id } }, projections: [projection] }],
    });
    if (method === 'POST' && path.endsWith('/action-offers')) {
      if (loseOfferResponse) throw new Error('offer response lost after server commit');
      return Response.json(offerResponse(body));
    }
    if (method === 'POST' && path.endsWith('/confirm')) return Response.json({ id });
    throw new Error('unexpected request');
  }));
  return { client, calls };
}

it.each(['start', 'reject', 'return', 'claim'] as const)('uses the decoded %s phase projection to prepare empty deferred fields and confirm separately', async phase => {
  const fields = [{ ...textField, required: false }];
  const projection = phase === 'start' ? { deployment: { id }, fields } : {
    task: { id, instance_id: id, revision: 4 }, fields,
    actions: [{ ...taskView.action!, action: phase, requires_reason: phase !== 'claim' }],
  };
  const { client, calls } = phaseProjectionClient(projection);
  const view = await client.interaction(id, id);
  expect(view.fields).toEqual(fields);
  const offer = await client.prepareOffer(id, id, view, {
    expectedRevision: 2, idempotencyKey: 'phase-' + phase, fields: {}, comment: '请退回重新核对',
  });
  expect(offer.request.fields).toEqual({});
  expect(offer.request.target).toEqual(phase === 'start'
    ? { kind: 'start', deployment_id: id } : { kind: 'task_action', task_id: id });
  if (phase !== 'start') expect(offer.request.expected_task_revision).toBe(4);
  expect(calls.map(call => call.method)).toEqual(['GET', 'POST']);
  expect(calls[1].body).toEqual(offer.request);
  expect(calls.some(call => call.path.endsWith('/confirm'))).toBe(false);
  await client.confirm(offer.id, {
    offerHash: offer.integrityHash, expectedConversationRevision: offer.conversationRevision,
    idempotencyKey: 'confirm-phase-' + phase,
  });
  expect(calls.map(call => call.path)).toEqual([
    '/conversations/' + id + '/turns/' + id + '/interaction',
    '/conversations/' + id + '/turns/' + id + '/action-offers',
    '/conversation-action-offers/' + id + '/confirm',
  ]);
  expect(calls[2].body).toEqual({ offer_hash: offer.integrityHash, expected_conversation_revision: 2,
    confirmed: true, idempotency_key: 'confirm-phase-' + phase });
});

it.each(['approve', 'submit', 'complete'] as const)('keeps decoded %s required fields mandatory before preparing an offer', async action => {
  const { client, calls } = phaseProjectionClient({ task: { id, instance_id: id, revision: 4 },
    fields: [textField], actions: [{ ...taskView.action!, action, requires_reason: false }] });
  const view = await client.interaction(id, id);
  expect(view.fields[0].required).toBe(true);
  const missing: Record<string, RuntimeValue>[] = [{}, { [id]: null }, { [id]: ' \u001c\u3000 ' }];
  for (const fields of missing) {
    await expect(client.prepareOffer(id, id, view, {
      expectedRevision: 2, idempotencyKey: 'required-' + action, fields,
    })).rejects.toMatchObject({ code: 'validation' });
  }
  expect(calls.map(call => call.method)).toEqual(['GET']);
  await client.prepareOffer(id, id, view, {
    expectedRevision: 2, idempotencyKey: 'filled-' + action, fields: { [id]: '已核对' },
  });
  expect(calls.map(call => call.method)).toEqual(['GET', 'POST']);
});

it.each(['reject', 'return'] as const)('still requires the decoded %s reason and rejects an undeclared target with optional fields', async action => {
  const { client, calls } = phaseProjectionClient({ task: { id, instance_id: id, revision: 4 },
    fields: [{ ...textField, required: false }], actions: [{ ...taskView.action!, action }] });
  const view = await client.interaction(id, id);
  const request = { expectedRevision: 2, idempotencyKey: 'reason-' + action, fields: {} };
  await expect(client.prepareOffer(id, id, view, request)).rejects.toThrow(/原因/);
  await expect(client.prepareOffer(id, id, view, { ...request, comment: '原因', targetUserId: id })).rejects.toThrow(/处理人/);
  expect(calls.map(call => call.method)).toEqual(['GET']);
});

it('keeps readonly, unknown, type and bounds checks for decoded optional phase fields', async () => {
  const readonlyId = 'a1100000-0000-4000-8000-000000000002';
  const fields: RuntimeField[] = [
    { ...textField, required: false, field_type: 'integer', validation: { ...validation, minimum: 1, maximum: 8 } },
    { ...textField, id: readonlyId, required: false, readonly: true, value: '保留事实' },
  ];
  const { client, calls } = phaseProjectionClient({ deployment: { id }, fields });
  const view = await client.interaction(id, id);
  expect(view.fields).toEqual(fields);
  const invalidInputs: Record<string, RuntimeValue>[] = [{ [id]: '2' }, { [id]: 0 }, { [id]: 9 }, { [readonlyId]: '改写' }, { unknown: '改写' }];
  for (const invalidFields of invalidInputs) {
    await expect(client.prepareOffer(id, id, view, { expectedRevision: 2, idempotencyKey: 'invalid-phase', fields: invalidFields })).rejects.toMatchObject({ code: 'validation' });
  }
  expect(calls.map(call => call.method)).toEqual(['GET']);
  const offer = await client.prepareOffer(id, id, view, {
    expectedRevision: 2, idempotencyKey: 'valid-phase', fields: { [id]: 2 },
  });
  expect(offer.request.fields).toEqual({ [id]: 2 });
  expect(calls).toHaveLength(2);
});

it('does not prepare a disabled phase action even when its projected fields are optional', async () => {
  const { client, calls } = phaseProjectionClient({ task: { id, instance_id: id, revision: 4 },
    fields: [{ ...textField, required: false }], actions: [{ ...taskView.action!, action: 'claim', enabled: false }] });
  const view = await client.interaction(id, id);
  await expect(client.prepareOffer(id, id, view, {
    expectedRevision: 2, idempotencyKey: 'disabled-phase', fields: {},
  })).rejects.toMatchObject({ code: 'permission' });
  expect(calls.map(call => call.method)).toEqual(['GET']);
});

it('does not retry or confirm an unknown optional-field offer after synthetic HTTP response loss', async () => {
  const { client, calls } = phaseProjectionClient({ deployment: { id }, fields: [{ ...textField, required: false }] }, true);
  const view = await client.interaction(id, id);
  await expect(client.prepareOffer(id, id, view, {
    expectedRevision: 2, idempotencyKey: 'unknown-phase', fields: {},
  })).rejects.toMatchObject({ code: 'network' });
  expect(calls.map(call => call.method)).toEqual(['GET', 'POST']);
  expect(calls[1].body).toMatchObject({ idempotency_key: 'unknown-phase', fields: {} });
  expect(calls.some(call => call.path.endsWith('/confirm'))).toBe(false);
});

const wechat = { ...conversation, id: 'a1100000-0000-4000-8000-000000000003', channel: 'wechat', title: '微信里的会话' };
const clientFor = (rows: unknown[], paths: string[] = []) => new ConversationRuntimeClient(new HttpRepository('/api', async input => {
  paths.push(String(input));
  return Response.json(rows);
}));

it('lists a page of web and H5 conversations only: asks the server for those channels and skips a WeChat row', async () => {
  const paths: string[] = [];
  const rows = await clientFor([wechat, conversation], paths).listPage(id, 20, 40);
  expect(rows.map(row => row.id)).toEqual([id]);
  expect(paths[0]).toContain('mode=runtime');
  expect(paths[0]).toContain('order=newest');
  expect(paths[0]).toContain('channel=web&channel=h5');
  expect(paths[0]).toContain('agent_id=' + id);
  expect(paths[0]).toContain('limit=20&offset=40');
});

it('skips WeChat runtime rows in list and listAll too, and still rejects a malformed row', async () => {
  expect((await clientFor([wechat, conversation]).list()).map(row => row.id)).toEqual([id]);
  expect((await clientFor([conversation, wechat]).listAll()).map(row => row.id)).toEqual([id]);
  await expect(clientFor([wechat, { ...conversation, revision: 'x' }]).list()).rejects.toMatchObject({ code: 'validation' });
  await expect(clientFor([wechat, 'not a row']).listPage(id)).rejects.toMatchObject({ code: 'validation' });
  await expect(clientFor([{ ...conversation, channel: 7 }]).list()).rejects.toMatchObject({ code: 'validation' });
});

it('still refuses to read a single WeChat conversation as a web conversation', async () => {
  await expect(new ConversationRuntimeClient(new HttpRepository('/api', async () => Response.json(wechat))).get(wechat.id)).rejects.toMatchObject({ code: 'validation' });
});
