interface Store { getItem(key: string): string | null; setItem(key: string, value: string): void; removeItem(key: string): void }

const key = (userId: string, businessId: string) => 'routing-prep-leftovers:' + userId + ':' + businessId;
const local = (): Store | undefined => typeof localStorage === 'undefined' ? undefined : localStorage;

export function readLeftovers(userId: string, businessId: string, store: Store | undefined = local()): string[] {
  try {
    const parsed: unknown = JSON.parse(store?.getItem(key(userId, businessId)) ?? '[]');
    return Array.isArray(parsed) ? parsed.filter((item): item is string => typeof item === 'string' && /^[0-9a-f-]{36}$/i.test(item)) : [];
  } catch { return []; }
}
function write(userId: string, businessId: string, ids: readonly string[], store: Store | undefined) {
  try { if (ids.length) store?.setItem(key(userId, businessId), JSON.stringify(ids)); else store?.removeItem(key(userId, businessId)); } catch { /* storage may be unavailable */ }
}
/** Recorded as soon as an instance exists, so a closed tab or crash cannot lose track of it. */
export function addLeftover(userId: string, businessId: string, instanceId: string, store: Store | undefined = local()) {
  const ids = readLeftovers(userId, businessId, store);
  if (!ids.includes(instanceId)) write(userId, businessId, [...ids, instanceId], store);
}
export function removeLeftovers(userId: string, businessId: string, instanceIds: readonly string[], store: Store | undefined = local()) {
  const gone = new Set(instanceIds);
  write(userId, businessId, readLeftovers(userId, businessId, store).filter(id => !gone.has(id)), store);
}
