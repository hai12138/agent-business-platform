import { expect, it, vi } from 'vitest';
import { ALL_TENANTS, TenantSelection, defaultTenantSelection, tenantSwitcherVisible } from './tenant-selection';

const storage = () => { const data = new Map<string, string>(); return { data, getItem: (k: string) => data.get(k) ?? null, setItem: (k: string, v: string) => { data.set(k, v); }, removeItem: (k: string) => { data.delete(k); } }; };
const A = { id: 'aaaaaaaa-0000-4000-8000-000000000001', name: '甲公司' };
const B = { id: 'bbbbbbbb-0000-4000-8000-000000000002', name: '乙公司' };

it('chooses defaults: admin all, single tenant that tenant, several the first by name', () => {
  expect(defaultTenantSelection({ subject_id: 's', all_tenants: true, tenants: [A, B] })).toBe(ALL_TENANTS);
  expect(defaultTenantSelection({ subject_id: 's', tenants: [A] })).toBe(A.id);
  expect(defaultTenantSelection({ subject_id: 's', tenants: [B, A] })).toBe(A.id);
});

it('shows the switcher only for all-tenant admins or several tenants', () => {
  expect(tenantSwitcherVisible(undefined)).toBe(false);
  expect(tenantSwitcherVisible({ subject_id: 's', tenants: [A] })).toBe(false);
  expect(tenantSwitcherVisible({ subject_id: 's', tenants: [A, B] })).toBe(true);
  expect(tenantSwitcherVisible({ subject_id: 's', all_tenants: true, tenants: [] })).toBe(true);
});

it('persists per subject, restores, and falls back when the stored tenant is gone', () => {
  const store = storage();
  const first = new TenantSelection(store);
  first.sync({ subject_id: 'p1', tenants: [A, B] });
  expect(first.current()).toBe(A.id);
  first.select(B.id);
  expect(store.data.get('platform.tenant-selection.p1')).toBe(B.id);
  const restored = new TenantSelection(store);
  restored.sync({ subject_id: 'p1', tenants: [A, B] });
  expect(restored.header()).toBe(B.id);
  const other = new TenantSelection(store);
  other.sync({ subject_id: 'p2', tenants: [A, B] });
  expect(other.current()).toBe(A.id);
  const gone = new TenantSelection(store);
  gone.sync({ subject_id: 'p1', tenants: [A] });
  expect(gone.current()).toBe(A.id);
  const downgraded = new TenantSelection(store);
  store.data.set('platform.tenant-selection.p3', ALL_TENANTS);
  downgraded.sync({ subject_id: 'p3', tenants: [A] });
  expect(downgraded.current()).toBe(A.id);
});

it('sends no header for all tenants and notifies only user-driven changes', () => {
  const selection = new TenantSelection(storage());
  const chosen = vi.fn();
  selection.onChosen(chosen);
  selection.sync({ subject_id: 'admin', all_tenants: true, tenants: [A, B] });
  expect(selection.header()).toBeUndefined();
  expect(chosen).not.toHaveBeenCalled();
  selection.select(A.id);
  expect(selection.header()).toBe(A.id);
  expect(chosen).toHaveBeenCalledTimes(1);
  selection.reset();
  expect(selection.current()).toBe(ALL_TENANTS);
  expect(chosen).toHaveBeenCalledTimes(2);
});
