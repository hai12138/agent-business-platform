import { platformId } from './access';
import { DataError } from './contracts';
import type { AgentDeploymentReference, AgentTestAvailability, AgentTestConfiguration } from './agent-runtime-test';
import { randomId } from './webcrypto';

/** Submitted operation metadata only: no test input, claim body, credential or authority. */
export interface AgentAvailabilityPending {
  schema: 'agent-availability-pending/1'; requestId: string; actorId: string;
  versionId: string; agentHash: string; configurationId: string; revision: number; digest: string;
  operation: 'deploy' | 'disable'; previous: AgentTestAvailability | null; reference: AgentDeploymentReference;
}
type StoragePort = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>;
const fail = () => new DataError('conflict', '无法安全核对启停恢复记录；保留原请求，只读核实，禁止重复提交。');
const key = (actor: string, version: string) => 'abp.agent-availability.pending.v1:' + platformId(actor) + ':' + platformId(version);
function object(value: unknown, keys: string): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value) || Object.keys(value).sort().join(',') !== keys.split(',').sort().join(',')) throw fail();
  return value as Record<string, unknown>;
}
const hash = (value: unknown) => { if (typeof value !== 'string' || !/^[a-f0-9]{64}$/.test(value)) throw fail(); };
const revision = (value: unknown) => { if (!Number.isSafeInteger(value) || Number(value) < 1) throw fail(); };
function decode(raw: string, actor: string, config: AgentTestConfiguration): AgentAvailabilityPending {
  if (raw.length > 4096) throw fail();
  const row = object(JSON.parse(raw), 'schema,requestId,actorId,versionId,agentHash,configurationId,revision,digest,operation,previous,reference');
  if (row.schema !== 'agent-availability-pending/1' || row.actorId !== actor || row.versionId !== config.version.id || row.agentHash !== config.version.integrity_hash || row.configurationId !== config.id || !['deploy', 'disable'].includes(String(row.operation))) throw fail();
  platformId(row.requestId); revision(row.revision); hash(row.digest); hash(row.agentHash);
  const ref = object(row.reference, 'resultId,lineage'); platformId(ref.resultId);
  if (ref.lineage !== null) {
    const lineage = object(ref.lineage, 'resultHash,claimId,claimHash,modelHash');
    platformId(lineage.claimId); hash(lineage.resultHash); hash(lineage.claimHash); hash(lineage.modelHash);
  }
  if (row.previous !== null) {
    const previous = object(row.previous, 'revision,enabled,matches,configurationId,actorId,configurationRevision,configurationDigest,claimId,claimHash,resultId,resultHash,modelHash,hash');
    if (previous.configurationId !== config.id || typeof previous.enabled !== 'boolean' || typeof previous.matches !== 'boolean') throw fail();
    revision(previous.revision); revision(previous.configurationRevision);
    for (const field of ['actorId', 'claimId', 'resultId']) platformId(previous[field]);
    for (const field of ['configurationDigest', 'claimHash', 'resultHash', 'modelHash', 'hash']) hash(previous[field]);
    if (row.operation === 'disable' && (previous.resultId !== ref.resultId || !previous.enabled)) throw fail();
  } else if (row.operation === 'disable') throw fail();
  return row as unknown as AgentAvailabilityPending;
}
export class AgentAvailabilityJournal {
  constructor(private readonly storage: () => StoragePort = () => localStorage) {}
  read(actor: string, configuration: AgentTestConfiguration): AgentAvailabilityPending | undefined {
    try { const raw = this.storage().getItem(key(actor, configuration.version.id)); return raw === null ? undefined : decode(raw, actor, configuration); }
    catch { throw fail(); }
  }
  begin(actor: string, configuration: AgentTestConfiguration, operation: AgentAvailabilityPending['operation'], previous: AgentTestAvailability | null, reference: AgentDeploymentReference): AgentAvailabilityPending {
    try {
      if (this.read(actor, configuration)) throw fail();
      const record: AgentAvailabilityPending = { schema: 'agent-availability-pending/1', requestId: randomId(), actorId: platformId(actor), versionId: configuration.version.id, agentHash: configuration.version.integrity_hash, configurationId: configuration.id, revision: configuration.revision, digest: configuration.digest, operation, previous, reference };
      const encoded = JSON.stringify(record); decode(encoded, actor, configuration);
      this.storage().setItem(key(actor, configuration.version.id), encoded);
      if (this.storage().getItem(key(actor, configuration.version.id)) !== encoded) throw fail();
      return record;
    } catch { throw fail(); }
  }
  clear(expected: AgentAvailabilityPending, configuration: AgentTestConfiguration): void {
    try {
      const current = this.read(expected.actorId, configuration);
      if (!current) return;
      if (JSON.stringify(current) !== JSON.stringify(expected)) throw fail();
      this.storage().removeItem(key(expected.actorId, configuration.version.id));
      if (this.storage().getItem(key(expected.actorId, configuration.version.id)) !== null) throw fail();
    } catch { throw fail(); }
  }
}
