/** Current tenant (root organization) choice for one signed-in person; the server stays authoritative. */
export interface TenantInfo { id: string; name: string }
export interface TenantSessionView { subject_id: string; tenants?: TenantInfo[]; all_tenants?: boolean }

export const ALL_TENANTS = 'all';
const PREFIX = 'platform.tenant-selection.';

/** Admin: all tenants. One tenant: that tenant. Several: the first by name. */
export function defaultTenantSelection(session: TenantSessionView): string {
  const tenants = session.tenants ?? [];
  if (session.all_tenants) return ALL_TENANTS;
  if (tenants.length === 1) return tenants[0].id;
  if (tenants.length === 0) return ALL_TENANTS;
  return [...tenants].sort((a, b) => a.name.localeCompare(b.name, 'zh-Hans-CN'))[0].id;
}

export function tenantSwitcherVisible(session: TenantSessionView | undefined): boolean {
  return !!session && (session.all_tenants === true || (session.tenants?.length ?? 0) > 1);
}

type Storage = Pick<globalThis.Storage, 'getItem' | 'setItem' | 'removeItem'>;
function browserStorage(): Storage | undefined {
  try { return typeof localStorage === 'undefined' ? undefined : localStorage; } catch { return undefined; }
}

export class TenantSelection {
  private subject: string | undefined;
  private value = ALL_TENANTS;
  private session: TenantSessionView | undefined;
  private listeners = new Set<() => void>();
  private chosen = new Set<() => void>();
  constructor(private readonly storage: Storage | undefined = browserStorage()) {}
  subscribe = (listener: () => void) => { this.listeners.add(listener); return () => { this.listeners.delete(listener); }; };
  /** Fires only when the person (or a rejected tenant) changes the choice, not on session sync. */
  onChosen = (listener: () => void) => { this.chosen.add(listener); return () => { this.chosen.delete(listener); }; };
  snapshot = () => (this.subject ?? '') + ':' + this.value;
  current(): string { return this.value; }
  /** Organizations the current session can pick from. */
  tenants(): TenantInfo[] { return this.session?.tenants ?? []; }
  /** Creating a resource needs one organization: true under "all tenants" while several exist. */
  needsChoice(): boolean { return this.value === ALL_TENANTS && this.tenants().length > 1; }
  /** Whether tenant switcher and the owning-tenant columns apply to the current session. */
  columnsVisible(): boolean { return tenantSwitcherVisible(this.session); }
  /** The `X-Tenant-Id` value; absent means every tenant the caller may see. */
  header(): string | undefined { return this.value === ALL_TENANTS ? undefined : this.value; }
  /** Apply a fresh session: restore the stored choice or fall back to the default. */
  sync(session: TenantSessionView): void {
    const wasVisible = this.columnsVisible();
    this.session = session;
    this.subject = session.subject_id;
    const stored = this.storage?.getItem(PREFIX + session.subject_id) ?? undefined;
    const known = (id: string) => (session.tenants ?? []).some(tenant => tenant.id === id);
    const allowedAll = session.all_tenants === true || (session.tenants?.length ?? 0) !== 1;
    const next = stored !== undefined && ((stored === ALL_TENANTS && allowedAll) || known(stored))
      ? stored : defaultTenantSelection(session);
    if (!this.apply(next, false) && wasVisible !== this.columnsVisible()) this.emit();
  }
  select(value: string): void { if (this.apply(value, true)) this.fireChosen(); }
  /** A rejected tenant (403 tenant_not_allowed) returns to the default choice. */
  reset(): void {
    if (this.subject !== undefined) this.storage?.removeItem(PREFIX + this.subject);
    if (this.apply(this.session ? defaultTenantSelection(this.session) : ALL_TENANTS, false)) this.fireChosen();
  }
  clear(): void { this.subject = undefined; this.session = undefined; this.value = ALL_TENANTS; this.emit(); }
  private apply(value: string, persist: boolean): boolean {
    const changed = value !== this.value;
    this.value = value;
    if (persist && this.subject !== undefined) this.storage?.setItem(PREFIX + this.subject, value);
    if (changed) this.emit();
    return changed;
  }
  private fireChosen(): void { for (const listener of this.chosen) listener(); }
  private emit(): void { for (const listener of this.listeners) listener(); }
}

export const tenantSelection = new TenantSelection();
