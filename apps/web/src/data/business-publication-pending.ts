import { platformId } from './access';
import { DataError } from './contracts';
import type { BusinessTestCandidate, BusinessTestPublication } from './business-test-publication';
import { randomId } from './webcrypto';

export type PublicationHandle = Pick<BusinessTestPublication, 'id' | 'test_id' | 'revision'>;
/** Recovery metadata only. Neither evidence, business input nor credentials are persisted. */
export interface PublicationPending {
  schema_version: 'business-publication-pending/1';
  actor_id: string; candidate_id: string; business_id: string; version_id: string; digest: string;
  request_id: string; operation: 'publish' | 'disable'; publication: PublicationHandle | null;
}
type StoragePort = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>;
const failure = () => new DataError('conflict', '无法安全核对发布恢复记录；请保留原请求并只读核实，禁止重新提交。');
const key = (actor: string, candidate: string) => 'abp.business-publication.pending.v1:' + platformId(actor) + ':' + platformId(candidate);
function decode(raw: string, actor: string, candidate: BusinessTestCandidate): PublicationPending {
  if (raw.length > 2048) throw failure();
  const row = JSON.parse(raw) as PublicationPending;
  if (!row || typeof row !== 'object' || Array.isArray(row) || Object.keys(row).sort().join(',') !== 'actor_id,business_id,candidate_id,digest,operation,publication,request_id,schema_version,version_id'
    || row.schema_version !== 'business-publication-pending/1' || row.actor_id !== actor || row.candidate_id !== candidate.id
    || row.business_id !== candidate.mapping.business_id || row.version_id !== candidate.mapping.business_version_id
    || row.digest !== candidate.digest || !/^[a-f0-9]{64}$/.test(row.digest) || !['publish', 'disable'].includes(row.operation)) throw failure();
  platformId(row.request_id);
  if (row.publication !== null) {
    const handle = row.publication;
    if (!handle || typeof handle !== 'object' || Object.keys(handle).sort().join(',') !== 'id,revision,test_id'
      || !Number.isSafeInteger(handle.revision) || handle.revision < 1) throw failure();
    platformId(handle.id); platformId(handle.test_id);
  }
  if (row.operation === 'disable' && !row.publication) throw failure();
  return row;
}
function equal(left: PublicationPending, right: PublicationPending) {
  return left.schema_version === right.schema_version && left.actor_id === right.actor_id && left.candidate_id === right.candidate_id
    && left.business_id === right.business_id && left.version_id === right.version_id && left.digest === right.digest
    && left.request_id === right.request_id && left.operation === right.operation
    && left.publication?.id === right.publication?.id && left.publication?.test_id === right.publication?.test_id && left.publication?.revision === right.publication?.revision;
}
export class PublicationPendingJournal {
  constructor(private readonly storage: () => StoragePort = () => window.localStorage) {}
  read(actor: string, candidate: BusinessTestCandidate): PublicationPending | undefined {
    try { const raw = this.storage().getItem(key(actor, candidate.id)); return raw === null ? undefined : decode(raw, actor, candidate); }
    catch { throw failure(); }
  }
  private save(record: PublicationPending, candidate: BusinessTestCandidate): PublicationPending {
    const encoded = JSON.stringify(record); decode(encoded, record.actor_id, candidate);
    this.storage().setItem(key(record.actor_id, candidate.id), encoded);
    if (this.storage().getItem(key(record.actor_id, candidate.id)) !== encoded) throw failure();
    return record;
  }
  begin(actor: string, candidate: BusinessTestCandidate, operation: PublicationPending['operation'], publication?: PublicationHandle): PublicationPending {
    try {
      if (this.read(actor, candidate)) throw failure();
      return this.save({ schema_version: 'business-publication-pending/1', actor_id: platformId(actor), candidate_id: platformId(candidate.id),
        business_id: platformId(candidate.mapping.business_id), version_id: platformId(candidate.mapping.business_version_id), digest: candidate.digest,
        request_id: randomId(), operation, publication: publication ? { id: publication.id, test_id: publication.test_id, revision: publication.revision } : null }, candidate);
    } catch { throw failure(); }
  }
  accepted(expected: PublicationPending, candidate: BusinessTestCandidate, publication: BusinessTestPublication): PublicationPending {
    try {
      const current = this.read(expected.actor_id, candidate);
      if (!current || !equal(current, expected) || publication.candidate_id !== candidate.id
        || expected.publication && (expected.publication.id !== publication.id || expected.publication.test_id !== publication.test_id || publication.revision < expected.publication.revision)) throw failure();
      return this.save({ ...expected, publication: { id: publication.id, test_id: publication.test_id, revision: publication.revision } }, candidate);
    } catch { throw failure(); }
  }
  clear(expected: PublicationPending, candidate: BusinessTestCandidate): void {
    try {
      const current = this.read(expected.actor_id, candidate);
      if (!current) return;
      if (!equal(current, expected)) throw failure();
      this.storage().removeItem(key(expected.actor_id, candidate.id));
      if (this.storage().getItem(key(expected.actor_id, candidate.id)) !== null) throw failure();
    } catch { throw failure(); }
  }
}
