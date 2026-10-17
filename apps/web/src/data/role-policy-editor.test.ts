import { describe, expect, it, vi } from 'vitest';
import {
  AccessService, MemoryAccessToken, type AccessAction, type AccessPolicy, type PolicyInput,
} from './access';
import type { RecordModel } from './contracts';
import {
  RolePolicyConflict, RolePolicyEditorService, rolePolicyScopes, validateRolePolicyInputs,
} from './role-policy-editor';

const uuid = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`;
const roleId = uuid(1), actorId = uuid(2), resourceId = uuid(3);
const role: RecordModel = {
  id: roleId, module: 'platform-roles', name: 'Synthetic bounded role', status: 'enabled',
  description: '', source: 'api', revision: 0, updatedAt: '2026-10-10T00:00:00Z', fields: {}, links: [],
};
const catalog: AccessAction[] = [
  { domain: 'platform', resource_type: 'platform_role', action: 'read' },
  { domain: 'platform', resource_type: 'model_credential', action: 'use' },
  { domain: 'platform', resource_type: 'plugin_manifest', action: 'publish' },
  { domain: 'business', resource_type: 'human_task', action: 'approve' },
];
function policy(change: Partial<PolicyInput> = {}): PolicyInput {
  return {
    action: 'read', resource_type: 'platform_role', effect: 'allow', scope: 'self_owned',
    resource_ids: [], environment: 'TEST', business_id: null, business_version_id: null, ...change,
  };
}
function stored(input: PolicyInput, index = 0): AccessPolicy {
  return { ...structuredClone(input), id: uuid(100 + index), role_id: roleId, domain: 'platform' };
}
interface Captured { url: string; method: string; body: unknown; bearer: string | null }
function setup(inputs: PolicyInput[] = [policy()]) {
  let now = 0;
  const token = new MemoryAccessToken(() => now);
  token.accept('synthetic', 60);
  const state = {
    version: 7, rules: inputs.map(stored), catalog: structuredClone(catalog),
    allowed: true, subjectType: 'human', putStatus: 200,
    hook: undefined as undefined | ((request: Captured) => Promise<Response | void> | Response | void),
  };
  const requests: Captured[] = [];
  const transport = vi.fn<typeof fetch>(async (url, init) => {
    const request = {
      url: String(url), method: init?.method ?? 'GET',
      body: init?.body ? JSON.parse(String(init.body)) : undefined,
      bearer: new Headers(init?.headers).get('Authorization'),
    };
    requests.push(request);
    const override = await state.hook?.(request);
    if (override) return override;
    if (request.url.endsWith('/decisions')) return Response.json({
      subject_id: actorId, subject_type: state.subjectType, ...(request.body as object),
      policy_version: state.version, decision: state.allowed ? 'allow' : 'deny',
      decision_code: 'synthetic_decision', reason: 'Synthetic decision', trace_id: 'synthetic-trace',
      timestamp: '2026-10-10T00:00:00Z',
    });
    if (request.url.endsWith('/catalog')) return Response.json({ actions: state.catalog });
    if (request.method === 'PUT') {
      if (state.putStatus !== 200) return Response.json({ detail: 'last_administrator' }, { status: state.putStatus });
      const body = request.body as { expected_version: number; policies: PolicyInput[] };
      if (body.expected_version !== state.version) return new Response(null, { status: 409 });
      state.version++;
      state.rules = body.policies.map((rule, index) => stored(rule, index + 1000));
    }
    return Response.json({ policy_version: state.version, policies: state.rules });
  });
  const access = new AccessService('/api', transport, token);
  const service = new RolePolicyEditorService(access);
  const recheck = vi.spyOn(token, 'recheck');
  return {
    token, state, requests, service, recheck,
    expire: () => { now = 61000; },
    writes: () => requests.filter(request => request.method === 'PUT'),
  };
}

describe('complete Platform policy input validation', () => {
  it.each(rolePolicyScopes)('retains the exact %s scope, effect and environment', scope => {
    const input = policy({ scope, effect: 'deny', environment: 'PROD', resource_ids: scope === 'explicit_resources' ? [resourceId] : [] });
    const result = validateRolePolicyInputs([input], catalog);
    expect(result).toEqual([input]);
    expect(result[0]).not.toBe(input);
    expect(result[0].resource_ids).not.toBe(input.resource_ids);
  });

  it.each([
    ['unknown resource', { resource_type: 'future_resource' }],
    ['unknown action', { action: 'delete' }],
    ['business action', { resource_type: 'human_task', action: 'approve' }],
    ['blank environment', { environment: '   ' }],
    ['leading whitespace', { environment: ' TEST' }],
    ['trailing whitespace', { environment: 'TEST\n' }],
    ['NUL environment', { environment: 'TE\0ST' }],
    ['oversized environment', { environment: 'T'.repeat(65) }],
    ['business context', { business_id: resourceId }],
    ['business version context', { business_version_id: resourceId }],
    ['missing business null', { business_id: undefined }],
    ['empty explicit resources', { scope: 'explicit_resources', resource_ids: [] }],
    ['duplicate IDs', { scope: 'explicit_resources', resource_ids: [resourceId, resourceId] }],
    ['case variant duplicate UUIDs', { scope: 'explicit_resources', resource_ids: ['abcdefab-0000-4000-8000-000000000001', 'ABCDEFAB-0000-4000-8000-000000000001'] }],
    ['external resource ID', { scope: 'explicit_resources', resource_ids: ['external-user'] }],
    ['IDs with a different scope', { scope: 'all', resource_ids: [resourceId] }],
    ['unknown scope', { scope: 'SELF' }],
    ['unknown effect', { effect: 'ALLOW' }],
  ])('rejects %s without silently broadening or normalizing the input', (_name, change) => {
    expect(() => validateRolePolicyInputs([policy(change as Partial<PolicyInput>)], catalog)).toThrow();
  });

  it('uses the complete current finite Platform catalog and never invents permission from catalog membership', () => {
    const input = policy({ resource_type: 'model_credential', action: 'use' });
    expect(validateRolePolicyInputs([input], catalog)).toEqual([input]);
    expect(() => validateRolePolicyInputs([input], catalog.filter(row => row.resource_type !== 'model_credential'))).toThrow();
    expect(validateRolePolicyInputs([], catalog)).toEqual([]);
    expect(() => validateRolePolicyInputs([input], [...catalog, catalog[0]])).toThrow();
  });

  it.each([
    ['unknown resource', { resource_type: 'future_resource' }, '请选择当前平台目录中的资源与动作'],
    ['unknown action', { action: 'delete' }, '请选择当前平台目录中的资源与动作'],
    ['business action', { resource_type: 'human_task', action: 'approve' }, '请选择当前平台目录中的资源与动作'],
    ['uppercase effect', { effect: 'ALLOW' }, '请选择允许或明确拒绝'],
    ['business context', { business_id: resourceId }, '平台策略不能包含业务或业务版本'],
    ['business version context', { business_version_id: resourceId }, '平台策略不能包含业务或业务版本'],
    ['IDs outside the explicit scope', { scope: 'all', resource_ids: [resourceId] }, '只有精确资源范围可以携带精确资源 ID'],
  ])('reports the %s boundary in Chinese without translating or mutating policy inputs', (_name, change, message) => {
    const proposed = [policy(), policy(change as Partial<PolicyInput>)], original = structuredClone(proposed), originalCatalog = structuredClone(catalog);
    let failure: unknown;
    try { validateRolePolicyInputs(proposed, catalog); } catch (error) { failure = error; }
    expect(failure).toMatchObject({ code: 'validation', message: `第 2 条规则：${message}` });
    expect(proposed).toEqual(original);
    expect(catalog).toEqual(originalCatalog);
  });
});

describe('versioned granular role editor HTTP workflow', () => {
  it('loads immutable Platform snapshots and the full Platform catalog without any mutation or inferred grants', async () => {
    const f = setup();
    const review = await f.service.load(role);
    expect(review).toMatchObject({ roleId, sessionGeneration: f.token.sessionSnapshot(), snapshot: { policy_version: 7 } });
    expect(review.catalog).toEqual(catalog.filter(row => row.domain === 'platform'));
    expect(Object.isFrozen(review)).toBe(true);
    expect(Object.isFrozen(review.snapshot.policies[0].resource_ids)).toBe(true);
    expect(Object.isFrozen(review.catalog[0])).toBe(true);
    expect(f.requests.every(request => request.method === 'GET')).toBe(true);
    expect(f.requests.every(request => request.bearer === 'Bearer synthetic')).toBe(true);
    expect(f.writes()).toHaveLength(0);
    expect(f.recheck).not.toHaveBeenCalled();
  });

  it('serializes all six scopes, mixed environments, ALLOW/DENY and untouched rules in one reviewed replacement', async () => {
    const rules = rolePolicyScopes.map((scope, index) => policy({
      scope, resource_ids: scope === 'explicit_resources' ? [resourceId, actorId] : [],
      effect: index % 2 ? 'deny' : 'allow', environment: index % 2 ? 'PROD' : 'TEST',
    }));
    rules.push(policy({ resource_type: 'model_credential', action: 'use', effect: 'deny' }));
    const f = setup(rules), review = await f.service.load(role);
    const proposed = validateRolePolicyInputs(review.snapshot.policies, review.catalog);
    proposed[0].effect = 'deny';
    const receipt = await f.service.save(role, review, proposed, review.sessionGeneration);
    expect(f.writes()).toHaveLength(1);
    expect(f.writes()[0]).toMatchObject({
      url: `/api/v1/access/role-policies/platform/${roleId}`,
      body: { expected_version: 7, policies: proposed },
    });
    expect(proposed.slice(1)).toEqual(rules.slice(1));
    expect(receipt.policy_version).toBe(8);
    expect(receipt.policies).toHaveLength(7);
    expect(validateRolePolicyInputs(receipt.policies, review.catalog)).toEqual(proposed);
    expect(f.recheck).toHaveBeenCalledTimes(1);
    expect(f.token.sessionSnapshot()).toBe(review.sessionGeneration);
    expect(f.requests.find(request => request.url.endsWith('/decisions'))?.body).toEqual({
      resource_type: 'permission_policy', action: 'update', resource_id: roleId,
    });
  });

  it('sends an explicitly reviewed empty policy set without adding defaults', async () => {
    const f = setup(), review = await f.service.load(role);
    const receipt = await f.service.save(role, review, [], review.sessionGeneration);
    expect(f.writes()[0].body).toEqual({ expected_version: 7, policies: [] });
    expect(receipt.policies).toEqual([]);
  });

  it.each(['preview', 'business', 'invalid ID'])('rejects %s roles before any HTTP', async kind => {
    const f = setup();
    const invalid = { ...role, ...(kind === 'preview' ? { source: 'mock' as const } : kind === 'business' ? { module: 'business-roles' as const } : { id: 'external-role' }) };
    await expect(f.service.load(invalid)).rejects.toHaveProperty('code');
    expect(f.requests).toHaveLength(0);
  });

  it('explains the business/version context requirement in Chinese without reading or changing a business role', async () => {
    const f = setup(), businessRole: RecordModel = { ...role, module: 'business-roles', name: 'Business role（虚构）', fields: { code: 'synthetic_business_role' } };
    const original = structuredClone(businessRole);
    await expect(f.service.load(businessRole)).rejects.toMatchObject({ code: 'unsupported', message: '业务策略必须在明确的业务与版本上下文中编辑' });
    expect(f.requests).toHaveLength(0);
    expect(f.recheck).not.toHaveBeenCalled();
    expect(businessRole).toEqual(original);
  });

  it.each(['version', 'environment', 'effect', 'scope', 'resource IDs', 'policy ID', 'catalog'])('exposes latest %s drift for comparison without a PUT', async kind => {
    const f = setup([policy({ scope: 'explicit_resources', resource_ids: [resourceId] })]);
    const review = await f.service.load(role);
    if (kind === 'version') f.state.version++;
    if (kind === 'environment') f.state.rules[0].environment = 'PROD';
    if (kind === 'effect') f.state.rules[0].effect = 'deny';
    if (kind === 'scope') { f.state.rules[0].scope = 'all'; f.state.rules[0].resource_ids = []; }
    if (kind === 'resource IDs') f.state.rules[0].resource_ids = [actorId];
    if (kind === 'policy ID') f.state.rules[0].id = uuid(400);
    if (kind === 'catalog') f.state.catalog.push({ domain: 'platform', resource_type: 'platform_role', action: 'create' });
    const error = await f.service.save(role, review, review.snapshot.policies, review.sessionGeneration).catch(error => error);
    expect(error).toBeInstanceOf(RolePolicyConflict);
    expect(error.latest.snapshot).toEqual({ policy_version: f.state.version, policies: f.state.rules });
    expect(f.writes()).toHaveLength(0);
    expect(f.recheck).not.toHaveBeenCalled();
    expect(review.snapshot.policy_version).toBe(7);
    expect(review.snapshot.policies[0].environment).toBe('TEST');
  });

  it('does not treat a catalog or snapshot ordering change as a policy change', async () => {
    const f = setup([policy(), policy({ effect: 'deny' })]), review = await f.service.load(role);
    f.state.catalog.reverse();
    f.state.rules.reverse();
    await f.service.save(role, review, review.snapshot.policies, review.sessionGeneration);
    expect(f.writes()).toHaveLength(1);
  });

  it('blocks revoked authority before policy reinspection or mutation', async () => {
    const f = setup(), review = await f.service.load(role);
    f.state.allowed = false;
    await expect(f.service.save(role, review, review.snapshot.policies, review.sessionGeneration)).rejects.toMatchObject({ code: 'permission' });
    expect(f.requests).toHaveLength(3);
    expect(f.writes()).toHaveLength(0);
    expect(f.recheck).not.toHaveBeenCalled();
  });

  it('rejects a Service Identity even if the advisory fixture claims ALLOW', async () => {
    const f = setup(), review = await f.service.load(role);
    f.state.subjectType = 'service';
    await expect(f.service.save(role, review, review.snapshot.policies, review.sessionGeneration)).rejects.toMatchObject({ code: 'permission', message: '平台策略编辑需要当前人员身份' });
    expect(f.writes()).toHaveLength(0);
    expect(f.requests).toHaveLength(3);
    expect(f.requests[2].body).toEqual({ resource_type: 'permission_policy', action: 'update', resource_id: roleId });
    expect(f.state.rules).toEqual(review.snapshot.policies);
    expect(f.recheck).not.toHaveBeenCalled();
  });

  it('does not claim last-administrator HTTP 409 as success, and exposes the unchanged latest snapshot', async () => {
    const f = setup(), review = await f.service.load(role);
    f.state.putStatus = 409;
    const error = await f.service.save(role, review, [], review.sessionGeneration).catch(error => error);
    expect(error).toBeInstanceOf(RolePolicyConflict);
    expect(error.message).toContain('最后管理员');
    expect(error.latest.snapshot).toEqual(review.snapshot);
    expect(f.writes()).toHaveLength(1);
    expect(f.state.rules).toEqual(review.snapshot.policies);
    expect(f.recheck).not.toHaveBeenCalled();
  });

  it('returns latest server state when a concurrent change wins after the frontend preflight', async () => {
    const f = setup(), review = await f.service.load(role);
    f.state.hook = request => { if (request.method === 'PUT') { f.state.version++; f.state.rules[0].environment = 'PROD'; } };
    const error = await f.service.save(role, review, [], review.sessionGeneration).catch(error => error);
    expect(error).toBeInstanceOf(RolePolicyConflict);
    expect(error.latest.snapshot).toMatchObject({ policy_version: 8, policies: [{ environment: 'PROD' }] });
    expect(f.writes()).toHaveLength(1);
    expect(f.recheck).not.toHaveBeenCalled();
  });

  it('keeps the conflict explicit when the latest snapshot cannot be read', async () => {
    const f = setup(), review = await f.service.load(role);
    f.state.putStatus = 409;
    f.state.hook = request => {
      if (f.writes().length && request.method === 'GET') return new Response(null, { status: 403 });
    };
    const error = await f.service.save(role, review, [], review.sessionGeneration).catch(error => error);
    expect(error).toBeInstanceOf(RolePolicyConflict);
    expect(error.latest).toBeNull();
    expect(f.writes()).toHaveLength(1);
  });

  it.each(['before save', 'decision', 'snapshot', 'catalog', 'write'])('cancels after session replacement at %s without success or stale token clearing', async stage => {
    const f = setup(), review = await f.service.load(role);
    const replaceSession = () => { f.token.clear(); f.token.accept('new-synthetic', 60); };
    if (stage === 'before save') replaceSession();
    f.state.hook = request => {
      const matches = stage === 'decision' && request.url.endsWith('/decisions') ||
        stage === 'snapshot' && request.method === 'GET' && request.url.includes('/role-policies/') ||
        stage === 'catalog' && request.url.endsWith('/catalog') || stage === 'write' && request.method === 'PUT';
      if (matches) replaceSession();
    };
    await expect(f.service.save(role, review, [], review.sessionGeneration)).rejects.toMatchObject({ code: 'permission' });
    expect(f.writes()).toHaveLength(stage === 'write' ? 1 : 0);
    expect(f.recheck).not.toHaveBeenCalled();
    expect(f.token.read()).toBe('new-synthetic');
  });

  it('does not accept a new generation supplied with an old reviewed snapshot', async () => {
    const f = setup(), review = await f.service.load(role);
    f.token.accept('new-synthetic', 60);
    await expect(f.service.save(role, review, [], f.token.sessionSnapshot())).rejects.toMatchObject({ code: 'permission' });
    expect(f.requests).toHaveLength(2);
  });

  it.each(['load', 'save'])('does not expose results if the session expires during %s', async stage => {
    const f = setup(), review = await f.service.load(role);
    f.state.hook = () => { f.expire(); };
    await expect(stage === 'load' ? f.service.load(role) : f.service.save(role, review, [], review.sessionGeneration)).rejects.toMatchObject({ code: 'permission' });
    expect(f.writes()).toHaveLength(0);
  });

  it('copies submitted rules before awaits and rejects concurrent submissions for the same role', async () => {
    const f = setup([policy({ scope: 'explicit_resources', resource_ids: [resourceId] })]);
    const review = await f.service.load(role);
    const input = validateRolePolicyInputs(review.snapshot.policies, review.catalog), expected = structuredClone(input);
    let resume!: () => void;
    const paused = new Promise<void>(resolve => { resume = resolve; });
    f.state.hook = request => request.url.endsWith('/decisions') ? paused : undefined;
    const pending = f.service.save(role, review, input, review.sessionGeneration);
    input[0].resource_ids.push(actorId);
    input[0].environment = 'PROD';
    input.push(policy({ effect: 'deny' }));
    await expect(f.service.save(role, review, [], review.sessionGeneration)).rejects.toMatchObject({ code: 'validation' });
    resume();
    await pending;
    expect(f.writes()).toHaveLength(1);
    expect(f.writes()[0].body).toEqual({ expected_version: 7, policies: expected });
  });

  it.each([401, 403, 422])('never turns HTTP %s write rejection into success', async status => {
    const f = setup(), review = await f.service.load(role);
    f.state.putStatus = status;
    await expect(f.service.save(role, review, [], review.sessionGeneration)).rejects.toHaveProperty('code');
    expect(f.writes()).toHaveLength(1);
    expect(f.recheck).not.toHaveBeenCalled();
  });

  it('reports an unknown transport outcome without automatically repeating the mutation', async () => {
    const f = setup(), review = await f.service.load(role);
    f.state.hook = request => { if (request.method === 'PUT') throw new Error('transport lost after possible commit'); };
    await expect(f.service.save(role, review, [], review.sessionGeneration)).rejects.toMatchObject({ code: 'network', message: expect.stringContaining('结果未知') });
    expect(f.writes()).toHaveLength(1);
    expect(f.recheck).not.toHaveBeenCalled();
  });

  it.each(['unchanged version', 'missing rule', 'changed environment', 'changed effect'])('does not claim a %s receipt as verified success', async kind => {
    const f = setup(), review = await f.service.load(role);
    f.state.hook = request => {
      if (request.method !== 'PUT') return;
      const rules = structuredClone(f.state.rules);
      if (kind === 'missing rule') rules.splice(0);
      if (kind === 'changed environment') rules[0].environment = 'PROD';
      if (kind === 'changed effect') rules[0].effect = 'deny';
      return Response.json({ policy_version: kind === 'unchanged version' ? 7 : 8, policies: rules });
    };
    await expect(f.service.save(role, review, review.snapshot.policies, review.sessionGeneration)).rejects.toMatchObject({ code: 'validation' });
    expect(f.writes()).toHaveLength(1);
    expect(f.recheck).not.toHaveBeenCalled();
  });
});
