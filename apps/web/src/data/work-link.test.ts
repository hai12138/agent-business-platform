import { describe, expect, it, vi } from 'vitest';
import { DataError } from './contracts';
import { NO_WORK_AGENT, resolveWorkHref } from './work-link';

const instance = 'a7800000-0000-4000-8000-000000000001', agent = 'a7800000-0000-4000-8000-000000000002', task = 'a7800000-0000-4000-8000-000000000003';

describe('opening a work item from a notification', () => {
  it('opens the agent page on the task, on the web or H5 composition', async () => {
    const client = { workAgent: vi.fn().mockResolvedValue(agent) };
    expect(await resolveWorkHref(client, instance, task, false)).toEqual({ href: '/portal?agent=' + agent + '&task=' + task });
    expect(client.workAgent).toHaveBeenLastCalledWith(instance, 'web');
    expect(await resolveWorkHref(client, instance, task, true)).toEqual({ href: '/h5?agent=' + agent + '&task=' + task });
    expect(client.workAgent).toHaveBeenLastCalledWith(instance, 'h5');
  });
  it('opens the agent page without a task when the notification has none (completion rows)', async () => {
    const client = { workAgent: async () => agent };
    expect(await resolveWorkHref(client, instance, null, false)).toEqual({ href: '/portal?agent=' + agent });
    expect(await resolveWorkHref(client, instance, undefined, true)).toEqual({ href: '/h5?agent=' + agent });
  });
  it('does not navigate when no agent covers the work item, and says why', async () => {
    const result = await resolveWorkHref({ workAgent: async () => null }, instance, task, false);
    expect(result).toEqual({ error: NO_WORK_AGENT });
    expect(NO_WORK_AGENT).toContain('没有找到可办理这条工单的智能体');
  });
  it('shows the error text of a failed lookup and does not navigate', async () => {
    expect(await resolveWorkHref({ workAgent: async () => { throw new DataError('permission', '没有权限查看这条工单'); } }, instance, task, false)).toEqual({ error: '没有权限查看这条工单' });
    expect(await resolveWorkHref({ workAgent: async () => { throw 'boom'; } }, instance, task, false)).toEqual({ error: '操作失败，请稍后再试' });
  });
});
