import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { ConversationActionSubmission, ConversationRuntimeClient, completedActionReceipt, type OrdinaryInteraction, type PreparedActionOffer, type RuntimeActionReceipt, type RuntimeConversation, type RuntimeTurn } from '../data/conversation-runtime';
import { accessToken } from '../data/access';
import { DataError } from '../data/contracts';
import type { RuntimeValue } from '../data/workflow-runtime-contract';
import { platform } from '../data/service';
import { Alert, Button, Card, Empty, Skeleton, Textarea } from '../ui/components';
import { Link, navigate, useLocation } from '../ui/router';
import { EndUserShell } from './EndUser';
import { ConversationActionPanel } from './ConversationActionPanel';

const messageOf = (reason: unknown) => reason instanceof Error ? reason.message : '操作未完成，请重试';
const keyFor = (prefix: string) => prefix + '-' + crypto.randomUUID();
const clientFor = (client?: ConversationRuntimeClient) => client ?? new ConversationRuntimeClient(platform.http);

export function receiptLabel(receipt: RuntimeActionReceipt) {
  try { completedActionReceipt(receipt); return '当前回执已成功'; }
  catch (reason) { return messageOf(reason); }
}

export function RealOrdinaryPortal({ mobile = false, client }: { mobile?: boolean; client?: ConversationRuntimeClient }) {
  const location = useLocation();
  const configurationId = new URLSearchParams(location.split('?')[1] ?? '').get('configuration') ?? '';
  const channel = mobile ? 'h5' : 'web';
  const [runtime] = useState(() => clientFor(client));
  const [rows, setRows] = useState<RuntimeConversation[]>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { let active = true; runtime.list().then(value => { if (active) setRows(value.filter(row => row.channel === channel)); }).catch(reason => { if (active) setError(messageOf(reason)); }); return () => { active = false; }; }, [channel, runtime]);
  async function openConversation() {
    setBusy(true); setError('');
    try {
      const created = await runtime.open({ configurationId, channel, title: '办理', idempotencyKey: keyFor('open') });
      navigate((mobile ? '/h5' : '/conversation/' + created.agentId) + '?conversation=' + created.id);
    } catch (reason) { setError(messageOf(reason)); } finally { setBusy(false); }
  }
  return <EndUserShell mobile={mobile} title="Agent Portal"><header className="user-heading"><div><h1>Agent Portal</h1><p>选择当前 runtime 会话。候选 TEST 会话不会出现在这个入口。</p></div></header>
    {error && <Alert tone="red">{error}</Alert>}
    {rows === undefined && !error ? <Skeleton /> : <Card title="当前会话">{rows?.length ? <ul>{rows.map(row => <li key={row.id}><Link href={(mobile ? '/h5' : '/conversation/' + row.agentId) + '?conversation=' + row.id}>{row.title}</Link></li>)}</ul> : <Empty title="暂无 runtime 会话" description="进入当前 Agent 会打开新的 runtime 会话，不会使用候选 TEST 会话。" />}
      {configurationId && <Button onClick={() => void openConversation()} busy={busy}>进入对话</Button>}</Card>}
  </EndUserShell>;
}

export function RealOrdinaryConversation({ mobile = false, client }: { mobile?: boolean; client?: ConversationRuntimeClient }) {
  const location = useLocation();
  const conversationId = new URLSearchParams(location.split('?')[1] ?? '').get('conversation') ?? '';
  const generation = useSyncExternalStore(accessToken.subscribe, accessToken.snapshot, accessToken.snapshot);
  return <ConversationSession key={conversationId + ':' + generation + ':' + mobile} conversationId={conversationId} mobile={mobile} client={client} />;
}

function ConversationSession({ conversationId, mobile, client }: { conversationId: string; mobile: boolean; client?: ConversationRuntimeClient }) {
  const [runtime] = useState(() => clientFor(client));
  const active = useRef(true);
  const submission = useRef<ConversationActionSubmission | undefined>(undefined);
  const [conversation, setConversation] = useState<RuntimeConversation>();
  const [text, setText] = useState('');
  const [sent, setSent] = useState<string[]>([]);
  const [turn, setTurn] = useState<RuntimeTurn>();
  const [interaction, setInteraction] = useState<OrdinaryInteraction>();
  const [offerView, setOfferView] = useState<OrdinaryInteraction>();
  const [values, setValues] = useState<Record<string, RuntimeValue>>({});
  const [comment, setComment] = useState('');
  const [target, setTarget] = useState('');
  const [confirmationStarted, setConfirmationStarted] = useState(false);
  const [offer, setOffer] = useState<PreparedActionOffer>();
  const [pendingInvocation, setPendingInvocation] = useState('');
  const [receipt, setReceipt] = useState<RuntimeActionReceipt>();
  const [timeline, setTimeline] = useState('');
  const [interactionError, setInteractionError] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { active.current = true; return () => { active.current = false; submission.current?.close(); }; }, []);
  const actionOpen = Boolean(offer) && receipt?.state !== 'succeeded' && receipt?.state !== 'failed';
  useEffect(() => { if (!conversationId) return; let active = true; runtime.get(conversationId).then(value => { if (active) setConversation(value); }).catch(reason => { if (active) setError(messageOf(reason)); }); return () => { active = false; }; }, [conversationId, runtime]);
  useEffect(() => {
    if (!turn) return; let active = true;
    const read = () => runtime.interaction(turn.conversationId, turn.id).then(value => { if (active) { setInteraction(value); setInteractionError(''); } }).catch(reason => { if (active && !(reason instanceof DataError && reason.code === 'not_found')) setInteractionError(messageOf(reason)); });
    void read(); const timer = window.setInterval(() => void read(), 1000);
    return () => { active = false; window.clearInterval(timer); };
  }, [runtime, turn]);
  useEffect(() => {
    if (!pendingInvocation || receipt?.state === 'succeeded' || receipt?.state === 'failed' || receipt?.state === 'outcome_unknown') return; let active = true;
    const read = () => runtime.receipt(pendingInvocation).then(value => { if (active) setReceipt(value); }).catch(reason => { if (!active || (reason instanceof DataError && reason.code === 'not_found')) return; setError(messageOf(reason)); });
    void read(); const timer = window.setInterval(() => void read(), 1000);
    return () => { active = false; window.clearInterval(timer); };
  }, [pendingInvocation, receipt?.state, runtime]);
  async function send(event: { preventDefault(): void }) {
    event.preventDefault(); if (!conversation || !text.trim() || busy || actionOpen) return; setBusy(true); setError('');
    try { const next = await runtime.send(conversation.id, { expectedRevision: conversation.revision, idempotencyKey: keyFor('message'), text: text.trim() }); if (!active.current) return; submission.current?.close(); submission.current = undefined; setSent(current => [...current, text.trim()]); setText(''); setTurn(next); setInteraction(undefined); setOfferView(undefined); setOffer(undefined); setValues({}); setComment(''); setTarget(''); setConfirmationStarted(false); setPendingInvocation(''); setReceipt(undefined); setTimeline(''); const fresh = await runtime.get(conversation.id); if (active.current) setConversation(fresh); }
    catch (reason) { if (active.current) setError(messageOf(reason)); } finally { if (active.current) setBusy(false); }
  }
  async function prepare() {
    if (!conversation || !turn || !interaction || offer || busy) return; setBusy(true); setError('');
    try {
      const prepared = await runtime.prepareOffer(conversation.id, turn.id, interaction, { expectedRevision: conversation.revision, idempotencyKey: keyFor('offer'), fields: values, comment, targetUserId: target || null });
      if (!active.current) return;
      submission.current = new ConversationActionSubmission(runtime, prepared); setOfferView(structuredClone(interaction)); setOffer(submission.current.snapshot);
    } catch (reason) { if (active.current) setError(messageOf(reason)); } finally { if (active.current) setBusy(false); }
  }
  async function confirm() {
    if (!offer || !submission.current || receipt || pendingInvocation || busy) return; setBusy(true); setError(''); setConfirmationStarted(true);
    try {
      const invocation = await submission.current.submit();
      if (active.current) setPendingInvocation(invocation.id);
    } catch (reason) { if (active.current) setError(messageOf(reason) + '；输入已锁定，只可恢复同一确认，不会生成新动作。'); } finally { if (active.current) setBusy(false); }
  }
  async function readTimeline() {
    if (!interaction?.instanceId || busy) return; setBusy(true); setError('');
    try { const current = await runtime.timeline(interaction.instanceId); if (active.current) setTimeline(current.instanceId + ' · ' + current.eventCount + ' 条事件'); }
    catch (reason) { if (active.current) setError(messageOf(reason)); } finally { if (active.current) setBusy(false); }
  }
  return <EndUserShell mobile={mobile} title="Agent 对话"><header className="user-heading"><div><h1>{conversation?.title || 'Agent 对话'}</h1><p>发送只提交消息。业务动作需要单独核对并确认，待处理回执不是办理成功。</p></div></header>
    {!conversationId ? <Empty title="请从 Portal 进入" description="普通入口只打开 runtime 会话。" action={<Link href={mobile ? '/h5' : '/portal'}>返回 Portal</Link>} /> : !conversation && !error ? <Skeleton /> : <Card title={conversation?.title || '会话'}>
      {sent.map(item => <p key={item}>你：{item}</p>)}
      <form className="user-composer" onSubmit={event => void send(event)}><Textarea aria-label="消息" value={text} maxLength={4000} onChange={event => setText(event.target.value)} disabled={busy || actionOpen} /><Button type="submit" disabled={!text.trim() || busy || actionOpen}>发送</Button></form>
      {interaction && <ConversationActionPanel view={offerView ?? interaction} values={values} comment={comment} target={target} offer={offer} busy={busy} confirmationStarted={confirmationStarted} onChange={(id, value) => { if (!offer && !busy) setValues(current => ({ ...current, [id]: value })); }} onComment={setComment} onTarget={setTarget} onPrepare={() => void prepare()} onEdit={() => { if (busy || confirmationStarted) return; submission.current?.close(); submission.current = undefined; setOfferView(undefined); setOffer(undefined); setError(''); }} />}
      <Button type="button" disabled={!offer || Boolean(receipt) || Boolean(pendingInvocation) || busy} onClick={() => void confirm()}>确认执行</Button>
      {receipt && <Alert tone={receipt.state === 'succeeded' ? 'green' : 'amber'} title={receiptLabel(receipt)}>{offer?.taskId && <p>同一 Human Task {offer.taskId}</p>}</Alert>}
      {interaction?.instanceId && <Button type="button" variant="secondary" onClick={() => void readTimeline()}>查看 Timeline</Button>}
      {timeline && <p>{timeline}</p>}
      {interactionError && <Alert tone="amber">{interactionError}</Alert>}
      {error && <Alert tone="red">{error}</Alert>}
      <Link href="/my-work">打开 My Work</Link>
    </Card>}
  </EndUserShell>;
}
