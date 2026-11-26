import { DataError } from './contracts';
import { platformId } from './access';
import type { HttpRepository } from './http';

export interface NodeNotification {
  id: string; instance_id: string; task_id: string; business_name: string; node_name: string;
  message: string; created_at: string; read_at: string | null;
}
export interface NodeNotificationPage { items: NodeNotification[]; unread: number }
const invalid = () => new DataError('validation', '节点通知响应无效');
const text = (value: unknown) => { if (typeof value !== 'string' || !value) throw invalid(); return value; };

export function decodeNodeNotifications(value: unknown): NodeNotificationPage {
  if (!value || typeof value !== 'object') throw invalid();
  const row = value as Record<string, unknown>;
  if (!Array.isArray(row.items) || row.items.length > 50 || typeof row.unread !== 'number' || !Number.isSafeInteger(row.unread) || row.unread < 0) throw invalid();
  return { unread: row.unread, items: row.items.map(entry => {
    const item = (entry ?? {}) as Record<string, unknown>;
    if (item.read_at !== null && typeof item.read_at !== 'string') throw invalid();
    return { id: platformId(item.id), instance_id: platformId(item.instance_id), task_id: platformId(item.task_id),
      business_name: text(item.business_name), node_name: text(item.node_name), message: text(item.message),
      created_at: text(item.created_at), read_at: item.read_at as string | null };
  }) };
}

export class NodeNotificationClient {
  constructor(private readonly http: Pick<HttpRepository, 'request'>) {}
  async list(): Promise<NodeNotificationPage> { return decodeNodeNotifications(await this.http.request('/node-notifications?limit=20')); }
  async markRead(id: string): Promise<void> { await this.http.request('/node-notifications/' + platformId(id) + '/read', 'POST', {}); }
}

export const mergedUnread = (native: NodeNotificationPage | undefined, pluginUnread: number) => (native?.unread ?? 0) + pluginUnread;
