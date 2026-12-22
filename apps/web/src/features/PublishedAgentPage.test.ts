import { describe, expect, it } from 'vitest';
import appShell from '../ui/AppShell.tsx?raw';
import gate from '../ui/VerifiedIdentityGate.tsx?raw';
import app from '../App.tsx?raw';
import menu from './MyAgentsMenu.tsx?raw';
import page from './PublishedAgentPage.tsx?raw';
import { myAgentItems, MY_AGENTS_EMPTY } from './MyAgentsMenu';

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
