import { describe, expect, it, vi } from 'vitest';
import type { AccessSession } from './access';
import type { BusinessDto } from './business-modeling-contract';
import type { BusinessReadiness } from './business-workspace';
import { DataError, HttpResponseError } from './contracts';
import { RealRequirementsService, type RequirementsPorts } from './real-requirements';

const id = 'a1100000-0000-4000-8000-000000000001', second = 'a1100000-0000-4000-8000-000000000002';
const needId = 'a1100000-0000-4000-8000-000000000003', resourceId = 'a1100000-0000-4000-8000-000000000004';
const userId = 'a1100000-0000-4000-8000-000000000005';
function receipt(businessId = id): BusinessDto {
  return { id: businessId, draft_id: second, owner_id: userId, revision: 3, created_at: '2026-10-09T00:00:00Z', updated_at: '2026-10-09T00:00:00Z', blueprint: {
    schema_version: '1', metadata: { name: '授权业务', purpose: '真实来源' }, workflow: null, fields: [], ui_fields: [], rules: [], statuses: [], transitions: [], capabilities: [], permission_policies: [],
    configuration: { plugins: [], triggers: [], sla: [], notifications: [], metrics: [], views: [] },
    requirements: [{ id: needId, kind: 'knowledge_asset', description: '作业指引', source_node_id: null, origin: 'business_interview', mandatory: true, confirmed: true }],
    bindings: [{ requirement_id: needId, reference: { resource_id: resourceId, version: '2' }, confirmed_by: userId, confirmed_at: '2026-10-09T00:00:00Z' }],
  } };
}
function readiness(state = 'Ready', evidenceOrigin: 'authoritative' | 'synthetic' = 'authoritative'): BusinessReadiness {
  return { evidenceOrigin, facts: [{ label: 'requirement/' + needId, state, detail: '覆盖、有效性与访问已核验' }], confirmed: 1, total: 1, design: true, test: true, production: false };
}
function setup(rows: unknown[] = [receipt()]) {
  let generation = 1;
  const ports = {
    session: vi.fn(async (): Promise<AccessSession> => ({ subject_id: userId, subject_type: 'human', policy_version: 2 })),
    generation: () => generation,
    request: vi.fn(async (path: string): Promise<unknown> => path.includes('?') ? rows : rows.find(row => (row as BusinessDto).id === path.split('/').at(-1))),
    readiness: vi.fn<(businessId: string) => Promise<BusinessReadiness>>().mockResolvedValue(readiness()),
  } satisfies RequirementsPorts;
  return { ports, service: new RealRequirementsService(ports), changeGeneration: () => { generation++; } };
}

it('projects authorized parent facts using one bounded source window and a revision reread', async () => {
  const { ports, service } = setup();
  const result = await service.load(40);
  expect(ports.request.mock.calls).toEqual([['/businesses?limit=20&offset=40'], ['/businesses/' + id]]);
  expect(ports.readiness).toHaveBeenCalledExactlyOnceWith(id);
  expect(ports.session.mock.invocationCallOrder[0]).toBeLessThan(ports.request.mock.invocationCallOrder[0]);
  expect(ports.readiness.mock.invocationCallOrder[0]).toBeLessThan(ports.request.mock.invocationCallOrder[1]);
  expect(result).toMatchObject({ subjectId: userId, offset: 40, limit: 20, businesses: [{ status: 'ok', revision: 3, requirements: [{ businessId: id, id: needId, binding: { resourceId, version: '2' }, satisfied: true, state: 'Ready' }] }] });
  expect(result).not.toHaveProperty('total'); expect(result).not.toHaveProperty('hasNext');
});

it('reads a selected business directly without a catalog query', async () => {
  const { ports, service } = setup();
  const result = await service.load(20, id);
  expect(ports.request.mock.calls).toEqual([['/businesses/' + id], ['/businesses/' + id]]);
  expect(result).toMatchObject({ businessId: id, offset: 0 });
});

describe('satisfaction needs independent authoritative evidence', () => {
  it.each(['Confirmed', 'Needs Confirmation', 'Missing Dependency', 'Conflict', 'Not Applicable'])('does not treat %s as knowledge satisfaction', async state => {
    const { ports, service } = setup(); ports.readiness.mockResolvedValue(readiness(state));
    expect((await service.load()).businesses[0]).toMatchObject({ status: 'ok', requirements: [{ confirmed: true, satisfied: false, state }] });
  });
  it('does not accept synthetic Ready evidence', async () => {
    const { ports, service } = setup(); ports.readiness.mockResolvedValue(readiness('Ready', 'synthetic'));
    expect((await service.load()).businesses[0]).toMatchObject({ status: 'ok', requirements: [{ evidenceOrigin: 'synthetic', satisfied: false }] });
  });
  it.each(['binding', 'confirmation', 'fact'])('does not infer missing %s', async missing => {
    const row = receipt();
    if (missing === 'binding') row.blueprint.bindings = [];
    if (missing === 'confirmation') row.blueprint.requirements[0].confirmed = false;
    const { ports, service } = setup([row]);
    if (missing === 'fact') ports.readiness.mockResolvedValue({ ...readiness(), facts: [] });
    expect((await service.load()).businesses[0]).toMatchObject({ status: 'ok', requirements: [{ satisfied: false }] });
  });
});

it.each([403, 500])('keeps per-business %s visible while retaining successful siblings', async status => {
  const { ports, service } = setup([receipt(), receipt(second)]);
  ports.readiness.mockImplementation(async businessId => {
    if (businessId === id) throw new HttpResponseError(status, status === 403 ? 'permission' : 'network', 'private-response');
    return readiness();
  });
  const result = await service.load();
  expect(result.businesses[0]).toMatchObject({ businessId: id, status: status === 403 ? 'denied' : 'error' });
  expect(result.businesses[0]).not.toHaveProperty('requirements');
  expect(JSON.stringify(result)).not.toContain('private-response');
  expect(result.businesses[1]).toMatchObject({ businessId: second, status: 'ok' });
});

it('never merges readiness across a changed revision', async () => {
  const { ports, service } = setup();
  ports.request.mockImplementation(async path => path.includes('?') ? [receipt()] : { ...receipt(), revision: 4 });
  const result = await service.load();
  expect(result.businesses[0]).toMatchObject({ status: 'stale' });
  expect(result.businesses[0]).not.toHaveProperty('requirements');
});

it('preserves reread denial rather than showing earlier readable facts', async () => {
  const { ports, service } = setup();
  ports.request.mockImplementation(async path => {
    if (path.includes('?')) return [receipt()];
    throw new HttpResponseError(403, 'permission', 'private-response');
  });
  expect((await service.load()).businesses[0]).toMatchObject({ status: 'denied' });
});

it('rejects another business returned for a direct lookup', async () => {
  const { ports, service } = setup(); ports.request.mockResolvedValue(receipt(second));
  expect((await service.load(0, id)).businesses[0]).toMatchObject({ status: 'error' });
  expect(ports.readiness).not.toHaveBeenCalled();
});

it('keeps an empty permission-filtered window open without claiming end or total', async () => {
  const { service } = setup([]);
  expect(await service.load(80)).toEqual({ subjectId: userId, offset: 80, limit: 20, businesses: [] });
});

it.each([-1, 1.5, NaN, Infinity, Number.MAX_SAFE_INTEGER + 1])('rejects unsafe offset %s before network use', async offset => {
  const { ports, service } = setup(); await expect(service.load(offset)).rejects.toMatchObject({ code: 'validation' }); expect(ports.session).not.toHaveBeenCalled();
});

it('rejects non-platform business IDs and overfull/duplicate windows', async () => {
  const { ports, service } = setup();
  await expect(service.load(0, '../knowledge')).rejects.toMatchObject({ code: 'validation' }); expect(ports.session).not.toHaveBeenCalled();
  ports.request.mockResolvedValue(Array.from({ length: 21 }, () => receipt()));
  await expect(service.load()).rejects.toMatchObject({ code: 'validation' });
  ports.request.mockResolvedValue([receipt(), receipt()]);
  await expect(service.load()).rejects.toMatchObject({ code: 'validation' });
});

it('requires a verified Human before reading businesses', async () => {
  const { ports, service } = setup(); ports.session.mockResolvedValue({ subject_id: userId, subject_type: 'service', policy_version: 2 });
  await expect(service.load()).rejects.toMatchObject({ code: 'permission', message: '知识需求需要已验证的人员会话' }); expect(ports.request).not.toHaveBeenCalled();
});

it.each(['session', 'catalog', 'readiness', 'reread'])('discards all data on generation changes during %s', async phase => {
  const { ports, service, changeGeneration } = setup();
  if (phase === 'session') ports.session.mockImplementation(async () => { changeGeneration(); return { subject_id: userId, subject_type: 'human', policy_version: 2 }; });
  if (phase === 'readiness') ports.readiness.mockImplementation(async () => { changeGeneration(); return readiness(); });
  if (phase === 'catalog' || phase === 'reread') ports.request.mockImplementation(async path => {
    if (path.includes('?')) { if (phase === 'catalog') changeGeneration(); return [receipt()]; }
    changeGeneration(); return receipt();
  });
  await expect(service.load()).rejects.toMatchObject({ code: 'permission' });
});

it('isolates malformed business/knowledge references without inventing resources', async () => {
  const bad = receipt(); bad.blueprint.bindings[0].reference.resource_id = 'preview-knowledge';
  const { service } = setup([bad, receipt(second)]);
  const result = await service.load();
  expect(result.businesses[0]).toMatchObject({ status: 'error' }); expect(result.businesses[1]).toMatchObject({ status: 'ok' });
});

it('propagates a rejected catalog without converting it to an empty list', async () => {
  const { ports, service } = setup(); ports.request.mockRejectedValue(new DataError('network', 'private-response'));
  await expect(service.load()).rejects.toMatchObject({ code: 'network' });
});
