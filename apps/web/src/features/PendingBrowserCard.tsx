import { useEffect, useRef, useState } from 'react';
import { pendingContinue } from '../data/browser-continue';
import { answerPending, cancelPending, confirmPending, loadPending, loadPendingScreenshot, pendingReasonLabels, pendingStateLabels, type PendingBrowserAction } from '../data/browser-actions';
import { Alert, Button, Card, Input } from '../ui/components';

const SETTLING = ['confirmed', 'answered'];
const messageOf = (reason: unknown) => (reason instanceof Error ? reason.message : '操作失败');

/** A browser action waiting for the user (confirm / cancel) or a secure input card; the agent never sees typed input. */
export function PendingBrowserCard({ pendingId, onContinue }: { pendingId: string; onContinue?(key: string, text: string): void }) {
  const [action, setAction] = useState<PendingBrowserAction>();
  const [error, setError] = useState('');
  const [image, setImage] = useState<string>();
  const [outcome, setOutcome] = useState<string>();
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const acted = useRef(false), continued = useRef(false), keep = useRef(onContinue);
  keep.current = onContinue;
  const watching = !!action && SETTLING.includes(action.state);
  useEffect(() => {
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = async () => {
      try {
        const next = await loadPending(pendingId);
        if (!live) return;
        setAction(next);
        if (SETTLING.includes(next.state)) timer = setTimeout(() => void tick(), 2000);
        const message = continued.current ? undefined : pendingContinue(next, acted.current);
        if (message) { continued.current = true; keep.current?.(message.key, message.text); }
      } catch (reason) { if (live) setError(messageOf(reason)); }
    };
    void tick();
    return () => { live = false; if (timer) clearTimeout(timer); };
  }, [pendingId, watching]);
  const run = async (work: () => Promise<PendingBrowserAction>) => {
    if (busy) return; setBusy(true); setError('');
    try { const next = await work(); acted.current = next.state === 'confirmed' || next.state === 'answered'; setAction(next); setText(''); } catch (reason) { setError(messageOf(reason)); } finally { setBusy(false); }
  };
  const show = (outcomeShot: boolean) => loadPendingScreenshot(pendingId, outcomeShot).then(outcomeShot ? setOutcome : setImage, () => setError('截图不可读取'));
  if (!action) return <Card title="浏览器操作">{error ? <Alert tone="amber">{error}</Alert> : <p className="muted">正在读取待确认操作…</p>}</Card>;
  return <PendingBrowserView action={action} error={error} image={image} outcome={outcome} text={text} busy={busy} onText={setText}
    onShow={show} onConfirm={() => void run(() => confirmPending(action.id))} onCancel={() => void run(() => cancelPending(action.id))} onAnswer={() => { if (text) void run(() => answerPending(action.id, text)); }} />;
}

export interface PendingViewProps {
  action: PendingBrowserAction; error: string; image?: string; outcome?: string; text: string; busy: boolean;
  onText(value: string): void; onShow(outcome: boolean): void; onConfirm(): void; onCancel(): void; onAnswer(): void;
}

/** Presentation only: the same card for every state. */
export function PendingBrowserView({ action, error, image, outcome, text, busy, onText, onShow, onConfirm, onCancel, onAnswer }: PendingViewProps) {
  const asking = action.kind === 'ask_user';
  const waiting = action.state === 'pending';
  return <Card title={asking ? '请你输入' : action.grantId ? '浏览器操作' : '待确认的浏览器操作'}>
    {action.grantId && action.state === 'executed' ? <p>已按任务授权直接执行</p> : <p>{pendingStateLabels[action.state]}{action.reason ? '：' + (pendingReasonLabels[action.reason] ?? action.reason) : ''}</p>}
    {asking ? <p>{action.prompt}</p> : <p><strong>{action.action}</strong>：{action.target}</p>}
    {action.pageUrl && <p className="muted">{action.pageUrl}</p>}
    {!asking && action.fields.length > 0 && <dl aria-label="将要提交的表单内容">{action.fields.map(field => <div key={field.name}><dt>{field.name}</dt><dd>{field.type === 'password' || field.type === 'file' ? (field.state === 'filled' ? '已填写' : '未填写') : (field.value ?? '—')}</dd></div>)}</dl>}
    {action.hasScreenshot && !image && <Button variant="secondary" onClick={() => onShow(false)}>查看截图</Button>}
    {image && <img src={image} alt="操作前的网页截图" loading="lazy" style={{ maxWidth: '100%', borderRadius: 4 }} />}
    {action.hasOutcomeScreenshot && !outcome && <Button variant="secondary" onClick={() => onShow(true)}>查看执行后的截图</Button>}
    {outcome && <img src={outcome} alt="执行后的网页截图" loading="lazy" style={{ maxWidth: '100%', borderRadius: 4 }} />}
    {error && <Alert tone="red">{error}</Alert>}
    {waiting && !asking && !action.grantId && <p><Button busy={busy} onClick={() => onConfirm()}>确认执行</Button> <Button variant="secondary" disabled={busy} onClick={() => onCancel()}>取消</Button></p>}
    {waiting && asking && <form onSubmit={event => { event.preventDefault(); onAnswer(); }}>
      <Input aria-label="输入内容" type="password" autoComplete="off" value={text} maxLength={500} placeholder="输入内容不会发给智能体" onChange={event => onText(event.target.value)} />
      {' '}<Button type="submit" busy={busy} disabled={!text}>提交</Button> <Button variant="secondary" type="button" disabled={busy} onClick={() => onCancel()}>取消</Button>
    </form>}
    {asking && action.state !== 'pending' && action.inputLength !== null && <p className="muted">用户已输入（{action.inputLength} 个字符，内容不显示）</p>}
  </Card>;
}
