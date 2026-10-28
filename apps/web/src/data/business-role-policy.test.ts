import { describe, expect, it, vi } from 'vitest';
import { AccessService, MemoryAccessToken, type AccessAction, type PolicyInput } from './access';
import { BusinessRolePolicyService, BusinessPolicyConflict, businessCapabilityInput, businessPolicyInputs } from './business-role-policy';
import type { RecordModel } from './contracts';

const id = (value: number) => '00000000-0000-4000-8000-' + String(value).padStart(12, '0');
const role: RecordModel = { id: id(1), name: '测试角色', description: '', module: 'business-roles', source: 'api', status: 'enabled', revision: 1, updatedAt: '', fields: {}, links: [] };
const catalog: AccessAction[] = [
  { domain: 'business', resource_type: 'business_capability', action: 'query' },
  { domain: 'business', resource_type: 'business_capability', action: 'action' },
  { domain: 'business', resource_type: 'human_task', action: 'approve' },
  { domain: 'platform', resource_type: 'permission_policy', action: 'update' },
];
const addition = () => businessCapabilityInput('query', id(2), id(3), id(4), catalog);
const original: PolicyInput = { resource_type: 'human_task', action: 'approve', effect: 'deny', scope: 'organization_subtree', resource_ids: [], environment: 'PROD', business_id: id(5), business_version_id: id(6) };
interface Request { method: string; path: string; body?: { expected_version: number; policies: PolicyInput[] } }
function setup() {
  let now = 0;
  const token = new MemoryAccessToken(() => now); token.accept('synthetic', 60);
  const store = (rules: PolicyInput[]) => rules.map((rule, index) => ({ ...structuredClone(rule), id: id(100 + index), role_id: role.id, domain: 'business' as const }));
  const state = { version: 7, rules: store([original]), catalog: structuredClone(catalog), allowed: true, subject: 'human',
    hook: undefined as ((request: Request) => Promise<Response | void> | Response | void) | undefined };
  const requests: Request[] = [];
  const transport = vi.fn<typeof fetch>(async (url, init) => {
    const request: Request = { path: String(url), method: init?.method ?? 'GET', body: init?.body ? JSON.parse(String(init.body)) : undefined };
    requests.push(request);
    const override = await state.hook?.(request); if (override) return override;
    if (request.path.endsWith('/decisions')) return Response.json({ subject_id: id(9), subject_type: state.subject, ...request.body,
      policy_version: state.version, decision: state.allowed ? 'allow' : 'deny', decision_code: 'synthetic', reason: 'Synthetic', trace_id: 'synthetic', timestamp: '2026-10-28T00:00:00Z' });
    if (request.path.endsWith('/catalog')) return Response.json({ actions: state.catalog });
    if (request.method === 'PUT') {
      if (request.body?.expected_version !== state.version) return new Response(null, { status: 409 });
      state.version++; state.rules = store(request.body.policies);
    }
    return Response.json({ policy_version: state.version, policies: state.rules });
  });
  const access = new AccessService('/api', transport, token), service = new BusinessRolePolicyService(access);
  return { state, token, service, access, requests, store, expire: () => { now = 61000; }, writes: () => requests.filter(row => row.method === 'PUT') };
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
    const recreated = new BusinessRolePolicyService(f.access), current = await recreated.load(role);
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
