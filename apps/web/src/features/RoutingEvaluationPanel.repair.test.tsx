import type { ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import type { FrozenAgentVersion } from '../data/agent-assembly';
import { AgentRuntimeTestClient } from '../data/agent-runtime-test';
import { access } from '../data/access';
import type { CapabilityResultRow } from '../data/business-testing';
import { FailureDiagnosisClient, type DiagnosisReadback } from '../data/failure-repair';
import { StopError } from '../data/failure-repair';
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

const deps = vi.hoisted(() => ({ build: vi.fn() }));
vi.mock('../data/failure-repair-deps', () => ({ buildRepairDeps: (...args: unknown[]) => deps.build(...args) }));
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

function* raw(node: unknown): Generator<{ type?: unknown; props: Record<string, unknown> }> {
  if (!node || typeof node !== 'object') return;
  if (Array.isArray(node)) { for (const item of node) yield* raw(item); return; }
  const element = node as { type?: unknown; props?: Record<string, unknown> };
  if (!element.props) return;
  yield element as { type?: unknown; props: Record<string, unknown> };
  for (const value of Object.values(element.props)) yield* raw(value);
}
const flush = async () => { for (let i = 0; i < 80; i++) await Promise.resolve(); };
const render = () => { h.cursor = 0; h.effects = []; return RoutingEvaluationPanel({ businessName: '招聘', version, rows, businessVersion: { id: u(2), business_id: u(1), blueprint: { fields: [], ui_fields: [], workflow: null, runtime_definition: { human_tasks: [] } } } as never }); };
const html = (tree: ReactNode) => renderToStaticMarkup(<>{tree}</>);
const button = (tree: unknown, label: string) => [...raw(tree)].find(item => JSON.stringify(item.props.children) === JSON.stringify(label) && 'onClick' in item.props);
const check = (tree: unknown, start: string) => [...raw(tree)].filter(item => typeof item.props.label === 'string' && item.props.label.startsWith(start)).at(-1)!;

const runOf = (id: string, cases = 2) => ({ id, configurationId: u(5), channel: 'web', createdAt: '2026-11-11T08:00:00Z', cases: Array.from({ length: cases }, (_, index) => ({ utterance: 'u' + index, expectedPublicationId: index === 0 ? u(10) : null })) });
const summary = (passed: number, total: number) => ({ total, passed, failed: total - passed, error: 0, pending: 0, byCapability: [], negatives: { total: 0, passed: 0 } });
const readbackOf = (id: string, categories: string[]) => ({
  run: runOf(id, categories.length), state: 'completed', summary: summary(categories.filter(item => item === 'passed').length, categories.length),
  results: categories.map((category, index) => ({ caseIndex: index, verdict: category === 'passed' ? 'passed' : 'failed', outcome: 'no_match', selectedPublicationIds: [], errorCode: null, presentedPublicationIds: [u(10)], category })),
});

const retestOf = (categories: string[]) => {
  const failed = categories.map((category, index) => category === 'passed' ? -1 : index).filter(index => index >= 0);
  const cases = failed.flatMap(index => [index, index].map(source => ({ utterance: 'u' + source, expectedPublicationId: null, sourceCaseIndex: source })));
  const base = readbackOf(u(70), cases.map(() => 'not_recognized'));
  return { ...base, run: { ...base.run, cases, purpose: 'retest' } };
};

async function mountWith(categories: string[]) {
  vi.spyOn(AgentRuntimeTestClient.prototype, 'configuration').mockResolvedValue(configuration as never);
  vi.spyOn(RoutingEvaluationClient.prototype, 'list').mockResolvedValue([{ run: runOf(u(50), categories.length), state: 'completed', summary: summary(1, categories.length) }] as never);
  const read = vi.spyOn(RoutingEvaluationClient.prototype, 'read').mockImplementation((async (id: string) => id === u(50) ? readbackOf(u(50), categories) : retestOf(categories)) as never);
  vi.spyOn(RoutingEvaluationClient.prototype, 'request').mockResolvedValue({ id: u(70), configurationId: u(5), channel: 'web', cases: [], createdAt: '' } as never);
  render(); h.effects.forEach(effect => effect()); await flush();
  let tree = render();
  const table = [...raw(tree)].find(item => item.props.caption === '历史自动测试')!;
  const open = (table.props.columns as { key: string; render: (row: unknown) => { props: { onClick: () => void } } }[]).find(column => column.key === 'open')!;
  open.render({ run: runOf(u(50)) }).props.onClick();
  await flush();
  tree = render();
  return { tree, read };
}

beforeEach(() => { h.slots = []; h.effects = []; deps.build.mockReset(); sessionStorage_clear(); });
function sessionStorage_clear() { /* node environment: entries default to environment */ }
afterEach(() => vi.restoreAllMocks());

const diagnosis = (patch: Partial<DiagnosisReadback> = {}): DiagnosisReadback => ({
  id: u(60), runId: u(50), state: 'completed', errorCode: null,
  cases: [{ caseIndex: 1, klass: 'instruction', reason: '缺少业务背景' }], corpusFixes: [], instruction: '新的智能体说明', capabilityFixes: [], flowRequest: null, ...patch,
});
void access;

it('groups failures by the current category before a diagnosis exists, and enables 一键修复 for any failure', async () => {
  const { tree } = await mountWith(['passed', 'not_recognized']);
  const page = html(tree);
  expect(page).toContain('失败归类与一键修复');
  expect(page).toContain('智能体说明（1）');
  expect(page).toContain('一键修复');
});

it('offers 重新准备并重跑 (no model) when only environment problems remain, and nothing for a fully passing run', async () => {
  const environment = await mountWith(['passed', 'capability_unavailable']);
  const page = html(environment.tree);
  expect(page).toContain('环境问题（1）');
  expect(page).toContain('重新准备并重跑');
  expect(page).not.toContain('将调用业务分析模型诊断');
  h.slots = [];
  const clean = await mountWith(['passed', 'passed']);
  expect(html(clean.tree)).not.toContain('失败归类与一键修复');
});

it('shows the cost disclosure, needs the confirmation, requests the diagnosis with the preparation codes and shows the plan', async () => {
  const { tree } = await mountWith(['passed', 'not_recognized']);
  const request = vi.spyOn(FailureDiagnosisClient.prototype, 'request').mockResolvedValue({ id: u(60) });
  vi.spyOn(FailureDiagnosisClient.prototype, 'read').mockResolvedValue(diagnosis());
  expect(html(tree)).toContain('将调用业务分析模型诊断失败原因（产生费用）');
  expect(button(tree, '一键修复')!.props.disabled).toBe(true);
  (check(tree, '我确认运行 ').props.onChange as (event: unknown) => void)({ target: { checked: true } });
  await (button(render(), '一键修复')!.props.onClick as () => Promise<void>)();
  await flush();
  expect(request).toHaveBeenCalledWith(u(50), expect.stringMatching(/^failure-diagnosis:/), [{ case_index: 1, code: 'environment' }]);  // only the stable failure is diagnosed
  const page = html(render());
  expect(page).toContain('智能体说明（1）');
  expect(page).toContain('缺少业务背景');
  expect(page).toContain('新的智能体说明');
  expect(page).toContain('应用并重跑');
});

it('shows the Chinese reason when the diagnosis fails', async () => {
  const { tree } = await mountWith(['not_recognized']);
  vi.spyOn(FailureDiagnosisClient.prototype, 'request').mockResolvedValue({ id: u(60) });
  vi.spyOn(FailureDiagnosisClient.prototype, 'read').mockResolvedValue(diagnosis({ state: 'failed', errorCode: 'failure_diagnosis_model_unavailable', cases: [], instruction: null }));
  (check(tree, '我确认运行 ').props.onChange as (event: unknown) => void)({ target: { checked: true } });
  await (button(render(), '一键修复')!.props.onClick as () => Promise<void>)();
  await flush();
  expect(html(render())).toContain('请先在系统设置 → 模型配置中设置“业务分析”默认模型');
});

async function toDiagnosis(patch: Partial<DiagnosisReadback> = {}) {
  const mounted = await mountWith(['passed', 'not_recognized', 'wrong_capability']);
  vi.spyOn(FailureDiagnosisClient.prototype, 'request').mockResolvedValue({ id: u(60) });
  vi.spyOn(FailureDiagnosisClient.prototype, 'read').mockResolvedValue(diagnosis(patch));
  (check(mounted.tree, '我确认运行 ').props.onChange as (event: unknown) => void)({ target: { checked: true } });
  await (button(render(), '一键修复')!.props.onClick as () => Promise<void>)();
  await flush();
}
const fakeDeps = () => ({
  wizardLink: '/businesses/x', isConversationOwner: vi.fn(async () => true), sendFlow: vi.fn(async () => ({ kind: 'unchanged' as const })),
  capabilityExists: vi.fn(async () => true), saveCapabilityDescriptions: vi.fn(async () => 0), readiness: vi.fn(async () => ({ ready: true, gaps: [] })),
  freezeBusiness: vi.fn(async () => 'bv'), publishAll: vi.fn(async () => new Map()), terminateLeftovers: vi.fn(async () => undefined),
  updateAgent: vi.fn(async () => ({ draft: { id: u(4), revision: 5 }, version: { id: u(30), revision: 2, agent_id: version.agent_id, capabilities: version.capabilities, configuration: baseConfig }, configuration: { id: u(31), revision: 1, version: { id: u(30), capabilities: version.capabilities, configuration: baseConfig }, channels: ['web'], digest } })),
});

it('retests first and stops without a diagnosis when every failure passes on retest', async () => {
  const { tree } = await mountWith(['passed', 'not_recognized']);
  const diagnose = vi.spyOn(FailureDiagnosisClient.prototype, 'request').mockResolvedValue({ id: u(60) });
  const retest = retestOf(['passed', 'not_recognized']);
  vi.spyOn(RoutingEvaluationClient.prototype, 'read').mockImplementation((async (id: string) => id === u(50) ? readbackOf(u(50), ['passed', 'not_recognized']) : { ...retest, results: retest.results.map(item => ({ ...item, category: 'passed', verdict: 'passed' })) }) as never);
  expect(html(tree)).toContain('2 次复测调用、1 次诊断调用和 2 次整体重跑调用');
  (check(tree, '我确认运行 ').props.onChange as (event: unknown) => void)({ target: { checked: true } });
  await (button(render(), '一键修复')!.props.onClick as () => Promise<void>)();
  await flush();
  expect(diagnose).not.toHaveBeenCalled();
  const page = html(render());
  expect(page).toContain('失败用例复测后都能通过，属于结果不稳定，未做修复');
  expect(page).toContain('结果不稳定，未修复（1）');
});

it('applies an instruction-only repair, reruns the same cases and compares pass rates', async () => {
  const d = fakeDeps();
  deps.build.mockReturnValue(d);
  const request = vi.spyOn(RoutingEvaluationClient.prototype, 'request').mockResolvedValue({ id: u(70), configurationId: u(31), channel: 'web', cases: [], createdAt: '' });
  await toDiagnosis();
  vi.spyOn(RoutingEvaluationClient.prototype, 'read').mockResolvedValue(readbackOf(u(70), ['passed', 'passed', 'passed']) as never);
  await (button(render(), '应用并重跑')!.props.onClick as () => Promise<void>)();
  await flush();
  expect(d.updateAgent).toHaveBeenCalledWith('新的智能体说明', expect.any(Map));
  expect(d.sendFlow).not.toHaveBeenCalled();
  expect(d.publishAll).not.toHaveBeenCalled();
  const [, , cases] = request.mock.calls.at(-1) as unknown as [unknown, string, { utterance: string }[]];
  expect(cases.map(item => item.utterance)).toEqual(['u0', 'u1', 'u2']);
  const page = html(render());
  expect(page).toContain('更新智能体并冻结、复制测试入口：完成');
  expect(page).toContain('修复前后对比');
  expect(page).toContain('通过率：33% → 100%');
});

it('stops with the link when the analyst conversation is not the tester\'s, and resumes from that step', async () => {
  const d = fakeDeps();
  d.isConversationOwner.mockResolvedValueOnce(false);
  deps.build.mockReturnValue(d);
  vi.spyOn(RoutingEvaluationClient.prototype, 'request').mockResolvedValue({ id: u(70), configurationId: u(31), channel: 'web', cases: [], createdAt: '' });
  await toDiagnosis({ flowRequest: '请增加动作', cases: [{ caseIndex: 1, klass: 'flow', reason: 'r' }], instruction: null });
  await (button(render(), '应用并重跑')!.props.onClick as () => Promise<void>)();
  await flush();
  const stopped = html(render());
  expect(stopped).toContain('需要由业务分析对话的创建人执行流程修复');
  expect(stopped).toContain('重试应用并重跑');
  expect(d.updateAgent).not.toHaveBeenCalled();
  void StopError;
});
