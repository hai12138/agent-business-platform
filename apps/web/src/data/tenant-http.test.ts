import { afterEach, expect, it, vi } from 'vitest';
import { MemoryAccessToken } from './access';
import { HttpRepository, TENANT_REQUIRED_TEXT } from './http';
import { tenantSelection } from './tenant-selection';

const A = { id: 'aaaaaaaa-0000-4000-8000-000000000001', name: '甲公司' };
const B = { id: 'bbbbbbbb-0000-4000-8000-000000000002', name: '乙公司' };
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
const repository = (transport: typeof fetch) => { const token = new MemoryAccessToken(); token.accept('synthetic', 60); return new HttpRepository('/api', transport, token); };
afterEach(() => tenantSelection.clear());

it('sends X-Tenant-Id only for a specific tenant', async () => {
  tenantSelection.sync({ subject_id: 'admin', all_tenants: true, tenants: [A, B] });
  const transport = vi.fn<typeof fetch>().mockImplementation(async () => json([]));
  const http = repository(transport);
  await http.request('/businesses');
  expect((transport.mock.calls[0][1]?.headers as Record<string, string>)['X-Tenant-Id']).toBeUndefined();
  tenantSelection.select(B.id);
  await http.request('/businesses');
  expect((transport.mock.calls[1][1]?.headers as Record<string, string>)['X-Tenant-Id']).toBe(B.id);
});

it('does not share in-flight GETs across tenants', async () => {
  tenantSelection.sync({ subject_id: 'admin', all_tenants: true, tenants: [A, B] });
  const transport = vi.fn<typeof fetch>().mockImplementation(async () => json([]));
  const http = repository(transport);
  tenantSelection.select(A.id);
  const first = http.request('/businesses');
  tenantSelection.select(B.id);
  const second = http.request('/businesses');
  await Promise.all([first, second]);
  expect(transport).toHaveBeenCalledTimes(2);
});

it('resets the selection on tenant_not_allowed', async () => {
  tenantSelection.sync({ subject_id: 'admin', all_tenants: true, tenants: [A, B] });
  tenantSelection.select(A.id);
  const http = repository(vi.fn<typeof fetch>().mockImplementation(async () => json({ code: 'tenant_not_allowed' }, 403)));
  await expect(http.request('/businesses')).rejects.toMatchObject({ reasonCode: 'tenant_not_allowed' });
  expect(tenantSelection.current()).toBe('all');
});

it('explains tenant_selection_required', async () => {
  const http = repository(vi.fn<typeof fetch>().mockImplementation(async () => json({ code: 'tenant_selection_required' }, 409)));
  await expect(http.request('/businesses', 'POST', {})).rejects.toMatchObject({ message: TENANT_REQUIRED_TEXT, reasonCode: 'tenant_selection_required' });
  expect(TENANT_REQUIRED_TEXT).toBe('请先在右上角“租户”中选择一个具体组织，再执行此操作。');
});
