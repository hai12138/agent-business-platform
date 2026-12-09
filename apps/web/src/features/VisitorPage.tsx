import { useEffect, useRef, useState } from 'react';
import { VisitorClient, VisitorError, type VisitorConversation } from '../data/visitor';

interface Line { from: 'visitor' | 'agent'; text: string }
const POLL_MS = 1500;
const POLL_LIMIT = 100;
const failure = (reason: unknown) => reason instanceof VisitorError ? reason.message : '操作未完成，请重试';

/** Public conversation page: no login, no menus, no notifications. Opened at /visit/<link>. */
export function VisitorPage({ link, client }: { link: string; client?: VisitorClient }) {
  const [api] = useState(() => client ?? new VisitorClient(link));
  const [agent, setAgent] = useState<{ name: string; description: string }>();
  const [error, setError] = useState('');
  const [lines, setLines] = useState<Line[]>([]);
  const [draft, setDraft] = useState('');
  const [busy, setBusy] = useState(false);
  const conversation = useRef<VisitorConversation | undefined>(undefined);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { let live = true; api.agent().then(value => { if (live) setAgent(value); }, reason => { if (live) setError(failure(reason)); }); return () => { live = false; }; }, [api]);
  useEffect(() => { end.current?.scrollIntoView?.({ block: 'end' }); }, [lines, busy]);

  async function submit() {
    const message = draft.trim();
    if (!message || busy) return;
    setBusy(true); setError(''); setDraft('');
    setLines(current => [...current, { from: 'visitor', text: message }]);
    try {
      conversation.current ??= await api.open();
      const turn = await api.send(conversation.current, message);
      conversation.current = await api.conversation(conversation.current.id);
      for (let attempt = 0; attempt < POLL_LIMIT; attempt++) {
        const reply = await api.reply(conversation.current.id, turn.id);
        if (reply.done) {
          setLines(current => [...current, { from: 'agent', text: reply.failed || !reply.text ? '这次没有得到回答，请换个说法再试。' : reply.text }]);
          return;
        }
        await new Promise(resolve => setTimeout(resolve, POLL_MS));
      }
      setError('等待回答超时，请稍后再试。');
    } catch (reason) { setError(failure(reason)); }
    finally { setBusy(false); }
  }

  if (error && !agent) return <main className="visitor-page"><p className="visitor-error" role="alert">{error}</p></main>;
  return <main className="visitor-page">
    <header className="visitor-head"><h1>{agent?.name ?? '正在加载…'}</h1>{agent?.description ? <p>{agent.description}</p> : null}</header>
    <section className="visitor-lines" aria-live="polite">
      {lines.map((line, index) => <div key={index} className={'visitor-line visitor-' + line.from}>{line.text}</div>)}
      {busy ? <div className="visitor-line visitor-agent">正在回答…</div> : null}
      <div ref={end} />
    </section>
    {error ? <p className="visitor-error" role="alert">{error}</p> : null}
    <form className="visitor-form" onSubmit={event => { event.preventDefault(); void submit(); }}>
      <textarea aria-label="输入问题" value={draft} maxLength={2000} rows={2} placeholder="请输入你的问题" disabled={!agent}
        onChange={event => setDraft(event.target.value)}
        onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); void submit(); } }} />
      <button type="submit" disabled={busy || !draft.trim() || !agent}>发送</button>
    </form>
  </main>;
}
