import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { confirmScheduledTask, decodeScheduledTask, declineScheduledTask, loadScheduledTask, type ScheduledTask } from '../data/scheduled-tasks';
import type { ConversationRuntimeClient, SessionTurnView } from '../data/conversation-runtime';
import { ScheduleProposalView } from './ScheduleProposalCard';
import { SessionTurnCards } from './SessionTurnCards';

const id = 'd2000000-0000-4000-8000-000000000001';
const task: ScheduledTask = { id, state: 'proposed', title: '每日采购情况', instruction: '汇总采购业务昨日新增、在办和超时', schedule: '每天 08:00', nextRun: '2026-12-18 08:00', replacesId: null };
const noop = () => undefined;
const view = (over: Partial<ScheduledTask> = {}) => renderToStaticMarkup(<ScheduleProposalView task={{ ...task, ...over }} error="" busy={false} onConfirm={noop} onDecline={noop} />);
const raw = { id, state: 'proposed', title: task.title, instruction: task.instruction, schedule: task.schedule, next_run: task.nextRun, replaces_id: null, end_reason: null };

describe('scheduled task proposal card', () => {
  it('shows the proposal with its first run and the confirm and decline buttons', () => {
    const html = view();
    for (const text of ['定时任务', '等待你确认', '每日采购情况', '每天 08:00', '确认后首次执行', '2026-12-18 08:00', '汇总采购业务昨日新增、在办和超时', '站内通知', '确认创建', '不创建']) expect(html).toContain(text);
  });
  it('drops the buttons once decided and names a replacement', () => {
    const active = view({ state: 'active' });
    expect(active).toContain('已创建，按时执行');
    expect(active).toContain('下次执行');
    expect(active).not.toContain('确认创建');
    expect(view({ state: 'declined' })).toContain('未创建');
    expect(view({ replacesId: id })).toContain('修改定时任务');
  });
  it('reads, confirms and declines through the owner routes and rejects a malformed reply', async () => {
    const request = vi.fn(async () => raw);
    expect(await loadScheduledTask(id, { request })).toEqual(task);
    await confirmScheduledTask(id, { request });
    expect(request).toHaveBeenLastCalledWith('/scheduled-tasks/' + id + '/confirm', 'POST', {});
    await declineScheduledTask(id, { request });
    expect(request).toHaveBeenLastCalledWith('/scheduled-tasks/' + id + '/decline', 'POST', {});
    expect(() => decodeScheduledTask({ ...raw, state: 'running' })).toThrow();
  });
  it('is the card of a schedule_task_propose item in a session turn', () => {
    const turn: SessionTurnView = { runStatus: 'completed', items: [{ kind: 'tool', toolName: 'schedule_task_propose', capabilityName: '定时任务', toolKind: 'Action', status: 'ok', result: { proposal_id: id, state: 'proposed' } }] } as SessionTurnView;
    const html = renderToStaticMarkup(<SessionTurnCards view={turn} runtime={{} as ConversationRuntimeClient} busy={false} canCancel={false} onCancel={noop} onConfirmed={noop} />);
    expect(html).toContain('正在读取定时任务');
    expect(html).not.toContain('待确认的操作');
  });
});
