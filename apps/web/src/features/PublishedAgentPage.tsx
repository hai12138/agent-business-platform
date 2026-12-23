import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore, type ReactNode } from 'react';
import { accessToken } from '../data/access';
import { AttachmentClient, type Attachment } from '../data/attachments';
import { attachmentName, attachmentRowsByTurn } from '../data/turn-attachments';
import { AgentMyWorkRepository, AgentMyWorkService } from '../data/agent-my-work';
import { agentWriteUncertain } from '../data/agent-runtime-test';
import { DataError, HttpResponseError } from '../data/contracts';
import { ConversationOpeningJournal, type PendingOpening } from '../data/conversation-opening';
import type { RetainedMessage } from '../data/conversation-recovery';
import { ConversationRuntimeClient, type RuntimeConversation, type SessionTurnView } from '../data/conversation-runtime';
import {
  MyAgentsClient, agentPageHref, entryDestination, taskHandlingMessage, toRuntimeEntry, type MyAgent,
} from '../data/my-agents';
import { runtimeClient } from '../data/runtime-client';
import { platform } from '../data/service';
import type { RuntimeTask, TaskInteraction } from '../data/workflow-runtime-contract';
import { beginLogoutRedirect } from '../data/oidc';
import { accountName } from '../data/account-labels';
import { Alert, Badge, Button, Empty, Modal, Skeleton } from '../ui/components';
import { Markdown } from '../ui/markdown';
import { Link, navigate, useLocation } from '../ui/router';
import { useAccountLabels } from '../ui/use-account-labels';
import { applyEvent, readTurnStream, ticketIssuer } from '../data/turn-stream';
import { readSidebarState, sidebarKey, writeSidebarState, type SidebarState } from './sidebar-state';
import { currentTurnId, navigatorVisible, NAVIGATOR_SCROLL_AFTER, truncateTurn, type NavigatorTurn } from './turn-navigator';
import { prefersReducedMotion, splitPartial, useRevealedText } from './stream-reveal';
import { PublishedComposer, sentChips as chipsToSend, ThinkingDots, useComposerChips, withoutChips } from './PublishedComposer';
import { InstanceTimeline } from './RealRuntime';
import { RuntimeInteraction } from './RuntimeInteraction';
import { taskStateLabel } from './ReturnedNotice';
import { createFollowUp } from '../data/follow-up';
import { InstanceAttachments } from './InstanceAttachments';
import { AttachmentPreview } from './AttachmentPreview';
import { userError } from '../data/user-display';
import { ContinueQueue } from '../data/browser-continue';
import { SessionTurnCards } from './SessionTurnCards';
import { randomId } from '../data/webcrypto';

const PAGE_TURNS = 20;
const REVEAL_FLUSH_MS = 320;
const NEAR_BOTTOM_PX = 80;
export const CONVERSATION_PAGE = 50;
const keyFor = (prefix: string) => prefix + '-' + randomId();
const messageOf = (reason: unknown) => reason instanceof Error ? reason.message : '操作未完成，请稍后重试';
export const OLD_CONVERSATION_TEXT = '该对话属于旧版本，请新建对话';
export const OTHER_PAGE_OPENING_TEXT = '另一个页面正在新建对话，请稍候再发送';
export const FOREIGN_CONVERSATION_TEXT = '该会话不属于当前智能体';
const sendError = (reason: unknown) => reason instanceof HttpResponseError && (reason.status === 409 || reason.status === 403) ? OLD_CONVERSATION_TEXT : messageOf(reason);
const ACTIVE = (task: RuntimeTask) => !['completed', 'cancelled'].includes(task.state);

/** Secondary time line of a sidebar item: MM-DD HH:mm in local time. */
export function shortTime(value: string | undefined): string {
  if (!value) return '';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '';
  const pad = (n: number) => String(n).padStart(2, '0');
  return pad(date.getMonth() + 1) + '-' + pad(date.getDate()) + ' ' + pad(date.getHours()) + ':' + pad(date.getMinutes());
}
/** A title equal to the agent name carries no information; show 对话 instead. */
export const conversationTitle = (title: string, agentName: string) => !title.trim() || title.trim() === agentName ? '对话' : title;
/** The sidebar line of a work item: for an open one the applicant and the first summary values, else the business and time. */
export function taskLine(item: RuntimeTask, view: TaskInteraction | undefined): string {
  const fromView = view?.summary.summary_items;
  const summary = item.summary ?? (fromView || view?.summary.applicant_name ? { applicant_name: view?.summary.applicant_name, items: fromView ?? [] } : undefined);
  if (ACTIVE(item) && summary && (summary.applicant_name || summary.items.length)) {
    return [summary.applicant_name ? '申请人 ' + summary.applicant_name : '', summary.items.map(entry => entry.value).join(' · ')].filter(Boolean).join(' · ');
  }
  return (view?.summary.business_name ?? '') + ' ' + shortTime(item.updated_at);
}
/** A reread never blanks the list: with more pages to come it only adds and updates rows; a complete
 *  first page also drops what is gone, except the task on screen. */
export function mergeTaskRows(current: ReadonlyMap<string, RuntimeTask>, items: readonly RuntimeTask[], complete: boolean, open: string): Map<string, RuntimeTask> {
  return new Map([...[...current].filter(([id]) => !complete || id === open), ...items.map(item => [item.id, item] as const)]);
}
export const taskReference = (view: TaskInteraction | undefined, task: RuntimeTask) => (view?.summary.business_name ?? '业务事项') + ' ' + task.instance_id.slice(0, 8);

export function PublishedAgentPage({ mobile = false }: { mobile?: boolean }) {
  const generation = useSyncExternalStore(accessToken.subscribe, accessToken.snapshot, accessToken.snapshot);
  return <PageSession key={generation + ':' + mobile} mobile={mobile} />;
}

function PageSession({ mobile }: { mobile: boolean }) {
  const location = useLocation();
  const params = new URLSearchParams(location.split('?')[1] ?? '');
  const agentParam = params.get('agent') ?? '';
  const channel = mobile ? 'h5' : 'web';
  const runtime = useMemo(() => new ConversationRuntimeClient(platform.http), []);
  const [agents, setAgents] = useState<MyAgent[]>();
  const [subjectId, setSubjectId] = useState('');
  const [error, setError] = useState('');
  const labels = useAccountLabels(subjectId ? [subjectId] : [], !!subjectId);
  useEffect(() => {
    let live = true;
    void Promise.all([runtime.subject(), new MyAgentsClient(platform.http).list(channel)])
      .then(([subject, list]) => { if (live) { setSubjectId(subject); setAgents(list); } })
      .catch(reason => { if (live) setError(messageOf(reason)); });
    return () => { live = false; };
  }, [runtime, channel]);
  const userName = subjectId ? accountName(subjectId, labels) : '';
  const destination = agents ? entryDestination(agents) : undefined;
  useEffect(() => {
    if (!agentParam && destination?.kind === 'agent') navigate(agentPageHref(destination.agent.agentId, channel), true);
  }, [agentParam, destination, channel]);
  const agent = agents?.find(item => item.agentId === agentParam);
  if (error) return <Frame mobile={mobile} title="智能体"><Alert tone="red">{error}</Alert></Frame>;
  if (!agents) return <Frame mobile={mobile} title="智能体"><Skeleton /></Frame>;
  if (!agentParam) return <Selection agents={agents} channel={channel} mobile={mobile} userName={userName} />;
  if (!agent) return <Frame mobile={mobile} title="智能体"><Empty title="无法打开这个智能体" description="该智能体尚未发布到此渠道，或你不在该渠道的可访问人员中。" action={<Link href={mobile ? '/h5' : '/portal'}>查看可访问的智能体</Link>} /></Frame>;
  return <AgentPage key={agent.agentId} agent={agent} runtime={runtime} subjectId={subjectId} userName={userName} channel={channel} mobile={mobile} conversationParam={params.get('conversation') ?? ''} taskParam={params.get('task') ?? ''} />;
}

function Frame({ mobile, title, children, side }: { mobile: boolean; title: string; children: ReactNode; side?: ReactNode }) {
  const [menu, setMenu] = useState(false);
  return <div className={'published-root' + (mobile ? ' published-mobile' : '')}>
    {mobile && <header className="published-topbar"><strong>{title}</strong><Button variant="ghost" aria-label="菜单" onClick={() => setMenu(value => !value)}>☰</Button></header>}
    {side && (!mobile || menu) && <aside className={mobile ? 'published-sheet' : 'published-sidebar'} onClick={event => { if (mobile && (event.target as HTMLElement).closest('a')) setMenu(false); }}>{side}</aside>}
    <main className="published-main">{children}</main>
  </div>;
}

/** Same frame for the agent list, grouped 生产/测试; used by the page and its render tests. */
export function SelectionView({ agents, channel, mobile, userName }: { agents: MyAgent[]; channel: 'web' | 'h5'; mobile: boolean; userName: string }) {
  return <Frame mobile={mobile} title="选择智能体" side={<SideFoot userName={userName} />}>
    <div className="published-column"><h1>选择智能体</h1>
      {!agents.length ? <Empty title="暂无可访问的已发布智能体" description="请联系管理员发布智能体，或把你加入渠道的可访问人员。" /> 
        : <ul className="published-agent-list">{agents.map(item => <li key={item.agentId}><Link className="published-agent-item" href={agentPageHref(item.agentId, channel)}><strong>{item.name}</strong><small>{item.description}</small></Link></li>)}</ul>}
    </div></Frame>;
}
const Selection = SelectionView;

function TurnNavigator({ turns, scrollRef }: { turns: NavigatorTurn[]; scrollRef: { current: HTMLDivElement | null } }) {
  const [current, setCurrent] = useState<string>();
  const ids = turns.map(turn => turn.id).join(',');
  useEffect(() => {
    const scroller = scrollRef.current;
    if (!scroller) return;
    const compute = () => {
      const base = scroller.getBoundingClientRect().top;
      const tops = [...scroller.querySelectorAll<HTMLElement>('[data-turn-id]')].map(element => ({ id: element.dataset.turnId as string, top: element.getBoundingClientRect().top - base + scroller.scrollTop }));
      setCurrent(currentTurnId(tops, scroller.scrollTop, scroller.clientHeight));
    };
    compute();
    scroller.addEventListener('scroll', compute, { passive: true });
    const observer = typeof ResizeObserver === 'undefined' ? undefined : new ResizeObserver(compute);
    observer?.observe(scroller);
    if (scroller.firstElementChild) observer?.observe(scroller.firstElementChild);
    return () => { scroller.removeEventListener('scroll', compute); observer?.disconnect(); };
  }, [ids]);
  const jump = (id: string) => {
    const bubble = scrollRef.current?.querySelector<HTMLElement>('[data-turn-id="' + id + '"] .published-user-message');
    bubble?.scrollIntoView({ block: 'start', behavior: prefersReducedMotion() ? 'auto' : 'smooth' });
  };
  return <nav className="turn-nav" aria-label="对话导航">
    <ul className={'turn-nav-dashes' + (turns.length > NAVIGATOR_SCROLL_AFTER ? ' scroll' : '')}>
      {turns.map(turn => <li key={turn.id}>
        <button type="button" className={'turn-nav-dash' + (turn.id === current ? ' on' : '')} title={turn.text} aria-label={turn.text} aria-current={turn.id === current ? 'true' : undefined} onClick={() => jump(turn.id)}>
          <span className="turn-nav-label" aria-hidden="true">{truncateTurn(turn.text)}</span>
          <span className="turn-nav-bar" aria-hidden="true" />
        </button>
      </li>)}
    </ul>
  </nav>;
}

function SectionHeader({ id, label, count, open, onToggle }: { id: string; label: string; count?: number | string; open: boolean; onToggle: () => void }) {
  return <h3><button type="button" className="published-section-toggle" aria-expanded={open} aria-controls={id} onClick={onToggle}>
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className={open ? 'chev open' : 'chev'}><path d="m9 6 6 6-6 6" /></svg>
    {label}{count !== undefined ? '（' + count + '）' : ''}</button></h3>;
}

function SideFoot({ userName }: { userName: string }) {
  return <div className="published-side-foot"><span className="published-user">{userName || '核验中'}</span><Button variant="ghost" onClick={() => { try { beginLogoutRedirect(); } catch { navigate('/login?reason=logout', true); } }}>注销</Button></div>;
}

interface Latest { id: string; revision: number; status: string }

function AgentPage({ agent, runtime, subjectId, userName, channel, mobile, conversationParam, taskParam }: { agent: MyAgent; runtime: ConversationRuntimeClient; subjectId: string; userName: string; channel: 'web' | 'h5'; mobile: boolean; conversationParam: string; taskParam: string }) {
  const [conversations, setConversations] = useState<RuntimeConversation[]>();
  const [more, setMore] = useState(false);
  const [tasks, setTasks] = useState<RuntimeTask[]>();
  const [views, setViews] = useState<Record<string, TaskInteraction>>({});
  const [showEnded, setShowEnded] = useState(false);
  const [text, setText] = useState(''), [busy, setBusy] = useState(false), [error, setError] = useState('');
  const [optimistic, setOptimistic] = useState<string>();
  const [optimisticFiles, setOptimisticFiles] = useState<string[]>([]);
  const [preview, setPreview] = useState({ text: '', thinking: false, ended: false });
  const previewAbort = useRef<AbortController | undefined>(undefined);
  const [finalView, setFinalView] = useState<{ turnId: string; view: SessionTurnView }>();
  const [streamLive, setStreamLive] = useState(false);
  const [activeTurn, setActiveTurn] = useState<string>();
  const sidebarStorageKey = sidebarKey(agent.agentId, channel);
  const [sidebar, setSidebar] = useState(() => readSidebarState(localStorage, sidebarStorageKey));
  const toggleSection = (name: keyof SidebarState) => setSidebar(current => { const next = { ...current, [name]: !current[name] }; writeSidebarState(localStorage, sidebarStorageKey, next); return next; });
  const [deleting, setDeleting] = useState<RuntimeConversation>();
  const [turns, setTurns] = useState<NavigatorTurn[]>([]);
  const [viewportWidth, setViewportWidth] = useState(() => window.innerWidth);
  useEffect(() => { const resize = () => setViewportWidth(window.innerWidth); window.addEventListener('resize', resize); return () => window.removeEventListener('resize', resize); }, []);
  const navigatorShown = navigatorVisible(turns.length, viewportWidth, mobile);
  const [deleteBusy, setDeleteBusy] = useState(false), [deleteError, setDeleteError] = useState('');
  const [listReload, setListReload] = useState(0);
  const runningRef = useRef(false);
  const queued = useRef(new ContinueQueue());
  const previewTextRef = useRef('');
  const scrollRef = useRef<HTMLDivElement>(null), contentRef = useRef<HTMLDivElement>(null);
  const pinnedRef = useRef(true);
  const [pinned, setPinned] = useState(true);
  const optimisticTurn = useRef<string | undefined>(undefined);
  const [pendingOpening, setPendingOpening] = useState<PendingOpening>();
  const [latest, setLatest] = useState<Latest>(), [reload, setReload] = useState(0);
  const [taskReload, setTaskReload] = useState(0);
  const openTask = useRef(taskParam);
  openTask.current = taskParam;
  const [taskCursor, setTaskCursor] = useState<string | null>(null);
  const taskRows = useRef(new Map<string, RuntimeTask>());
  const [owned, setOwned] = useState<Record<string, boolean>>({});
  const live = useRef(true);
  useEffect(() => { live.current = true; return () => { live.current = false; }; }, []);
  const work = useMemo(() => new AgentMyWorkService(new AgentMyWorkRepository(platform.http)), []);
  const journal = useMemo(() => new ConversationOpeningJournal(localStorage), []);
  const entry = useMemo(() => toRuntimeEntry(agent), [agent]);

  useEffect(() => {
    if (!subjectId) return;
    try { const pending = journal.read(subjectId, channel); setPendingOpening(pending && pending.agent === agent.agentId ? pending : undefined); }
    catch { setError('原会话请求无法核实，请保留记录'); }
  }, [journal, subjectId, channel, agent.agentId]);
  useEffect(() => {
    let valid = true;
    void runtime.listPage(agent.agentId, CONVERSATION_PAGE, 0).then(rows => { if (valid) { setConversations(rows); setMore(rows.length === CONVERSATION_PAGE); } }).catch(reason => { if (valid) setError(messageOf(reason)); });
    return () => { valid = false; };
  }, [runtime, agent.agentId, reload, listReload]);
  useEffect(() => {
    let valid = true;
    void (async () => {
      try {
        const result = await work.repository.tasks(entry, channel, undefined);
        if (!valid) return;
        taskRows.current = mergeTaskRows(taskRows.current, result.items, result.next_cursor === null, openTask.current);
        setTasks([...taskRows.current.values()].sort((x, y) => y.updated_at.localeCompare(x.updated_at)));
        setTaskCursor(result.next_cursor);
      } catch { if (valid) setTasks(current => current ?? []); }
    })();
    return () => { valid = false; };
  }, [work, entry, channel, taskReload]);
  // The first task page loads immediately. A send or open within about 1 s of opening the page
  // can wait behind that read once (measured worst case: turn created after 1.63 s instead of
  // 0.75 s); every further page waits until no send, open or turn is in flight.
  const loadingTasks = useRef(false);
  const idle = !busy && !(latest && ['accepted', 'routing'].includes(latest.status)) && !optimistic;
  useEffect(() => {
    if (taskCursor && idle && !loadingTasks.current) void loadMoreTasks();
  }, [taskCursor, idle]);
  async function loadMoreTasks() {
    if (!taskCursor || runningRef.current || loadingTasks.current) return;
    loadingTasks.current = true;
    try { await loadMoreTasksPage(); } finally { loadingTasks.current = false; }
  }
  async function loadMoreTasksPage() {
    if (!taskCursor) return;
    const result = await work.repository.tasks(entry, channel, taskCursor);
    for (const item of result.items) taskRows.current.set(item.id, item);
    setTasks([...taskRows.current.values()].sort((x, y) => y.updated_at.localeCompare(x.updated_at)));
    setTaskCursor(result.next_cursor);
  }
  async function loadMore() {
    const rows = await runtime.listPage(agent.agentId, CONVERSATION_PAGE, conversations?.length ?? 0);
    setConversations(current => [...(current ?? []), ...rows]); setMore(rows.length === CONVERSATION_PAGE);
  }

  const activeTasks = (tasks ?? []).filter(ACTIVE), endedTasks = (tasks ?? []).filter(item => !ACTIVE(item));
  const loadView = useCallback(async (ids: string[]) => {
    for (let i = 0; i < ids.length; i += 4) {
      await Promise.all(ids.slice(i, i + 4).map(id => runtimeClient.interaction(id).then(view => { if (live.current) setViews(current => ({ ...current, [id]: view })); }).catch(() => undefined)));
    }
  }, []);
  const activeKey = activeTasks.map(item => item.id).join(',');
  useEffect(() => { void loadView(activeTasks.filter(item => !views[item.id]).map(item => item.id)); }, [activeKey]);
  useEffect(() => { if (showEnded) void loadView(endedTasks.slice(0, 30).filter(item => !views[item.id]).map(item => item.id)); }, [showEnded, endedTasks.length]);
  // A work item opened from a notification may not be on the first loaded page: read it directly (authorized by the platform).
  const [deepTask, setDeepTask] = useState<RuntimeTask>();
  const task = tasks?.find(item => item.id === taskParam) ?? (deepTask?.id === taskParam ? deepTask : undefined);
  useEffect(() => {
    if (!taskParam || tasks === undefined || tasks.some(item => item.id === taskParam) || deepTask?.id === taskParam) return;
    let valid = true;
    void runtimeClient.interaction(taskParam).then(view => {
      if (!valid || !live.current) return;
      taskRows.current.set(view.task.id, view.task);
      setDeepTask(view.task);
      setTasks([...taskRows.current.values()].sort((x, y) => y.updated_at.localeCompare(x.updated_at)));
      setViews(current => ({ ...current, [view.task.id]: view }));
    }).catch(() => undefined);
    return () => { valid = false; };
  }, [taskParam, tasks === undefined]);
  useEffect(() => { if (task && !views[task.id]) void loadView([task.id]); }, [task?.id]);

  // After work changes: reread the list and the open task, and once more shortly after,
  // because the engine creates the next task of the flow a moment later.
  const reloadWork = useRef<() => void>(() => undefined);
  reloadWork.current = () => {
    setTaskReload(value => value + 1);
    if (!taskParam) return;
    void runtimeClient.interaction(taskParam).then(view => {
      if (!live.current) return;
      taskRows.current.set(view.task.id, view.task);
      setDeepTask(current => current?.id === view.task.id ? view.task : current);
      setTasks([...taskRows.current.values()].sort((x, y) => y.updated_at.localeCompare(x.updated_at)));
      setViews(current => ({ ...current, [view.task.id]: view }));
    }).catch(() => undefined);
  };
  const followUp = useMemo(() => createFollowUp(() => reloadWork.current(), 2500), []);
  useEffect(() => () => followUp.cancel(), [followUp]);
  const workChanged = useCallback(() => { reloadWork.current(); followUp.schedule(); }, [followUp]);

  const listed = !!conversationParam && !!conversations?.some(item => item.id === conversationParam);
  useEffect(() => {
    if (!conversationParam || listed || conversations === undefined || conversationParam in owned) return;
    let valid = true;
    void runtime.get(conversationParam).then(row => { if (valid) setOwned(current => ({ ...current, [conversationParam]: row.agentId === agent.agentId && row.channel === channel })); })
      .catch(() => { if (valid) setOwned(current => ({ ...current, [conversationParam]: false })); });
    return () => { valid = false; };
  }, [conversationParam, listed, conversations, owned, runtime, agent.agentId, channel]);
  const foreign = !!conversationParam && !listed && conversations !== undefined && owned[conversationParam] === false;
  const conversationId = conversationParam && !foreign ? conversationParam : '';
  const running = !!latest && ['accepted', 'routing'].includes(latest.status);
  runningRef.current = running;

  async function createConversation(title: string) {
    if (pendingOpening) throw new Error('有一个会话结果待核实，请先点击“核实原会话”');
    const pending: PendingOpening = { owner: subjectId, agent: agent.agentId, channel, key: keyFor('open') };
    try { journal.begin(pending); }
    catch (reason) { throw reason instanceof DataError && reason.code === 'conflict' ? new Error(OTHER_PAGE_OPENING_TEXT) : reason; }
    try {
      const created = await runtime.openReleased({ agentId: agent.agentId, configurationId: agent.configurationId, channel, title: title.trim().slice(0, 200) || '新对话', idempotencyKey: pending.key });
      journal.verify(pending, created); journal.clear(pending);
      if (created.agentId !== agent.agentId) throw new Error(FOREIGN_CONVERSATION_TEXT);
      return created;
    } catch (reason) {
      if (agentWriteUncertain(reason)) setPendingOpening(pending);
      else { try { journal.clear(pending); } catch { /* the record stays and blocks a second open */ } }
      throw reason;
    }
  }
  async function recoverOpening() {
    if (!pendingOpening || busy) return;
    setBusy(true); setError('');
    try {
      const created = await runtime.recoverOpening(pendingOpening.key);
      journal.verify(pendingOpening, created); journal.clear(pendingOpening); setPendingOpening(undefined);
      navigate(agentPageHref(agent.agentId, channel, { conversation: created.id }));
    } catch (reason) { setError(reason instanceof HttpResponseError && reason.status === 404 ? '暂未找到原会话，保留待核实状态。' : messageOf(reason)); }
    finally { if (live.current) setBusy(false); }
  }
  async function sendTo(id: string, message: string, key = keyFor('message')) {
    const current = await runtime.get(id);
    return runtime.send(id, { expectedRevision: current.revision, idempotencyKey: key, text: message });
  }
  function startPreview(id: string, turnId: string) {
    previewAbort.current?.abort();
    const abort = new AbortController();
    previewAbort.current = abort;
    setPreview({ text: '', thinking: false, ended: false });
    setFinalView(undefined);
    let ended = false;
    void readTurnStream(ticketIssuer((path, method, body) => platform.http.request(path, method, body), id, turnId), event => {
      if (abort.signal.aborted) return;
      setPreview(current => applyEvent(current, event));
      setStreamLive(true);
      if (event.k === 'turn_end') {
        ended = true; setLatest(undefined); setStreamLive(false);
        // The preview stays mounted until the final view is ready, then both change in one render.
        const settle = new Promise(resolve => setTimeout(resolve, previewTextRef.current ? REVEAL_FLUSH_MS : 0));
        void Promise.all([runtime.sessionView(id, turnId), settle])
          .then(([view]) => { if (!abort.signal.aborted) { setFinalView({ turnId, view }); setPreview({ text: '', thinking: false, ended: false }); setActiveTurn(undefined); } })
          .catch(() => { setPreview({ text: '', thinking: false, ended: false }); setActiveTurn(undefined); setReload(value => value + 1); });
        window.setTimeout(() => setListReload(value => value + 1), 2000);
      }
    }, abort.signal).then(() => { setStreamLive(false); if (!ended && !abort.signal.aborted) { setPreview({ text: '', thinking: false, ended: false }); setActiveTurn(undefined); } });
  }
  useEffect(() => () => previewAbort.current?.abort(), []);
  async function ensureConversation() {
    if (conversationId) return conversationId;
    const created = await createConversation('新对话');
    navigate(agentPageHref(agent.agentId, channel, { conversation: created.id }));
    return created.id;
  }
  const send = () => sendMessage(text.trim(), keyFor('message'), true);
  const continueIdle = !busy && !running && !activeTurn;
  const flush = () => { const next = queued.current.take(); if (next) void sendMessage(next.text, next.key, false); };
  useEffect(() => { if (continueIdle) flush(); }, [continueIdle]);
  async function sendMessage(message: string, key: string, fromComposer: boolean) {
    if (!message || busy || running) return;
    optimisticTurn.current = undefined;
    pinnedRef.current = true; setPinned(true);
    const draft = text, sentChips = fromComposer ? chipsToSend(chipState.chips) : [];
    setBusy(true); setError(''); setOptimistic(message); setText(''); if (!fromComposer) setText(draft); setOptimisticFiles(sentChips.map(chip => chip.name));
    try {
      let id = conversationId;
      if (!id) id = (await createConversation(message)).id;
      const turn = await sendTo(id, message, key);
      optimisticTurn.current = turn.id;
      if (!live.current) return;
      chipState.setChips(current => withoutChips(current, sentChips));
      setActiveTurn(turn.id);
      startPreview(id, turn.id);
      setReload(value => value + 1);
      if (!conversationId) navigate(agentPageHref(agent.agentId, channel, { conversation: id }));
      else setLatest(undefined);
    } catch (reason) {
      if (live.current) { optimisticTurn.current = undefined; setOptimistic(undefined); setText(message); if (!fromComposer) setText(draft); setOptimisticFiles([]); setError(conversationId ? sendError(reason) : messageOf(reason)); }
    } finally { if (live.current) setBusy(false); }
  }
  async function handleInChat(item: RuntimeTask) {
    if (busy) return;
    const view = views[item.id];
    setBusy(true); setError('');
    try {
      const label = view?.node_name ?? '待办';
      const created = await createConversation('办理：' + label);
      await sendTo(created.id, taskHandlingMessage(label, taskReference(view, item)));
      if (live.current) navigate(agentPageHref(agent.agentId, channel, { conversation: created.id }));
    } catch (reason) { if (live.current) setError(messageOf(reason)); }
    finally { if (live.current) setBusy(false); }
  }
  useEffect(() => {
    if (!deleting) return;
    const timer = window.setTimeout(() => document.getElementById('published-delete-cancel')?.focus(), 60);
    return () => window.clearTimeout(timer);
  }, [deleting]);
  async function confirmDelete() {
    if (!deleting || deleteBusy) return;
    setDeleteBusy(true); setDeleteError('');
    try {
      const current = await runtime.get(deleting.id);
      await runtime.archive(deleting.id, current.revision);
      const removed = deleting.id;
      setConversations(list => list?.filter(item => item.id !== removed));
      setDeleting(undefined);
      if (removed === conversationId) navigate(agentPageHref(agent.agentId, channel));
    } catch (reason) { setDeleteError(reason instanceof HttpResponseError && reason.status === 409 ? '对话已被更新，请关闭后重试' : messageOf(reason)); }
    finally { setDeleteBusy(false); }
  }
  async function cancel() {
    if (!latest || !conversationId) return;
    try { await runtime.cancelTurn(conversationId, latest.id, latest.revision); setReload(value => value + 1); setLatest(undefined); } catch (reason) { setError(messageOf(reason)); }
  }

  const taskItem = (item: RuntimeTask) => {
    const view = views[item.id];
    return <Link key={item.id} className={'published-item' + (item.id === taskParam ? ' active' : '') + (ACTIVE(item) ? '' : ' muted')} href={agentPageHref(agent.agentId, channel, { task: item.id })}>
      <span>{view?.node_name ?? '待办'}{ACTIVE(item) && (view?.returned || item.summary?.returned) && <> <Badge tone="amber">被退回</Badge></>}</span><small title={taskLine(item, view)}>{taskLine(item, view)}</small></Link>;
  };
  const side = <>
    <div className="published-side-head"><strong>{agent.name}</strong></div>
    <Button className="published-new" onClick={() => navigate(agentPageHref(agent.agentId, channel))}>＋ 新对话</Button>
    <nav className="published-section published-section-conversations" aria-label="对话">
      <SectionHeader id="published-conversations" label="对话" count={conversations === undefined ? undefined : conversations.length + (more ? '+' : '')} open={sidebar.conversations} onToggle={() => toggleSection('conversations')} />
      {sidebar.conversations && <div id="published-conversations" className="published-list-scroll">
        {conversations === undefined ? <Skeleton /> : conversations.length === 0 ? <p className="muted">还没有对话</p> : conversations.map(item => {
          const blocked = item.id === conversationId && running;
          return <div key={item.id} className="published-item-row">
            <Link className={'published-item' + (item.id === conversationId ? ' active' : '')} href={agentPageHref(agent.agentId, channel, { conversation: item.id })}><span>{conversationTitle(item.title, agent.name)}</span><small>{shortTime(item.createdAt)}</small></Link>
            <button type="button" className="published-item-delete" aria-label={'删除对话：' + conversationTitle(item.title, agent.name)} disabled={blocked} title={blocked ? '回复进行中，暂不能删除' : '删除对话'} onClick={() => { setDeleteError(''); setDeleting(item); }}>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M3 6h18M8 6V4h8v2m-9 0 1 14h8l1-14M10 11v6M14 11v6" /></svg>
            </button>
          </div>;
        })}
        {more && <Button variant="ghost" onClick={() => void loadMore()}>加载更多</Button>}
      </div>}
    </nav>
    <nav className="published-section" aria-label="我的待办">
      <SectionHeader id="published-todos" label="我的待办" count={tasks ? activeTasks.length : undefined} open={sidebar.todos} onToggle={() => toggleSection('todos')} />
      {sidebar.todos && <div id="published-todos">
        {tasks === undefined ? <Skeleton /> : activeTasks.length === 0 ? <p className="muted">暂无需要你处理的待办</p> : activeTasks.map(taskItem)}
        {endedTasks.length > 0 && <Button variant="ghost" onClick={() => setShowEnded(value => !value)}>{showEnded ? '收起' : '已结束（' + endedTasks.length + '）'}</Button>}
        {showEnded && endedTasks.slice(0, 30).map(taskItem)}
        {taskCursor && <Button variant="ghost" onClick={() => void loadMoreTasks()}>加载更多待办</Button>}
      </div>}
    </nav>
    <SideFoot userName={userName} />
  </>;

  previewTextRef.current = preview.text;
  const toBottom = useCallback((smooth = false) => {
    const element = scrollRef.current;
    if (!element) return;
    pinnedRef.current = true; setPinned(true);
    element.scrollTo({ top: element.scrollHeight, behavior: smooth && !prefersReducedMotion() ? 'smooth' : 'auto' });
  }, []);
  const chipState = useComposerChips();
  const previousConversation = useRef(conversationId);
  useEffect(() => {
    if (previousConversation.current && previousConversation.current !== conversationId) chipState.setChips([]);
    previousConversation.current = conversationId;
  }, [conversationId]);
  const hero = !task && !conversationId && !optimistic;
  useEffect(() => {
    const element = scrollRef.current, content = contentRef.current;
    if (!element || !content || typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(() => { if (pinnedRef.current) element.scrollTop = element.scrollHeight; });
    observer.observe(content);
    return () => observer.disconnect();
  }, [hero, task, conversationId]);
  const onScroll = () => {
    const element = scrollRef.current;
    if (!element) return;
    const near = element.scrollHeight - element.scrollTop - element.clientHeight <= NEAR_BOTTOM_PX;
    if (near !== pinnedRef.current) { pinnedRef.current = near; setPinned(near); }
  };
  const composer = <PublishedComposer chipState={chipState} text={text} onText={setText} onSend={() => void send()} running={running} onStop={() => void cancel()} disabled={busy || foreign} canSend={!!text.trim() && !busy && !running && !foreign}
    conversationId={conversationId} subjectId={subjectId} ensureConversation={ensureConversation} hero={hero} error={error} />;
  const notices = <>
    {foreign && <Alert tone="amber">{FOREIGN_CONVERSATION_TEXT}</Alert>}
    {pendingOpening && <Alert tone="amber">会话结果待核实。<Button variant="secondary" disabled={busy} onClick={() => void recoverOpening()}>核实原会话</Button></Alert>}
  </>;
  return <Frame mobile={mobile} title={agent.name} side={side}>
    <Modal open={!!deleting} title="删除对话" onClose={() => setDeleting(undefined)} dismissible={!deleteBusy}
      footer={<><Button id="published-delete-cancel" variant="secondary" autoFocus disabled={deleteBusy} onClick={() => setDeleting(undefined)}>取消</Button><Button variant="danger" busy={deleteBusy} onClick={() => void confirmDelete()}>删除</Button></>}>
      <p>「{deleting ? conversationTitle(deleting.title, agent.name) : ''}」将从对话列表中移除。已提交的业务申请和办理记录不受影响。</p>
      {deleteError && <Alert tone="red">{deleteError}</Alert>}
    </Modal>
    {hero ? <div className="published-hero"><div className="published-column-narrow">{notices}<div className="published-empty"><h1>{agent.name}</h1><p>{agent.description || '输入消息开始新的对话。'}</p></div></div>{composer}</div>
      : <><div className="published-scroller" ref={scrollRef} onScroll={onScroll}><div className="published-column published-column-flow"><div className="published-scroll-content" ref={contentRef}>
        {notices}
        {task ? <TaskDetail task={task} view={views[task.id]} busy={busy} onHandle={() => void handleInChat(task)} onChanged={workChanged} />
          : <Transcript runtime={runtime} conversationId={conversationId} subjectId={subjectId} reload={reload} optimistic={optimistic} optimisticFiles={optimisticFiles} preview={preview} finalView={finalView} streaming={streamLive} activeTurnId={activeTurn} onTurns={setTurns} onLatest={setLatest} onCancel={() => void cancel()} onExecuted={workChanged} onContinue={(key, message) => { queued.current.offer(key, message); if (continueIdle) flush(); }}
              onLoaded={list => { const sent = optimisticTurn.current; if (sent && list.some(message => message.turnId === sent)) { optimisticTurn.current = undefined; setOptimistic(undefined); setOptimisticFiles([]); } }} />
        }
      </div>{!pinned && !task && <button type="button" className="published-to-bottom" onClick={() => toBottom(true)}>↓ 回到底部</button>}</div></div>{!task && composer}{!task && navigatorShown && <TurnNavigator turns={turns} scrollRef={scrollRef} />}</>}
  </Frame>;
}

function TaskDetail({ task, view, busy, onHandle, onChanged }: { task: RuntimeTask; view: TaskInteraction | undefined; busy: boolean; onHandle: () => void; onChanged: () => void }) {
  const [timeline, setTimeline] = useState(false);
  const active = ACTIVE(task);
  return <section className="published-task">
    <header className="published-task-head"><h1>{view?.node_name ?? '待办'}</h1><Badge tone={active ? 'amber' : 'muted'}>{taskStateLabel(task.state, view?.returned ?? task.summary?.returned)}</Badge>
      {active && <Button disabled={busy} onClick={onHandle}>在对话中办理</Button>}</header>
    <div className="published-task-card">
      {view && <dl className="record-details"><div><dt>业务事项</dt><dd>{taskReference(view, task)}</dd></div>{view.summary.applicant_name && <div><dt>申请人</dt><dd>{view.summary.applicant_name}</dd></div>}{view.summary.created_at && <div><dt>发起时间</dt><dd>{shortTime(view.summary.created_at)}</dd></div>}{!!view.summary.summary_items?.length && <div><dt>摘要</dt><dd>{view.summary.summary_items.map(entry => entry.label + '：' + entry.value).join('；')}</dd></div>}<div><dt>业务状态</dt><dd>{view.summary.business_status_label}</dd></div><div><dt>更新时间</dt><dd>{shortTime(task.updated_at)}</dd></div></dl>}
      <RuntimeInteraction taskId={task.id} onChanged={onChanged} />
      <div className="published-task-attachments"><h3>附件</h3><InstanceAttachments instance={task.instance_id} /></div>
    </div>
    <details onToggle={event => setTimeline((event.target as HTMLDetailsElement).open)}><summary>查看办理记录</summary>{timeline && <InstanceTimeline id={task.instance_id} />}</details>
  </section>;
}

interface TurnView { message: RetainedMessage; session?: SessionTurnView; reply?: string }

function StreamingText({ text, ended }: { text: string; ended: boolean }) {
  const shown = useRevealedText(text, ended, prefersReducedMotion());
  const { stable, tail } = splitPartial(shown);
  return <div className="published-agent-message">
    <Markdown text={stable} />
    {tail && <span className="stream-tail">{tail}</span>}
    {!ended && <span className="stream-caret" aria-hidden="true" />}
  </div>;
}

/** Sent files are buttons that open them; optimistic chips (no stored row yet) stay plain. */
export function FileChips({ names, onOpen }: { names: string[]; onOpen?: (index: number) => void }) {
  if (names.length === 0) return null;
  return <ul className="published-turn-files" aria-label="本条消息的附件">{names.map((name, index) => <li key={index} className="published-turn-file" title={name}>{onOpen ? <button type="button" aria-label={'预览 ' + name} onClick={() => onOpen(index)}>{name}</button> : name}</li>)}</ul>;
}

/** Downloads a stored attachment only when it is asked for. */
export async function openStoredAttachment(client: Pick<AttachmentClient, 'download'>, row: Attachment): Promise<{ blob: Blob; name: string }> {
  return { blob: await client.download(row), name: attachmentName(row) };
}

function Transcript({ runtime, conversationId, subjectId, reload, optimistic, optimisticFiles, preview, finalView, streaming, activeTurnId, onTurns, onLatest, onCancel, onContinue, onLoaded, onExecuted }: { onExecuted: () => void; onContinue: (key: string, text: string) => void; onTurns: (turns: NavigatorTurn[]) => void; activeTurnId?: string; finalView?: { turnId: string; view: SessionTurnView }; streaming: boolean; preview?: { text: string; thinking: boolean; ended?: boolean }; runtime: ConversationRuntimeClient; conversationId: string; subjectId: string; reload: number; optimisticFiles: string[]; optimistic?: string; onLatest: (value: Latest | undefined) => void; onCancel: () => void; onLoaded: (list: RetainedMessage[]) => void }) {
  const [messages, setMessages] = useState<RetainedMessage[]>();
  const [views, setViews] = useState<Record<string, TurnView>>({});
  const [count, setCount] = useState(PAGE_TURNS), [error, setError] = useState('');
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const loadedFor = useRef('');
  useEffect(() => {
    if (!subjectId || !conversationId) return;
    let valid = true;
    // Only a switch to a different existing conversation clears; a reload or the first id of a new conversation merges in place.
    if (loadedFor.current && loadedFor.current !== conversationId) { setMessages(undefined); setViews({}); }
    loadedFor.current = conversationId;
    void runtime.messages(conversationId, subjectId).then(list => { if (valid) { setMessages(list); onLoaded(list); } }).catch(reason => { if (valid) setError(messageOf(reason)); });
    return () => { valid = false; };
  }, [runtime, conversationId, subjectId, reload]);
  useEffect(() => {
    if (!subjectId || !conversationId || !messages) { setAttachments([]); return; }
    let valid = true;
    void new AttachmentClient(platform.http, conversationId, subjectId, window.sessionStorage, accessToken).page()
      .then(rows => { if (valid) setAttachments(rows); }).catch(() => { if (valid) setAttachments([]); });
    return () => { valid = false; };
  }, [conversationId, subjectId, messages]);
  const filesByTurn = useMemo(() => attachmentRowsByTurn(messages ?? [], attachments), [messages, attachments]);
  const [opened, setOpened] = useState<{ blob: Blob; name: string }>();
  const [fileError, setFileError] = useState('');
  useEffect(() => { setOpened(undefined); setFileError(''); }, [conversationId]);
  async function openFile(row: Attachment) {
    setFileError('');
    try {
      const client = new AttachmentClient(platform.http, conversationId, subjectId, window.sessionStorage, accessToken);
      setOpened(await openStoredAttachment(client, row));
    } catch (reason) { setFileError(userError(messageOf(reason))); }
  }
  const shown = messages?.slice(-count) ?? [];
  const lastId = messages?.at(-1)?.turnId;
  useEffect(() => { onTurns((messages ?? []).map(item => ({ id: item.turnId, text: item.text }))); }, [messages]);
  const load = useCallback(async (message: RetainedMessage) => {
    const session = await runtime.sessionView(conversationId, message.turnId).catch(() => undefined);
    let reply: string | undefined;
    if (session && !session.isSession) {
      try { reply = (await runtime.interactionView(conversationId, message.turnId)).response.text; } catch { reply = undefined; }
    }
    return { message, session: session?.isSession ? session : undefined, reply } as TurnView;
  }, [runtime, conversationId]);
  useEffect(() => {
    let valid = true;
    for (const message of shown) {
      if (message.turnId === lastId || views[message.turnId]) continue;
      void load(message).then(view => { if (valid) setViews(current => ({ ...current, [message.turnId]: view })); });
    }
    return () => { valid = false; };
  }, [shown.map(item => item.turnId).join(','), load]);
  useEffect(() => {
    if (!lastId || !messages) return;
    let valid = true, timer: number | undefined;
    if (finalView?.turnId === lastId) { setViews(current => ({ ...current, [lastId]: { message: messages.at(-1) as RetainedMessage, session: finalView.view.isSession ? finalView.view : undefined } })); return; }
    const tick = async () => {
      try {
        const status = await runtime.turnStatus(conversationId, lastId);
        const view = await load(messages.at(-1) as RetainedMessage);
        if (!valid) return;
        onLatest({ id: lastId, revision: status.turnRevision, status: status.status });
        setViews(current => ({ ...current, [lastId]: view }));
        if (status.status === 'accepted' || status.status === 'routing') timer = window.setTimeout(() => void tick(), streaming ? 5000 : 1000);
      } catch (reason) { if (valid) setError(messageOf(reason)); }
    };
    void tick();
    return () => { valid = false; window.clearTimeout(timer); onLatest(undefined); };
  }, [runtime, conversationId, lastId, messages, load, onLatest, finalView, streaming]);
  if (error) return <Alert tone="red">{error}</Alert>;
  const previewBlock = preview?.text ? <StreamingText text={preview.text} ended={!!preview.ended} /> : null;
  const optimisticArticle = optimistic ? <article key="optimistic" className="published-turn"><div className="published-user-message">{optimistic}</div><FileChips names={optimisticFiles} />{previewBlock ?? <ThinkingDots />}</article> : null;
  if (!messages) return conversationId && !optimistic ? <Skeleton /> : <div className="published-transcript">{optimisticArticle}</div>;
  return <div className="published-transcript">
    {messages.length > shown.length && <Button variant="ghost" onClick={() => setCount(value => value + PAGE_TURNS)}>加载更早的消息</Button>}
    {shown.map(message => {
      const view = finalView?.turnId === message.turnId ? { message, session: finalView.view.isSession ? finalView.view : undefined } as TurnView : views[message.turnId];
      const isLast = message.turnId === lastId;
      return <article key={message.id} className="published-turn" data-turn-id={message.turnId}>
        <div className="published-user-message">{message.text}</div>
        <FileChips names={(filesByTurn[message.turnId] ?? []).map(attachmentName)} onOpen={index => void openFile(filesByTurn[message.turnId][index])} />
        {view?.session ? <SessionTurnCards plain view={view.session} runtime={runtime} busy={false} canCancel={isLast} onCancel={onCancel} onConfirmed={() => undefined} onExecuted={onExecuted} onContinue={onContinue} />
          : view?.reply ? <div className="published-agent-message"><Markdown text={view.reply} /></div> : view || isLast ? null : <Skeleton />}
        {isLast && !optimistic && previewBlock}
        {!optimistic && !previewBlock && message.turnId === activeTurnId && !view?.reply && !view?.session?.items.some(item => item.kind === 'text') && <ThinkingDots />}
      </article>;
    })}
    {optimisticArticle}
    {fileError && <Alert tone="red">附件打开失败：{fileError}</Alert>}
    <AttachmentPreview blob={opened?.blob ?? null} fallbackName={opened?.name ?? ''} onClose={() => setOpened(undefined)} />
  </div>;
}

/** `/conversation/:agentId?conversation=` keeps working and lands on the agent page. */
export function LegacyConversationRedirect({ agentId, search }: { agentId: string; search: string }) {
  const conversation = new URLSearchParams(search).get('conversation');
  useEffect(() => { navigate(agentPageHref(agentId, 'web', conversation ? { conversation } : {}), true); }, [agentId, conversation]);
  return <Skeleton />;
}
