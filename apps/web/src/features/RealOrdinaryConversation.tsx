import { useEffect, useState } from 'react';
import { ConversationRuntimeClient, completedActionReceipt, type OrdinaryInteraction, type PreparedActionOffer, type RuntimeActionReceipt, type RuntimeConversation, type RuntimeTurn } from '../data/conversation-runtime';
import { DataError } from '../data/contracts';
import { platform } from '../data/service';
import { Alert, Button, Card, Empty, ErrorState, Field, Input, Skeleton, Textarea } from '../ui/components';
import { Link, navigate, useLocation } from '../ui/router';
import { EndUserShell } from './EndUser';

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
  const [runtime] = useState(() => clientFor(client));
  const [conversation, setConversation] = useState<RuntimeConversation>();
  const [text, setText] = useState('');
  const [sent, setSent] = useState<string[]>([]);
  const [turn, setTurn] = useState<RuntimeTurn>();
  const [interaction, setInteraction] = useState<OrdinaryInteraction>();
  const [values, setValues] = useState<Record<string, string>>({});
  const [offer, setOffer] = useState<PreparedActionOffer>();
  const [pendingInvocation, setPendingInvocation] = useState('');
  const [receipt, setReceipt] = useState<RuntimeActionReceipt>();
  const [timeline, setTimeline] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (!conversationId) return; let active = true; runtime.get(conversationId).then(value => { if (active) setConversation(value); }).catch(reason => { if (active) setError(messageOf(reason)); }); return () => { active = false; }; }, [conversationId, runtime]);
  useEffect(() => {
    if (!turn) return; let active = true;
    const read = () => runtime.interaction(turn.conversationId, turn.id).then(value => { if (active) setInteraction(value); }).catch(() => undefined);
    void read(); const timer = window.setInterval(() => void read(), 1000);
    return () => { active = false; window.clearInterval(timer); };
  }, [runtime, turn]);
  useEffect(() => {
    if (!pendingInvocation || receipt?.state === 'succeeded' || receipt?.state === 'failed') return; let active = true;
    const read = () => runtime.receipt(pendingInvocation).then(value => { if (active) setReceipt(value); }).catch(reason => { if (!active || (reason instanceof DataError && reason.code === 'not_found')) return; setError(messageOf(reason)); });
    void read(); const timer = window.setInterval(() => void read(), 1000);
    return () => { active = false; window.clearInterval(timer); };
  }, [pendingInvocation, receipt?.state, runtime]);
  async function send(event: { preventDefault(): void }) {
    event.preventDefault(); if (!conversation || !text.trim() || busy) return; setBusy(true); setError('');
    try { const next = await runtime.send(conversation.id, { expectedRevision: conversation.revision, idempotencyKey: keyFor('message'), text: text.trim() }); setSent(current => [...current, text.trim()]); setText(''); setTurn(next); setInteraction(undefined); setOffer(undefined); setPendingInvocation(''); setReceipt(undefined); const fresh = await runtime.get(conversation.id); setConversation(fresh); }
    catch (reason) { setError(messageOf(reason)); } finally { setBusy(false); }
  }
  async function prepare() {
    if (!conversation || !turn || !interaction || offer) return; setBusy(true); setError('');
    try { setOffer(await runtime.prepareOffer(conversation.id, turn.id, interaction, { expectedRevision: conversation.revision, idempotencyKey: keyFor('offer'), fields: values })); }
    catch (reason) { setError(messageOf(reason)); } finally { setBusy(false); }
  }
  async function confirm() {
    if (!offer || receipt || pendingInvocation) return; setBusy(true); setError('');
    try {
      const invocation = await runtime.confirm(offer.id, { offerHash: offer.integrityHash, expectedConversationRevision: offer.conversationRevision, idempotencyKey: keyFor('confirm') });
      setPendingInvocation(invocation.id);
    } catch (reason) { setError(messageOf(reason)); } finally { setBusy(false); }
  }
  async function readTimeline() {
    if (!interaction?.instanceId) return; setBusy(true); setError('');
    try { const current = await runtime.timeline(interaction.instanceId); setTimeline(current.instanceId + ' · ' + current.eventCount + ' 条事件'); }
    catch (reason) { setError(messageOf(reason)); } finally { setBusy(false); }
  }
  return <EndUserShell mobile={mobile} title="Agent 对话"><header className="user-heading"><div><h1>{conversation?.title || 'Agent 对话'}</h1><p>发送只提交消息。业务动作需要单独核对并确认，待处理回执不是办理成功。</p></div></header>
    {!conversationId ? <Empty title="请从 Portal 进入" description="普通入口只打开 runtime 会话。" action={<Link href={mobile ? '/h5' : '/portal'}>返回 Portal</Link>} /> : !conversation && !error ? <Skeleton /> : <Card title={conversation?.title || '会话'}>
      {sent.map(item => <p key={item}>你：{item}</p>)}
      <form className="user-composer" onSubmit={event => void send(event)}><Textarea aria-label="消息" value={text} maxLength={4000} onChange={event => setText(event.target.value)} disabled={busy} /><Button type="submit" disabled={!text.trim() || busy}>发送</Button></form>
      {interaction && <Card title={interaction.kind === 'start' ? '发起前核对' : '任务前核对'}>{interaction.taskId && <p>Human Task {interaction.taskId}</p>}{interaction.fields.map(field => <Field key={field.id} label={field.label}><Input aria-label={field.label} value={values[field.id] ?? ''} onChange={event => setValues(current => ({ ...current, [field.id]: event.target.value }))} /></Field>)}<Button type="button" variant="secondary" disabled={Boolean(offer) || busy} onClick={() => void prepare()}>生成动作确认</Button></Card>}
      <Button type="button" disabled={!offer || Boolean(receipt) || Boolean(pendingInvocation) || busy} onClick={() => void confirm()}>确认执行</Button>
      {receipt && <Alert tone={receipt.state === 'succeeded' ? 'green' : 'amber'} title={receiptLabel(receipt)}>{offer?.taskId && <p>同一 Human Task {offer.taskId}</p>}</Alert>}
      {interaction?.instanceId && <Button type="button" variant="secondary" onClick={() => void readTimeline()}>查看 Timeline</Button>}
      {timeline && <p>{timeline}</p>}
      {error && <Alert tone="red">{error}</Alert>}
      <Link href="/my-work">打开 My Work</Link>
    </Card>}
  </EndUserShell>;
}
