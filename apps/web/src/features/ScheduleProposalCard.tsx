import { useEffect, useState } from 'react';
import { confirmScheduledTask, declineScheduledTask, loadScheduledTask, scheduleStateLabels, type ScheduledTask } from '../data/scheduled-tasks';
import { Alert, Button, Card } from '../ui/components';

const messageOf = (reason: unknown) => (reason instanceof Error ? reason.message : '操作失败');

/** The scheduled task the agent proposed: it runs only after the owner confirms it here (or replies “确认” in WeChat). */
export function ScheduleProposalCard({ taskId }: { taskId: string }) {
  const [task, setTask] = useState<ScheduledTask>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let live = true;
    loadScheduledTask(taskId).then(next => { if (live) setTask(next); }, reason => { if (live) setError(messageOf(reason)); });
    return () => { live = false; };
  }, [taskId]);
  const run = async (work: () => Promise<ScheduledTask>) => {
    if (busy) return; setBusy(true); setError('');
    try { setTask(await work()); } catch (reason) { setError(messageOf(reason)); } finally { setBusy(false); }
  };
  if (!task) return <Card title="定时任务">{error ? <Alert tone="amber">{error}</Alert> : <p className="muted">正在读取定时任务…</p>}</Card>;
  return <ScheduleProposalView task={task} error={error} busy={busy} onConfirm={() => void run(() => confirmScheduledTask(task.id))} onDecline={() => void run(() => declineScheduledTask(task.id))} />;
}

export interface ScheduleProposalViewProps { task: ScheduledTask; error: string; busy: boolean; onConfirm(): void; onDecline(): void }

/** Presentation only: the same card for every state. */
export function ScheduleProposalView({ task, error, busy, onConfirm, onDecline }: ScheduleProposalViewProps) {
  return <Card title={task.replacesId ? '修改定时任务' : '定时任务'}>
    <p>{scheduleStateLabels[task.state]}</p>
    <p><strong>{task.title}</strong></p>
    <dl aria-label="定时任务内容">
      <div><dt>时间</dt><dd>{task.schedule}</dd></div>
      {task.nextRun && (task.state === 'proposed' || task.state === 'active') && <div><dt>{task.state === 'proposed' ? '确认后首次执行' : '下次执行'}</dt><dd>{task.nextRun}</dd></div>}
      <div><dt>每次执行的内容</dt><dd style={{ whiteSpace: 'pre-wrap' }}>{task.instruction}</dd></div>
      <div><dt>结果推送</dt><dd>站内通知；已绑定微信 ClawBot 的同时推送到微信</dd></div>
    </dl>
    {error && <Alert tone="red">{error}</Alert>}
    {task.state === 'proposed' && <p><Button busy={busy} onClick={onConfirm}>确认创建</Button> <Button variant="secondary" disabled={busy} onClick={onDecline}>不创建</Button></p>}
  </Card>;
}
