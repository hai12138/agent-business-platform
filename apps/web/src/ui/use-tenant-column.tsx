import { useEffect, useState } from 'react';
import { platform } from '../data/service';
import { loadOwnership, tenantLabel, type TenantOwner } from '../data/tenant-ownership';
import type { OwnershipKind } from '../data/tenant-ownership-kinds';
import { tenantSelection } from '../data/tenant-selection';

export interface TenantColumn<T> { key: string; title: string; render: (row: T) => string }

/** "所属租户" column, only when the tenant switcher applies; one ownership call per page of rows. */
export function useTenantColumn<T>(kind: OwnershipKind | undefined, rows: readonly T[], idOf: (row: T) => string, request: (path: string) => Promise<unknown> = path => platform.http.request(path)): TenantColumn<T>[] {
  const [, refresh] = useState(0);
  useEffect(() => tenantSelection.subscribe(() => refresh(count => count + 1)), []);
  const visible = tenantSelection.columnsVisible();
  const ids = rows.map(idOf);
  const key = ids.join(',');
  const [owners, setOwners] = useState<{ key: string; value: Map<string, TenantOwner> }>();
  useEffect(() => {
    if (!visible || !ids.length || !kind) return;
    let active = true;
    void loadOwnership(request, kind, ids).then(value => { if (active) setOwners({ key, value }); }).catch(() => { if (active) setOwners({ key, value: new Map() }); });
    return () => { active = false; };
  }, [visible, kind, key]);
  if (!visible || !kind) return [];
  const current = owners?.key === key ? owners.value : new Map<string, TenantOwner>();
  return [{ key: 'tenant', title: '所属租户', render: row => tenantLabel(current, idOf(row)) }];
}
