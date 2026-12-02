import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from 'react';
import { takeoverContinue } from '../data/browser-continue';
import { endTakeover, gestureFromPointer, loadFrame, loadTakeover, sendInput, takeoverEndLabels, takeoverKeys, wheelInput, type Frame, type PointerSample, type Takeover, type TakeoverInput } from '../data/browser-takeover';
import { Alert, Button, Card, Input } from '../ui/components';

const messageOf = (reason: unknown) => (reason instanceof Error ? reason.message : '操作失败');

export interface TakeoverViewProps {
  takeover: Takeover; frame?: Frame; error: string; text: string; busy: boolean; imageRef?: React.Ref<HTMLImageElement>;
  onText(value: string): void; onSendText(): void; onKey(key: TakeoverInput & { kind: 'key' }): void; onEnd(): void;
  onPointerDown?(event: ReactPointerEvent<HTMLImageElement>): void; onPointerMove?(event: ReactPointerEvent<HTMLImageElement>): void; onPointerUp?(event: ReactPointerEvent<HTMLImageElement>): void;
}

/** Presentation of one takeover: the live image, typing controls and the hand-back button. */
export function TakeoverView({ takeover, frame, error, text, busy, imageRef, onText, onSendText, onKey, onEnd, onPointerDown, onPointerMove, onPointerUp }: TakeoverViewProps) {
  const open = takeover.state === 'open';
  return <Card title="人工接管浏览器">
    <p>{open ? '智能体请你接管：' : takeoverEndLabels[takeover.endReason ?? 'user'] ?? '接管已结束'}{open ? takeover.reason : ''}</p>
    {frame ? <img ref={imageRef} src={frame.src} alt="沙箱浏览器的实时画面" draggable={false} style={{ width: '100%', borderRadius: 4, touchAction: 'none', cursor: open ? 'crosshair' : 'not-allowed', userSelect: 'none', opacity: open ? 1 : 0.6 }}
      onPointerDown={open ? onPointerDown : undefined} onPointerMove={open ? onPointerMove : undefined} onPointerUp={open ? onPointerUp : undefined} />
      : <p className="muted">正在获取实时画面…</p>}
    <p className="muted">{open ? '实时画面，约每秒刷新；在画面上点击、拖动或滚动即可操作，完成后点“交还智能体”。' : '接管已结束，画面不再刷新。'}</p>
    {error && <Alert tone="red">{error}</Alert>}
    {open && <div>
      <form onSubmit={event => { event.preventDefault(); onSendText(); }}>
        <Input aria-label="输入文字" autoComplete="off" value={text} maxLength={500} placeholder="在画面中点中输入框后，在此输入文字并发送" onChange={event => onText(event.target.value)} />
        {' '}<Button type="submit" variant="secondary" disabled={!text || busy}>发送文字</Button>
      </form>
      <p>{takeoverKeys.map(item => <span key={item.key}><Button variant="secondary" disabled={busy} onClick={() => onKey({ kind: 'key', payload: { key: item.key } })}>{item.label}</Button>{' '}</span>)}</p>
      <Button busy={busy} onClick={onEnd}>交还智能体</Button>
    </div>}
  </Card>;
}

export function TakeoverCard({ takeoverId, onContinue }: { takeoverId: string; onContinue?(key: string, text: string): void }) {
  const [takeover, setTakeover] = useState<Takeover>();
  const [frame, setFrame] = useState<Frame>();
  const [error, setError] = useState('');
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const image = useRef<HTMLImageElement>(null);
  const keep = useRef(onContinue);
  keep.current = onContinue;
  const samples = useRef<PointerSample[]>([]);
  const open = takeover?.state === 'open';
  useEffect(() => {
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = async () => {
      try {
        const next = await loadTakeover(takeoverId);
        if (!live) return;
        setTakeover(next);
        try { const fresh = await loadFrame(takeoverId); if (live) setFrame(previous => (previous && previous.seq === fresh.seq ? previous : fresh)); } catch { /* the first frame is still on its way */ }
        if (next.state === 'open' && live) timer = setTimeout(() => void tick(), 1000);
      } catch (reason) { if (live) setError(messageOf(reason)); }
    };
    void tick();
    return () => { live = false; if (timer) clearTimeout(timer); };
  }, [takeoverId]);
  useEffect(() => {
    const element = image.current;
    if (!element || !open || !takeover) return undefined;
    const onWheel = (event: WheelEvent) => {
      event.preventDefault();
      void submit(wheelInput(event, element.getBoundingClientRect(), takeover.viewport));
    };
    element.addEventListener('wheel', onWheel, { passive: false });
    return () => element.removeEventListener('wheel', onWheel);
  }, [open, Boolean(frame), takeover, takeoverId]);
  async function submit(input: TakeoverInput) {
    try { await sendInput(takeoverId, input); setError(''); } catch (reason) { setError(messageOf(reason)); }
  }
  const sample = (event: ReactPointerEvent<HTMLImageElement>) => samples.current.push({ clientX: event.clientX, clientY: event.clientY, time: performance.now() });
  if (!takeover) return <Card title="人工接管浏览器">{error ? <Alert tone="amber">{error}</Alert> : <p className="muted">正在读取接管状态…</p>}</Card>;
  return <TakeoverView takeover={takeover} frame={frame} error={error} text={text} busy={busy} imageRef={image} onText={setText}
    onSendText={() => { const value = text; if (!value) return; setText(''); void submit({ kind: 'text', text: value }); }}
    onKey={input => void submit(input)}
    onEnd={() => { setBusy(true); endTakeover(takeoverId).then(next => { setTakeover(next); if (next.state === 'ended') { const message = takeoverContinue(takeoverId); keep.current?.(message.key, message.text); } }, reason => setError(messageOf(reason))).finally(() => setBusy(false)); }}
    onPointerDown={event => { event.currentTarget.setPointerCapture(event.pointerId); samples.current = []; sample(event); }}
    onPointerMove={event => { if (event.buttons === 1 && samples.current.length > 0) sample(event); }}
    onPointerUp={event => { sample(event); const gesture = gestureFromPointer(samples.current, event.currentTarget.getBoundingClientRect(), takeover.viewport); samples.current = []; if (gesture) void submit(gesture); }} />;
}
