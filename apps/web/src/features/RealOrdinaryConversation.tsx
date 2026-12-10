import { submitOnEnter } from '../ui/submit-on-enter';
import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import type { SessionTurnView } from '../data/conversation-runtime';
import { ConversationActionSubmission, ConversationRuntimeClient, completedActionReceipt, type OrdinaryInteraction, type PreparedActionOffer, type RuntimeActionReceipt, type RuntimeConversation, type RuntimeTurn, type RuntimeAgentEntry } from '../data/conversation-runtime';
import { accessToken } from '../data/access';
import { accountName } from '../data/account-labels';
import { DataError, HttpResponseError } from '../data/contracts';
import { agentWriteUncertain } from '../data/agent-runtime-test';
import { ConversationOpeningJournal, type PendingOpening } from '../data/conversation-opening';
import { userError } from '../data/user-display';
import type { RuntimeValue } from '../data/workflow-runtime-contract';
import type { RuntimeProjection } from '../data/workflow-runtime';
import type { ConversationInteractionChoice, ConversationInteractionView } from '../data/conversation-interaction';
import type { RetainedMessage, RetainedOperation } from '../data/conversation-recovery';
import { platform } from '../data/service';
import { Alert, Button, Card, Empty, Skeleton, Table, Textarea } from '../ui/components';
import { Link, navigate, useLocation } from '../ui/router';
import { agentWorkHref, globalWorkHref } from '../ui/runtime-navigation';
import { useAccountLabels } from '../ui/use-account-labels';
import { RuntimeEndUserFrame } from './RuntimeEndUserFrame';
import { ConversationActionPanel } from './ConversationActionPanel';
import { ConversationQueryResult } from './ConversationQueryResult';
import { ConversationAttachments } from './ConversationAttachments';
import { ContinueQueue } from '../data/browser-continue';
import { SessionTurnCards } from './SessionTurnCards';
import { missingEntryText, openDenialText, reusableConversation } from '../data/agent-deep-link';
import { randomId } from '../data/webcrypto';

const messageOf = (reason: unknown) => reason instanceof Error ? userError(reason.message) : '操作未完成，请重试';
const keyFor = (prefix: string) => prefix + '-' + randomId();
const clientFor = (client?: ConversationRuntimeClient) => client ?? new ConversationRuntimeClient(platform.http);

export function receiptLabel(receipt: RuntimeActionReceipt) {
  try { completedActionReceipt(receipt); return '当前回执已成功'; }
  catch (reason) { return messageOf(reason); }
}

export function RealOrdinaryPortal({ mobile = false, client }: { mobile?: boolean; client?: ConversationRuntimeClient }) {
  const generation = useSyncExternalStore(accessToken.subscribe, accessToken.snapshot, accessToken.snapshot);
  return <PortalSession key={generation + ':' + mobile} mobile={mobile} client={client} />;
}

function PortalSession({ mobile, client }: { mobile: boolean; client?: ConversationRuntimeClient }) {
  const location = useLocation();
  const params = new URLSearchParams(location.split('?')[1] ?? '');
  const search = params.get('search') ?? '', agentParam = params.get('agent') ?? '';
  const deepLinked = useRef(false);
  const channel = mobile ? 'h5' : 'web';
  const [runtime] = useState(() => clientFor(client));
  const [openingJournal] = useState(() => new ConversationOpeningJournal({
    getItem: key => localStorage.getItem(key), setItem: (key, value) => localStorage.setItem(key, value),
    removeItem: key => localStorage.removeItem(key),
  }));
  const [pendingOpening, setPendingOpening] = useState<PendingOpening>();
  const [openingLocked, setOpeningLocked] = useState(false);
  const [openingError, setOpeningError] = useState('');
  const opening = useRef(false);
  const [rows, setRows] = useState<RuntimeConversation[]>();
  const [subjectId, setSubjectId] = useState<string>();
  const [entries, setEntries] = useState<RuntimeAgentEntry[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const labels = useAccountLabels(subjectId ? [subjectId] : [], !!subjectId);
  const subjectLabel = subjectId ? accountName(subjectId, labels) : undefined;
  const active = useRef(true);
  useEffect(() => { active.current = true; return () => { active.current = false; }; }, []);
  useEffect(() => {
    let current = true;
    // Each read checks current authority. Avoid queuing expensive reads from an abandoned
    // mount, or making the entry request spend its timeout behind the history request.
    async function read() {
      const subject = await runtime.subject();
      if (!current) return;
      try { setPendingOpening(openingJournal.read(subject, channel)); setOpeningLocked(false); }
      catch { setOpeningLocked(true); throw new DataError('validation', '原会话请求无法核实，请保留记录'); }
      const conversations = await runtime.list();
      if (!current) return;
      if (conversations.some(row => row.ownerId !== subject)) throw new DataError('permission', '会话目录主体不匹配');
      const available = await runtime.entries(channel, 100, offset);
      if (!current) return;
      setSubjectId(subject); setRows(conversations.filter(row => row.channel === channel)); setEntries(available); setError('');
    }
    void read().catch(reason => { if (current) { setRows(undefined); setEntries([]); setError(messageOf(reason)); } });
    return () => { current = false; };
  }, [channel, runtime, offset, openingJournal]);
  const visible = entries.filter(row => (row.name + row.description).includes(search));
  const selected = visible.find(row => row.configurationId === selectedId) ?? visible[0];
  async function openConversation(entry: RuntimeAgentEntry) {
    if (busy || opening.current || !subjectId || pendingOpening || openingLocked) return;
    opening.current = true; setBusy(true); setError('');
    const pending: PendingOpening = { owner: subjectId, agent: entry.agentId, channel, key: keyFor('open') };
    let recorded = false;
    try {
      openingJournal.begin(pending); recorded = true; setPendingOpening(pending);
      const created = await runtime.openReleased({ agentId: entry.agentId, configurationId: entry.configurationId, channel, title: entry.name, idempotencyKey: pending.key });
      if (!active.current) return;
      openingJournal.verify(pending, created); openingJournal.clear(pending); setPendingOpening(undefined);
      navigate((mobile ? '/h5' : '/conversation/' + created.agentId) + '?conversation=' + created.id);
    } catch (reason) { if (active.current) {
      if (!recorded) setOpeningLocked(true);
      if (recorded && !agentWriteUncertain(reason)) { try { openingJournal.clear(pending); setPendingOpening(undefined); } catch { setOpeningLocked(true); } }
      if (recorded && agentWriteUncertain(reason)) setOpeningError('');
      else setError(agentParam ? openDenialText(reason) ?? messageOf(reason) : messageOf(reason));
    } } finally { opening.current = false; if (active.current) setBusy(false); }
  }
  useEffect(() => {
    if (!agentParam || deepLinked.current || rows === undefined || !subjectId || pendingOpening || openingLocked || busy) return;
    deepLinked.current = true;
    void (async () => {
      let all = rows;
      try { all = await runtime.listAll(); } catch { /* the first page already read is the fallback */ }
      if (!active.current) return;
      const reusable = reusableConversation(all, agentParam, channel);
      if (reusable) { navigate((mobile ? '/h5' : '/conversation/' + reusable.agentId) + '?conversation=' + reusable.id, true); return; }
      const entry = entries.find(row => row.agentId === agentParam);
      if (!entry) { setError(missingEntryText()); return; }
      void openConversation(entry);
    })();
  }, [agentParam, rows, entries, subjectId, pendingOpening, openingLocked, busy]);
  async function recoverOpening() {
    if (!pendingOpening || busy || opening.current) return;
    opening.current = true; setBusy(true); setOpeningError('');
    try {
      const result = await runtime.recoverOpening(pendingOpening.key);
      if (!active.current) return;
      openingJournal.verify(pendingOpening, result); openingJournal.clear(pendingOpening); setPendingOpening(undefined);
      navigate((mobile ? '/h5' : '/conversation/' + result.agentId) + '?conversation=' + result.id);
    } catch (reason) { if (active.current) setOpeningError(reason instanceof HttpResponseError && reason.status === 404 ? '暂未找到原会话，保留待核实状态。' : messageOf(reason)); }
    finally { opening.current = false; if (active.current) setBusy(false); }
  }
  return <RuntimeEndUserFrame mobile={mobile} title="智能体门户" subjectId={subjectId} subjectLabel={subjectLabel} recent={rows}><header className="user-heading"><div><h1>智能体门户</h1><p>选择智能体，或从我的工作继续办理。</p></div><div><span className="user-available">● 当前平台用户</span><strong>{subjectLabel ?? '正在核验身份'}</strong><small>{subjectId ?? '正在核验身份'}</small></div></header>
    {error && <Alert tone="red">{error}</Alert>}
    {pendingOpening && <Alert tone="amber"><span>{openingError || '会话结果待核实。'}</span><Button variant="secondary" disabled={busy || openingLocked} onClick={() => void recoverOpening()}>核实原会话</Button></Alert>}
    {rows === undefined && !error ? <Skeleton /> : <div className="user-content-grid"><Card className="user-portal-panel" title="可用智能体">
      {visible.length ? <Table rows={visible} rowKey={row => row.configurationId} columns={[
        { key: 'name', title: '智能体 / 版本', render: row => <button className="link-button" onClick={() => setSelectedId(row.configurationId)}>{row.name}<small className="muted"> / {row.versionId}</small></button> },
        { key: 'scope', title: '能力范围', render: row => row.capabilities.map(cap => cap.name).join(' · ') },
        { key: 'recent', title: '最近使用', render: row => rows?.find(conversation => conversation.agentId === row.agentId)?.title ?? '尚未使用' },
        { key: 'enter', title: '状态', render: row => <Button variant="ghost" disabled={busy || !subjectId || !!pendingOpening || openingLocked} onClick={() => void openConversation(row)}>可进入</Button> },
      ]} /> : <Empty title="暂无可用智能体" description="当前渠道与受众范围内没有可进入的智能体。" />}
      <div className="actions spaced"><Button variant="secondary" disabled={!offset || busy} onClick={() => setOffset(value => Math.max(0, value - 100))}>上一页</Button><Button variant="secondary" disabled={busy} onClick={() => setOffset(value => value + 100)}>下一页</Button></div>
      {selected && <Card className="spaced" title={selected.name}><p>{selected.description}</p><p className="muted spaced">固定智能体版本 {selected.versionId}</p><h3 className="spaced">最近会话</h3>
        {rows?.filter(row => row.agentId === selected.agentId).map(row => <p className="spaced" key={row.id}><Link href={(mobile ? '/h5' : '/conversation/' + row.agentId) + '?conversation=' + row.id}>{row.title}</Link></p>)}
        <Button className="spaced" disabled={busy || !subjectId || !!pendingOpening || openingLocked} onClick={() => void openConversation(selected)}>进入对话</Button><Link className="button button-secondary spaced" href={agentWorkHref(selected.agentId,mobile,selected.configurationId)}>本智能体 · 我的工作</Link></Card>}

    </Card><aside className="user-context"><Card title="智能体门户"><p>当前页可用智能体 {entries.length}</p><Link className="button button-secondary" href={globalWorkHref(mobile)}>打开全局我的工作</Link></Card>

      <Card title="当前主体"><p><strong>{subjectLabel ?? '核验中'}</strong></p><p className="muted">平台用户：{subjectId ?? '核验中'}</p></Card></aside></div>}
  </RuntimeEndUserFrame>;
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
  const [subjectId, setSubjectId] = useState<string>();
  const [text, setText] = useState('');
  const [sent, setSent] = useState<string[]>([]);
  const [history, setHistory] = useState<RetainedMessage[]>([]);
  const [recovered, setRecovered] = useState<RetainedOperation[]>([]);
  const [historyReady, setHistoryReady] = useState(false);
  const [historyRead, setHistoryRead] = useState(0);
  const recoveryGeneration = useRef(0);
  const [turn, setTurn] = useState<RuntimeTurn>();
  const [session, setSession] = useState<SessionTurnView>();
  const [turnRevision, setTurnRevision] = useState(0);
  const [interaction, setInteraction] = useState<OrdinaryInteraction>();
  const [view, setView] = useState<ConversationInteractionView>();
  const [queryResult, setQueryResult] = useState<RuntimeProjection>();
  const queryKeys = useRef(new Map<string, string>());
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
  const [responseRead, setResponseRead] = useState(0), [receiptRead, setReceiptRead] = useState(0);
  const [responseWaiting, setResponseWaiting] = useState(false), [receiptWaiting, setReceiptWaiting] = useState(false);
  const queued = useRef(new ContinueQueue());
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const labels = useAccountLabels(subjectId ? [subjectId] : [], !!subjectId);
  const subjectLabel = subjectId ? accountName(subjectId, labels) : undefined;
  useEffect(() => { active.current = true; return () => { active.current = false; submission.current?.close(); }; }, []);
  const actionOpen = Boolean(offer) && receipt?.state !== 'succeeded' && receipt?.state !== 'failed';
  useEffect(() => {
    if (!conversationId) return; let valid = true;
    setHistoryReady(false);
    Promise.all([runtime.subject(), runtime.get(conversationId)]).then(async ([subject, value]) => {
      if (!valid) return;
      if (value.ownerId !== subject) throw new DataError('permission', '会话不属于当前主体');
      setSubjectId(subject); setConversation(value);
      const messages = await runtime.messages(conversationId, subject);
      if (!valid) return;
      setHistory(messages); setSent([]);
      const latest = messages.at(-1);
      if (latest) {
        const current = await runtime.turnStatus(conversationId, latest.turnId);
        if (!valid) return;
        setTurn(current);
        // Retained operations can be slow for a turn with many calls; they never block the composer.
        void runtime.operations(conversationId, latest.turnId, subject).then(operations => { if (valid) setRecovered(operations); }).catch(() => undefined);
      }
      setHistoryReady(true);
    }).catch(reason => { if (valid) setError(messageOf(reason)); });
    return () => { valid = false; };
  }, [conversationId, runtime, historyRead]);
  async function restoreTurn(turnId: string) {
    if (!subjectId || busy || actionOpen) return;
    const generation = ++recoveryGeneration.current;
    setBusy(true); setError('');
    try {
      const [current, operations] = await Promise.all([runtime.turnStatus(conversationId, turnId), runtime.operations(conversationId, turnId, subjectId)]);
      if (!active.current || generation !== recoveryGeneration.current) return;
      submission.current?.close(); submission.current = undefined;
      setView(undefined); setInteraction(undefined); setQueryResult(undefined); setOffer(undefined); setOfferView(undefined);
      setPendingInvocation(''); setReceipt(undefined); setConfirmationStarted(false); setTimeline('');
      setTurn(current); setRecovered(operations);
    } catch (reason) { if (active.current && generation === recoveryGeneration.current) { setRecovered([]); setError(messageOf(reason)); } }
    finally { if (active.current && generation === recoveryGeneration.current) setBusy(false); }
  }
  function restoreOffer(operation: Extract<RetainedOperation, { kind: 'action' }>) {
    if (!view || busy || actionOpen || operation.confirmationId) return;
    try {
      const choice = view.choices.find(item => item.publicationId === operation.offer.request.publication_id);
      if (!choice) throw new DataError('permission', '该动作当前不可办理，请重新读取');
      const target = operation.offer.request.target;
      const index = choice.projections.findIndex(item => target.kind === 'start' ? item.kind === 'start' && item.value.deployment.id === target.deployment_id : item.kind === 'task' && item.value.task.id === target.task_id);
      const selected = runtime.actionSelection(choice, index);
      submission.current?.close(); submission.current = new ConversationActionSubmission(runtime, operation.offer);
      setInteraction(selected); setOfferView(structuredClone(selected)); setOffer(submission.current.snapshot); setConfirmationStarted(false); setError('');
    } catch (reason) { setError(messageOf(reason)); }
  }
  useEffect(() => {
    if (!turn) return; let valid = true, attempts = 0;
    let timer: number | undefined;
    setResponseWaiting(true); setInteractionError('');
    const read = async () => {
      try {
        const current = await runtime.turnStatus(turn.conversationId, turn.id);
        if (!valid) return;
        setTurnRevision(current.turnRevision);
        const live = await runtime.sessionView(turn.conversationId, turn.id).catch(() => undefined);
        if (!valid) return;
        setSession(live?.isSession ? live : undefined);
        if (live?.isSession) {
          setView(undefined); setInteraction(undefined); setInteractionError('');
          if (current.status === 'completed' || current.status === 'failed' || current.status === 'cancelled') { setResponseWaiting(false); return; }
          if (++attempts >= 900) { setResponseWaiting(false); setInteractionError('本轮仍在处理中，可重新读取同一会话轮次；不会自动重新提交消息或模型调用'); return; }
          timer = window.setTimeout(() => void read(), 1000);
          return;
        }
        if (current.status === 'failed' || current.status === 'cancelled') {
          setResponseWaiting(false); setView(undefined); setInteraction(undefined);
          setInteractionError(current.status === 'failed' ? '本轮回复失败，不会自动重试模型调用' : '本轮回复已取消；不撤销已提交的业务事实');
          return;
        }
        if (current.status === 'completed') {
          const value = await runtime.interactionView(turn.conversationId, turn.id);
          if (!valid) return;
          setView(value); setInteractionError(''); setResponseWaiting(false);
          if (value.choices.length === 1 && value.choices[0].kind === 'Action' && value.choices[0].projections.length === 1) {
            try { setInteraction(runtime.actionSelection(value.choices[0], 0)); } catch (reason) { setInteraction(undefined); setInteractionError(messageOf(reason)); }
          }
          return;
        }
        if (++attempts >= 30) {
          setResponseWaiting(false); setInteractionError('本轮仍在处理中，可重新读取同一会话轮次；不会自动重新提交消息或模型调用');
          return;
        }
        timer = window.setTimeout(() => void read(), 1000);
      } catch (reason) { if (valid) { setResponseWaiting(false); setInteractionError(messageOf(reason)); } }
    };
    void read();
    return () => { valid = false; window.clearTimeout(timer); };
  }, [runtime, turn, responseRead]);
  useEffect(() => {
    if (!pendingInvocation || receipt?.state === 'succeeded' || receipt?.state === 'failed' || receipt?.state === 'outcome_unknown') return;
    let valid = true, attempts = 0;
    let timer: number | undefined;
    setReceiptWaiting(true);
    const read = async () => {
      try {
        const value = await runtime.receipt(pendingInvocation);
        if (!valid) return;
        setReceipt(value);
        if (value.state === 'succeeded' || value.state === 'failed' || value.state === 'outcome_unknown') { setReceiptWaiting(false); return; }
      } catch (reason) {
        if (!valid) return;
        if (!(reason instanceof DataError && reason.code === 'not_found')) { setReceiptWaiting(false); setError(messageOf(reason)); return; }
      }
      if (++attempts >= 30) { setReceiptWaiting(false); setError('同一动作的结果仍待核实，请显式重新读取回执；不会重发业务动作'); return; }
      timer = window.setTimeout(() => void read(), 1000);
    };
    void read();
    return () => { valid = false; window.clearTimeout(timer); };
  }, [pendingInvocation, receipt?.state === 'succeeded' || receipt?.state === 'failed' || receipt?.state === 'outcome_unknown', runtime, receiptRead]);
  const idle = historyReady && !busy && !actionOpen && !responseWaiting;
  const flush = () => { const next = queued.current.take(); if (next) void sendMessage(next.text, next.key, false); };
  useEffect(() => { if (idle) flush(); }, [idle]);
  const send = (event: { preventDefault(): void }) => { event.preventDefault(); return sendMessage(text.trim(), keyFor('message'), true); };
  async function sendMessage(message: string, key: string, fromComposer: boolean) {
    if (!conversation || !historyReady || !message || busy || actionOpen) return; setBusy(true); setError(''); setRecovered([]); ++recoveryGeneration.current;
    try { const current = fromComposer ? conversation : await runtime.get(conversation.id); const next = await runtime.send(conversation.id, { expectedRevision: current.revision, idempotencyKey: key, text: message }); if (!active.current) return; submission.current?.close(); submission.current = undefined; setSent(current => [...current, message]); if (fromComposer) setText(''); setTurn(next); setInteraction(undefined); setView(undefined); setQueryResult(undefined); queryKeys.current.clear(); setOfferView(undefined); setOffer(undefined); setValues({}); setComment(''); setTarget(''); setConfirmationStarted(false); setPendingInvocation(''); setReceipt(undefined); setTimeline(''); const fresh = await runtime.get(conversation.id); if (active.current) setConversation(fresh); }
    catch (reason) { if (active.current) setError(messageOf(reason)); } finally { if (active.current) setBusy(false); }
  }
  async function select(choice: ConversationInteractionChoice, index: number) {
    if (!conversation || !turn || busy || actionOpen) return;
    setError('');
    if (choice.kind === 'Action') {
      try { setInteraction(runtime.actionSelection(choice, index)); setValues({}); setComment(''); setTarget(''); setQueryResult(undefined); }
      catch (reason) { setError(messageOf(reason)); }
      return;
    }
    setBusy(true); setQueryResult(undefined); setInteraction(undefined);
    const selection = choice.publicationId + ':' + index;
    const key = queryKeys.current.get(selection) ?? keyFor('query'); queryKeys.current.set(selection, key);
    try {
      const invocation = await runtime.prepareQuery(conversation.id, turn.id, choice, index, key);
      if (!active.current) return;
      const result = await runtime.awaitQueryReceipt(invocation, () => active.current);
      if (active.current) { setQueryResult(result); setInteraction(undefined); }
    } catch (reason) { if (active.current) setError(messageOf(reason)); }
    finally { if (active.current) setBusy(false); }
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
  async function cancelSession() {
    if (!turn || !turnRevision || busy) return; setBusy(true); setError('');
    try { await runtime.cancelTurn(turn.conversationId, turn.id, turnRevision); if (active.current) setResponseRead(value => value + 1); }
    catch (reason) { if (active.current) setError(messageOf(reason)); } finally { if (active.current) setBusy(false); }
  }
  async function readTimeline() {
    if (!interaction?.instanceId || busy) return; setBusy(true); setError('');
    try { const current = await runtime.timeline(interaction.instanceId); if (active.current) setTimeline(current.instanceId + ' · ' + current.eventCount + ' 条事件'); }
    catch (reason) { if (active.current) setError(messageOf(reason)); } finally { if (active.current) setBusy(false); }
  }
  return <RuntimeEndUserFrame mobile={mobile} title="智能体对话" subjectId={subjectId} subjectLabel={subjectLabel} agentId={conversation?.agentId}><header className="user-heading"><div><h1>{conversation?.title || '智能体对话'}</h1><p>业务操作需单独确认。</p></div></header>
    {!conversationId ? <Empty title="请从门户进入"  action={<Link href={mobile ? '/h5' : '/portal'}>返回门户</Link>} /> : !conversation && !error ? <Skeleton /> : <div className="user-content-grid"><Card className="user-conversation" title={conversation?.title || '会话'}>
      <div className="user-message-list">{history.map(item => <div className="user-message from-user" key={item.id}><strong>你</strong><p>{item.text}</p><Button variant="ghost" disabled={busy || actionOpen} onClick={() => void restoreTurn(item.turnId)}>查看本轮记录</Button></div>)}{sent.map((item, index) => <div className="user-message from-user" key={index}><strong>你</strong><p>{item}</p></div>)}
      {session && turn && <SessionTurnCards view={session} runtime={runtime} busy={busy} canCancel={turnRevision > 0} onCancel={() => void cancelSession()} onConfirmed={id => setPendingInvocation(id)} onContinue={(key, message) => { queued.current.offer(key, message); if (idle) flush(); }} />}
      {view && <div className="user-message"><strong>智能体</strong><p>{view.response.text}</p>{view.response.clarification && view.response.clarification !== view.response.text && <p>{view.response.clarification}</p>}</div>}</div>
      {view && <div className="user-task-actions">{view.choices.flatMap(choice => choice.projections.map((projection, index) => <Button key={choice.publicationId + ':' + index} variant="secondary" disabled={busy || actionOpen} onClick={() => void select(choice, index)}>{choice.name} · {projection.kind === 'instances' ? '查询记录' : projection.kind === 'instance' ? projection.value.summary.id : projection.kind === 'task' ? projection.value.task.id : projection.value.deployment.id}</Button>))}</div>}
      {queryResult && <ConversationQueryResult projection={queryResult} />}
      {recovered.map(operation => operation.kind === 'query' ? <Card key={operation.id} title="已保留的查询">{operation.result ? <ConversationQueryResult projection={operation.result} /> : <p>查询结果待核实，可读取原记录。</p>}</Card> : <Card key={operation.offer.id} title={operation.confirmationId ? '已确认的动作' : '待确认的动作'}>{operation.receipt ? <Alert tone={operation.receipt.state === 'succeeded' ? 'green' : 'amber'}>{receiptLabel(operation.receipt)}</Alert> : <p>{operation.confirmationId ? '确认已保留，执行结果尚待核实。' : '输入已准备，尚未确认执行。'}</p>}{operation.offer.taskId && <p>人工任务 {operation.offer.taskId}</p>}{!operation.confirmationId && <Button variant="secondary" disabled={!view || busy || actionOpen} onClick={() => restoreOffer(operation)}>核对已准备的输入</Button>}</Card>)}
      {(recovered.length > 0 || !!error) && turn && <Button variant="secondary" disabled={busy || actionOpen} onClick={() => void restoreTurn(turn.id)}>重新读取本轮记录</Button>}
      {interaction && <ConversationActionPanel view={offerView ?? interaction} values={values} comment={comment} target={target} offer={offer} busy={busy} confirmationStarted={confirmationStarted} onChange={(id, value) => { if (!offer && !busy) setValues(current => ({ ...current, [id]: value })); }} onComment={setComment} onTarget={setTarget} onPrepare={() => void prepare()} onEdit={() => { if (busy || confirmationStarted) return; submission.current?.close(); submission.current = undefined; setOfferView(undefined); setOffer(undefined); setError(''); }} />}
      <Button type="button" disabled={!offer || Boolean(receipt) || Boolean(pendingInvocation) || busy} onClick={() => void confirm()}>确认执行</Button>
      {receipt && <Alert tone={receipt.state === 'succeeded' ? 'green' : 'amber'} title={receiptLabel(receipt)}>{offer?.taskId && <p>同一 人工任务 {offer.taskId}</p>}</Alert>}
      {interaction?.instanceId && <Button type="button" variant="secondary" onClick={() => void readTimeline()}>查看时间线</Button>}
      {timeline && <p>{timeline}</p>}
      {responseWaiting && <Alert>正在读取回复状态…</Alert>}
      {interactionError && <Alert tone="amber"><p>{interactionError}</p><Button variant="secondary" className="spaced" disabled={responseWaiting || busy} onClick={() => setResponseRead(value => value + 1)}>重新读取回复</Button></Alert>}
      {pendingInvocation && !receiptWaiting && receipt?.state !== 'succeeded' && receipt?.state !== 'failed' && receipt?.state !== 'outcome_unknown' && <Button variant="secondary" disabled={busy} onClick={() => setReceiptRead(value => value + 1)}>重新读取回执</Button>}
      {error && <Alert tone="red">{error}</Alert>}
      {!historyReady && error && <Button variant="secondary" disabled={busy || actionOpen} onClick={() => setHistoryRead(value => value + 1)}>重新读取会话历史</Button>}
      {conversation && subjectId && historyReady && <ConversationAttachments conversation={conversation.id} actor={subjectId} />}
      <form className="user-composer" onSubmit={event => void send(event)}><Textarea aria-label="消息" onKeyDown={submitOnEnter} title="回车发送，Shift+Enter 换行" placeholder="继续补充信息，或询问办理进度…（回车发送，Shift+Enter 换行）" value={text} maxLength={4000} onChange={event => setText(event.target.value)} disabled={!historyReady || busy || actionOpen} /><div className="user-composer-actions"><small className="muted">业务操作需单独确认</small><Button type="submit" disabled={!historyReady || !text.trim() || busy || actionOpen}>发送</Button></div></form>
    </Card><aside className="user-context"><Card title="当前业务"><p>{interaction?.kind === 'task' ? '人工任务 ' + interaction.taskId : interaction?.kind === 'start' ? '当前发起信息' : '等待明确的业务选择'}</p><p>{offer ? confirmationStarted ? '已确认，正在核实同一动作' : '待你确认，尚未执行' : '可用操作'}</p></Card><Card title="身份与资料"><p><strong>{subjectLabel ?? '核验中'}</strong></p><p className="muted">平台用户：{subjectId ?? '核验中'}</p><Link className="button button-secondary" href={globalWorkHref(mobile)}>打开我的工作</Link></Card></aside></div>}
  </RuntimeEndUserFrame>;
}
