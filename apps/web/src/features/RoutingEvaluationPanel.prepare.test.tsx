import type { ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import type { BusinessVersion } from '../data/business-modeling-contract';
import type { FrozenAgentVersion } from '../data/agent-assembly';
import { AgentRuntimeTestClient } from '../data/agent-runtime-test';
import type { CapabilityResultRow } from '../data/business-testing';
import { RoutingEvaluationClient } from '../data/routing-evaluation';
import { RoutingEvaluationPanel } from './RoutingEvaluationPanel';

const h = vi.hoisted(() => ({
  slots: [] as unknown[], cursor: 0, effects: [] as (() => void | (() => void))[],
  contexts: [] as { values?: Record<string, unknown> }[], start: vi.fn(), openTask: vi.fn(), plainTask: vi.fn(), terminateAll: vi.fn(), detail: vi.fn(), listTasks: vi.fn(), roles: vi.fn(), assign: vi.fn(),
}));
vi.mock('react', async original => ({
  ...await original<typeof import('react')>(),
  useState: (initial: unknown) => {
    const i = h.cursor++;
    if (!(i in h.slots)) h.slots[i] = typeof initial === 'function' ? (initial as () => unknown)() : initial;
    return [h.slots[i], (value: unknown) => { h.slots[i] = typeof value === 'function' ? (value as (v: unknown) => unknown)(h.slots[i]) : value; }];
  },
  useRef: (initial: unknown) => { const i = h.cursor++; if (!(i in h.slots)) h.slots[i] = { current: initial }; return h.slots[i]; },
  useEffect: (effect: () => void | (() => void)) => h.effects.push(effect),
  useMemo: (factory: () => unknown) => { const i = h.cursor++; h.slots[i] = factory(); return h.slots[i]; },
  useCallback: (callback: unknown) => { const i = h.cursor++; h.slots[i] = callback; return h.slots[i]; },
  useContext: () => ({ notice: null, blocked: () => false }),
  useId: () => 'test-id',
}));
vi.mock('../data/access', async original => ({ ...await original<typeof import('../data/access')>(), access: { session: async () => ({ subject_id: 'owner-1', subject_type: 'human' }) } }));
vi.mock('../data/runtime-client', () => ({ runtimeClient: { detail: (...args: unknown[]) => h.detail(...args) } }));
vi.mock('../data/runtime-terminate', () => ({ terminateAll: (...args: unknown[]) => h.terminateAll(...args) }));
vi.mock('../data/test-runtime-driver', () => ({
  buildTestRuntimeDriver: (context: { values?: Record<string, unknown> }) => (h.contexts.push(context), {
    ensureDeployment: async () => 'dep-1', plainStart: (...args: unknown[]) => h.start(...args), openTask: (...args: unknown[]) => h.openTask(...args),
    plainTask: (...args: unknown[]) => h.plainTask(...args), view: async () => ({ task: { id: 't', nodeId: 'n1', state: 'assigned', revision: 1 }, actions: [{ action: 'approve', enabled: true }], editableFieldIds: [] }),
  }),
  listExistingTasks: (...args: unknown[]) => h.listTasks(...args),
  readRoleStates: (...args: unknown[]) => h.roles(...args),
  assignMissingRoles: (...args: unknown[]) => h.assign(...args),
}));

const u = (n: number) => 'a7900000-0000-4000-8000-' + String(n).padStart(12, '0');
const digest = 'cd'.repeat(32);
const cap = (n: number) => ({ publication_id: u(n), candidate_id: u(n), digest, business_id: u(1), business_version_id: u(2), business_hash: digest, capability_id: u(100 + n), capability_version: '1' });
const version = { id: u(3), agent_id: u(4), revision: 1, capabilities: [cap(10), cap(11)], configuration: { publication_ids: [u(10), u(11)] } } as unknown as FrozenAgentVersion;
const rows: CapabilityResultRow[] = [
  { capabilityId: u(110), name: '办理「初试」·批准', kind: 'Action', published: true, enabled: true, testId: null, publishedAt: null, operation: 'task_action' },
  { capabilityId: u(111), name: '查询招聘进度', kind: 'Query', published: true, enabled: true, testId: null, publishedAt: null, operation: 'instance' },
];
const validation = { max_length: null, min_length: null, minimum: null, maximum: null, choices: [] };
const businessVersion = { id: u(2), business_id: u(1), blueprint: { fields: [{ id: u(900), name: '候选人姓名', field_type: 'text', required: true, validation }, { id: u(901), name: '简历附件', field_type: 'file', required: true, validation }], ui_fields: [], workflow: { nodes: [{ id: 'n1', name: '初试' }] }, runtime_definition: { human_tasks: [] } } } as unknown as BusinessVersion;
const configuration = { id: u(5), revision: 2, digest, version, channels: ['web'] };

function* raw(node: unknown): Generator<{ type?: unknown; props: Record<string, unknown> }> {
  if (!node || typeof node !== 'object') return;
  if (Array.isArray(node)) { for (const item of node) yield* raw(item); return; }
  const element = node as { type?: unknown; props?: Record<string, unknown> };
  if (!element.props) return;
  yield element as { type?: unknown; props: Record<string, unknown> };
  for (const value of Object.values(element.props)) yield* raw(value);
}
const flush = async () => { for (let i = 0; i < 80; i++) await Promise.resolve(); };
const render = () => { h.cursor = 0; h.effects = []; return RoutingEvaluationPanel({ businessName: '招聘', version, rows, businessVersion }); };
const html = (tree: ReactNode) => renderToStaticMarkup(<>{tree}</>);
async function mount() { render(); h.effects.forEach(effect => effect()); await flush(); const tree = render(); return tree; }
const confirm = (tree: unknown) => [...raw(tree)].find(item => typeof item.props.label === 'string' && item.props.label.startsWith('我确认运行'))!;
const button = (tree: unknown, label: string) => [...raw(tree)].find(item => JSON.stringify(item.props.children) === JSON.stringify(label) && 'onClick' in item.props);
const startButton = (tree: unknown) => [...raw(tree)].find(item => JSON.stringify(item.props.children) === '"开始自动测试"')!;

const completed = (verdicts: ('passed' | 'failed')[]) => ({
  run: { id: u(50), configurationId: u(5), channel: 'web', cases: [], createdAt: '2026-11-11T00:00:00Z' }, state: 'completed',
  results: [], summary: { total: verdicts.length, passed: verdicts.filter(item => item === 'passed').length, failed: 0, error: 0, pending: 0, byCapability: [], negatives: { total: 0, passed: 0 } },
});

beforeEach(() => {
  h.slots = []; h.effects = []; h.contexts = [];
  for (const mock of [h.start, h.openTask, h.plainTask, h.terminateAll, h.detail, h.listTasks, h.roles, h.assign]) mock.mockReset();
  vi.spyOn(AgentRuntimeTestClient.prototype, 'configuration').mockResolvedValue(configuration as never);
  vi.spyOn(RoutingEvaluationClient.prototype, 'list').mockResolvedValue([]);
  h.listTasks.mockResolvedValue([]);
  h.roles.mockResolvedValue([{ id: 'r1', name: '初试面试官', held: false }]);
  h.start.mockResolvedValue({ instanceId: 'inst-1' });
  h.openTask.mockResolvedValue({ task: { id: 't', nodeId: 'n1', state: 'assigned', revision: 1 }, actions: [{ action: 'approve', enabled: true }], editableFieldIds: [], instanceId: 'inst-1' });
  h.detail.mockResolvedValue({ summary: { id: 'inst-1', revision: 3, workflow_state: 'running' } });
  h.terminateAll.mockResolvedValue([{ id: 'inst-1', ok: true, message: '已终止' }]);
});
afterEach(() => vi.restoreAllMocks());

it('shows the preparation plan without any role preflight for task-action cases', async () => {
  const page = html(await mount());
  expect(page).toContain('将复用 0 个现有待办，新建 1 个测试流程并推进到对应步骤；评估结束后自动终止新建的流程。');
  expect(page).not.toContain('你尚未持有');
  expect(page).not.toContain('为我分配所需业务角色');
  expect(page).toContain('初试通过');
});

it('plans reuse when the tester already has a suitable task', async () => {
  h.listTasks.mockResolvedValue([{ taskId: 'task-1', nodeId: 'n1', state: 'assigned', mine: true, enabledActions: ['approve'] }]);
  expect(html(await mount())).toContain('将复用 1 个现有待办，新建 0 个测试流程');
});

it('prepares, runs the evaluation, then terminates the instances it created', async () => {
  const order: string[] = [];
  h.start.mockImplementation(async () => { order.push('start'); return { instanceId: 'inst-1' }; });
  const request = vi.spyOn(RoutingEvaluationClient.prototype, 'request').mockImplementation(async () => { order.push('request'); return { id: u(50), configurationId: u(5), channel: 'web', cases: [], createdAt: '' }; });
  vi.spyOn(RoutingEvaluationClient.prototype, 'read').mockImplementation(async () => { order.push('read'); return completed(['passed', 'passed']) as never; });
  h.terminateAll.mockImplementation(async () => { order.push('terminate'); return [{ id: 'inst-1', ok: true, message: '已终止' }]; });
  let tree = await mount();
  (confirm(tree).props.onChange as (event: unknown) => void)({ target: { checked: true } });
  tree = render();
  await (startButton(tree).props.onClick as () => Promise<void>)();
  await flush();
  expect(order).toEqual(['start', 'request', 'read', 'terminate']);
  expect(request).toHaveBeenCalledTimes(1);
  const [summaries, reason] = h.terminateAll.mock.calls[0] as [{ id: string }[], string];
  expect(summaries.map(item => item.id)).toEqual(['inst-1']);
  expect(reason).toBe('自动测试结束后自动清理');
  expect(html(render())).toContain('自动清理结果');
});

it('still cleans up when the evaluation request fails, and points failed cleanups to the unfinished-flows card', async () => {
  vi.spyOn(RoutingEvaluationClient.prototype, 'request').mockRejectedValue(new Error('boom'));
  h.terminateAll.mockResolvedValue([{ id: 'inst-1', ok: false, message: '需要终止测试流程权限' }]);
  let tree = await mount();
  (confirm(tree).props.onChange as (event: unknown) => void)({ target: { checked: true } });
  tree = render();
  await (startButton(tree).props.onClick as () => Promise<void>)();
  await flush();
  expect(h.terminateAll).toHaveBeenCalledTimes(1);
  const page = html(render());
  expect(page).toContain('需要终止测试流程权限');
  expect(page).toContain('未结束的测试流程');
});

const failedPreparation = () => h.openTask.mockResolvedValue({ task: { id: 't', nodeId: 'n1', state: 'assigned', revision: 1 }, actions: [{ action: 'reject', enabled: true }], editableFieldIds: [], instanceId: 'inst-1' });
async function startPreparation() {
  let tree = await mount();
  (confirm(tree).props.onChange as (event: unknown) => void)({ target: { checked: true } });
  tree = render();
  await (startButton(tree).props.onClick as () => Promise<void>)();
  await flush();
}

it('generates the test data like the one-click publish and submits it, showing it in the plan', async () => {
  const page = html(await mount());
  expect(page).toContain('准备待办的测试数据');
  expect(page).toContain('候选人姓名');
  expect(page).toContain('测试-候选人姓名');
  expect(page).toContain('将自动上传测试文件 测试-简历附件.txt');
  vi.spyOn(RoutingEvaluationClient.prototype, 'request').mockResolvedValue({ id: u(50), configurationId: u(5), channel: 'web', cases: [], createdAt: '' });
  vi.spyOn(RoutingEvaluationClient.prototype, 'read').mockResolvedValue(completed(['passed']) as never);
  await startPreparation();
  const values = h.contexts.map(context => context.values).find(value => value && Object.keys(value).length);
  expect(values).toEqual({ [u(900)]: '测试-候选人姓名' });
});

it('stops without any model call when a todo could not be prepared, and cleans up on the default choice', async () => {
  failedPreparation();
  const request = vi.spyOn(RoutingEvaluationClient.prototype, 'request').mockResolvedValue({ id: u(50), configurationId: u(5), channel: 'web', cases: [], createdAt: '' });
  await startPreparation();
  const failed = html(render());
  expect(failed).toContain('无法准备待办：「初试」的待办当前不提供所需动作');
  expect(failed).toContain('终止已新建的流程并停止');
  expect(failed).toContain('仍然运行（这些用例将判为能力不可用）');
  expect(request).not.toHaveBeenCalled();
  expect(h.terminateAll).not.toHaveBeenCalled();
  expect(button(render(), '开始自动测试')!.props.disabled).toBe(true);
  await (button(render(), '终止已新建的流程并停止')!.props.onClick as () => Promise<void>)();
  await flush();
  expect(request).not.toHaveBeenCalled();
  expect(h.terminateAll).toHaveBeenCalledTimes(1);
  expect(html(render())).not.toContain('仍然运行');
});

it('runs anyway on request and still terminates the created instances afterwards', async () => {
  failedPreparation();
  const request = vi.spyOn(RoutingEvaluationClient.prototype, 'request').mockResolvedValue({ id: u(50), configurationId: u(5), channel: 'web', cases: [], createdAt: '' });
  vi.spyOn(RoutingEvaluationClient.prototype, 'read').mockResolvedValue(completed(['passed']) as never);
  await startPreparation();
  await (button(render(), '仍然运行（这些用例将判为能力不可用）')!.props.onClick as () => Promise<void>)();
  await flush();
  expect(request).toHaveBeenCalledTimes(1);
  expect(h.terminateAll).toHaveBeenCalledTimes(1);
});

it('shows the preparation progress with stage and counter, and disables the buttons while it runs', async () => {
  let release: () => void = () => undefined;
  h.start.mockImplementation(() => new Promise(resolve => { release = () => resolve({ instanceId: 'inst-1' }); }));
  let tree = await mount();
  (confirm(tree).props.onChange as (event: unknown) => void)({ target: { checked: true } });
  tree = render();
  const running = (startButton(tree).props.onClick as () => Promise<void>)();
  await flush();
  const page = html(render());
  expect(page).toContain('准备待办');
  expect(page).toContain('0 / 1');
  expect(page).toContain('progress-fill');
  expect(button(render(), '重新生成用例')!.props.disabled).toBe(true);
  expect(button(render(), '测试进行中…') ?? button(render(), '开始自动测试')).toBeDefined();
  vi.spyOn(RoutingEvaluationClient.prototype, 'request').mockResolvedValue({ id: u(50), configurationId: u(5), channel: 'web', cases: [], createdAt: '' });
  vi.spyOn(RoutingEvaluationClient.prototype, 'read').mockResolvedValue(completed(['passed']) as never);
  release();
  await running;
  await flush();
  expect(html(render())).toContain('自动清理结果');
});

it('plans again from the current tasks when it runs, so an ended reused task never causes a failure', async () => {
  h.listTasks.mockResolvedValueOnce([{ taskId: 'task-1', nodeId: 'n1', state: 'assigned', mine: true, enabledActions: ['approve'] }]).mockResolvedValue([]);
  vi.spyOn(RoutingEvaluationClient.prototype, 'request').mockResolvedValue({ id: u(50), configurationId: u(5), channel: 'web', cases: [], createdAt: '' });
  vi.spyOn(RoutingEvaluationClient.prototype, 'read').mockResolvedValue(completed(['passed']) as never);
  expect(html(await mount())).toContain('将复用 1 个现有待办，新建 0 个测试流程');
  let tree = render();
  (confirm(tree).props.onChange as (event: unknown) => void)({ target: { checked: true } });
  tree = render();
  await (startButton(tree).props.onClick as () => Promise<void>)();
  await flush();
  expect(h.listTasks).toHaveBeenCalledTimes(2);
  expect(h.start).toHaveBeenCalledTimes(1);
  expect(html(render())).not.toContain('部分待办未能准备');
});

it('renders the category reason and suggestion for each failed row', async () => {
  const run = { id: u(50), configurationId: u(5), channel: 'web', createdAt: '2026-11-11T00:00:00Z', cases: [{ utterance: '初试通过', expectedPublicationId: u(10) }] };
  const readback = {
    run, state: 'completed', results: [{ caseIndex: 0, verdict: 'failed', outcome: 'no_match', selectedPublicationIds: [], errorCode: null, presentedPublicationIds: [], category: 'capability_unavailable' }],
    summary: { total: 1, passed: 0, failed: 1, error: 0, pending: 0, byCapability: [], negatives: { total: 0, passed: 0 } },
  };
  vi.spyOn(RoutingEvaluationClient.prototype, 'list').mockResolvedValue([{ run, state: 'completed', summary: readback.summary }] as never);
  vi.spyOn(RoutingEvaluationClient.prototype, 'read').mockResolvedValue(readback as never);
  let tree = await mount();
  const table = [...raw(tree)].find(element => element.props.caption === '历史自动测试')!;
  const open = (table.props.columns as { key: string; render: (row: unknown) => { props: { onClick: () => void } } }[]).find(column => column.key === 'open')!;
  open.render({ run }).props.onClick();
  await flush();
  tree = render();
  const page = html(tree);
  expect(page).toContain('当时没有向模型提供这个能力');
  expect(page).toContain('当时没有可执行该动作的待办或缺少权限，请使用待办准备后重跑');
});
