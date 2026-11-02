import { platformId } from './access';
import { DataError } from './contracts';

/** Only a dispatched-intent digest is durable. Drafts, rules and credentials never enter this journal. */
export interface BusinessPolicyPending {
  schema_version: 'business-role-policy-pending/1';
  actor_id: string;
  role_id: string;
  base_version: number;
  proposed_digest: string;
}
export type BusinessPolicyStorage = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>;
const failure = () => new DataError('network', '待核实记录无法安全读取或保存；不能发出新的策略写入。');
const key = (actor: string, role: string) => 'abp.business-role-policy.pending.v1:' + platformId(actor).toLowerCase() + ':' + platformId(role).toLowerCase();
function decode(raw: string, actor: string, role: string): BusinessPolicyPending {
  if (raw.length > 1024) throw failure();
  const value: unknown = JSON.parse(raw);
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw failure();
  const row = value as Record<string, unknown>;
  if (Object.keys(row).sort().join(',') !== 'actor_id,base_version,proposed_digest,role_id,schema_version' ||
    row.schema_version !== 'business-role-policy-pending/1' || row.actor_id !== actor || row.role_id !== role ||
    !Number.isSafeInteger(row.base_version) || (row.base_version as number) < 0 || (row.base_version as number) >= Number.MAX_SAFE_INTEGER ||
    typeof row.proposed_digest !== 'string' || !/^[0-9a-f]{64}$/.test(row.proposed_digest)) throw failure();
  return row as unknown as BusinessPolicyPending;
}
export class BusinessPolicyPendingJournal {
  constructor(private readonly storage: () => BusinessPolicyStorage = () => localStorage) {}
  read(actor: string, role: string): BusinessPolicyPending | undefined {
    try {
      const raw = this.storage().getItem(key(actor, role));
      return raw === null ? undefined : decode(raw, actor, role);
    } catch { throw failure(); }
  }
  write(pending: BusinessPolicyPending): void {
    try {
      if (this.read(pending.actor_id, pending.role_id)) throw failure();
      const encoded = JSON.stringify(pending);
      decode(encoded, pending.actor_id, pending.role_id);
      this.storage().setItem(key(pending.actor_id, pending.role_id), encoded);
      if (this.storage().getItem(key(pending.actor_id, pending.role_id)) !== encoded) throw failure();
    } catch { throw failure(); }
  }
  clear(pending: BusinessPolicyPending): void {
    try {
      const current = this.read(pending.actor_id, pending.role_id);
      if (!current || JSON.stringify(current) !== JSON.stringify(pending)) throw failure();
      this.storage().removeItem(key(pending.actor_id, pending.role_id));
      if (this.storage().getItem(key(pending.actor_id, pending.role_id)) !== null) throw failure();
    } catch { throw failure(); }
  }
}
