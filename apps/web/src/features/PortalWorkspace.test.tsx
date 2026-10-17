import { Children, isValidElement, type ReactElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { beforeEach, expect, it, vi } from 'vitest';
import type { Module, RecordModel } from '../data/contracts';
import type { userWorkspace } from '../data/user-workspace';
import { ErrorState, Status, Table } from '../ui/components';
import { Link } from '../ui/router';
import { PortalWorkspace } from './PortalWorkspace';

type Workspace = Awaited<ReturnType<typeof userWorkspace>>;
const h = vi.hoisted(() => ({
  capture: false, selected: '', data: undefined as Workspace | undefined,
  loading: false, error: '', reload: vi.fn(),
  conversationHref: vi.fn((agentId: string, mobile: boolean, conversation?: string) =>
    (mobile ? '/h5' : '/conversation/' + agentId) + (conversation ? '?conversation=' + encodeURIComponent(conversation) : '')),
}));
vi.mock('react', async original => {
  const actual = await original<typeof import('react')>();
  return { ...actual, useState: (initial: unknown) => h.capture
    ? [h.selected, (next: string) => { h.selected = next; }]
    : actual.useState(initial) };
});
vi.mock('./EndUser', () => ({
  EndUserShell: ({ children }: { children: ReactNode }) => <section>{children}</section>,
  useUserWorkspace: () => ({ data: h.data, loading: h.loading, error: h.error, reload: h.reload }),
  conversationHref: h.conversationHref,
}));

function record(module: Module, id: string, name: string, status: string, fields: RecordModel['fields'] = {}): RecordModel {
  return { module, id, name, status, fields, description: 'Capability TEST 自定义说明（虚构）',
    revision: 3, updatedAt: '2026-10-18T01:02:03Z', source: 'mock', links: [] };
}
function fixture(): Workspace {
  return {
    actor: record('users', 'actor-fictional', 'Agent Human 人员名（虚构）', 'enabled', { principal_kind: 'human' }),
    agents: [record('agents', 'agent-first', 'Agent Business TEST 名称（虚构）', 'Published', { version: 'v1-TEST' }),
      record('agents', 'agent-second', '第二智能体（虚构）', 'Published', { version: 'v2-PROD' })],
    instances: [record('instances', 'instance-pending', '申请 Agent 原文（虚构）', '等待审批', { agent: 'agent-first', applicant: 'actor-fictional', reference: 'CASE-TEST-001' }),
      record('instances', 'instance-completed', '已完成申请（虚构）', '已完成', { agent: 'agent-first', applicant: 'actor-fictional' }),
      record('instances', 'instance-attention', '待补充申请（虚构）', '待补录', { agent: 'agent-second', applicant: 'actor-fictional' }),
      record('instances', 'instance-other', '他人申请（虚构）', '等待审批', { agent: 'agent-second', applicant: 'other-fictional' })],
    tasks: [record('work', 'task-pending', '待办（虚构）', '待处理', { instance: 'instance-pending', assignee: 'actor-fictional' }),
      record('work', 'task-other', '他人待办（虚构）', '待处理', { instance: 'instance-other', assignee: 'other-fictional' }),
      record('work', 'task-attention', '补录（虚构）', '待补录', { instance: 'instance-attention', assignee: 'other-fictional' }),
      record('work', 'task-other-attention', '他人补录（虚构）', '待补录', { instance: 'instance-other', assignee: 'actor-fictional' })],
    messages: [record('messages', 'message-first', '会话消息（虚构）', 'completed', { agent: 'agent-first', actor: 'actor-fictional', conversation: 'conversation/TEST?one' }),
      record('messages', 'legacy-second', '历史消息（虚构）', 'completed', { agent: 'agent-second', actor: 'actor-fictional' })],
    roles: [], audit: [], traces: [], interactions: [],
  };
}
function elements(node: ReactNode): ReactElement<Record<string, unknown>>[] {
  return Children.toArray(node).flatMap(child => isValidElement<Record<string, unknown>>(child)
    ? [child, ...elements(child.props.children as ReactNode)] : []);
}
function find<T>(node: ReactNode, type: unknown): ReactElement<T> {
  const element = elements(node).find(child => child.type === type);
  if (!element) throw new Error('Expected actual portal component was not rendered');
  return element as ReactElement<T>;
}
type PortalTable = { rows: RecordModel[]; columns: { key: string; title: string; render: (row: RecordModel) => ReactNode }[] };
function view() { h.capture = true; try { return PortalWorkspace(); } finally { h.capture = false; } }
function table(node: ReactNode) { return find<PortalTable>(node, Table).props; }
function choose(node: ReactNode, row: RecordModel) {
  const cell = table(node).columns.find(column => column.key === 'name')!.render(row);
  find<{ onClick: () => void }>(cell, 'button').props.onClick();
}
beforeEach(() => {
  h.capture = false; h.selected = ''; h.data = fixture(); h.loading = false; h.error = '';
  h.reload.mockReset(); h.conversationHref.mockClear();
});

it('renders Chinese portal labels and authorization explanations while preserving custom content', () => {
  const before = structuredClone(h.data), tree = view(), html = renderToStaticMarkup(tree);
  for (const label of ['智能体门户', '选择当前可访问的智能体', '已关联平台用户', '可用智能体', '网页 / 移动端 · 版本',
    '跨智能体聚合', '全局我的工作与各智能体的我的工作共用同一运行时任务 / 业务实例',
    '部署受众', '智能体访问策略', '用户权限 / 渠道', '进入智能体', '平台用户：', '打开全局我的工作',
    '智能体可见不等于业务能力授权；运行时会再次检查权限。']) expect(html).toContain(label);
  expect(table(tree).columns.map(column => column.title)).toEqual(['智能体 / 版本', '能力范围', '最近使用', '状态']);
  for (const original of ['Agent Human 人员名（虚构）', 'Agent Business TEST 名称（虚构）', 'Capability TEST 自定义说明（虚构）',
    'v1-TEST', 'v2-PROD', 'CASE-TEST-001']) expect(html).toContain(original);
  expect(h.data).toEqual(before); expect(h.reload).not.toHaveBeenCalled();
});

it('keeps actor-scoped pending and supplement counts and all original row and status values', () => {
  const before = structuredClone(h.data), tree = view(), html = renderToStaticMarkup(tree), grid = table(tree);
  expect(html).toContain('<small>有待办</small><strong>1</strong>');
  expect(html).toContain('<small>需要关注</small><strong>1</strong>');
  expect(html).toContain('<small>已完成</small><strong>1</strong>');
  expect(html).toContain('待我处理 2 项');
  expect(grid.rows).toBe(h.data!.agents);
  expect(grid.columns.find(column => column.key === 'scope')!.render(grid.rows[0])).toBe(grid.rows[0].description);
  const statuses = elements(tree).filter(element => element.type === Status);
  expect(statuses.map(element => element.props.value)).toEqual(['等待审批', '已完成']);
  expect(html).toContain('<span class="badge tone-green">已完成</span>');
  expect(html).toContain('<span class="badge tone-amber">等待审批</span>');
  expect(h.data).toEqual(before);
});

it('preserves selection, instance links, conversation source IDs and existing navigation actions', () => {
  const before = structuredClone(h.data), first = view(), grid = table(first);
  expect(grid.rows.map(row => find<{ href: string }>(grid.columns.find(column => column.key === 'status')!.render(row), Link).props.href))
    .toEqual(['/conversation/agent-first', '/conversation/agent-second']);
  expect(h.conversationHref).toHaveBeenLastCalledWith('agent-first', false, 'conversation/TEST?one');
  const firstLinks = elements(first).filter(element => element.type === Link).map(element => element.props.href);
  expect(firstLinks).toEqual(['/my-work/instances/instance-pending', '/my-work/instances/instance-completed',
    '/conversation/agent-first?conversation=conversation%2FTEST%3Fone', '/my-work']);
  choose(first, grid.rows[1]); expect(h.selected).toBe('agent-second');
  const second = view(), html = renderToStaticMarkup(second);
  expect(h.conversationHref).toHaveBeenLastCalledWith('agent-second', false, 'legacy-second');
  expect(html).toContain('待补充申请（虚构）'); expect(html).not.toContain('申请 Agent 原文（虚构）');
  expect(html).toContain('href="/my-work/instances/instance-attention"');
  expect(html).toContain('href="/conversation/agent-second?conversation=legacy-second"');
  expect((html.match(/<button/g) ?? [])).toHaveLength(2);
  expect(html).not.toMatch(/<form|type="submit"|type="checkbox"/);
  expect(h.data).toEqual(before); expect(h.reload).not.toHaveBeenCalled();
});

it('keeps the first available fallback and absence of a recent conversation unchanged', () => {
  choose(view(), h.data!.agents[1]); h.data!.agents = [h.data!.agents[0]]; h.data!.messages = [];
  const tree = view();
  expect(h.selected).toBe('agent-second');
  expect(h.conversationHref).toHaveBeenLastCalledWith('agent-first', false, undefined);
  expect(renderToStaticMarkup(tree)).toContain('href="/conversation/agent-first"');
});

it('shows a Chinese empty entry without offering a new permission or action', () => {
  h.data!.agents = []; const html = renderToStaticMarkup(view());
  expect(html).toContain('暂无可用智能体'); expect(html).toContain('当前没有可进入的已发布智能体。');
  expect(html).not.toMatch(/<button|href="\/conversation\//);
  expect(html).toContain('href="/my-work"'); expect(h.conversationHref).not.toHaveBeenCalled();
});

it.each(['ENTRY_DENIED', 'constructor', '__proto__', 'toString'])('explains the raw error code %s without changing read or retry behavior', code => {
  h.error = code; const tree = view(), error = find<Parameters<typeof ErrorState>[0]>(tree, ErrorState).props;
  expect(error.message).toBe('操作未完成，请核对当前状态（错误码：' + code + '）');
  expect(error.onRetry).toBe(h.reload); expect(h.error).toBe(code);
  expect(h.conversationHref).not.toHaveBeenCalled();
  error.onRetry?.(); expect(h.reload).toHaveBeenCalledOnce();
});

it.each(['当前会话没有访问权限。', 'unchanged diagnostic sentence'])('preserves an existing error explanation: %s', message => {
  h.error = message; expect(find<Parameters<typeof ErrorState>[0]>(view(), ErrorState).props.message).toBe(message);
  expect(h.error).toBe(message); expect(h.reload).not.toHaveBeenCalled();
});

it('keeps loading ahead of error and does not reveal workspace content before it is ready', () => {
  h.loading = true; h.error = 'ENTRY_DENIED'; const html = renderToStaticMarkup(view());
  expect(html).not.toContain('ENTRY_DENIED'); expect(html).not.toContain('Agent Business TEST 名称（虚构）');
  expect(h.conversationHref).not.toHaveBeenCalled();
  h.loading = false; h.error = ''; h.data = undefined;
  expect(renderToStaticMarkup(view())).toContain('会话不可用');
});
