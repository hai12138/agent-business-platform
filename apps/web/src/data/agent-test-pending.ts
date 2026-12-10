import { platformId } from './access';
import { DataError } from './contracts';
import type { AgentTestConfiguration } from './agent-runtime-test';
import { randomId, subtleDigest } from './webcrypto';

interface Storage { getItem(key: string): string | null; setItem(key: string, value: string): void; removeItem(key: string): void }
export interface PendingAgentTest {
  key: string; ownerId: string; versionId: string; configurationId: string; revision: number; digest: string;
  channel: 'web' | 'h5'; inputHash: string; claimId?: string;
}
const invalid = () => new DataError('validation', '保留的智能体测试申请无效，不能创建替代申请');
const storageKey = (owner: string, version: string) => 'abp.agent-test.pending.v1:' + platformId(owner) + ':' + platformId(version);
const fingerprint = async (input: string) => [...new Uint8Array(await subtleDigest('SHA-256', new TextEncoder().encode(input.trim())))].map(byte => byte.toString(16).padStart(2, '0')).join('');

/** Keep only provenance and a fingerprint, never the input text or an authentication token. */
export class AgentTestPendingStore {
  constructor(private readonly storage: Storage) {}
  load(owner: string, version: string): PendingAgentTest | null {
    const raw = this.storage.getItem(storageKey(owner, version));
    if (!raw) return null;
    try {
      const row = JSON.parse(raw) as PendingAgentTest;
      if (row.ownerId !== owner || row.versionId !== version || typeof row.key !== 'string' || !/^[A-Za-z0-9.:-]{1,160}$/.test(row.key) ||
        !Number.isSafeInteger(row.revision) || row.revision < 1 || !/^[a-f0-9]{64}$/.test(row.digest) ||
        !/^[a-f0-9]{64}$/.test(row.inputHash) || !['web', 'h5'].includes(row.channel)) throw invalid();
      platformId(row.configurationId); if (row.claimId) platformId(row.claimId);
      return row;
    } catch { throw invalid(); }
  }
  async prepare(configuration: AgentTestConfiguration, owner: string, channel: 'web' | 'h5', input: string): Promise<PendingAgentTest> {
    if (!input.trim() || input.trim().length > 16000 || !configuration.channels.includes(channel)) throw invalid();
    const existing = this.load(owner, configuration.version.id), inputHash = await fingerprint(input);
    // Recheck after hashing so another pending operation in this tab cannot replace it.
    const current = this.load(owner, configuration.version.id);
    if (JSON.stringify(existing) !== JSON.stringify(current)) throw new DataError('conflict', '待核对的测试申请已变化，请重新读取');
    if (existing) {
      if (existing.configurationId !== configuration.id || existing.revision !== configuration.revision || existing.digest !== configuration.digest || existing.channel !== channel || existing.inputHash !== inputHash || existing.claimId) throw new DataError('conflict', '请使用原配置、原渠道和原测试输入核对同一申请；不能换标识重复提交');
      return existing;
    }
    const pending: PendingAgentTest = { key: 'agent-test-' + randomId(), ownerId: owner, versionId: configuration.version.id,
      configurationId: configuration.id, revision: configuration.revision, digest: configuration.digest, channel, inputHash };
    this.storage.setItem(storageKey(owner, pending.versionId), JSON.stringify(pending));
    return pending;
  }
  accepted(pending: PendingAgentTest, claimId: string) {
    this.storage.setItem(storageKey(pending.ownerId, pending.versionId), JSON.stringify({ ...pending, claimId: platformId(claimId) }));
  }
  /** An explicit new-configuration choice retains the old unknown envelope separately. */
  retainForNewConfiguration(configuration: AgentTestConfiguration, owner: string) {
    const pending = this.load(owner, configuration.version.id);
    if (!pending || pending.claimId || pending.configurationId !== configuration.id || pending.revision === configuration.revision && pending.digest === configuration.digest) throw new DataError('conflict', '只能明确保留旧配置的未知申请，不能替换当前申请');
    const key = storageKey(owner, configuration.version.id);
    this.storage.setItem(key + ':retained:' + pending.revision + ':' + pending.digest, JSON.stringify(pending));
    this.storage.removeItem(key);
  }
  clear(owner: string, version: string) { this.storage.removeItem(storageKey(owner, version)); }
}
