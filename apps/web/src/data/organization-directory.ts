import { directoryCanContinue, directoryOffsetLimit, securityDirectory, type DirectoryPage, type DirectoryWindow, type Organization, type OrganizationUnit } from './security-directory';
import type { DirectoryData, DirMembership } from './organization-tree';

export const DIRECTORY_PAGE = 100, MAX_PEOPLE = 2000, MAX_UNITS = 1000;
type Source = Pick<typeof securityDirectory, 'organizations' | 'roots' | 'descendants' | 'people'>;

async function pages<T>(read: (window: DirectoryWindow) => Promise<DirectoryPage<T>>, limit: number): Promise<{ items: T[]; partial: boolean }> {
  const items: T[] = [];
  for (let offset = 0; ;) {
    const page = await read({ limit: DIRECTORY_PAGE, offset });
    items.push(...page.items);
    if (page.next_offset === null) return { items, partial: false };
    if (!directoryCanContinue(page) || items.length >= limit || page.next_offset > directoryOffsetLimit) return { items, partial: true };
    offset = page.next_offset;
  }
}

/** All organizations, units and people the caller may read; `partial` is set when a cap or the read horizon cut it short. */
export interface LiveDirectory extends DirectoryData { raw: { organizations: Organization[]; units: OrganizationUnit[] } }
export async function loadDirectoryData(source: Source = securityDirectory): Promise<LiveDirectory> {
  const organizations = await pages(window => source.organizations(window), MAX_UNITS);
  let partial = organizations.partial;
  const units: OrganizationUnit[] = [];
  for (const organization of organizations.items) {
    const roots = await pages(window => source.roots(organization.id, window), MAX_UNITS);
    partial = partial || roots.partial;
    for (const root of roots.items) {
      if (units.length >= MAX_UNITS) { partial = true; break; }
      units.push(root);
      units.push(...(await source.descendants(organization.id, root.id)).filter(row => row.id !== root.id));
    }
  }
  if (units.length > MAX_UNITS) { partial = true; units.length = MAX_UNITS; }
  const people = [];
  for (let offset = 0; ; offset += DIRECTORY_PAGE) {
    const page = await source.people({ limit: DIRECTORY_PAGE, offset });
    people.push(...page.items);
    if (people.length >= page.total) break;
    if (people.length >= MAX_PEOPLE || page.items.length === 0 || offset >= directoryOffsetLimit) { partial = true; break; }
  }
  const memberships: DirMembership[] = people.flatMap(row => row.organizations.map(place => ({ userId: row.platform_user_id, unitId: place.organization_unit_id, primary: place.is_primary })));
  const known = new Map(units.map(row => [row.id, row]));
  return {
    organizations: organizations.items.map(row => ({ id: row.id, name: row.name, code: row.code, status: row.status })),
    units: [...known.values()].map(row => ({ id: row.id, organization_id: row.organization_id, parent_id: row.parent_id, name: row.name, code: row.code, status: row.status, sort_order: row.sort_order, leader_user_id: row.leader_user_id ?? null })),
    memberships,
    people: people.map(row => ({ id: row.platform_user_id, name: row.name || row.username || row.platform_user_id.slice(0, 8), account: row.username ?? '', status: row.status, hasName: !!row.name })),
    partial,
    raw: { organizations: organizations.items, units: [...known.values()] },
  };
}
