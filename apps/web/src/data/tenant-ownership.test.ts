import { expect, it, vi } from 'vitest';
import { OWNERSHIP_BATCH, SHARED_TENANT_LABEL, loadOwnership, tenantLabel } from './tenant-ownership';

it('batches ids, keeps platform rules shared and shows a dash when absent', async () => {
  const ids = Array.from({ length: OWNERSHIP_BATCH + 1 }, (_, i) => '00000000-0000-4000-8000-' + String(i).padStart(12, '0'));
  const request = vi.fn(async (path: string) => ({ items: path.includes(ids[0]) ? [{ id: ids[0], tenant_id: 't1', tenant_name: '甲公司' }, { id: ids[1], tenant_id: null, tenant_name: null }] : [] }));
  const owners = await loadOwnership(request, 'data_egress_policy', ids);
  expect(request).toHaveBeenCalledTimes(2);
  expect(request.mock.calls[0][0]).toContain('/tenancy/ownership?type=data_egress_policy&ids=');
  expect(tenantLabel(owners, ids[0])).toBe('甲公司');
  expect(tenantLabel(owners, ids[1])).toBe(SHARED_TENANT_LABEL);
  expect(tenantLabel(owners, ids[2])).toBe('—');
});
