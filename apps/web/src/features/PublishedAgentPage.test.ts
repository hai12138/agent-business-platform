import { describe, expect, it } from 'vitest';
import appShell from '../ui/AppShell.tsx?raw';
import gate from '../ui/VerifiedIdentityGate.tsx?raw';
import app from '../App.tsx?raw';
import menu from './MyAgentsMenu.tsx?raw';
import page from './PublishedAgentPage.tsx?raw';
import { myAgentItems, MY_AGENTS_EMPTY } from './MyAgentsMenu';
import { mergeTaskRows, taskLine } from './PublishedAgentPage';

describe('published agent page and platform entry', () => {
  it('labels sign-out 注销 and drops the portal and global work menu items', () => {
    expect(appShell).toContain("label: '注销'");
    expect(appShell).not.toContain('退出平台会话');
    expect(appShell).not.toContain("label: '智能体门户'");
    expect(appShell).not.toContain("label: '全局我的工作'");
    expect(gate).toContain('注销');
    expect(gate).not.toContain('退出平台会话');
  });
  it('shows 我的智能体 in the top bar and opens each agent page in a new tab, with the empty text', () => {
    expect(appShell).toContain('<MyAgentsMenu/>');
    const opened: string[] = [];
    const items = myAgentItems([{ agentId: 'a1', name: '甲', environment: 'TEST' } as never, { agentId: 'a2', name: '乙', environment: 'TEST' } as never], url => opened.push(url));
    expect(items.map(item => item.label)).toEqual(['甲', '乙']);
    items[0].action();
    expect(opened).toEqual(['/portal?agent=a1']);
    expect(myAgentItems([], () => undefined)[0]).toMatchObject({ label: MY_AGENTS_EMPTY, disabled: true });
    expect(menu).toContain("'_blank'");
  });
  it('routes /portal, /h5 and the legacy conversation URL to the one page', () => {
    expect(app).toContain('<PublishedAgentPage/>');
    expect(app).toContain('<PublishedAgentPage mobile/>');
    expect(app).toContain('LegacyConversationRedirect');
  });
  it('isolates agents: foreign conversations are refused and the list is the page agent only', () => {
    expect(page).toContain('runtime.listPage(agent.agentId, CONVERSATION_PAGE, 0)');
    expect(page).toContain("export const FOREIGN_CONVERSATION_TEXT = '该会话不属于当前智能体'");
    expect(page).toContain('row.agentId === agent.agentId && row.channel === channel');
    expect(page).toContain('owned[conversationParam] === false');
  });
  it('auto-enters a single agent, creates conversations through the released route and explains old versions', () => {
    expect(page).toContain("destination?.kind === 'agent'");
    expect(page).toContain('runtime.openReleased(');
    expect(page).toContain("export const OLD_CONVERSATION_TEXT = '该对话属于旧版本，请新建对话'");
  });
  it('handles a todo in the chat with a message that carries labels only', () => {
    expect(page).toContain('在对话中办理');
    expect(page).toContain("taskHandlingMessage(label, taskReference(view, item))");
    expect(page).toContain('查看办理记录');
    expect(page).not.toContain('RealWorkItems');
    expect(page).not.toContain('node_id');
  });
  it('loads the latest 20 turns with a control for older ones and never waits for retained operations', () => {
    expect(page).toContain('const PAGE_TURNS = 20');
    expect(page).toContain('加载更早的消息');
    expect(page).not.toContain('runtime.operations');
  });

  it('reads a deep-linked work item that is not on the first loaded page, directly through its authorized interaction', () => {
    expect(page).toContain('const [deepTask, setDeepTask] = useState<RuntimeTask>();');
    expect(page).toContain('tasks.some(item => item.id === taskParam) || deepTask?.id === taskParam');
    expect(page).toContain('void runtimeClient.interaction(taskParam).then(view => {');
    expect(page).toContain('taskRows.current.set(view.task.id, view.task);');
    expect(page).toContain('setViews(current => ({ ...current, [view.task.id]: view }));');
    expect(page).toContain('?? (deepTask?.id === taskParam ? deepTask : undefined)');
    expect(page).toContain('}).catch(() => undefined);'); // a failed read keeps the current behaviour
  });
});

describe('what an approver sees of a work item (CR-APPROVER-VISIBILITY)', () => {
  const task = (state: string, summary?: unknown) => ({ id: 't', instance_id: 'i', state, updated_at: '2026-12-22T08:00:00Z', ...(summary ? { summary } : {}) }) as never;
  const view = (extra: object = {}) => ({ summary: { business_name: '采购', ...extra } }) as never;
  it('shows the applicant and the first summary values for an open task, else the business and time', () => {
    expect(taskLine(task('assigned', { applicant_name: '张三', items: [{ label: '事项', value: '采购笔记本' }, { label: '金额', value: '12000' }] }), undefined)).toBe('申请人 张三 · 采购笔记本 · 12000');
    expect(taskLine(task('assigned'), view({ applicant_name: '李四', summary_items: [{ label: '事项', value: '办公桌' }] }))).toBe('申请人 李四 · 办公桌');
    expect(taskLine(task('assigned', { items: [] }), view())).toMatch(/^采购 /);
    expect(taskLine(task('completed', { applicant_name: '张三', items: [{ label: '事项', value: 'x' }] }), view())).toMatch(/^采购 /);
  });
  it('lays the detail out as applicant, start time, summary, the fields, the attachments and the record', () => {
    expect(page).toContain("<dt>申请人</dt><dd>{view.summary.applicant_name}</dd>");
    expect(page).toContain("<dt>发起时间</dt><dd>{shortTime(view.summary.created_at)}</dd>");
    expect(page).toContain("<dt>摘要</dt>");
    expect(page).toContain('<RuntimeInteraction taskId={task.id} onChanged={onChanged} />');
    expect(page).toContain('<InstanceAttachments instance={task.instance_id} />');
    expect(page).toContain('查看办理记录');
    expect(page).not.toContain('该待办已结束，不能再办理。');
  });
});

describe('a task that was sent back (CR-RETURN-REASON)', () => {
  it('says so in the task header and tags the open item in the sidebar, without a second alert', () => {
    expect(page).toContain('{taskStateLabel(task.state, view?.returned ?? task.summary?.returned)}');
    expect(page).toContain('{ACTIVE(item) && (view?.returned || item.summary?.returned) && <> <Badge tone="amber">被退回</Badge></>}');
    expect(page).not.toContain('ReturnedAlert'); // the one alert is the interaction card's
  });
});

describe('the page follows work that changed (CR-AUTO-RECEIPT)', () => {
  it('rereads at once and once more, from the task view and from the chat confirmation card', () => {
    expect(page).toContain('onChanged={workChanged}');
    expect(page).toContain('onExecuted={workChanged}');
    expect(page).toContain('onExecuted={onExecuted}');
    expect(page).toContain('const followUp = useMemo(() => createFollowUp(() => reloadWork.current(), 2500), []);');
    expect(page).toContain('useEffect(() => () => followUp.cancel(), [followUp]);');
  });
  it('never blanks the list or the open task while rereading', () => {
    expect(page).toContain('setTasks(current => current ?? [])');
    const row = (id: string, revision = 1) => ({ id, revision }) as never;
    const rows = new Map([['a', row('a')], ['b', row('b')], ['open', row('open')]]);
    // more pages to come: nothing on screen disappears
    expect([...mergeTaskRows(rows, [row('a', 2), row('c')], false, 'open').keys()]).toEqual(['a', 'b', 'open', 'c']);
    // the whole list: what is gone is dropped, the task on screen stays
    const complete = mergeTaskRows(rows, [row('a', 2)], true, 'open');
    expect([...complete.keys()].sort()).toEqual(['a', 'open']);
    expect(complete.get('a')).toEqual({ id: 'a', revision: 2 });
    expect(page).toContain('void runtimeClient.interaction(taskParam).then(view => {');
  });
});
