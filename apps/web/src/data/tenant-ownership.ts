import type { OwnershipKind } from './tenant-ownership-kinds';

export interface TenantOwner { tenant_id: string | null; tenant_name: string | null }
type Request = (path: string) => Promise<unknown>;
export const OWNERSHIP_BATCH = 200;
export const SHARED_TENANT_LABEL = '平台共用';

function owner(value: unknown): [string, TenantOwner] | undefined {
  if (!value || typeof value !== 'object') return undefined;
  const row = value as Record<string, unknown>;
  if (typeof row.id !== 'string') return undefined;
  return [row.id, {
    tenant_id: typeof row.tenant_id === 'string' ? row.tenant_id : null,
    tenant_name: typeof row.tenant_name === 'string' ? row.tenant_name : null,
  }];
}

/** One batched read per page (chunked at the server limit); unreadable ids are simply absent. */
export async function loadOwnership(request: Request, kind: OwnershipKind, ids: readonly string[]): Promise<Map<string, TenantOwner>> {
  const unique = [...new Set(ids)];
  const result = new Map<string, TenantOwner>();
  for (let start = 0; start < unique.length; start += OWNERSHIP_BATCH) {
    const chunk = unique.slice(start, start + OWNERSHIP_BATCH);
    const body = await request('/tenancy/ownership?type=' + kind + '&ids=' + chunk.map(encodeURIComponent).join(','));
    const items = body && typeof body === 'object' ? (body as { items?: unknown }).items : undefined;
    if (!Array.isArray(items)) continue;
    for (const item of items) { const entry = owner(item); if (entry) result.set(entry[0], entry[1]); }
  }
  return result;
}

/** Display text: tenant name, 平台共用 for a platform-scope rule, "—" when unknown or unreadable. */
export function tenantLabel(owners: ReadonlyMap<string, TenantOwner>, id: string): string {
  const found = owners.get(id);
  if (!found) return '—';
  if (found.tenant_id === null) return SHARED_TENANT_LABEL;
  return found.tenant_name ?? '—';
}
