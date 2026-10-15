import { expect, it } from 'vitest';
import { ConversationRuntimeClient } from './conversation-runtime';
import { HttpRepository } from './http';

const id = 'a1100000-0000-4000-8000-000000000001';
const other = 'a1100000-0000-4000-8000-000000000002';
const reference = { publication_id: id, candidate_id: id, digest: 'a'.repeat(64), business_id: id,
  business_version_id: id, business_hash: 'b'.repeat(64), capability_id: id, capability_version: '1' };
const capability = { reference, name: '查询业务', kind: 'Query', description: '当前授权记录' };
const response = { id, claim_id: id, turn_id: id, turn_revision: 3, conversation_id: id, owner_id: id,
  role: 'assistant', decision: { outcome: 'clarification_required', choices: [], requires_confirmation: false, clarification: '请明确查询哪个业务' },
  text: '请明确查询哪个业务', text_trust: 'untrusted', evidence_kind: 'test_adapter', business_effect: 'none',
  created_at: '2026-10-03T00:00:00Z', integrity_hash: 'a'.repeat(64) };

it('reads clarification and multiple authorized choices without selecting or invoking a capability', async () => {
  const calls: string[] = [];
  let payload: unknown = { response, choices: [] };
  const client = new ConversationRuntimeClient(new HttpRepository('/api', async (input, init) => {
    calls.push((init?.method ?? 'GET') + ' ' + String(input)); return Response.json(payload);
  }));
  expect(await client.interactionView(id, id)).toMatchObject({ response: { text: '请明确查询哪个业务', outcome: 'clarification_required' }, choices: [] });
  payload = { response: { ...response, decision: { ...response.decision, outcome: 'ambiguous', choices: [capability, { ...capability, reference: { ...reference, publication_id: other } }] } }, choices: [
    { capability, projections: [{ items: [], next_cursor: null }] },
    { capability: { ...capability, name: '另一个业务', reference: { ...reference, publication_id: other } }, projections: [{ items: [], next_cursor: null }, { items: [], next_cursor: id }] },
  ] };
  const view = await client.interactionView(id, id);
  expect(view.choices.map(choice => choice.publicationId)).toEqual([id, other]);
  expect(view.choices[1].projections).toHaveLength(2);
  expect(view.choices[1].projections[1]).toEqual({ kind: 'instances', value: { items: [], next_cursor: id } });
  expect(calls).toEqual(['GET /api/v1/conversations/' + id + '/turns/' + id + '/interaction', 'GET /api/v1/conversations/' + id + '/turns/' + id + '/interaction']);
});

it('rejects a foreign turn or an unselected capability instead of rendering it as current authority', async () => {
  let payload: unknown = { response: { ...response, turn_id: other }, choices: [] };
  const client = new ConversationRuntimeClient(new HttpRepository('/api', async () => Response.json(payload)));
  await expect(client.interactionView(id, id)).rejects.toThrow(/响应/);
  payload = { response, choices: [{ capability, projections: [] }] };
  await expect(client.interactionView(id, id)).rejects.toThrow(/投影/);
});

it('prepares only the explicitly selected Query and correlates its retained receipt without confirming an Action', async () => {
  const calls: { path: string; method: string; body: unknown }[] = [];
  const client = new ConversationRuntimeClient(new HttpRepository('/api', async (input, init) => {
    const path = String(input), method = init?.method ?? 'GET', body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ path, method, body });
    if (method === 'POST') return Response.json({ id: other, conversation_id: id, turn_id: id, mode: 'query', request: body, execution_id: id });
    return Response.json({ contract: 'platform-agent-invocation/1', invocation_ref: other, execution_id: id,
      trace_id: id, mode: 'query', result_ref: id, result: { kind: 'query', data: { items: [], next_cursor: null } } });
  }));
  const choice = { publicationId: other, name: '明确选择的查询', description: '', kind: 'Query' as const,
    projections: [{ kind: 'instances' as const, value: { items: [], next_cursor: null } }] };
  const invocation = await client.prepareQuery(id, id, choice, 0, 'query-selected');
  expect(invocation).toEqual({ id: other, executionId: id });
  expect(await client.queryReceipt(invocation)).toEqual({ kind: 'instances', value: { items: [], next_cursor: null } });
  expect(calls).toEqual([
    { path: '/api/v1/conversations/' + id + '/turns/' + id + '/query-invocations', method: 'POST', body: { publication_id: other, idempotency_key: 'query-selected' } },
    { path: '/api/v1/agent-invocations/' + other + '/receipt', method: 'GET', body: undefined },
  ]);
});

it('re-reads only the retained Query receipt while it is pending and never re-submits the Query', async () => {
  const calls: string[] = [];
  let pending = 2;
  const client = new ConversationRuntimeClient(new HttpRepository('/api', async (input, init) => {
    calls.push((init?.method ?? 'GET') + ' ' + String(input));
    if (pending-- > 0) return Response.json({ code: 'invocation_receipt_unavailable' }, { status: 409 });
    return Response.json({ contract: 'platform-agent-invocation/1', invocation_ref: other, execution_id: id,
      trace_id: id, mode: 'query', result_ref: id, result: { kind: 'query', data: { items: [], next_cursor: null } } });
  }));
  const waits: number[] = [];
  const wait = async (ms: number) => { waits.push(ms); };
  expect(await client.awaitQueryReceipt({ id: other, executionId: id }, () => true, wait)).toEqual({ kind: 'instances', value: { items: [], next_cursor: null } });
  expect(waits).toEqual([1000, 1000]);
  expect(calls).toEqual(Array(3).fill('GET /api/v1/agent-invocations/' + other + '/receipt'));
  pending = 100; calls.length = 0;
  await expect(client.awaitQueryReceipt({ id: other, executionId: id }, () => true, wait)).rejects.toThrow(/不会重新提交/);
  expect(calls).toHaveLength(30);
  pending = 100; calls.length = 0;
  await expect(client.awaitQueryReceipt({ id: other, executionId: id }, () => false, wait)).rejects.toThrow(/已取消/);
  expect(calls).toHaveLength(1);
  const denied = new ConversationRuntimeClient(new HttpRepository('/api', async () => new Response(null, { status: 403 })));
  await expect(denied.awaitQueryReceipt({ id: other, executionId: id }, () => true, wait)).rejects.toMatchObject({ code: 'permission' });
});

it('discovers ordinary channel entries without requiring a manually supplied configuration ID', async () => {
  const urls: string[] = [];
  const client = new ConversationRuntimeClient(new HttpRepository('/api', async input => {
    urls.push(String(input));
    return Response.json([{ configuration_id: id, configuration_revision: 2, agent_id: other,
      name: '真实目录 Agent', description: '当前可进入', agent_version_id: id, agent_hash: 'a'.repeat(64),
      capabilities: [{ publication_id: id, name: '查询', kind: 'Query' }] }]);
  }));
  expect(await client.entries('h5', 50, 100)).toEqual([{ configurationId: id, configurationRevision: 2,
    agentId: other, name: '真实目录 Agent', description: '当前可进入', versionId: id, hash: 'a'.repeat(64),
    capabilities: [{ publicationId: id, name: '查询', kind: 'Query' }] }]);
  expect(urls).toEqual(['/api/v1/agent-runtime-entries?channel=h5&limit=50&offset=100']);
});

it('uses the authenticated platform session for user chrome and rejects Service Identity', async () => {
  let kind = 'human';
  const client = new ConversationRuntimeClient(new HttpRepository('/api', async () => Response.json({ subject_id: other, subject_type: kind, policy_version: 2 })));
  expect(await client.subject()).toBe(other);
  kind = 'service';
  await expect(client.subject()).rejects.toMatchObject({ code: 'permission' });
});

it('rejects a substituted capability version or kind even when its publication ID matches the Router choice', async () => {
  let presented = capability;
  const client = new ConversationRuntimeClient(new HttpRepository('/api', async () => Response.json({
    response: { ...response, decision: { ...response.decision, outcome: 'single_match', choices: [capability] } },
    choices: [{ capability: presented, projections: [{ items: [], next_cursor: null }] }],
  })));
  presented = { ...capability, reference: { ...reference, business_version_id: other } };
  await expect(client.interactionView(id, id)).rejects.toMatchObject({ code: 'validation' });
  presented = { ...capability, kind: 'Action' };
  await expect(client.interactionView(id, id)).rejects.toMatchObject({ code: 'validation' });
});

it('prepares only the explicitly chosen Start target when an Action exposes multiple deployments', async () => {
  const client = new ConversationRuntimeClient(new HttpRepository('/api', async () => { throw new Error('selection must not invoke HTTP'); }));
  const deployment = { id, business_id: id, version_id: id, business_name: '业务', environment: 'TEST' as const, ready: true };
  const choice = { publicationId: id, name: '发起', kind: 'Action' as const, description: '', projections: [
    { kind: 'start' as const, value: { deployment, fields: [], sources: ['api' as const], confirmation: true as const } },
    { kind: 'start' as const, value: { deployment: { ...deployment, id: other }, fields: [], sources: ['api' as const], confirmation: true as const } },
  ] };
  const selected = client.actionSelection(choice, 1);
  expect(selected).toEqual({ kind: 'start', publicationId: id, deploymentId: other, fields: [] });
  expect(() => client.actionSelection(choice, -1)).toThrow(/目标/);
  expect(() => client.actionSelection({ ...choice, kind: 'Query' }, 0)).toThrow(/目标/);
  choice.projections[1].value.deployment.id = id;
  expect(selected.deploymentId).toBe(other);
});
