import { describe, expect, it, vi } from 'vitest';
import { AccessService, MemoryAccessToken, type AccessAction, type PolicyInput } from './access';
import { BusinessRolePolicyService, BusinessPolicyConflict, businessCapabilityInput, businessPolicyInputs, businessPolicyAdditionInput, businessPolicyChoices } from './business-role-policy';
import { BusinessPolicyPendingJournal, type BusinessPolicyStorage } from './business-role-policy-pending';
import type { RecordModel } from './contracts';

const id = (value: number) => '00000000-0000-4000-8000-' + String(value).padStart(12, '0');
const role: RecordModel = { id: id(1), name: '测试角色', description: '', module: 'business-roles', source: 'api', status: 'enabled', revision: 1, updatedAt: '', fields: {}, links: [] };
const catalog: AccessAction[] = [
  ...(['query', 'action', 'subscribe'] as const).map(action => ({ domain: 'business' as const, resource_type: 'enterprise_capability', action })),
  ...(['read', 'reconcile', 'compensate', 'receive_event'] as const).map(action => ({ domain: 'business' as const, resource_type: 'capability_invocation', action })),
  { domain: 'business', resource_type: 'business_capability', action: 'query' },
  { domain: 'business', resource_type: 'business_capability', action: 'action' },
  { domain: 'business', resource_type: 'human_task', action: 'approve' },
  ...(['read', 'claim', 'submit', 'complete', 'transfer'] as const).map(action => ({ domain: 'business' as const, resource_type: 'human_task', action })),
  ...(['read', 'execute'] as const).map(action => ({ domain: 'business' as const, resource_type: 'business_resource', action })),
  ...(['read', 'activate', 'suspend', 'resume', 'reconcile'] as const).map(action => ({ domain: 'business' as const, resource_type: 'plugin_runtime', action })),
  { domain: 'business', resource_type: 'notification_intent', action: 'read' },
  { domain: 'platform', resource_type: 'permission_policy', action: 'update' },
];
const addition = () => businessCapabilityInput('query', id(2), id(3), id(4), catalog);
const original: PolicyInput = { resource_type: 'human_task', action: 'approve', effect: 'deny', scope: 'organization_subtree', resource_ids: [], environment: 'PROD', business_id: id(5), business_version_id: id(6) };
interface Request { method: string; path: string; body?: { expected_version: number; policies: PolicyInput[] } }
function memoryStorage(): BusinessPolicyStorage {
  const values = new Map<string, string>();
  return { getItem: key => values.get(key) ?? null, setItem: (key, value) => { values.set(key, value); }, removeItem: key => { values.delete(key); } };
}
function setup() {
  let now = 0;
  const token = new MemoryAccessToken(() => now); token.accept('synthetic', 60);
  const store = (rules: PolicyInput[]) => rules.map((rule, index) => ({ ...structuredClone(rule), id: id(100 + index), role_id: role.id, domain: 'business' as const }));
  const state = { version: 7, rules: store([original]), catalog: structuredClone(catalog), allowed: true, subject: 'human', actor: id(9),
    hook: undefined as ((request: Request) => Promise<Response | void> | Response | void) | undefined };
  const requests: Request[] = [];
  const transport = vi.fn<typeof fetch>(async (url, init) => {
    const request: Request = { path: String(url), method: init?.method ?? 'GET', body: init?.body ? JSON.parse(String(init.body)) : undefined };
    requests.push(request);
    const override = await state.hook?.(request); if (override) return override;
    if (request.path.endsWith('/session')) return Response.json({ subject_id: state.actor, subject_type: state.subject, policy_version: state.version });
    if (request.path.endsWith('/decisions')) return Response.json({ subject_id: state.actor, subject_type: state.subject, ...request.body,
      policy_version: state.version, decision: state.allowed ? 'allow' : 'deny', decision_code: 'synthetic', reason: 'Synthetic', trace_id: 'synthetic', timestamp: '2026-10-28T00:00:00Z' });
    if (request.path.endsWith('/catalog')) return Response.json({ actions: state.catalog });
    if (request.method === 'PUT') {
      if (request.body?.expected_version !== state.version) return new Response(null, { status: 409 });
      state.version++; state.rules = store(request.body.policies);
    }
    return Response.json({ policy_version: state.version, policies: state.rules });
  });
  const access = new AccessService('/api', transport, token), storage = memoryStorage(), journal = new BusinessPolicyPendingJournal(() => storage), service = new BusinessRolePolicyService(access, journal);
  return { state, token, service, access, requests, store, storage, journal, expire: () => { now = 61000; }, writes: () => requests.filter(row => row.method === 'PUT') };
}
describe('Business role capability policy addition', () => {
  it('reads only business role policies and appends one exact TEST grant with all existing fields preserved', async () => {
    const f = setup(), base = await f.service.load(role);
    expect(base.catalog.every(row => row.domain === 'business')).toBe(true);
    expect(Object.isFrozen(base.snapshot.policies[0])).toBe(true);
    const receipt = await f.service.save(role, base, addition(), () => true);
    expect(f.writes()).toHaveLength(1);
    expect(f.writes()[0]).toMatchObject({ path: `/api/v1/access/role-policies/business/${role.id}`, body: { expected_version: 7, policies: [original, addition()] } });
    expect(businessPolicyInputs(receipt)).toEqual([original, addition()]);
    expect(f.service.operation(role)?.phase).toBe('saved');
    await expect(f.service.save(role, base, addition(), () => true)).rejects.toThrow('已有保存请求');
    f.service.acknowledge(role);
    const next = await f.service.load(role);
    expect(() => f.service.propose(next, addition())).toThrow('已存在');
  });
  it.each(['', 'approve', 'delete'])('rejects action %s outside the bounded current catalog', action => {
    expect(() => businessCapabilityInput(action, id(2), id(3), id(4), catalog)).toThrow();
  });
  it('rejects the already saved semantic rule after controller recreation without a second PUT', async () => {
    const f = setup(), base = await f.service.load(role);
    await f.service.save(role, base, addition(), () => true);
    const recreated = new BusinessRolePolicyService(f.access, f.journal), current = await recreated.load(role);
    await expect(recreated.save(role, current, addition(), () => true)).rejects.toThrow('已存在');
    expect(f.writes()).toHaveLength(1);
  });
  it('rejects a platform-only catalog entry and altered scope or environment', async () => {
    expect(() => businessCapabilityInput('query', id(2), id(3), id(4), [{ domain: 'platform', resource_type: 'business_capability', action: 'query' }])).toThrow();
    const f = setup(), base = await f.service.load(role);
    for (const change of [{ environment: 'PROD' }, { scope: 'all', resource_ids: [] }, { effect: 'deny' }]) {
      expect(() => f.service.propose(base, { ...addition(), ...change } as PolicyInput)).toThrow();
    }
    expect(f.writes()).toHaveLength(0);
  });
  it('rejects foreign-role bases and non-API/platform roles before writing', async () => {
    const f = setup(), base = await f.service.load(role);
    await expect(f.service.load({ ...role, module: 'platform-roles' })).rejects.toThrow();
    await expect(f.service.load({ ...role, source: 'mock' })).rejects.toThrow();
    await expect(f.service.save({ ...role, id: id(99) }, base, addition(), () => true)).rejects.toThrow('不属于');
    expect(f.writes()).toHaveLength(0);
  });
  it.each(['version', 'policy', 'catalog'])('exposes base/latest %s conflict without silently rebasing', async change => {
    const f = setup(), base = await f.service.load(role);
    if (change === 'version') f.state.version++;
    if (change === 'policy') f.state.rules[0].effect = 'allow';
    if (change === 'catalog') f.state.catalog = f.state.catalog.filter(row => row.action !== 'action');
    const error = await f.service.save(role, base, addition(), () => true).catch(error => error);
    expect(error).toBeInstanceOf(BusinessPolicyConflict);
    expect(error.latest.snapshot).toEqual({ policy_version: f.state.version, policies: f.state.rules });
    expect(base.snapshot.policy_version).toBe(7); expect(base.snapshot.policies[0].effect).toBe('deny');
    expect(f.writes()).toHaveLength(0);
    await f.service.save(role, error.latest, addition(), () => true);
    expect(f.writes()).toHaveLength(1);
  });
  it('keeps a real PUT 409 separate and exposes latest rules for explicit selection', async () => {
    const f = setup(), base = await f.service.load(role);
    f.state.hook = request => { if (request.method === 'PUT') { f.state.version++; f.state.rules[0].effect = 'allow'; } };
    const error = await f.service.save(role, base, addition(), () => true).catch(error => error);
    expect(error).toBeInstanceOf(BusinessPolicyConflict); expect(error.latest.snapshot.policy_version).toBe(8);
    expect(f.writes()).toHaveLength(1); expect(f.service.operation(role)).toBeUndefined();
  });
  it('shows an unreadable latest snapshot as unresolved conflict, retaining the original base', async () => {
    const f = setup(), base = await f.service.load(role);
    f.state.hook = request => request.method === 'PUT' ? new Response(null, { status: 409 }) : f.writes().length ? new Response(null, { status: 403 }) : undefined;
    const error = await f.service.save(role, base, addition(), () => true).catch(error => error);
    expect(error).toBeInstanceOf(BusinessPolicyConflict); expect(error.latest).toBeNull();
    expect(base.snapshot.policies).toHaveLength(1);
  });
  it.each(['denied', 'service'])('blocks %s authority before any PUT', async kind => {
    const f = setup(), base = await f.service.load(role);
    if (kind === 'denied') f.state.allowed = false; else f.state.subject = 'service';
    await expect(f.service.save(role, base, addition(), () => true)).rejects.toHaveProperty('code', 'permission');
    expect(f.writes()).toHaveLength(0); expect(f.service.operation(role)).toBeUndefined();
  });
  it('distinguishes an explicit PUT 403 from unknown transport and does not claim success', async () => {
    const f = setup(), base = await f.service.load(role);
    f.state.hook = request => request.method === 'PUT' ? new Response(null, { status: 403 }) : undefined;
    await expect(f.service.save(role, base, addition(), () => true)).rejects.toHaveProperty('code', 'permission');
    expect(f.writes()).toHaveLength(1); expect(f.service.operation(role)).toBeUndefined();
  });
  it.each(['before commit', 'after commit', 'malformed receipt'])('locks %s uncertainty across reopen and uses GET-only recovery', async loss => {
    const f = setup(), base = await f.service.load(role);
    f.state.hook = request => {
      if (request.method !== 'PUT') return;
      if (loss !== 'before commit') { f.state.version++; f.state.rules = f.store(request.body!.policies); }
      if (loss === 'malformed receipt') return Response.json({ malformed: true });
      throw new Error('lost response');
    };
    await expect(f.service.save(role, base, addition(), () => true)).rejects.toThrow('待核实');
    const pending = f.service.operation(role)!; expect(pending.phase).toBe('unknown');
    await f.service.load(role);
    await expect(f.service.save(role, base, addition(), () => true)).rejects.toThrow('已有保存请求');
    const start = f.requests.length, result = await f.service.recover(role, pending);
    expect(f.requests.slice(start).every(request => request.method === 'GET')).toBe(true);
    expect(!!result).toBe(loss !== 'before commit'); expect(f.writes()).toHaveLength(1);
  });
  it.each(['role', 'domain'])('does not accept a write receipt with the wrong %s as success', async changed => {
    const f = setup(), base = await f.service.load(role);
    f.state.hook = request => {
      if (request.method !== 'PUT') return;
      const policies = f.store(request.body!.policies).map(rule => ({ ...rule, ...(changed === 'role' ? { role_id: id(99) } : { domain: 'platform' }) }));
      return Response.json({ policy_version: 8, policies });
    };
    await expect(f.service.save(role, base, addition(), () => true)).rejects.toThrow('待核实');
    expect(f.service.operation(role)?.phase).toBe('unknown'); expect(f.writes()).toHaveLength(1);
  });
  it.each(['later matching version', 'next mismatched set', 'read denied'])('does not turn %s into unknown-write success or unlock', async condition => {
    const f = setup(), base = await f.service.load(role);
    f.state.hook = request => { if (request.method === 'PUT') throw new Error('lost'); };
    await f.service.save(role, base, addition(), () => true).catch(() => undefined);
    const pending = f.service.operation(role)!;
    if (condition === 'later matching version') { f.state.version += 2; f.state.rules = f.store(pending.proposed); }
    if (condition === 'next mismatched set') f.state.version++;
    if (condition === 'read denied') f.state.hook = () => new Response(null, { status: 403 });
    const result = await f.service.recover(role, pending).catch(() => null);
    expect(result).toBeNull(); expect(pending.phase).toBe('unknown');
    await expect(f.service.save(role, base, addition(), () => true)).rejects.toThrow('已有保存请求');
    expect(f.writes()).toHaveLength(1);
  });
  it.each(['unmounted', 'identity changed', 'expired'])('stops before PUT when %s during the preflight', async kind => {
    const f = setup(), base = await f.service.load(role); let mounted = true;
    f.state.hook = request => { if (request.path.endsWith('/decisions')) {
      if (kind === 'unmounted') mounted = false;
      if (kind === 'identity changed') f.token.accept('different-human', 60);
      if (kind === 'expired') f.expire();
    } };
    await expect(f.service.save(role, base, addition(), () => mounted)).rejects.toHaveProperty('code', 'permission');
    expect(f.writes()).toHaveLength(0);
  });
  it('keeps same-Human renewal and blocks concurrent saves without changing the confirmed input', async () => {
    const f = setup(), base = await f.service.load(role); let release!: () => void;
    const waiting = new Promise<void>(resolve => { release = resolve; });
    f.state.hook = request => request.path.endsWith('/decisions') ? waiting : undefined;
    const input = addition(), pending = f.service.save(role, base, input, () => true);
    input.resource_ids.push(id(22));
    await expect(f.service.save(role, base, addition(), () => true)).rejects.toThrow('已有保存请求');
    f.token.rotate('same-human', 60, f.token.credentialSnapshot()); release();
    await pending; expect(f.writes()[0].body?.policies).toEqual([original, addition()]);
  });
});

const runtimeAddition = (resource: string, action: string, scope: string, resourceId = '') =>
  businessPolicyAdditionInput(resource, action, scope, id(2), id(3), resourceId, catalog);
describe('bounded runtime permission additions under the existing complete-policy contract', () => {
  const allowed = [
    ...['query','action','subscribe'].map(action=>['enterprise_capability',action,'explicit_resources']),
    ...['read','reconcile','receive_event'].flatMap(action=>['all','explicit_resources'].map(scope=>['capability_invocation',action,scope])),
    ['capability_invocation','compensate','explicit_resources'],
    ['business_resource', 'read', 'all'],
    ...['read','activate','suspend','resume','reconcile'].flatMap(action=>['all','explicit_resources'].map(scope=>['plugin_runtime',action,scope])),
    ...['self_owned','all','explicit_resources'].map(scope=>['notification_intent','read',scope]),
    ['business_capability', 'query', 'explicit_resources'], ['business_capability', 'action', 'explicit_resources'],
    ['business_resource', 'read', 'self_owned'], ['business_resource', 'read', 'explicit_resources'], ['business_resource', 'execute', 'all'],
    ['human_task', 'read', 'self_owned'], ['human_task', 'read', 'all'], ['human_task', 'read', 'explicit_resources'],
    ['human_task', 'claim', 'all'], ['human_task', 'claim', 'explicit_resources'], ['human_task', 'submit', 'self_owned'], ['human_task', 'complete', 'self_owned'],
    ['human_task', 'transfer', 'self_owned'],
  ];
  it.each(allowed)('saves %s/%s/%s with the original deny and fields unchanged', async (resource, action, scope) => {
    const f = setup(), base = await f.service.load(role), input = runtimeAddition(resource, action, scope, scope === 'explicit_resources' ? id(4) : '');
    expect(input).toEqual({ resource_type: resource, action, effect: 'allow', scope, resource_ids: scope === 'explicit_resources' ? [id(4)] : [], environment: 'TEST', business_id: id(2), business_version_id: id(3) });
    const receipt = await f.service.save(role, base, input, () => true);
    expect(f.writes()).toHaveLength(1); expect(f.writes()[0].body).toEqual({ expected_version: 7, policies: [original, input] });
    expect(businessPolicyInputs(receipt)).toEqual([original, input]);
  });
  it.each([
    ['human_task', 'approve', 'self_owned'], ['human_task', 'claim', 'self_owned'], ['human_task', 'submit', 'all'],
    ['human_task', 'complete', 'all'], ['human_task', 'submit', 'explicit_resources'], ['human_task', 'complete', 'explicit_resources'],
    ['human_task', 'transfer', 'all'], ['human_task', 'transfer', 'explicit_resources'],
    ['business_resource', 'read', 'organization'], ['business_resource', 'execute', 'self_owned'], ['business_resource', 'execute', 'explicit_resources'],
    ['business_capability', 'query', 'all'], ['human_task', 'read', 'organization_subtree'], ['file', 'read', 'all'],
  ])('rejects %s/%s/%s even if an adjacent catalog entry exists', (resource, action, scope) => {
    expect(() => runtimeAddition(resource, action, scope, scope === 'explicit_resources' ? id(4) : '')).toThrow();
  });
  it('intersects the closed menu with current Business catalog entries and deduplicates entries', () => {
    const choices = businessPolicyChoices([...catalog, catalog[0], { domain: 'platform', resource_type: 'human_task', action: 'cancel' }]);
    expect(choices).toHaveLength(22); expect(choices.some(choice => (choice.action as string) === 'approve')).toBe(false);
    expect(businessPolicyChoices(catalog.filter(row => row.action !== 'transfer')).some(choice => choice.action === 'transfer')).toBe(false);
    expect(businessPolicyChoices([{ domain: 'platform', resource_type: 'human_task', action: 'read' }])).toEqual([]);
  });
  it.each(['', 'not-a-uuid'])('requires exact resource IDs and Business/version UUIDs (%s)', invalid => {
    expect(() => runtimeAddition('human_task', 'claim', 'explicit_resources', invalid)).toThrow();
    expect(() => businessPolicyAdditionInput('human_task', 'claim', 'all', invalid, id(3), '', catalog)).toThrow();
    expect(() => businessPolicyAdditionInput('human_task', 'claim', 'all', id(2), invalid, '', catalog)).toThrow();
  });
  it('rejects hidden IDs, additional explicit IDs, non-TEST and deny additions without altering the complete old policy', async () => {
    const f = setup(), base = await f.service.load(role), input = runtimeAddition('human_task', 'claim', 'explicit_resources', id(4));
    expect(() => runtimeAddition('human_task', 'submit', 'self_owned', id(4))).toThrow();
    for (const change of [{ resource_ids: [id(4), id(8)] }, { environment: 'PROD' }, { effect: 'deny' }, { business_id: null }, { business_version_id: null }]) {
      expect(() => f.service.propose(base, { ...input, ...change } as PolicyInput)).toThrow();
    }
    expect(businessPolicyInputs(base.snapshot)).toEqual([original]); expect(f.writes()).toHaveLength(0);
  });
  it('refuses to save when the selected runtime action disappears from the current catalog', async () => {
    const f = setup(), base = await f.service.load(role), input = runtimeAddition('human_task', 'claim', 'all');
    f.state.catalog = f.state.catalog.filter(row => row.action !== 'claim');
    const error = await f.service.save(role, base, input, () => true).catch(error => error);
    expect(error).toBeInstanceOf(BusinessPolicyConflict); expect(f.writes()).toHaveLength(0);
    expect(() => f.service.propose(error.latest, input)).toThrow();
  });
  it.each(['business_id', 'business_version_id', 'scope'])('does not treat a runtime receipt with different %s as success', async field => {
    const f = setup(), base = await f.service.load(role), input = runtimeAddition('human_task', 'submit', 'self_owned');
    f.state.hook = request => {
      if (request.method !== 'PUT') return;
      const policies = f.store(request.body!.policies); Object.assign(policies[1], { [field]: field === 'scope' ? 'all' : id(999) });
      return Response.json({ policy_version: 8, policies });
    };
    await expect(f.service.save(role, base, input, () => true)).rejects.toThrow('待核实');
    expect(f.service.operation(role)?.phase).toBe('unknown'); expect(f.writes()).toHaveLength(1);
    f.state.version = 9; f.state.rules = f.store([original, input]); f.state.hook = undefined;
    const start = f.requests.length;
    expect(await f.service.recover(role, f.service.operation(role)!)).toBeNull();
    expect(f.requests.slice(start).every(request => request.method === 'GET')).toBe(true);
    await expect(f.service.save(role, base, input, () => true)).rejects.toThrow('已有保存请求'); expect(f.writes()).toHaveLength(1);
  });
});

describe('stable-Human durable unknown recovery', () => {
  it.each(['before', 'after'])('survives a full service recreation after %s-commit response loss and only recovers the exact next set', async when => {
    const f = setup(), base = await f.service.load(role), input = runtimeAddition('human_task', 'complete', 'self_owned');
    f.state.hook = request => {
      if (request.method !== 'PUT') return;
      if (when === 'after') { f.state.version++; f.state.rules = f.store(request.body!.policies); }
      throw new Error('lost response');
    };
    await expect(f.service.save(role, base, input, () => true)).rejects.toThrow('待核实');
    const durable = f.journal.read(id(9), role.id)!; expect(durable.base_version).toBe(7); expect(durable.proposed_digest).toMatch(/^[0-9a-f]{64}$/);
    f.token.accept('same-human-new-page-session', 60);
    const recreated = new BusinessRolePolicyService(f.access, f.journal), start = f.requests.length;
    const current = await recreated.load(role), pending = recreated.operation(role)!;
    expect(pending.restored).toBe(true); expect(pending.proposed).toEqual([]); expect(pending.base.snapshot.policies).toEqual([]);
    await expect(recreated.save(role, current, input, () => true)).rejects.toThrow('已有保存请求');
    const receipt = await recreated.recover(role, pending);
    expect(!!receipt).toBe(when === 'after'); expect(f.writes()).toHaveLength(1);
    expect(f.requests.slice(start).every(request => request.method === 'GET')).toBe(true);
    expect(!!f.journal.read(id(9), role.id)).toBe(when === 'before');
  });
  it.each(['403', '404', 'empty', 'later', 'wrong role', 'wrong domain'])('retains the durable lock for %s after a reload', async condition => {
    const f = setup(), base = await f.service.load(role), input = runtimeAddition('human_task', 'claim', 'all');
    f.state.hook = request => { if (request.method === 'PUT') throw new Error('lost'); };
    await f.service.save(role, base, input, () => true).catch(() => undefined);
    f.state.version = condition === 'later' ? 9 : 8; f.state.rules = condition === 'empty' ? [] : f.store([original, input]);
    if (condition === 'wrong role') f.state.rules[1].role_id = id(99);
    if (condition === 'wrong domain') Object.assign(f.state.rules[1], { domain: 'platform' });
    f.state.hook = request => request.path.includes('/role-policies/') && ['403', '404'].includes(condition) ? new Response(null, { status: Number(condition) }) : undefined;
    const recreated = new BusinessRolePolicyService(f.access, f.journal), start = f.requests.length;
    await recreated.load(role).catch(() => undefined);
    const pending = recreated.operation(role)!; expect(pending.restored).toBe(true);
    expect(await recreated.recover(role, pending).catch(() => null)).toBeNull();
    expect(pending.phase).toBe('unknown'); expect(f.journal.read(id(9), role.id)).toBeDefined();
    expect(f.requests.slice(start).every(request => request.method === 'GET')).toBe(true); expect(f.writes()).toHaveLength(1);
  });
  it('does not erase another actor pending and restores it on the same actor next login', async () => {
    const f = setup(), base = await f.service.load(role);
    f.state.hook = request => { if (request.method === 'PUT') throw new Error('lost'); };
    await f.service.save(role, base, addition(), () => true).catch(() => undefined);
    const originalPending = f.journal.read(id(9), role.id);
    f.state.actor = id(10); f.token.accept('another-human', 60);
    const other = await f.service.load(role); expect(other.actorId).toBe(id(10)); expect(f.service.operation(role)).toBeUndefined();
    expect(f.journal.read(id(9), role.id)).toEqual(originalPending);
    f.state.actor = id(9); f.token.accept('original-human-returned', 60); await f.service.load(role);
    expect(f.service.operation(role)?.restored).toBe(true); expect(f.writes()).toHaveLength(1);
  });
  it('rechecks the decision Human against the reviewed actor and refuses a mismatched subject before PUT', async () => {
    const f = setup(), base = await f.service.load(role); f.state.actor = id(88);
    await expect(f.service.save(role, base, addition(), () => true)).rejects.toHaveProperty('code', 'permission');
    expect(f.writes()).toHaveLength(0);
  });
  it.each(['throw', 'silent', 'corrupt'])('never issues PUT if durable intent %s fails', async kind => {
    const f = setup(), base = await f.service.load(role);
    if (kind === 'throw') vi.spyOn(f.storage, 'setItem').mockImplementation(() => { throw new Error(); });
    if (kind === 'silent') vi.spyOn(f.storage, 'setItem').mockImplementation(() => {});
    if (kind === 'corrupt') { f.journal.write({ schema_version: 'business-role-policy-pending/1', actor_id: id(9), role_id: role.id, base_version: 7, proposed_digest: 'a'.repeat(64) });
      vi.spyOn(f.storage, 'getItem').mockReturnValue('{invalid'); }
    await expect(f.service.save(role, base, addition(), () => true)).rejects.toThrow('不能发出'); expect(f.writes()).toHaveLength(0);
  });
  it('keeps the original durable pending when the actor changes while a committed response is in flight', async () => {
    const f = setup(), base = await f.service.load(role);
    f.state.hook = request => { if (request.method === 'PUT') { f.state.actor = id(10); f.token.accept('another-human', 60); } };
    await expect(f.service.save(role, base, addition(), () => true)).rejects.toThrow('待核实');
    expect(f.journal.read(id(9), role.id)).toBeDefined(); expect(f.writes()).toHaveLength(1);
    await f.service.load(role); expect(f.service.operation(role)).toBeUndefined();
    f.state.actor = id(9); f.token.accept('original-human', 60);
    await f.service.load(role); expect(f.service.operation(role)?.restored).toBe(true);
  });
});

it('does not let an older delayed PUT receipt erase a later unknown operation from another controller', async () => {
  const f = setup(), originalBase = await f.service.load(role);
  let committed!: () => void, release!: () => void, count = 0;
  const firstCommitted = new Promise<void>(resolve => { committed = resolve; });
  const delayed = new Promise<void>(resolve => { release = resolve; });
  f.state.hook = async request => {
    if (request.method !== 'PUT') return;
    count++; f.state.version++; f.state.rules = f.store(request.body!.policies);
    if (count === 1) {
      const originalReceipt = structuredClone({ policy_version: f.state.version, policies: f.state.rules });
      committed(); await delayed; return Response.json(originalReceipt);
    }
    throw new Error('second committed PUT response lost');
  };
  const first = f.service.save(role, originalBase, addition(), () => true);
  await firstCommitted;
  const second = new BusinessRolePolicyService(f.access, f.journal);
  await second.load(role);
  const firstObserved = second.operation(role)!;
  expect(firstObserved.restored).toBe(true);
  expect((await second.recover(role, firstObserved))?.policy_version).toBe(8);
  second.acknowledge(role);
  const nextBase = await second.load(role), nextInput = runtimeAddition('human_task', 'complete', 'self_owned');
  await expect(second.save(role, nextBase, nextInput, () => true)).rejects.toThrow('待核实');
  const nextPending = f.journal.read(id(9), role.id)!;
  expect(nextPending.base_version).toBe(8);
  expect(second.operation(role)?.phase).toBe('unknown');
  release(); await expect(first).rejects.toThrow('待核实记录');
  expect(f.journal.read(id(9), role.id)).toEqual(nextPending);
  expect(f.service.operation(role)?.phase).toBe('unknown');
  const third = new BusinessRolePolicyService(f.access, f.journal), reloaded = await third.load(role);
  expect(third.operation(role)?.pending).toEqual(nextPending);
  await expect(third.save(role, reloaded, nextInput, () => true)).rejects.toThrow('已有保存请求');
  expect(f.writes()).toHaveLength(2);
});
