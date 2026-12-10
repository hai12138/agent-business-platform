import { useEffect, useRef, useState } from 'react';
import { ConversationRuntimeClient, type SessionTurnView, type TestConversation } from '../data/conversation-runtime';
import { platform } from '../data/service';
import { userError } from '../data/user-display';
import { Alert, Button, Card, Textarea } from '../ui/components';
import { ContinueQueue } from '../data/browser-continue';
import { SessionTurnCards } from './SessionTurnCards';
import { randomId } from '../data/webcrypto';

const messageOf = (reason: unknown) => reason instanceof Error ? userError(reason.message) : '操作未完成，请重试';
const keyFor = (prefix: string) => prefix + '-' + randomId();
const TERMINAL = ['completed', 'failed', 'cancelled'];

interface ChatTurn { id: string; text: string; status: string; revision: number; view?: SessionTurnView }

/** Multi-turn candidate-test chat: session turn cards, continue, cancel the turn, confirm offers. */
export function AgentTestChat({ configurationId, channel, client }: { configurationId: string; channel: 'web' | 'h5'; client?: ConversationRuntimeClient }) {
  const [runtime] = useState(() => client ?? new ConversationRuntimeClient(platform.http));
  const [conversation, setConversation] = useState<TestConversation>();
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [note, setNote] = useState('');
  const active = useRef(true);
  const queued = useRef(new ContinueQueue());
  const last = turns[turns.length - 1];
  const running = !!last && !TERMINAL.includes(last.status);
  useEffect(() => { active.current = true; return () => { active.current = false; }; }, []);
  const lastId = last?.id, conversationId = conversation?.id, lastRunning = running;
  useEffect(() => {
    if (!conversationId || !lastId || !lastRunning) return;
    let valid = true, attempts = 0, timer: number | undefined;
    const read = async () => {
      try {
        const status = await runtime.turnStatus(conversationId, lastId);
        const view = await runtime.sessionView(conversationId, lastId).catch(() => undefined);
        if (!valid) return;
        setTurns(current => current.map(item => item.id === lastId ? { ...item, status: status.status, revision: status.turnRevision, view: view?.isSession ? view : item.view } : item));
        if (TERMINAL.includes(status.status)) {
          const fresh = await runtime.getTest(conversationId);
          if (valid) setConversation(fresh);
          return;
        }
        if (++attempts >= 900) { setError('本轮仍在处理中，可稍后重新读取；不会自动重发消息或模型调用'); return; }
        timer = window.setTimeout(() => void read(), 1000);
      } catch (reason) { if (valid) setError(messageOf(reason)); }
    };
    void read();
    return () => { valid = false; window.clearTimeout(timer); };
  }, [runtime, conversationId, lastId, lastRunning]);
  async function sendMessage(message: string, key: string, fromComposer: boolean) {
    if (!message || busy || running) return;
    setBusy(true); setError(''); setNote('');
    try {
      const opened = conversation ? (fromComposer ? conversation : await runtime.getTest(conversation.id)) : await runtime.openTest({ configurationId, channel, title: '多轮对话测试', idempotencyKey: keyFor('test-chat') });
      const turn = await runtime.send(opened.id, { expectedRevision: opened.revision, idempotencyKey: key, text: message });
      if (!active.current) return;
      setConversation(opened);
      setTurns(current => [...current, { id: turn.id, text: message, status: 'accepted', revision: 0 }]);
      if (fromComposer) setText('');
    } catch (reason) { if (active.current) setError(messageOf(reason)); } finally { if (active.current) setBusy(false); }
  }
  const send = () => sendMessage(text.trim(), keyFor('message'), true);
  const idle = !busy && !running;
  const flush = () => { const next = queued.current.take(); if (next) void sendMessage(next.text, next.key, false); };
  useEffect(() => { if (idle) flush(); }, [idle]);
  async function cancel() {
    if (!conversation || !last || !last.revision || busy) return;
    setBusy(true); setError('');
    try { await runtime.cancelTurn(conversation.id, last.id, last.revision); }
    catch (reason) { if (active.current) setError(messageOf(reason)); } finally { if (active.current) setBusy(false); }
  }
  return <Card title="多轮对话测试" description="像真实用户一样连续对话；智能体的查询会真实执行，办理类操作先生成待确认提议，需在这里确认后才执行。">
    <div className="user-message-list">{turns.map(turn => <div key={turn.id}>
      <div className="user-message from-user"><strong>你</strong><p>{turn.text}</p></div>
      {turn.view ? <SessionTurnCards view={turn.view} runtime={runtime} busy={busy} canCancel={turn.id === lastId && turn.revision > 0} onCancel={() => void cancel()} onConfirmed={() => setNote('已确认；执行结果请在业务实例或我的工作中查看。')} onContinue={(key, message) => { queued.current.offer(key, message); if (idle) flush(); }} />
        : turn.status === 'accepted' || turn.status === 'routing' ? <Alert>智能体正在处理…{turn.id === lastId && turn.revision > 0 && <Button variant="secondary" disabled={busy} onClick={() => void cancel()}>取消本轮</Button>}</Alert>
        : turn.status === 'cancelled' ? <Alert tone="amber">本轮已取消；不撤销已提交的业务事实</Alert>
        : turn.status === 'failed' ? <Alert tone="amber">本轮回复失败，不会自动重试模型调用</Alert> : null}
    </div>)}</div>
    <Textarea aria-label="测试消息" placeholder="输入一条消息，例如：我来处理初试这一步" value={text} maxLength={16000} disabled={busy || running} onChange={event => setText(event.target.value)} />
    <Button disabled={!text.trim() || busy || running} busy={busy} onClick={() => void send()}>{turns.length ? '继续发送' : '开始对话'}</Button>
    {note && <Alert tone="green">{note}</Alert>}
    {error && <Alert tone="red">{error}</Alert>}
  </Card>;
}
