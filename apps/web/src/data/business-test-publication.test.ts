import { expect, it, vi } from 'vitest';
import { BusinessActionRecoveryStore, BusinessTestPublicationClient, businessPublicationError, matchingCandidatePublication, businessActionRecoveryFields, publicationMapping, type BusinessActionInput, type BusinessTestCandidate } from './business-test-publication';
import type { BusinessVersion, CapabilityDeclarationV4 } from './business-modeling-contract';
import { DataError, HttpResponseError } from './contracts';

const id = (n: number) => 'a5100000-0000-4000-8000-' + String(n).padStart(12, '0');
const owner = id(3), now = '2026-10-10T00:00:00Z';
function fixture(kind: 'Query' | 'Action' = 'Query', operation: 'query' | 'start' | 'approve' = kind === 'Query' ? 'query' : 'start') {
  const declaration: CapabilityDeclarationV4 = { id: id(4), version: '1', name: 'Independent capability', kind, input_fields: [], output_fields: [], semantics: 'Exact TEST operation', side_effects: kind === 'Action' ? 'Creates runtime facts' : 'None', intent: kind === 'Action' ? 'async' : 'sync', capability_requirement_ids: [], authorization_requirement: { resource_type: 'business_capability', action: kind === 'Query' ? 'query' : 'action', any_of_roles: [{ resource_id: id(5), version: '1' }], scope: 'all', resource_ids: [], ...(operation === 'query' ? {} : { workflow_operation: operation }) } };
  const version: BusinessVersion = { id: id(2), business_id: id(1), revision: 2, blueprint: { schema_version: '4', metadata: { name: 'Business', purpose: 'Independent TEST' }, workflow: null, fields: [], ui_fields: [], rules: [], statuses: [], transitions: [], requirements: [], bindings: [], permission_policies: [], configuration: { plugins: [], triggers: [], sla: [], notifications: [], metrics: [], views: [] }, capabilities: [declaration], runtime_definition: { human_tasks: [{ node_id: 'review', assignment: { mode: 'designated', user_ids: [owner] }, actions: [{ action: 'approve', actor: 'assignee', outcome: null, target_node_id: null, confirmation: true }], forbid_self_approval: false, editable_field_ids: [] }], status_mappings: [] } }, dependencies: [], readiness: { facts: [], design_ready: true, test_ready: true, production_ready: false, evidence_origin: 'authoritative' }, actor_id: owner, trace_id: id(6), frozen_at: now, integrity_hash: 'a'.repeat(64), status: 'Frozen' };
  const mapping = publicationMapping(version, declaration.id, kind === 'Query' ? 'instances' : operation === 'start' ? 'start' : 'task_action', operation === 'approve' ? 'review' : '');
  const candidate: BusinessTestCandidate = { id: id(7), mapping, declaration, business_hash: version.integrity_hash, digest: 'b'.repeat(64), created_by: owner, created_at: now };
  const test = { id: id(8), candidate_id: candidate.id, digest: candidate.digest, state: 'passed', execution_ref: id(9), actor_id: owner, trace_id: id(6), created_at: now };
  const publication = { id: id(10), candidate_id: candidate.id, test_id: test.id, enabled: true, revision: 1, published_by: owner, published_at: now };
  const calls: { path: string; method?: string; body?: unknown }[] = [];
  const request = vi.fn(async (path: string, method?: string, body?: unknown): Promise<unknown> => {
    calls.push({ path, method, body });
    if (path.endsWith('/candidates') || path.endsWith('/candidates/' + candidate.id)) return candidate;
    if (path.endsWith('/tests') || path.endsWith('/evidence')) return test;
    if (path.includes('?')) return [{ publication, candidate, business_name: 'Business', business_purpose: 'Independent TEST', business_revision: version.revision, selectable: true }];
    return publication;
  });
  return { version, candidate, test, publication, request, calls, client: new BusinessTestPublicationClient({ request }) };
}
it('prepares only an exact immutable declared capability and uses current public TEST paths', async () => {
  const f = fixture();
  expect(await f.client.prepare(f.version, f.candidate.mapping)).toEqual(f.candidate);
  expect(f.calls).toEqual([{ path: '/business-capability-publications/candidates', method: 'POST', body: f.candidate.mapping }]);
  expect(await f.client.candidate(f.candidate.id, f.version)).toEqual(f.candidate);
  const changed = { ...f.candidate.mapping, business_version_id: id(99) };
  await expect(f.client.prepare(f.version, changed)).rejects.toThrow();
  expect(f.calls).toHaveLength(2);
});
it('rejects response source, mapping and declaration changes before exposing a candidate', async () => {
  for (const change of [{ business_hash: 'c'.repeat(64) }, { mapping: { ...fixture().candidate.mapping, business_id: id(99) } }, { declaration: { ...fixture().candidate.declaration, semantics: 'forged' } }]) {
    const f = fixture(); f.request.mockResolvedValueOnce({ ...f.candidate, ...change });
    await expect(f.client.prepare(f.version, f.candidate.mapping)).rejects.toThrow('关联无效');
  }
});
it('never upgrades legacy authorization or unsupported field mappings', () => {
  const f = fixture(); Object.assign(f.candidate.declaration, { authorization_requirement: undefined });
  expect(() => publicationMapping(f.version, id(4), 'instances')).toThrow('旧授权');
  const output = fixture(); output.candidate.declaration.output_fields = [id(20)];
  expect(() => publicationMapping(output.version, id(4), 'instances')).toThrow('字段');
  const action = fixture('Action'); action.candidate.declaration.output_fields = [id(20)];
  expect(() => publicationMapping(action.version, id(4), 'start')).toThrow('输出字段');
});
it('rejects undeclared task/action mappings and mismatched query/action kind', () => {
  const f = fixture('Action', 'approve');
  expect(() => publicationMapping(f.version, id(4), 'task_action', 'unmodeled')).toThrow('人员任务');
  expect(() => publicationMapping(f.version, id(4), 'instances')).toThrow();
  expect(() => publicationMapping(f.version, id(4), 'start')).toThrow();
});
it('executes Query with no client evidence flags and requires matching evidence ownership', async () => {
  const f = fixture();
  expect(await f.client.query(f.candidate, owner)).toEqual(f.test);
  expect(f.calls[0].body).toEqual({});
  f.request.mockResolvedValueOnce({ ...f.test, actor_id: id(99) });
  await expect(f.client.query(f.candidate, owner)).rejects.toThrow();
  f.request.mockResolvedValueOnce({ ...f.test, digest: 'c'.repeat(64) });
  await expect(f.client.query(f.candidate, owner)).rejects.toThrow();
});
it('validates Query targets before any request', async () => {
  const f = fixture();
  await expect(f.client.query(f.candidate, owner, id(20))).rejects.toThrow();
  await expect(f.client.query({ ...f.candidate, mapping: { ...f.candidate.mapping, operation: 'instance' } }, owner)).rejects.toThrow();
  expect(f.calls).toHaveLength(0);
});
it('does not retry a lost Query response or manufacture passed evidence', async () => {
  const f = fixture(); f.request.mockRejectedValueOnce(new DataError('network', 'lost'));
  await expect(f.client.query(f.candidate, owner)).rejects.toThrow('lost');
  expect(f.request).toHaveBeenCalledOnce();
});
it('explicit publication remains separate, accepts server-retained evidence and does not reenable disabled releases', async () => {
  const f = fixture();
  await expect(f.client.publish(f.candidate, false)).rejects.toThrow('确认');
  expect(f.calls).toHaveLength(0);
  f.request.mockResolvedValueOnce({ ...f.publication, enabled: false, revision: 2 });
  expect((await f.client.publish(f.candidate, true)).enabled).toBe(false);
  expect(f.request.mock.calls[0][2]).toEqual({ confirmed: true });
});
it('publication read/disable reject mismatched identity or regressed revision', async () => {
  const f = fixture();
  f.request.mockResolvedValueOnce({ ...f.publication, enabled: true });
  await expect(f.client.disable(f.publication, f.candidate, true)).rejects.toThrow();
  f.request.mockResolvedValueOnce({ ...f.publication, enabled: false, revision: 2 });
  expect((await f.client.disable(f.publication, f.candidate, true)).revision).toBe(2);
  f.request.mockResolvedValueOnce({ ...f.publication, test_id: id(99) });
  await expect(f.client.read(f.publication, f.candidate)).rejects.toThrow();
  await expect(f.client.read({ ...f.publication, revision: 2 }, f.candidate)).rejects.toThrow();
});
it('preserves page offset and exact-version provenance without inventing catalog completeness', async () => {
  const f = fixture();
  expect(await f.client.list(f.version, 100)).toEqual([{ candidate: f.candidate, publication: f.publication, selectable: true }]);
  expect(f.calls[0].path).toContain('&limit=100&offset=100');
  f.request.mockResolvedValueOnce([{ candidate: f.candidate, publication: f.publication, business_revision: 99, selectable: true }]);
  await expect(f.client.list(f.version)).rejects.toThrow();
});
function actionFixture(task = false) {
  const f = fixture('Action', task ? 'approve' : 'start');
  const input: BusinessActionInput = task ? { kind: 'task_action', task_id: id(30), action: 'approve', expected_revision: 4, idempotency_key: 'action-original', confirmed: true, fields: {}, comment: 'approved', target_user_id: null } : { kind: 'start', deployment_id: id(30), idempotency_key: 'action-original', confirmed: true, fields: {} };
  const intent = { id: id(31), candidate_id: f.candidate.id, digest: f.candidate.digest, actor_id: owner, command_id: id(32), mode: 'candidate_test' as const, input, request_hash: 'd'.repeat(64), trace_id: id(6), created_at: now };
  const receipt = { id: intent.command_id, business_id: id(1), version_id: id(2), actor_id: owner, kind: task ? 'task' : 'start', key: 'bc-test:' + 'e'.repeat(64), request_hash: 'f'.repeat(64), trace_id: intent.trace_id, target_id: task ? input.kind === 'task_action' ? input.task_id : id(33) : id(33), state: 'pending', revision: 1, error_code: null };
  return { ...f, input, intent, receipt };
}
it('single-flights Action submission and recovers lost response with the identical input/key', async () => {
  const f = actionFixture(), input = structuredClone(f.input);
  let reject!: (reason: Error) => void;
  f.request.mockImplementationOnce(() => new Promise((_resolve, fail) => { reject = fail; }));
  const operation = f.client.action(f.candidate, owner, input), a = operation.submit(), b = operation.submit();
  expect(a).toBe(b); expect(f.request).toHaveBeenCalledOnce();
  input.idempotency_key = 'changed'; reject(new Error('lost'));
  await expect(a).rejects.toThrow();
  f.request.mockResolvedValueOnce(f.intent);
  expect(await operation.submit()).toEqual(f.intent);
  const bodies = f.request.mock.calls.map(call => call[2]); expect(bodies[0]).toEqual(bodies[1]);
  expect(await operation.submit()).toEqual(f.intent); expect(f.request).toHaveBeenCalledTimes(2);
});
it('normalizes whitespace exactly before capture and comparison with a canonical server receipt', async () => {
  const f = actionFixture(true); f.candidate.declaration.input_fields = [id(20)];
  const input: BusinessActionInput = { ...f.input, idempotency_key: '  action-original  ', fields: { [id(20)]: '  field value  ' }, ...(f.input.kind === 'task_action' ? { comment: ' approved ' } : {}) };
  const normalized = { ...f.input, fields: { [id(20)]: 'field value' } };
  f.request.mockResolvedValueOnce({ ...f.intent, input: normalized });
  expect((await f.client.action(f.candidate, owner, input).submit()).input).toEqual(normalized);
  expect(f.request.mock.calls[0][2]).toEqual(normalized);
});
it('accepts a real namespaced S3 receipt and separately records evidence only via the evidence route', async () => {
  const f = actionFixture(); f.request.mockResolvedValueOnce({ ...f.receipt, state: 'succeeded', revision: 3 });
  expect((await f.client.receipt(f.intent, f.candidate)).state).toBe('succeeded');
  expect(f.request).toHaveBeenCalledOnce();
  expect(await f.client.evidence(f.intent, f.candidate)).toEqual(f.test);
  expect(f.calls.at(-1)?.body).toEqual({});
  expect(f.calls.at(-1)?.path).toBe('/business-capability-publications/action-tests/' + f.intent.id + '/evidence');
});
it('rejects wrong command/actor/source/trace/target receipts and forged Action evidence', async () => {
  for (const changed of [{ id: id(99) }, { actor_id: id(99) }, { version_id: id(99) }, { trace_id: id(99) }, { target_id: id(99) }]) {
    const f = actionFixture(true); f.request.mockResolvedValueOnce({ ...f.receipt, ...changed });
    await expect(f.client.receipt(f.intent, f.candidate)).rejects.toThrow();
  }
  const f = actionFixture(); f.request.mockResolvedValueOnce({ ...f.test, candidate_id: id(99) });
  await expect(f.client.evidence(f.intent, f.candidate)).rejects.toThrow();
});
it.each(['pending', 'dispatching', 'failed', 'outcome_unknown'] as const)('keeps %s as its exact command state without synthesizing evidence or publication', async state => {
  const f = actionFixture(); f.request.mockResolvedValueOnce({ ...f.receipt, state });
  expect((await f.client.receipt(f.intent, f.candidate)).state).toBe(state); expect(f.request).toHaveBeenCalledOnce();
});
it.each([401, 403, 409, 503])('preserves %s failure and current-authority boundary', async status => {
  const f = fixture(), failure = new HttpResponseError(status, 'permission', 'private backend text'); f.request.mockRejectedValueOnce(failure);
  await expect(f.client.prepare(f.version, f.candidate.mapping)).rejects.toBe(failure);
  expect(businessPublicationError(failure)).not.toContain('private backend'); expect(f.request).toHaveBeenCalledOnce();
});
function memoryStore() { const values = new Map<string, string>(); return { values, getItem: (key: string) => values.get(key) ?? null, setItem: (key: string, value: string) => { values.set(key, value); }, removeItem: (key: string) => { values.delete(key); } }; }
it('retains only nonsecret recovery metadata and permits identical replay across reload', async () => {
  const f = actionFixture(true), storage = memoryStore(), store = new BusinessActionRecoveryStore(storage);
  f.candidate.declaration.input_fields = [id(20)]; f.input.fields = { [id(20)]: 'private business text' };
  if (f.input.kind === 'task_action') f.input.comment = 'private business comment';
  const pending = await store.retain(f.candidate.id, owner, f.input), reloaded = new BusinessActionRecoveryStore(storage);
  expect(reloaded.read(f.candidate.id, owner)).toEqual(pending);
  expect(await reloaded.retain(f.candidate.id, owner, structuredClone(f.input))).toEqual(pending);
  const data = [...storage.values.values()].join(); expect(data).not.toContain('private'); expect(data).not.toContain('fields');
  expect(reloaded.read(f.candidate.id, id(99))).toBeUndefined();
  await expect(reloaded.retain(f.candidate.id, owner, { ...f.input, idempotency_key: 'replacement' })).rejects.toThrow('不一致');
  await expect(reloaded.retain(f.candidate.id, owner, { ...f.input, fields: { [id(20)]: 'changed' } })).rejects.toThrow('不一致');
});
it('recovers accepted handle for read/evidence without storing original fields or comments', async () => {
  const f = actionFixture(true), storage = memoryStore(), store = new BusinessActionRecoveryStore(storage);
  await store.retain(f.candidate.id, owner, f.input); store.accepted(f.candidate.id, owner, f.intent);
  const recovered = new BusinessActionRecoveryStore(storage).read(f.candidate.id, owner)!;
  expect(recovered.intent?.id).toBe(f.intent.id);
  expect(JSON.stringify(recovered)).not.toContain('fields'); expect(JSON.stringify(recovered)).not.toContain('comment');
  f.request.mockResolvedValueOnce(f.receipt);
  expect((await f.client.receipt(recovered.intent!, f.candidate)).id).toBe(f.intent.command_id);
  expect((await f.client.evidence(recovered.intent!, f.candidate)).id).toBe(f.test.id);
});
it('refuses unreadable or unavailable recovery storage before a write can be prepared', async () => {
  const f = actionFixture(), storage = memoryStore(), store = new BusinessActionRecoveryStore(storage);
  storage.setItem('business-test-action:' + owner + ':' + f.candidate.id, '{}');
  expect(() => store.read(f.candidate.id, owner)).toThrow('恢复记录');
  const broken = new BusinessActionRecoveryStore({ getItem: () => null, setItem: () => { throw new Error('storage unavailable'); }, removeItem: () => {} });
  await expect(broken.retain(f.candidate.id, owner, f.input)).rejects.toThrow('storage unavailable');
  expect(f.request).not.toHaveBeenCalled();
});

function policyFixture(kind: 'Query' | 'Action' = 'Query', operation: 'query' | 'start' | 'approve' = kind === 'Query' ? 'query' : 'start') {
  const f = fixture(kind, operation), { authorization_requirement: _requirement, ...fields } = f.candidate.declaration;
  void _requirement;
  f.candidate.declaration = { ...fields, authorization: { resource_id: id(50), version: '2' } };
  f.version.blueprint.capabilities = [f.candidate.declaration];
  f.version.dependencies = [{ kind: 'business_permission_policy', resource_id: id(50), version: '2', path: 'capabilities/' + id(4) + '/permission' }];
  return f;
}
it.each(['query', 'start', 'approve'] as const)('retains exact frozen policy %s candidates through prepare, read, list and recovery without policy reads', async operation => {
  const f = policyFixture(operation === 'query' ? 'Query' : 'Action', operation);
  expect(publicationMapping(f.version, id(4), f.candidate.mapping.operation, f.candidate.mapping.node_id ?? '', f.candidate.mapping.task_action ?? '')).toEqual(f.candidate.mapping);
  expect(await f.client.prepare(f.version, f.candidate.mapping)).toEqual(f.candidate);
  expect(await f.client.candidate(f.candidate.id, f.version)).toEqual(f.candidate);
  expect((await f.client.list(f.version))[0].candidate).toEqual(f.candidate);
  expect(f.calls.map(call => call.path).every(path => path.startsWith('/business-capability-publications'))).toBe(true);
  expect(f.candidate.declaration.authorization_requirement).toBeUndefined();
  if (operation !== 'query') expect(businessActionRecoveryFields(f.version, f.candidate)).toEqual([]);
});
it('rejects ambiguous, old, noncanonical or unpinned policy provenance before making any request', async () => {
  const changes: ((f: ReturnType<typeof policyFixture>) => void)[] = [
    f => { Object.assign(f.version.blueprint, { schema_version: '3' }); },
    f => { f.version.dependencies = []; },
    f => { f.version.dependencies[0].version = '3'; },
    f => { f.version.dependencies[0].resource_id = id(99); },
    f => { f.version.dependencies[0].path = 'permission_policies/0'; },
    f => { f.version.dependencies[0].kind = 'business_role'; },
    f => { f.version.dependencies.push({ ...f.version.dependencies[0] }); },
    f => { f.version.blueprint.capabilities = [...f.version.blueprint.capabilities, f.candidate.declaration]; },
    f => { f.candidate.declaration.authorization!.version = '02'; f.version.dependencies[0].version = '02'; },
    f => { Object.assign(f.candidate.declaration, { authorization_requirement: fixture().candidate.declaration.authorization_requirement }); },
  ];
  for (const change of changes) {
    const f = policyFixture(); change(f);
    await expect(f.client.prepare(f.version, f.candidate.mapping)).rejects.toThrow();
    expect(f.request).not.toHaveBeenCalled();
  }
});
it('rejects replaced policy references, declaration, hash and mappings in server candidates', async () => {
  const f = policyFixture();
  for (const change of [
    { declaration: { ...f.candidate.declaration, authorization: { resource_id: id(99), version: '2' } } },
    { declaration: { ...f.candidate.declaration, authorization: { resource_id: id(50), version: '3' } } },
    { declaration: { ...f.candidate.declaration, semantics: 'replacement' } },
    { business_hash: 'c'.repeat(64) },
    { mapping: { ...f.candidate.mapping, business_version_id: id(99) } },
    { mapping: { ...f.candidate.mapping, operation: 'start' } },
  ]) {
    f.request.mockResolvedValueOnce({ ...f.candidate, ...change });
    await expect(f.client.candidate(f.candidate.id, f.version)).rejects.toThrow();
  }
});
it('requires a declared explicit task action without resolving or inventing policy constraints', () => {
  const f = policyFixture('Action', 'approve');
  expect(() => publicationMapping(f.version, id(4), 'task_action', 'review')).toThrow('人员任务');
  expect(() => publicationMapping(f.version, id(4), 'task_action', 'missing', 'approve')).toThrow('人员任务');
  expect(() => publicationMapping(f.version, id(4), 'task_action', 'review', 'reject')).toThrow('人员任务');
  expect(() => publicationMapping(f.version, id(4), 'instances')).toThrow();
  expect(() => publicationMapping(f.version, id(4), 'start', '', 'approve')).toThrow();
  expect(() => publicationMapping(f.version, id(4), 'unknown' as 'start')).toThrow();
  expect(publicationMapping(f.version, id(4), 'task_action', 'review', 'approve')).toEqual(f.candidate.mapping);
});

it('rejects parent list rows from a different candidate digest or declaration before publication recovery', async () => {
  const f = fixture(), item = { candidate: f.candidate, publication: f.publication, selectable: true };
  expect(matchingCandidatePublication(item, f.candidate)).toEqual(f.publication);
  expect(() => matchingCandidatePublication({ ...item, candidate: { ...f.candidate, digest: 'c'.repeat(64) } }, f.candidate)).toThrow();
  expect(() => matchingCandidatePublication({ ...item, candidate: { ...f.candidate, declaration: { ...f.candidate.declaration, name: 'other' } } }, f.candidate)).toThrow();
  expect(await f.client.read({ id: f.publication.id, test_id: f.publication.test_id, revision: 1 }, f.candidate)).toEqual(f.publication);
});

it.each([
  ['required_business_field', 422, '必填字段未填写'],
  ['file_field_requires_instance', 422, '附件字段需要在流程待办中上传，发起时不能填写'],
  ['attachment_not_on_instance', 422, '所选附件不属于此流程或已移除'],
  ['attachment_referenced_by_field', 409, '该附件已被字段引用，不能移除'],
  ['instance_already_ended', 409, '该测试流程已经结束'],
])('maps the runtime code %s to its Chinese sentence instead of the generic status text', (code, status, text) => {
  expect(businessPublicationError(new HttpResponseError(status, status === 409 ? 'conflict' : 'validation', 'x', code as never))).toBe(text);
});

it('keeps the generic sentences for 409 and 422 without a known detail code', () => {
  expect(businessPublicationError(new HttpResponseError(409, 'conflict', 'x'))).toContain('前置条件不满足');
  expect(businessPublicationError(new HttpResponseError(422, 'validation', 'x'))).toContain('提交字段不符合既有契约');
});

it('submits an external Query test request, polls with backoff and returns only a passed receipt', async () => {
  const { candidate, calls } = fixture();
  const external = { ...candidate, mapping: { ...candidate.mapping, operation: 'enterprise_query' as const }, declaration: { ...candidate.declaration, input_fields: [id(30)] } };
  const states = ['queued', 'dispatching', 'passed'];
  let requestId = '';
  const waits: number[] = [];
  const client = new BusinessTestPublicationClient({
    request: vi.fn(async (path: string, method?: string, body?: unknown) => {
      calls.push({ path, method, body });
      if (method === 'POST') requestId = (body as { request_id: string }).request_id;
      const state = states.shift() ?? 'passed';
      return { request_id: requestId, candidate_id: candidate.id, invocation_id: id(40), state, test_id: state === 'passed' ? id(41) : null };
    }),
  });
  await expect(client.enterpriseQuery(external, owner, { [id(31)]: 'x' }, async ms => { waits.push(ms); })).rejects.toThrow();
  const done = await client.enterpriseQuery(external, owner, { [id(30)]: 'x' }, async ms => { waits.push(ms); });
  expect(done).toEqual({ state: 'passed', test_id: id(41) });
  const posts = calls.filter(call => call.method === 'POST');
  expect(posts[0].path).toBe('/business-capability-publications/candidates/' + candidate.id + '/tests');
  expect(posts[0].body).toMatchObject({ fields: { [id(30)]: 'x' } });
  expect(calls.some(call => call.path.includes('/test-requests/' + requestId))).toBe(true);
  expect(waits.length).toBe(2);
  expect(waits[1]).toBeGreaterThan(waits[0]);
});

it.each([['failed', '调用失败'], ['rejected', '被拒绝'], ['result_unknown', '结果未知']])('maps an external Query test that ends %s to a readable error and never a pass', async (state, text) => {
  const { candidate } = fixture();
  const external = { ...candidate, mapping: { ...candidate.mapping, operation: 'enterprise_query' as const } };
  let requestId = '';
  const client = new BusinessTestPublicationClient({
    request: vi.fn(async (_path: string, method?: string, body?: unknown) => {
      if (method === 'POST') requestId = (body as { request_id: string }).request_id;
      return { request_id: requestId, candidate_id: candidate.id, invocation_id: id(40), state, test_id: null };
    }),
  });
  await expect(client.enterpriseQuery(external, owner, {}, async () => undefined)).rejects.toThrow(text);
});

it('stops polling after a bounded number of attempts', async () => {
  const { candidate } = fixture();
  const external = { ...candidate, mapping: { ...candidate.mapping, operation: 'enterprise_query' as const } };
  let requestId = '', reads = 0;
  const client = new BusinessTestPublicationClient({
    request: vi.fn(async (_path: string, method?: string, body?: unknown) => {
      if (method === 'POST') requestId = (body as { request_id: string }).request_id; else reads++;
      return { request_id: requestId, candidate_id: candidate.id, invocation_id: id(40), state: 'queued', test_id: null };
    }),
  });
  await expect(client.enterpriseQuery(external, owner, {}, async () => undefined)).rejects.toThrow('尚未完成');
  expect(reads).toBe(60);
});

it('submits an external Action test, polls it and returns only a passed receipt', async () => {
  const { candidate, calls } = fixture('Action');
  const external = { ...candidate, mapping: { ...candidate.mapping, operation: 'enterprise_action' as const }, declaration: { ...candidate.declaration, input_fields: [id(30)] } };
  const states = ['queued', 'dispatching', 'passed'];
  let requestId = '';
  const waits: number[] = [];
  const client = new BusinessTestPublicationClient({
    request: vi.fn(async (path: string, method?: string, body?: unknown) => {
      calls.push({ path, method, body });
      if (method === 'POST') requestId = (body as { request_id: string }).request_id;
      const state = states.shift() ?? 'passed';
      return { request_id: requestId, candidate_id: candidate.id, invocation_id: id(40), state, test_id: state === 'passed' ? id(41) : null };
    }),
  });
  await expect(client.enterpriseQuery(external, owner, {}, async () => undefined)).rejects.toThrow();
  const done = await client.enterpriseAction(external, owner, { [id(30)]: 'x' }, async ms => { waits.push(ms); });
  expect(done).toEqual({ state: 'passed', test_id: id(41) });
  expect(calls.filter(call => call.method === 'POST')[0].path).toBe('/business-capability-publications/candidates/' + candidate.id + '/tests');
  expect(waits.length).toBe(2);
});

it.each([['failed', '外部写入失败'], ['rejected', '被拒绝'], ['result_unknown', '避免重复写入']])('maps an external Action test that ends %s to a readable error and never a pass', async (state, text) => {
  const { candidate } = fixture('Action');
  const external = { ...candidate, mapping: { ...candidate.mapping, operation: 'enterprise_action' as const } };
  let requestId = '';
  const client = new BusinessTestPublicationClient({
    request: vi.fn(async (_path: string, method?: string, body?: unknown) => {
      if (method === 'POST') requestId = (body as { request_id: string }).request_id;
      return { request_id: requestId, candidate_id: candidate.id, invocation_id: id(40), state, test_id: null };
    }),
  });
  await expect(client.enterpriseAction(external, owner, {}, async () => undefined)).rejects.toThrow(text);
});

it('requires a configured external write for the enterprise_action mapping', () => {
  const { version } = fixture('Action');
  expect(() => publicationMapping(version, id(4), 'enterprise_action')).toThrow('尚未配置外部写入');
});
