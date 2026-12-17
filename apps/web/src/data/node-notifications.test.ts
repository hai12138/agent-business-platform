import { describe, expect, it, vi } from 'vitest';
import { KIND_LABELS, NodeNotificationClient, WECHAT_LABELS, decodeNodeNotifications, mergedUnread } from './node-notifications';
import { validateNodeNotification } from './node-notification-authoring';
import { formOf, recipientsOf } from '../features/NodeNotificationEditor';

const id = '11111111-1111-4111-8111-111111111111';
const item = (extra = {}) => ({ id, instance_id: id, task_id: id, business_name: '借用', node_name: '审批', message: '借用：流程「x」', created_at: '2026-11-24T00:00:00Z', read_at: null, ...extra });

describe('native node notifications', () => {
  it('decodes the own-items page and merges unread counts with the plugin inbox', () => {
    const page = decodeNodeNotifications({ items: [item(), item({ read_at: '2026-11-24T01:00:00Z' })], unread: 1 });
    expect(page.items).toHaveLength(2);
    expect(mergedUnread(page, 2)).toBe(3);
    expect(mergedUnread(undefined, 2)).toBe(2);
    expect(() => decodeNodeNotifications({ items: [item({ id: 'bad' })], unread: 0 })).toThrow();
    expect(() => decodeNodeNotifications({ items: [], unread: -1 })).toThrow();
  });
  it('decodes the reminder kind and the WeChat delivery state, defaulting older rows', () => {
    const page = decodeNodeNotifications({ items: [item(), item({ kind: 'task_assigned', wechat: 'sent' }), item({ kind: 'task_overdue', wechat: 'pending' }), item({ kind: 'task_due_soon', wechat: 'failed' })], unread: 4 });
    expect(page.items.map(row => row.kind)).toEqual(['node_completed', 'task_assigned', 'task_overdue', 'task_due_soon']);
    expect(page.items.map(row => row.wechat)).toEqual([null, 'sent', 'pending', 'failed']);
    expect(KIND_LABELS.task_assigned).toBe('新待办');
    expect(WECHAT_LABELS.pending).toContain('先给 Bot 发一条消息');
    expect(() => decodeNodeNotifications({ items: [item({ kind: 'other' })], unread: 0 })).toThrow();
    expect(() => decodeNodeNotifications({ items: [item({ wechat: 'maybe' })], unread: 0 })).toThrow();
  });
  it('decodes a scheduled-task row: no work order, its conversation and agent instead', () => {
    const page = decodeNodeNotifications({ items: [item({ kind: 'scheduled_task', instance_id: null, task_id: null, conversation_id: id, agent_id: id, business_name: '采购助手', node_name: '每日采购情况' })], unread: 1 });
    expect(page.items[0]).toMatchObject({ kind: 'scheduled_task', instance_id: null, task_id: null, conversation_id: id, agent_id: id });
    expect(KIND_LABELS.scheduled_task).toBe('定时任务');
    expect(() => decodeNodeNotifications({ items: [item({ kind: 'scheduled_task', instance_id: null, task_id: null })], unread: 0 })).toThrow();
    expect(() => decodeNodeNotifications({ items: [item({ instance_id: null })], unread: 0 })).toThrow();
  });
  it('lists and marks read through the native routes', async () => {
    const request = vi.fn(async () => ({ items: [item()], unread: 1 }));
    const client = new NodeNotificationClient({ request } as never);
    expect((await client.list()).unread).toBe(1);
    await client.markRead(id);
    expect(request).toHaveBeenLastCalledWith('/node-notifications/' + id + '/read', 'POST', {});
  });
});

describe('node notification designer logic', () => {
  it('round-trips the form and rejects unknown nodes and empty lists', () => {
    const config = { enabled: true, recipients: recipientsOf({ applicant: true, participants: false, nodes: ['a'], persons: [id], units: [id], descendants: true }) };
    expect(config.recipients.map(item => item.kind)).toEqual(['applicant', 'node_handlers', 'person', 'org_unit']);
    expect(formOf(config)).toMatchObject({ applicant: true, nodes: ['a'], persons: [id], units: [id], descendants: true });
    expect(() => validateNodeNotification(config, ['a'])).not.toThrow();
    expect(() => validateNodeNotification(config, ['b'])).toThrow();
    expect(() => validateNodeNotification({ enabled: true, recipients: [] }, ['a'])).toThrow();
    expect(formOf(null).enabled).toBe(true);
  });
});
