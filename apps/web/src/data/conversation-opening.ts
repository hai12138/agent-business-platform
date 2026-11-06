import { platformId } from './access';
import { DataError } from './contracts';
import type { RuntimeConversation } from './conversation-runtime';

export interface PendingOpening { owner: string; agent: string; channel: 'web' | 'h5'; key: string }
const invalid = () => new DataError('validation', '原会话请求无法核实，请保留记录');
function decode(value: unknown): PendingOpening {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw invalid();
  const row = value as Record<string, unknown>;
  if (Object.keys(row).sort().join(',') !== 'agent,channel,key,owner' || (row.channel !== 'web' && row.channel !== 'h5') || typeof row.key !== 'string' || !/^open-[a-f0-9-]{36}$/.test(row.key)) throw invalid();
  return { owner: platformId(row.owner), agent: platformId(row.agent), channel: row.channel, key: row.key };
}
const same = (a: PendingOpening, b: PendingOpening) => a.owner === b.owner && a.agent === b.agent && a.channel === b.channel && a.key === b.key;
/** No text, token or version snapshot. Unknown writes are recovered with a GET under the owner. */
export class ConversationOpeningJournal {
  constructor(private readonly storage: Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>) {}
  private storageKey(owner: string, channel: 'web' | 'h5') { return 'abp.conversation.opening.v1:' + platformId(owner) + ':' + channel; }
  read(owner: string, channel: 'web' | 'h5'): PendingOpening | undefined {
    const raw = this.storage.getItem(this.storageKey(owner, channel));
    if (raw === null) return;
    const value = decode(JSON.parse(raw));
    if (value.owner !== owner || value.channel !== channel) throw invalid();
    return value;
  }
  begin(value: PendingOpening) {
    const pending = decode(value);
    if (this.read(pending.owner, pending.channel)) throw new DataError('conflict', '请先核实原会话');
    this.storage.setItem(this.storageKey(pending.owner, pending.channel), JSON.stringify(pending));
    const saved = this.read(pending.owner, pending.channel);
    if (!saved || !same(saved, pending)) throw invalid();
  }
  verify(value: PendingOpening, conversation: RuntimeConversation) {
    if (conversation.ownerId !== value.owner || conversation.agentId !== value.agent || conversation.channel !== value.channel || conversation.mode !== 'runtime') throw invalid();
  }
  clear(value: PendingOpening) {
    const saved = this.read(value.owner, value.channel);
    if (!saved || !same(saved, value)) throw invalid();
    this.storage.removeItem(this.storageKey(value.owner, value.channel));
    if (this.read(value.owner, value.channel)) throw invalid();
  }
}
