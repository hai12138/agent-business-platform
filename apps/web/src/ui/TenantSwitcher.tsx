import { useEffect, useSyncExternalStore } from 'react';
import { Select } from './components';
import { ALL_TENANTS, tenantSelection, tenantSwitcherVisible, type TenantSessionView } from '../data/tenant-selection';

export const reloadCurrentPage = () => window.location.reload();

/** Top-bar tenant choice; only people who can see more than one tenant get it. */
export function TenantSwitcher({ session, reload = reloadCurrentPage }: { session?: TenantSessionView; reload?: () => void }) {
  const value = useSyncExternalStore(tenantSelection.subscribe, () => tenantSelection.current(), () => tenantSelection.current());
  useEffect(() => tenantSelection.onChosen(reload), [reload]);
  if (!session || !tenantSwitcherVisible(session)) return null;
  return <label className="tenant-switcher"><span>租户</span>
    <Select aria-label="租户" value={value} onChange={event => tenantSelection.select(event.target.value)}>
      <option value={ALL_TENANTS}>全部租户</option>
      {(session.tenants ?? []).map(tenant => <option key={tenant.id} value={tenant.id}>{tenant.name}</option>)}
    </Select></label>;
}
