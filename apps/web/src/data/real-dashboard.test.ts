import { expect, it, vi } from 'vitest';
import { DataError, HttpResponseError, type RecordModel } from './contracts';
import { RealDashboardService, type DashboardPorts } from './real-dashboard';
const actor = 'a1100000-0000-4000-8000-000000000001';
function setup(overrides: Partial<DashboardPorts> = {}) {
  const ports: DashboardPorts = { session: vi.fn(async () => ({ subject_id: actor, subject_type: 'human' as const, policy_version: 4 })), generation: () => 1,
    businesses: vi.fn(async () => []), agents: vi.fn(async () => []), tasks: vi.fn(async () => ({ items: [], next_cursor: null })),
    instances: vi.fn(async () => ({ items: [], next_cursor: null })), deployments: vi.fn(async () => ({ items: [], next_cursor: null })), ...overrides };
  return { ports, service: new RealDashboardService(ports) };
}
it('requires the trusted Human session before any dashboard resource request', async () => {
  const { ports, service } = setup({ session: async () => ({ subject_id: actor, subject_type: 'service', policy_version: 4 }) });
  await expect(service.load()).rejects.toMatchObject({ code: 'permission', message: '工作台需要已验证的人员会话。' });
  for(const request of [ports.businesses,ports.agents,ports.tasks,ports.instances,ports.deployments])expect(request).not.toHaveBeenCalled();
  expect(ports.businesses).not.toHaveBeenCalled(); expect(ports.tasks).not.toHaveBeenCalled();
});
it('does not read resources after failed authentication or accept a preview actor', async () => {
  for (const session of [async () => { throw new DataError('permission', 'denied'); }, async () => ({ subject_id: 'u1', subject_type: 'human' as const, policy_version: 4 })]) {
    const { ports, service } = setup({ session }); await expect(service.load()).rejects.toBeInstanceOf(DataError); expect(ports.agents).not.toHaveBeenCalled();
  }
});
it('retains explicit 403 denial while other independent windows succeed', async () => {
  const { ports, service } = setup({ businesses: async () => { throw new HttpResponseError(403, 'permission', 'sensitive-server-detail'); } });
  const data = await service.load(); expect(data.businesses).toMatchObject({ status: 'denied', message: expect.stringContaining('403') });
  expect(JSON.stringify(data)).not.toContain('sensitive-server-detail'); expect(data.agents).toEqual({ status: 'ok', value: [] }); expect(ports.instances).toHaveBeenCalledOnce();
});
it('keeps network, missing routes and validation failures distinct from successful zero rows', async () => {
  for (const error of [new DataError('network', 'private'), new HttpResponseError(404, 'not_found', 'private'), new Error('private')]) {
    const data = await setup({ agents: async () => { throw error; } }).service.load();
    expect(data.agents).toEqual({ status: 'error', message: '暂无法加载此区域的数据，请重试。' }); expect(JSON.stringify(data)).not.toContain('private');
  }
});
it('preserves sparse cursors without fetching, inferring completion, or collecting global totals', async () => {
  const { ports, service } = setup({ tasks: vi.fn(async () => ({ items: [], next_cursor: 'opaque-next-window' })) });
  const data = await service.load(); expect(data.tasks).toEqual({ status: 'ok', value: { items: [], next_cursor: 'opaque-next-window' } }); expect(ports.tasks).toHaveBeenCalledOnce();
});
it('discards all results when the policy or session generation changes during resource reads', async () => {
  let generation = 1; const { service } = setup({ generation: () => generation, businesses: async () => { generation++; return []; } });
  await expect(service.load()).rejects.toMatchObject({ code: 'permission' });
});
it('starts no resource reads if the session changes while it is being verified', async () => {
  let generation = 1; const { ports, service } = setup({ generation: () => generation, session: async () => { generation++; return { subject_id: actor, subject_type: 'human', policy_version: 4 }; } });
  await expect(service.load()).rejects.toMatchObject({ code: 'permission' }); expect(ports.businesses).not.toHaveBeenCalled();
});
it('projects only authoritative business declarations without claiming dependency satisfaction', async () => {
  const blueprint = { schema_version: '1', metadata: { name: 'Business', purpose: 'Purpose' }, workflow: null, fields: [], ui_fields: [], rules: [], statuses: [], transitions: [],
    requirements: [{ id: actor, kind: 'knowledge_asset', description: 'Policy evidence', mandatory: true, confirmed: true }], bindings: [], configuration: {}, capabilities: [], permission_policies: [] };
  const record: RecordModel = { id: actor, module: 'businesses', name: 'Business', description: 'Purpose', revision: 2, status: 'Draft', updatedAt: '2026-10-09T00:00:00Z', source: 'api', fields: { s2_blueprint: JSON.stringify(blueprint) }, links: [] };
  const data = await setup({ businesses: async () => [record] }).service.load();
  expect(data.businesses).toMatchObject({ status: 'ok', value: [{ needs: [{ description: 'Policy evidence', confirmed: true }] }] });
  expect(JSON.stringify(data)).not.toMatch(/Test Ready|Production Ready|Published|satisfied/);
  expect((await setup({ businesses: async () => [{ ...record, source: 'mock' }] }).service.load()).businesses.status).toBe('error');
});
