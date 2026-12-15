import { useState } from 'react';
import { Button } from '../ui/components';

/** One 终止 button for a running analyst turn; a small inline confirm instead of a dialog. */
export function AnalystStopButton({ visible, busy, onStop }: { visible: boolean; busy: boolean; onStop: () => void | Promise<unknown> }) {
  const [confirming, setConfirming] = useState(false);
  if (!visible) return null;
  if (!confirming) return <Button variant="secondary" type="button" onClick={() => setConfirming(true)}>终止</Button>;
  return <span className="analyst-stop-confirm" role="group" aria-label="确认终止">
    <span className="muted">终止本轮分析？已发出的调用会尽快中断，记录保留，草稿不变。</span>{' '}
    <Button type="button" busy={busy} onClick={() => { void onStop(); setConfirming(false); }}>确认终止</Button>{' '}
    <Button variant="secondary" type="button" disabled={busy} onClick={() => setConfirming(false)}>取消</Button>
  </span>;
}
