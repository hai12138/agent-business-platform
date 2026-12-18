import type { ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import type { FrozenAgentVersion } from '../data/agent-assembly';
import { AgentAssemblyClient } from '../data/agent-assembly';
import { AgentRuntimeTestClient } from '../data/agent-runtime-test';
import type { CapabilityResultRow } from '../data/business-testing';
import { RoutingCaseGenerationClient } from '../data/routing-case-generation';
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
  useCallback: (callback: unknown) => { const i = h.cursor++; if (!(i in h.slots)) h.slots[i] = callback; return h.slots[i]; },
  useContext: () => ({ notice: null, blocked: () => false }),
  useId: () => 'test-id',
}));

const u = (n: number) => 'a7800000-0000-4000-8000-' + String(n).padStart(12, '0');
const digest = 'cd'.repeat(32);
const cap = (n: number) => ({ publication_id: u(n), candidate_id: u(n), digest, business_id: u(1), business_version_id: u(2), business_hash: digest, capability_id: u(100 + n), capability_version: '1' });
const version = { id: u(3), agent_id: u(4), revision: 1, capabilities: [cap(10), cap(11)], configuration: { publication_ids: [u(10), u(11)] } } as unknown as FrozenAgentVersion;
const rows: CapabilityResultRow[] = [
  { capabilityId: u(110), name: '发起招聘', kind: 'Action', published: true, enabled: true, testId: null, publishedAt: null, operation: 'start' },
  { capabilityId: u(111), name: '查询招聘进度', kind: 'Query', published: true, enabled: true, testId: null, publishedAt: null, operation: null },
];
const configuration = { id: u(5), revision: 2, digest, version, channels: ['web'] };
function* raw(node: unknown): Generator<{ type?: unknown; props: Record<string, unknown> }> {
  if (!node || typeof node !== 'object') return;
  if (Array.isArray(node)) { for (const item of node) yield* raw(item); return; }
  const element = node as { type?: unknown; props?: Record<string, unknown> };
  if (!element.props) return;
  yield element as { type?: unknown; props: Record<string, unknown> };
  for (const value of Object.values(element.props)) yield* raw(value);
}
const flush = async () => { for (let i = 0; i < 60; i++) await Promise.resolve(); };
const render = () => { h.cursor = 0; h.effects = []; return RoutingEvaluationPanel({ businessName: '招聘', version, rows }); };
const html = (tree: ReactNode) => renderToStaticMarkup(<>{tree}</>);
async function mount() { render(); h.effects.forEach(effect => effect()); await flush(); return render(); }

beforeEach(() => { h.slots = []; h.effects = []; });
afterEach(() => vi.restoreAllMocks());

const run = { id: u(50), configuration_id: u(5), channel: 'web', created_at: '2026-11-11T00:00:00Z', cases: [{ utterance: '我要发起招聘', expected_publication_id: u(10) }, { utterance: '今天天气怎么样', expected_publication_id: null }] };
const completed = (verdict: 'passed' | 'failed') => ({
  run, state: 'completed',
  results: [{ case_index: 0, verdict: 'passed', outcome: 'single_match', selected_publication_ids: [u(10)], error_code: null, presented_publication_ids: [u(10), u(11)], category: 'passed' },
    { case_index: 1, verdict, outcome: verdict === 'failed' ? 'single_match' : 'no_match', selected_publication_ids: verdict === 'failed' ? [u(11)] : [], error_code: null, presented_publication_ids: [u(10), u(11)], category: verdict === 'failed' ? 'negative_matched' : 'passed' }],
  summary: { total: 2, passed: verdict === 'passed' ? 2 : 1, failed: verdict === 'failed' ? 1 : 0, error: 0, pending: 0, by_capability: [{ publication_id: u(10), total: 1, passed: 1 }], negatives: { total: 1, passed: verdict === 'passed' ? 1 : 0 } },
});

it('guides to the entry configuration when the version has no test entry', async () => {
  vi.spyOn(AgentRuntimeTestClient.prototype, 'configuration').mockResolvedValue(null);
  const tree = await mount();
  expect(html(tree)).toContain('还没有配置测试入口');
  expect(html(tree)).toContain('「配置测试入口」');
});

it('seeds template cases, shows the model-call count and gates the run on confirmation', async () => {
  vi.spyOn(AgentRuntimeTestClient.prototype, 'configuration').mockResolvedValue(configuration as never);
  vi.spyOn(RoutingEvaluationClient.prototype, 'list').mockResolvedValue([]);
  const request = vi.spyOn(RoutingEvaluationClient.prototype, 'request');
  const tree = await mount();
  const page = html(tree);
  expect(page).toContain('将进行 5 次模型调用（产生费用）');
  expect(page).toContain('我要发起招聘');
  expect(page).toContain('不应匹配任何能力');
  const start = [...raw(tree)].find(element => JSON.stringify(element.props.children) === '"开始自动测试"')!;
  expect(start.props.disabled).toBe(true);
  expect(request).not.toHaveBeenCalled();
});

it('submits confirmed cases, polls to completion and lists failed rows with expected and actual', async () => {
  vi.useFakeTimers();
  vi.spyOn(AgentRuntimeTestClient.prototype, 'configuration').mockResolvedValue(configuration as never);
  vi.spyOn(RoutingEvaluationClient.prototype, 'list').mockResolvedValue([]);
  const running = { ...completed('failed'), state: 'running', results: completed('failed').results.slice(0, 1), summary: { ...completed('failed').summary, pending: 1, passed: 1, failed: 0, negatives: { total: 1, passed: 0 } } };
  const decoded = [await new RoutingEvaluationClient({ request: async () => running }).read(u(50)), await new RoutingEvaluationClient({ request: async () => completed('failed') }).read(u(50))];
  const request = vi.spyOn(RoutingEvaluationClient.prototype, 'request').mockResolvedValue({ id: u(50), configurationId: u(5), channel: 'web', cases: [], createdAt: '' });
  const read = vi.spyOn(RoutingEvaluationClient.prototype, 'read').mockImplementation(async () => decoded.shift()!);
  let tree = await mount();
  const checkbox = [...raw(tree)].find(element => typeof element.props.label === 'string' && element.props.label.startsWith('我确认运行'))!;
  (checkbox.props.onChange as (event: unknown) => void)({ target: { checked: true } });
  tree = render();
  const start = [...raw(tree)].find(element => JSON.stringify(element.props.children) === '"开始自动测试"')!;
  expect(start.props.disabled).toBe(false);
  await (start.props.onClick as () => Promise<void>)();
  await flush();
  expect(request).toHaveBeenCalledTimes(1);
  expect(request.mock.calls[0][1]).toBe('web');
  expect(request.mock.calls[0][2]).toHaveLength(5);
  expect(String(request.mock.calls[0][3])).toMatch(/^routing-eval:/);
  expect(read).toHaveBeenCalledTimes(1);
  expect(html(render())).toContain('测试进行中：已完成 1 / 2');
  await vi.advanceTimersByTimeAsync(2000);
  await flush();
  expect(read).toHaveBeenCalledTimes(2);
  const page = html(render());
  expect(page).toContain('总体通过率 50%');
  expect(page).toContain('全部用例结果');
  const results = page.slice(page.indexOf('全部用例结果'));
  const heads = ['用户话术', '判定', '预期', '实际', '原因与建议', '操作'].map(title => results.indexOf('>' + title + '</th>'));
  expect(heads.every(index => index > 0) && [...heads].sort((a, b) => a - b).join() === heads.join()).toBe(true);
  expect(results).not.toContain('>建议</th>');
  expect(results).toContain('case-sticky');
  expect(results).toContain('class="muted"');
  expect(page).toContain('今天天气怎么样');
  expect(page).toContain('查询招聘进度');
  expect(page).toContain('选中了能力');
  vi.useRealTimers();
});

const generationRun = { id: u(60), configurationId: u(5), positivesPerCapability: 3, negativeCount: 4 };
const generatedReadback = (state: 'completed' | 'failed') => ({
  run: generationRun, state,
  cases: state === 'completed' ? { positives: [{ publicationId: u(10), utterance: '帮我发起一次招聘' }, { publicationId: u(11), utterance: '招聘现在到哪一步了' }], negatives: ['讲个笑话'] } : null,
  errorCode: state === 'failed' ? 'routing_case_generation_output_invalid' : null,
});
const generateButton = (tree: unknown) => [...raw(tree)].find(element => ['"由模型生成用例"', '"重新生成用例"'].includes(JSON.stringify(element.props.children)) && 'onClick' in element.props)!;
async function startGeneration(tree: unknown) {
  (generateButton(tree).props.onClick as () => void)();
  const confirm = [...raw(render())].find(element => JSON.stringify(element.props.children) === '"确认替换并生成"' && 'onClick' in element.props)!;
  await (confirm.props.onClick as () => Promise<void>)();
}
const generationCheckbox = (tree: unknown) => [...raw(tree)].find(element => typeof element.props.label === 'string' && element.props.label.startsWith('我确认调用一次业务分析模型'))!;

it('gates model generation on confirmation, shows the cost note and replaces the case table on success', async () => {
  vi.spyOn(AgentRuntimeTestClient.prototype, 'configuration').mockResolvedValue(configuration as never);
  vi.spyOn(RoutingEvaluationClient.prototype, 'list').mockResolvedValue([]);
  const request = vi.spyOn(RoutingCaseGenerationClient.prototype, 'request').mockResolvedValue(generationRun);
  const read = vi.spyOn(RoutingCaseGenerationClient.prototype, 'read').mockResolvedValue(generatedReadback('completed'));
  let tree = await mount();
  const page = html(tree);
  expect(page).toContain('将调用一次业务分析模型（产生费用）');
  expect(page).toContain('将生成 10 条用例');
  expect(generateButton(tree).props.disabled).toBe(true);
  (generationCheckbox(tree).props.onChange as (event: unknown) => void)({ target: { checked: true } });
  tree = render();
  expect(generateButton(tree).props.disabled).toBe(false);
  expect(generateButton(tree).props.children).toBe('重新生成用例');
  (generateButton(tree).props.onClick as () => void)();
  expect(html(render())).toContain('将用新生成的用例替换当前用例表（当前的修改会丢失），并调用一次业务分析模型。');
  expect(request).not.toHaveBeenCalled();
  await startGeneration(tree);
  await flush();
  expect(request).toHaveBeenCalledTimes(1);
  expect(request.mock.calls[0].slice(1, 4)).toEqual(['web', 3, 4]);
  expect(String(request.mock.calls[0][4])).toMatch(/^routing-cases:/);
  expect(read).toHaveBeenCalledTimes(1);
  const after = html(render());
  expect(after).toContain('已生成 3 条用例');
  expect(generationCheckbox(render()).props.checked).toBe(false);
  expect(after).toContain('帮我发起一次招聘');
  expect(after).toContain('讲个笑话');
  expect(after).not.toContain('我要发起招聘');
});

it('shows the Chinese mapped error when generation fails and keeps the existing cases', async () => {
  vi.spyOn(AgentRuntimeTestClient.prototype, 'configuration').mockResolvedValue(configuration as never);
  vi.spyOn(RoutingEvaluationClient.prototype, 'list').mockResolvedValue([]);
  vi.spyOn(RoutingCaseGenerationClient.prototype, 'request').mockResolvedValue(generationRun);
  vi.spyOn(RoutingCaseGenerationClient.prototype, 'read').mockResolvedValue(generatedReadback('failed'));
  let tree = await mount();
  (generationCheckbox(tree).props.onChange as (event: unknown) => void)({ target: { checked: true } });
  tree = render();
  await startGeneration(tree);
  await flush();
  const page = html(render());
  expect(page).toContain('模型生成的用例数量不足或内容无效');
  expect(page).not.toContain('routing_case_generation');
  expect(page).toContain('我要发起招聘');
});

it('reports a rejected generation request in Chinese', async () => {
  vi.spyOn(AgentRuntimeTestClient.prototype, 'configuration').mockResolvedValue(configuration as never);
  vi.spyOn(RoutingEvaluationClient.prototype, 'list').mockResolvedValue([]);
  vi.spyOn(RoutingCaseGenerationClient.prototype, 'request').mockRejectedValue(new Error('routing_case_generation_model_unavailable'));
  let tree = await mount();
  (generationCheckbox(tree).props.onChange as (event: unknown) => void)({ target: { checked: true } });
  tree = render();
  await startGeneration(tree);
  await flush();
  const page = html(render());
  expect(page).toContain('请先在系统设置');
  expect(page).not.toContain('routing_case_generation_model_unavailable');
});

const historyItem = (n: number, createdAt: string) => ({
  run: { id: u(n), configurationId: u(5), channel: 'web', cases: [], createdAt },
  state: 'completed',
  summary: { total: 19, passed: 5, failed: 14, error: 0, pending: 0, byCapability: [], negatives: { total: 0, passed: 0 } },
});

it('lists the history newest first, whatever order the API returned', async () => {
  vi.spyOn(AgentRuntimeTestClient.prototype, 'configuration').mockResolvedValue(configuration as never);
  vi.spyOn(RoutingEvaluationClient.prototype, 'list').mockResolvedValue([
    historyItem(51, '2026-11-11T01:00:00Z'), historyItem(52, '2026-11-11T08:54:17Z'), historyItem(53, '2026-11-10T08:00:00Z'),
  ] as never);
  const tree = await mount();
  const table = [...raw(tree)].find(element => element.props.caption === '历史自动测试')!;
  expect((table.props.rows as { run: { id: string } }[]).map(row => row.run.id)).toEqual([u(52), u(51), u(53)]);
  const time = (table.props.columns as { key: string; render: (row: unknown) => unknown }[]).find(column => column.key === 'time')!;
  expect(time.render(historyItem(52, '2026-11-11T08:54:17Z'))).toBe('2026-11-11 16:54:17');
});

it('查看 loads that run, shows which run is being viewed and scrolls the results into view, also for the same run again', async () => {
  vi.spyOn(AgentRuntimeTestClient.prototype, 'configuration').mockResolvedValue(configuration as never);
  vi.spyOn(RoutingEvaluationClient.prototype, 'list').mockResolvedValue([historyItem(50, '2026-11-11T08:54:17Z')] as never);
  const decoded = await new RoutingEvaluationClient({ request: async () => completed('failed') }).read(u(50));
  const read = vi.spyOn(RoutingEvaluationClient.prototype, 'read').mockResolvedValue(decoded);
  let tree = await mount();
  expect(html(tree)).not.toContain('正在查看');
  const open = (current: unknown) => {
    const table = [...raw(current)].find(element => element.props.caption === '历史自动测试')!;
    const column = (table.props.columns as { key: string; render: (row: unknown) => { props: { onClick: () => void } } }[]).find(item => item.key === 'open')!;
    column.render(historyItem(50, '2026-11-11T08:54:17Z')).props.onClick();
  };
  open(tree); await flush();
  tree = render();
  expect(read).toHaveBeenCalledWith(u(50));
  expect(html(tree)).toContain('正在查看：2026-11-11 08:00:00');
  const scroll = vi.fn();
  const resultsRef = h.slots.find(slot => !!slot && typeof slot === 'object' && 'current' in slot && (slot as { current: unknown }).current === null) as { current: unknown };
  resultsRef.current = { scrollIntoView: scroll };
  h.effects.forEach(effect => effect());
  expect(scroll).toHaveBeenCalledTimes(1);
  open(tree); await flush();
  render(); h.effects.forEach(effect => effect());
  expect(scroll).toHaveBeenCalledTimes(2);
});

it('lists unfinished runs with their i / N progress and refreshes the history while one is unfinished', async () => {
  vi.useFakeTimers();
  vi.spyOn(AgentRuntimeTestClient.prototype, 'configuration').mockResolvedValue(configuration as never);
  const running = { ...historyItem(61, '2026-11-11T08:54:17Z'), state: 'running', summary: { ...historyItem(61, '').summary, total: 19, pending: 7, passed: 4, failed: 8 } };
  const done = { ...running, state: 'completed', summary: { ...running.summary, pending: 0 } };
  const list = vi.spyOn(RoutingEvaluationClient.prototype, 'list').mockResolvedValueOnce([running] as never).mockResolvedValue([done] as never);
  render(); h.effects.forEach(effect => effect()); await flush();
  let tree = render();
  const rate = () => {
    const table = [...raw(tree)].find(element => element.props.caption === '历史自动测试')!;
    return (table.props.columns as { key: string; render: (row: unknown) => unknown }[]).find(column => column.key === 'rate')!.render;
  };
  expect(rate()(running)).toBe('进行中 12 / 19');
  expect(rate()(done)).toBe('21%');
  const before = list.mock.calls.length;
  const refresh = h.effects.slice(-1)[0];
  refresh();
  await vi.advanceTimersByTimeAsync(4100);
  await flush();
  expect(list.mock.calls.length).toBe(before + 1);
  tree = render();
  const after = list.mock.calls.length;
  h.effects.slice(-1)[0]();
  await vi.advanceTimersByTimeAsync(10000);
  expect(list.mock.calls.length).toBe(after);
  vi.useRealTimers();
});

it('keeps polling after a dropped or slow reply without an error banner, and flags a run that stops progressing', async () => {
  vi.useFakeTimers();
  vi.spyOn(AgentRuntimeTestClient.prototype, 'configuration').mockResolvedValue(configuration as never);
  vi.spyOn(RoutingEvaluationClient.prototype, 'list').mockResolvedValue([]);
  const running = { ...completed('failed'), state: 'running', results: completed('failed').results.slice(0, 1), summary: { ...completed('failed').summary, pending: 1, passed: 1, failed: 0, negatives: { total: 1, passed: 0 } } };
  const decoded = await new RoutingEvaluationClient({ request: async () => running }).read(u(50));
  vi.spyOn(RoutingEvaluationClient.prototype, 'request').mockResolvedValue({ id: u(50), configurationId: u(5), channel: 'web', cases: [], createdAt: '' });
  const { DataError } = await import('../data/contracts');
  let calls = 0;
  const read = vi.spyOn(RoutingEvaluationClient.prototype, 'read').mockImplementation(async (_id, options) => {
    calls += 1;
    if (calls === 1) throw new DataError('network', '请求超时，平台服务可能正忙，请稍后重试');
    options?.onSlow?.();
    return decoded;
  });
  let tree = await mount();
  const checkbox = [...raw(tree)].find(element => typeof element.props.label === 'string' && element.props.label.startsWith('我确认运行'))!;
  (checkbox.props.onChange as (event: unknown) => void)({ target: { checked: true } });
  tree = render();
  const start = [...raw(tree)].find(element => JSON.stringify(element.props.children) === '"开始自动测试"')!;
  await (start.props.onClick as () => Promise<void>)();
  await flush();
  let page = html(render());
  expect(page).toContain('服务器响应较慢，仍在等待…');
  expect(page).not.toContain('请求超时');
  await vi.advanceTimersByTimeAsync(2000);
  await flush();
  expect(read).toHaveBeenCalledTimes(2);
  expect(html(render())).not.toContain('评估长时间没有进展');
  vi.setSystemTime(Date.now() + 301000);
  await vi.advanceTimersByTimeAsync(2000);
  await flush();
  page = html(render());
  expect(page).toContain('评估长时间没有进展');
  expect(page).toContain(u(50));
  expect(page).not.toContain('请求超时');
});

const pastRunItem = (id: string, createdAt: string, utterance: string) => ({
  run: { id, configurationId: u(5), channel: 'web', cases: [{ utterance, expectedPublicationId: u(10), followUp: '补充' }, { utterance: '讲个笑话', expectedPublicationId: null }], createdAt },
  summary: { total: 2, passed: 1, failed: 1, error: 0, pending: 0, byCapability: [], negatives: { total: 1, passed: 1 } }, state: 'completed',
});
const pressText = (tree: unknown, text: string) => [...raw(tree)].find(element => JSON.stringify(element.props.children) === JSON.stringify(text) && 'onClick' in element.props)!;

it('载入历史用例 replaces the case table with the chosen test, asking first when the table was edited', async () => {
  vi.spyOn(AgentRuntimeTestClient.prototype, 'configuration').mockResolvedValue(configuration as never);
  vi.spyOn(AgentAssemblyClient.prototype, 'versions').mockResolvedValue([version]);
  vi.spyOn(RoutingEvaluationClient.prototype, 'list').mockResolvedValue([pastRunItem(u(70), '2026-12-17T12:31:00Z', '历史用例甲'), pastRunItem(u(71), '2026-12-16T08:00:00Z', '历史用例乙')] as never);
  let tree = await mount();
  expect(html(tree)).toContain('历史用例甲'); // the table opens with the latest test
  (pressText(tree, '添加用例').props.onClick as () => void)(); // an edit
  tree = render();
  expect(html(tree)).toContain('载入历史用例');
  await (pressText(tree, '载入历史用例').props.onClick as () => Promise<void>)();
  await flush();
  tree = render();
  const page = html(tree);
  expect(page).toContain('· 修订 1 · 2 条（1 条带补充）· 通过 1');
  const select = [...raw(tree)].find(element => element.props['aria-label'] === '历史测试')!;
  (select.props.onChange as (event: unknown) => void)({ target: { value: u(71) } });
  tree = render();
  (pressText(tree, '载入所选用例').props.onClick as () => void)();
  tree = render();
  expect(html(tree)).toContain('确认载入历史用例'); // edited table: confirmation first
  expect(html(tree)).not.toContain('已载入所选自动测试');
  (pressText(tree, '确认替换').props.onClick as () => void)();
  tree = render();
  const after = html(tree);
  expect(after).toContain('历史用例乙');
  expect(after).not.toContain('历史用例甲');
  expect(after).toContain('已载入所选自动测试的 2 条用例');
});

it('载入历史用例 does not ask when the table is still what was loaded', async () => {
  vi.spyOn(AgentRuntimeTestClient.prototype, 'configuration').mockResolvedValue(configuration as never);
  vi.spyOn(AgentAssemblyClient.prototype, 'versions').mockResolvedValue([version]);
  vi.spyOn(RoutingEvaluationClient.prototype, 'list').mockResolvedValue([pastRunItem(u(70), '2026-12-17T12:31:00Z', '历史用例甲'), pastRunItem(u(71), '2026-12-16T08:00:00Z', '历史用例乙')] as never);
  let tree = await mount();
  await (pressText(tree, '载入历史用例').props.onClick as () => Promise<void>)();
  await flush();
  tree = render();
  const select = [...raw(tree)].find(element => element.props['aria-label'] === '历史测试')!;
  (select.props.onChange as (event: unknown) => void)({ target: { value: u(71) } });
  tree = render();
  (pressText(tree, '载入所选用例').props.onClick as () => void)();
  const after = html(render());
  expect(after).not.toContain('确认载入历史用例');
  expect(after).toContain('历史用例乙');
});
