import { useEffect, useRef, useState } from 'react';
import { planContinue } from '../data/browser-continue';
import { confirmPlan, declinePlan, endPlan, loadPlan, planActionLabels, planEndReasonLabels, planStateLabels, type BrowserPlan } from '../data/browser-plans';
import { Alert, Button, Card } from '../ui/components';

const messageOf = (reason: unknown) => (reason instanceof Error ? reason.message : '操作失败');

/** The task plan the agent proposed: the user authorizes it once, then in-plan page actions run without a confirmation each. */
export function BrowserPlanCard({ planId, onContinue }: { planId: string; onContinue?(key: string, text: string): void }) {
  const [plan, setPlan] = useState<BrowserPlan>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const keep = useRef(onContinue);
  keep.current = onContinue;
  useEffect(() => {
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = async () => {
      try {
        const next = await loadPlan(planId);
        if (!live) return;
        setPlan(next);
        if (next.state === 'proposed' || next.state === 'active') timer = setTimeout(() => void tick(), 2000);
      } catch (reason) { if (live) setError(messageOf(reason)); }
    };
    void tick();
    return () => { live = false; if (timer) clearTimeout(timer); };
  }, [planId]);
  const run = async (work: () => Promise<BrowserPlan>, after?: () => void) => {
    if (busy) return; setBusy(true); setError('');
    try { setPlan(await work()); after?.(); } catch (reason) { setError(messageOf(reason)); } finally { setBusy(false); }
  };
  if (!plan) return <Card title="任务计划">{error ? <Alert tone="amber">{error}</Alert> : <p className="muted">正在读取任务计划…</p>}</Card>;
  return <BrowserPlanView plan={plan} error={error} busy={busy}
    onConfirm={() => void run(() => confirmPlan(plan.id), () => { const next = planContinue(plan.id); keep.current?.(next.key, next.text); })}
    onDecline={() => void run(() => declinePlan(plan.id))} onEnd={() => void run(() => endPlan(plan.id))} />;
}

export interface PlanViewProps { plan: BrowserPlan; error: string; busy: boolean; onConfirm(): void; onDecline(): void; onEnd(): void }

/** Presentation only: the same card for every state. */
export function BrowserPlanView({ plan, error, busy, onConfirm, onDecline, onEnd }: PlanViewProps) {
  return <Card title="任务计划">
    <p>{planStateLabels[plan.state]}{plan.endReason && planEndReasonLabels[plan.endReason] ? '：' + planEndReasonLabels[plan.endReason] : ''}</p>
    <p><strong>{plan.goal}</strong></p>
    <dl aria-label="任务计划内容">
      <div><dt>站点</dt><dd>{plan.sites.join('、')}</dd></div>
      <div><dt>允许的动作</dt><dd>{plan.actions.map(action => planActionLabels[action] ?? action).join('、')}</dd></div>
      {plan.recipients.length > 0 && <div><dt>收件人</dt><dd>{plan.recipients.join('、')}</dd></div>}
      {plan.details.map((detail, index) => <div key={index}><dt>{detail.label}</dt><dd style={{ whiteSpace: 'pre-wrap' }}>{detail.value}</dd></div>)}
      {plan.attachmentCount > 0 && <div><dt>附件</dt><dd>{plan.attachmentCount} 个</dd></div>}
    </dl>
    {error && <Alert tone="red">{error}</Alert>}
    {plan.state === 'proposed' && <p><Button busy={busy} onClick={onConfirm}>确认授权</Button> <Button variant="secondary" disabled={busy} onClick={onDecline}>不同意</Button></p>}
    {plan.state === 'active' && <p><Button variant="secondary" busy={busy} onClick={onEnd}>结束授权</Button></p>}
  </Card>;
}
