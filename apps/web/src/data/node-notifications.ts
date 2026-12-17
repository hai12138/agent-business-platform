import { DataError } from './contracts';
import { platformId } from './access';
import type { HttpRepository } from './http';

export interface NodeNotification {
  id: string; instance_id: string | null; task_id: string | null; business_name: string; node_name: string;
  message: string; created_at: string; read_at: string | null;
  kind: NotificationKind; wechat: WechatState;
  /** A scheduled-task run: the conversation it ran in and its agent. */
  conversation_id: string | null; agent_id: string | null;
}
export type NotificationKind = 'node_completed' | 'task_assigned' | 'task_due_soon' | 'task_overdue' | 'scheduled_task';
export type WechatState = 'sent' | 'pending' | 'failed' | null;
export const KIND_LABELS: Record<NotificationKind, string> = { node_completed: '节点完成', task_assigned: '新待办', task_due_soon: '即将超时', task_overdue: '已超时', scheduled_task: '定时任务' };
export const WECHAT_LABELS: Record<Exclude<WechatState, null>, string> = { sent: '已推送到微信', pending: '未送达（请先给 Bot 发一条消息）', failed: '微信推送失败' };
const KINDS = Object.keys(KIND_LABELS);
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
    const kind = item.kind ?? 'node_completed', wechat = item.wechat ?? null;
    if (typeof kind !== 'string' || !KINDS.includes(kind) || (wechat !== null && !['sent', 'pending', 'failed'].includes(wechat as string))) throw invalid();
    const optional = (value: unknown) => value === null || value === undefined ? null : platformId(value);
    const scheduled = kind === 'scheduled_task';
    if (scheduled ? item.agent_id == null : item.instance_id == null || item.task_id == null) throw invalid();
    return { id: platformId(item.id), instance_id: optional(item.instance_id), task_id: optional(item.task_id),
      conversation_id: optional(item.conversation_id), agent_id: optional(item.agent_id),
      business_name: text(item.business_name), node_name: text(item.node_name), message: text(item.message),
      created_at: text(item.created_at), read_at: item.read_at as string | null,
      kind: kind as NotificationKind, wechat: wechat as WechatState };
  }) };
}

export class NodeNotificationClient {
  constructor(private readonly http: Pick<HttpRepository, 'request'>) {}
  async list(): Promise<NodeNotificationPage> { return decodeNodeNotifications(await this.http.request('/node-notifications?limit=20')); }
  async markRead(id: string): Promise<void> { await this.http.request('/node-notifications/' + platformId(id) + '/read', 'POST', {}); }
}

export const mergedUnread = (native: NodeNotificationPage | undefined, pluginUnread: number) => (native?.unread ?? 0) + pluginUnread;
