import type { ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { AgentAssemblyClient, type FrozenAgentVersion } from '../data/agent-assembly';
import { AgentRuntimeTestClient } from '../data/agent-runtime-test';
import type { CapabilityResultRow } from '../data/business-testing';
import { InstructionRepairClient } from '../data/instruction-repair';
import { RoutingEvaluationClient } from '../data/routing-evaluation';
import { RoutingEvaluationPanel } from './RoutingEvaluationPanel';

const h = vi.hoisted(() => ({ slots: [] as unknown[], cursor: 0, effects: [] as (() => void | (() => void))[] }));
vi.mock('react', async original => ({
  ...await original<typeof import('react')>(),
  useState: (initial: unknown) => {
    const i = h.cursor++;
    if (!(i in h.slots)) h.slots[i] = typeof initial === 'function' ? (initial as () => unknown)() : initial;
    return [h.slots[i], (value: unknown) => { h.slots[i] = typeof value === 'function' ? (value as (v: unknown) => unknown)(h.slots[i]) : value; }];
  },
  useRef: (initial: unknown) => { const i = h.cursor++; if (!(i in h.slots)) h.slots[i] = { current: initial }; return h.slots[i]; },
  useEffect: (effect: () => void | (() => void)) => h.effects.push(effect),
  useMemo: (factory: () => unknown) => { const i = h.cursor++; if (!(i in h.slots)) h.slots[i] = factory(); return h.slots[i]; },
  useCallback: (callback: unknown) => { const i = h.cursor++; h.slots[i] = callback; return h.slots[i]; },
  useContext: () => ({ notice: null, blocked: () => false }),
  useId: () => 'test-id',
}));

const u = (n: number) => 'a7a00000-0000-4000-8000-' + String(n).padStart(12, '0');
const digest = 'cd'.repeat(32);
const cap = (n: number) => ({ publication_id: u(n), candidate_id: u(n), digest, business_id: u(1), business_version_id: u(2), business_hash: digest, capability_id: u(100 + n), capability_version: '1' });
const baseConfig = { name: '招聘', description: 'd', instruction: '旧说明', model_policy: null, publication_ids: [u(10), u(11)], extra_knowledge: [], channel_intent: ['web'], router: {} };
const version = { id: u(3), agent_id: u(4), revision: 1, capabilities: [cap(10), cap(11)], configuration: baseConfig } as unknown as FrozenAgentVersion;
const rows: CapabilityResultRow[] = [
  { capabilityId: u(110), name: '发起招聘', kind: 'Action', published: true, enabled: true, testId: null, publishedAt: null, operation: 'start' },
  { capabilityId: u(111), name: '查询招聘进度', kind: 'Query', published: true, enabled: true, testId: null, publishedAt: null, operation: null },
];
const configuration = { id: u(5), revision: 2, digest, version, channels: ['web'], policy: { access: { kind: 'users', user_ids: [u(7)] }, test_audience_user_ids: [u(7)], channels: ['web'] } };
const newVersion = { ...version, id: u(30), revision: 2 };
const newConfiguration = { ...configuration, id: u(31), revision: 1, version: newVersion };

function* raw(node: unknown): Generator<{ type?: unknown; props: Record<string, unknown> }> {
  if (!node || typeof node !== 'object') return;
  if (Array.isArray(node)) { for (const item of node) yield* raw(item); return; }
  const element = node as { type?: unknown; props?: Record<string, unknown> };
  if (!element.props) return;
  yield element as { type?: unknown; props: Record<string, unknown> };
  for (const value of Object.values(element.props)) yield* raw(value);
}
const flush = async () => { for (let i = 0; i < 80; i++) await Promise.resolve(); };
const render = () => { h.cursor = 0; h.effects = []; return RoutingEvaluationPanel({ businessName: '招聘', version, rows }); };
const html = (tree: ReactNode) => renderToStaticMarkup(<>{tree}</>);
const button = (tree: unknown, label: string) => [...raw(tree)].find(item => JSON.stringify(item.props.children) === JSON.stringify(label) && 'onClick' in item.props);
const check = (tree: unknown, start: string) => [...raw(tree)].filter(item => typeof item.props.label === 'string' && item.props.label.startsWith(start)).at(-1)!;

const runOf = (id: string, cases = 2) => ({ id, configurationId: u(5), channel: 'web', createdAt: '2026-11-11T08:00:00Z', cases: Array.from({ length: cases }, (_, index) => ({ utterance: 'u' + index, expectedPublicationId: index === 0 ? u(10) : null })) });
const summary = (passed: number, total: number) => ({ total, passed, failed: total - passed, error: 0, pending: 0, byCapability: [], negatives: { total: 0, passed: 0 } });
const readbackOf = (id: string, categories: string[]) => ({
  run: runOf(id, categories.length), state: 'completed', summary: summary(categories.filter(item => item === 'passed').length, categories.length),
  results: categories.map((category, index) => ({ caseIndex: index, verdict: category === 'passed' ? 'passed' : 'failed', outcome: 'no_match', selectedPublicationIds: [], errorCode: null, presentedPublicationIds: [u(10)], category })),
});

async function mountWith(categories: string[]) {
  vi.spyOn(AgentRuntimeTestClient.prototype, 'configuration').mockResolvedValue(configuration as never);
  vi.spyOn(RoutingEvaluationClient.prototype, 'list').mockResolvedValue([{ run: runOf(u(50), categories.length), state: 'completed', summary: summary(1, categories.length) }] as never);
  const read = vi.spyOn(RoutingEvaluationClient.prototype, 'read').mockResolvedValue(readbackOf(u(50), categories) as never);
  render(); h.effects.forEach(effect => effect()); await flush();
  let tree = render();
  const table = [...raw(tree)].find(item => item.props.caption === '历史自动测试')!;
  const open = (table.props.columns as { key: string; render: (row: unknown) => { props: { onClick: () => void } } }[]).find(column => column.key === 'open')!;
  open.render({ run: runOf(u(50)) }).props.onClick();
  await flush();
  tree = render();
  return { tree, read };
}

beforeEach(() => { h.slots = []; h.effects = []; });
afterEach(() => vi.restoreAllMocks());

it('offers 一键修复 only when a repairable failure exists', async () => {
  const { tree } = await mountWith(['passed', 'capability_unavailable']);
  expect(html(tree)).not.toContain('让业务分析模型根据失败用例改写智能体说明');
  expect(html(tree)).toContain('一键修复不可用');
  expect(html(tree)).toContain('「当时能力不可用」');
  h.slots = [];
  const repairable = await mountWith(['passed', 'not_recognized']);
  expect(html(repairable.tree)).toContain('让业务分析模型根据失败用例改写智能体说明');
  expect(html(repairable.tree)).not.toContain('一键修复不可用');
});

it('needs the cost confirmation, then shows old and new instruction side by side with the rationale', async () => {
  const { tree } = await mountWith(['passed', 'not_recognized']);
  const request = vi.spyOn(InstructionRepairClient.prototype, 'request').mockResolvedValue({ id: u(60), runId: u(50) });
  vi.spyOn(InstructionRepairClient.prototype, 'read').mockResolvedValue({ run: { id: u(60), runId: u(50) }, state: 'completed', instruction: '新的智能体说明', rationale: '补充了适用范围', errorCode: null });
  expect(button(tree, '一键修复')!.props.disabled).toBe(true);
  expect(html(tree)).toContain('我确认调用一次业务分析模型并接受产生的费用');
  (check(tree, '我确认调用一次业务分析模型').props.onChange as (event: unknown) => void)({ target: { checked: true } });
  const confirmed = render();
  expect(button(confirmed, '一键修复')!.props.disabled).toBe(false);
  await (button(confirmed, '一键修复')!.props.onClick as () => Promise<void>)();
  await flush();
  expect(request).toHaveBeenCalledWith(u(50), expect.stringMatching(/^instruction-repair:/));
  const page = html(render());
  expect(page).toContain('当前说明');
  expect(page).toContain('旧说明');
  expect(page).toContain('修复后的说明');
  expect(page).toContain('新的智能体说明');
  expect(page).toContain('理由：补充了适用范围');
  expect(page).toContain('应用并重跑');
});

it('shows the Chinese reason when the repair fails', async () => {
  const { tree } = await mountWith(['not_recognized']);
  vi.spyOn(InstructionRepairClient.prototype, 'request').mockResolvedValue({ id: u(60), runId: u(50) });
  vi.spyOn(InstructionRepairClient.prototype, 'read').mockResolvedValue({ run: { id: u(60), runId: u(50) }, state: 'failed', instruction: null, rationale: null, errorCode: 'instruction_repair_model_unavailable' });
  (check(tree, '我确认调用一次业务分析模型').props.onChange as (event: unknown) => void)({ target: { checked: true } });
  await (button(render(), '一键修复')!.props.onClick as () => Promise<void>)();
  await flush();
  expect(html(render())).toContain('请先在系统设置 → 模型配置中设置“业务分析”默认模型');
});

async function toRepair() {
  const mounted = await mountWith(['passed', 'not_recognized', 'wrong_capability']);
  vi.spyOn(InstructionRepairClient.prototype, 'request').mockResolvedValue({ id: u(60), runId: u(50) });
  vi.spyOn(InstructionRepairClient.prototype, 'read').mockResolvedValue({ run: { id: u(60), runId: u(50) }, state: 'completed', instruction: '新的智能体说明', rationale: '理由', errorCode: null });
  (check(mounted.tree, '我确认调用一次业务分析模型').props.onChange as (event: unknown) => void)({ target: { checked: true } });
  await (button(render(), '一键修复')!.props.onClick as () => Promise<void>)();
  await flush();
}

it('applies step by step, reruns the same cases on the new version and compares pass rates', async () => {
  const order: string[] = [];
  vi.spyOn(AgentAssemblyClient.prototype, 'get').mockImplementation(async () => { order.push('get'); return { id: u(4), revision: 4, configuration: { ...baseConfig, instruction: '草稿里的其他内容' } } as never; });
  const save = vi.spyOn(AgentAssemblyClient.prototype, 'save').mockImplementation(async (_id, expected, next) => { order.push('save'); return { id: u(4), revision: expected + 1, configuration: next } as never; });
  vi.spyOn(AgentAssemblyClient.prototype, 'freeze').mockImplementation(async () => { order.push('freeze'); return newVersion as never; });
  vi.spyOn(AgentRuntimeTestClient.prototype, 'configure').mockImplementation(async () => { order.push('configure'); return newConfiguration as never; });
  const request = vi.spyOn(RoutingEvaluationClient.prototype, 'request').mockImplementation(async () => { order.push('rerun'); return { id: u(70), configurationId: u(31), channel: 'web', cases: [], createdAt: '' }; });
  await toRepair();
  vi.spyOn(RoutingEvaluationClient.prototype, 'read').mockResolvedValue(readbackOf(u(70), ['passed', 'passed', 'passed']) as never);
  await (button(render(), '应用并重跑')!.props.onClick as () => Promise<void>)();
  await flush();
  expect(order).toEqual(['get', 'save', 'freeze', 'configure', 'rerun']);
  expect(save.mock.calls[0][2]).toEqual({ ...baseConfig, instruction: '新的智能体说明' });
  const [, channel, cases] = request.mock.calls[0] as unknown as [unknown, string, { utterance: string }[]];
  expect(channel).toBe('web');
  expect(cases.map(item => item.utterance)).toEqual(['u0', 'u1', 'u2']);
  const page = html(render());
  expect(page).toContain('更新智能体草稿的说明：完成');
  expect(page).toContain('冻结新版本：完成');
  expect(page).toContain('复制上一版本的测试入口配置：完成');
  expect(page).toContain('修复前后对比');
  expect(page).toContain('通过率：33% → 100%');
  expect(page).toContain('新版本已冻结，尚未发布');
});

it('shows the failing step, keeps finished steps and resumes without repeating them', async () => {
  const get = vi.spyOn(AgentAssemblyClient.prototype, 'get').mockResolvedValue({ id: u(4), revision: 4, configuration: baseConfig } as never);
  const save = vi.spyOn(AgentAssemblyClient.prototype, 'save').mockResolvedValue({ id: u(4), revision: 5, configuration: baseConfig } as never);
  const freeze = vi.spyOn(AgentAssemblyClient.prototype, 'freeze').mockRejectedValueOnce(new Error('冻结被拒绝')).mockResolvedValue(newVersion as never);
  vi.spyOn(AgentRuntimeTestClient.prototype, 'configure').mockResolvedValue(newConfiguration as never);
  const request = vi.spyOn(RoutingEvaluationClient.prototype, 'request').mockResolvedValue({ id: u(70), configurationId: u(31), channel: 'web', cases: [], createdAt: '' });
  vi.spyOn(RoutingEvaluationClient.prototype, 'list').mockResolvedValue([]);
  await toRepair();
  await (button(render(), '应用并重跑')!.props.onClick as () => Promise<void>)();
  await flush();
  const failed = html(render());
  expect(failed).toContain('冻结新版本：失败：冻结被拒绝');
  expect(failed).toContain('更新智能体草稿的说明：完成');
  expect(failed).toContain('重试应用并重跑');
  expect(request).not.toHaveBeenCalled();
  vi.spyOn(RoutingEvaluationClient.prototype, 'read').mockResolvedValue(readbackOf(u(70), ['passed', 'passed', 'passed']) as never);
  await (button(render(), '重试应用并重跑')!.props.onClick as () => Promise<void>)();
  await flush();
  expect(get).toHaveBeenCalledTimes(1);
  expect(save).toHaveBeenCalledTimes(1);
  expect(freeze).toHaveBeenCalledTimes(2);
  expect(request).toHaveBeenCalledTimes(1);
  expect(html(render())).toContain('修复前后对比');
});
