import { useSyncExternalStore } from 'react';
import { Alert, Select } from './components';
import { tenantSelection } from '../data/tenant-selection';
import { TENANT_REQUIRED_TEXT } from '../data/http';

/** True while the person is on "all tenants" with several organizations: a new resource needs one of them. */
export function useTenantChoiceNeeded(): boolean {
  const read = () => tenantSelection.needsChoice();
  return useSyncExternalStore(tenantSelection.subscribe, read, read);
}

/** Inline prompt above a create form; picking an organization works like the top-right 租户 selector. */
export function TenantChoiceNotice() {
  const needed = useTenantChoiceNeeded();
  if (!needed) return null;
  return <Alert tone="amber">
    <span>{TENANT_REQUIRED_TEXT}</span>{' '}
    <Select aria-label="选择组织" value="" onChange={event => { if (event.target.value) tenantSelection.select(event.target.value); }}>
      <option value="">选择组织…</option>
      {tenantSelection.tenants().map(tenant => <option key={tenant.id} value={tenant.id}>{tenant.name}</option>)}
    </Select>
  </Alert>;
}
