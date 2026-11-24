import { DataError } from './contracts';
import { platform } from './service';
import { securityDirectory, type HumanMembership } from './security-directory';

export interface MembershipSource { memberships(userId: string): Promise<HumanMembership[]> }
export interface MembershipTransport { request(path: string, method?: string, body?: unknown): Promise<unknown> }
export type MembershipChange = { kind: 'primary' } | { kind: 'transfer'; targetUnitId: string } | { kind: 'end' };

export const activeMembership = (rows: readonly HumanMembership[], unitId: string) =>
  rows.find(row => row.status === 'active' && row.organization_unit_id === unitId);
export const currentPrimaryId = (rows: readonly HumanMembership[]): string | null =>
  rows.find(row => row.status === 'active' && row.is_primary)?.id ?? null;

/** Reads the person's memberships fresh, then applies one change to the active membership in `unitId`. */
export async function changeMembership(
  userId: string, unitId: string, change: MembershipChange,
  source: MembershipSource = securityDirectory, transport: MembershipTransport = platform.http,
): Promise<unknown> {
  const rows = await source.memberships(userId);
  const target = activeMembership(rows, unitId);
  if (!target) throw new DataError('conflict', '该归属已不再有效，请刷新后重试');
  const base = '/organization-memberships/' + encodeURIComponent(target.id);
  if (change.kind === 'end') return transport.request(base + '/end', 'POST', {});
  if (change.kind === 'transfer') return transport.request(base + '/transfer', 'POST', { organization_unit_id: change.targetUnitId });
  return transport.request(base + '/primary', 'POST', { replaces_primary_membership_id: currentPrimaryId(rows) });
}
