import type { ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { AgentAssemblyClient } from '../data/agent-assembly';
import { AgentRuntimeTestClient } from '../data/agent-runtime-test';
import { BusinessTestPublicationClient } from '../data/business-test-publication';
import { platform } from '../data/service';
import { BusinessTestingDetail } from './BusinessTestingDetail';
import { RealAgentRuntimeTest } from './RealAgentRuntimeTest';
import { AgentRoutingPanel } from './AgentRoutingPanel';
import { UnfinishedTestInstances } from './TerminateTestInstances';

const h = vi.hoisted(() => ({ slots: [] as unknown[], cursor: 0, effects: [] as (() => void | (() => void))[], location: '/testing/businesses/x' }));
vi.mock('../ui/router', async original => ({ ...await original<typeof import('../ui/router')>(), useLocation: () => h.location }));
vi.mock('react', async original => ({
  ...await original<typeof import('react')>(),
  useState: (initial: unknown) => {
    const i = h.cursor++;
    if (!(i in h.slots)) h.slots[i] = typeof initial === 'function' ? (initial as () => unknown)() : initial;
    return [h.slots[i], (value: unknown) => { h.slots[i] = typeof value === 'function' ? (value as (v: unknown) => unknown)(h.slots[i]) : value; }];
  },
  useRef: (initial: unknown) => { const i = h.cursor++; if (!(i in h.slots)) h.slots[i] = { current: initial }; return h.slots[i]; },
  useEffect: (effect: () => void | (() => void)) => h.effects.push(effect),
  useContext: () => ({ notice: null, blocked: () => false }),
  useId: () => 'test-id',
}));
vi.mock('./GenerateAgentFromBusiness', () => ({ GenerateAgentFromBusiness: () => null }));

const u = (n: number) => 'a9500000-0000-4000-8000-' + String(n).padStart(12, '0');
const BUSINESS = u(1);
const cfg = (name: string, ids: string[]) => ({ name, description: '', instruction: '', model_policy: null, publication_ids: ids, extra_knowledge: [], channel_intent: ['web', 'h5'], router: {} });
function* raw(node: unknown): Generator<{ type?: unknown; props: Record<string, unknown> }> {
  if (!node || typeof node !== 'object') return;
  if (Array.isArray(node)) { for (const item of node) yield* raw(item); return; }
  const element = node as { type?: unknown; props?: Record<string, unknown> };
  if (!element.props) return;
  yield element as { type?: unknown; props: Record<string, unknown> };
  for (const value of Object.values(element.props)) yield* raw(value);
}
const flush = async () => { for (let i = 0; i < 60; i++) await Promise.resolve(); };
const render = () => { h.cursor = 0; h.effects = []; return BusinessTestingDetail({ businessId: BUSINESS }); };
const html = (tree: ReactNode) => renderToStaticMarkup(<>{tree}</>);

function mocks(agents: { id: string; name: string; publications: string[]; revision: number }[]) {
  vi.spyOn(platform.http.businesses, 'get').mockResolvedValue({ id: BUSINESS, name: '招聘业务' } as never);
  vi.spyOn(platform.http.businesses, 'versions').mockResolvedValue([{ id: u(60), business_id: BUSINESS, revision: 4, status: 'Frozen', frozen_at: 'x', blueprint: { capabilities: [{ id: u(10), name: '发起招聘', kind: 'Action' }, { id: u(11), name: '查询进度', kind: 'Query' }] } }] as never);
  vi.spyOn(BusinessTestPublicationClient.prototype, 'list').mockResolvedValue([{ candidate: { mapping: { capability_id: u(10), operation: 'start' } }, publication: { id: u(20), test_id: u(900), enabled: true, published_at: '2026-11-11T09:00:00Z' }, selectable: true }] as never);
  vi.spyOn(AgentAssemblyClient.prototype, 'list').mockResolvedValue(agents.map(item => ({ id: item.id, revision: item.revision, configuration: cfg(item.name, []) })) as never);
  vi.spyOn(AgentAssemblyClient.prototype, 'versions').mockImplementation((async (id: string) => { const item = agents.find(entry => entry.id === id)!; return [{ id: u(700 + item.revision), agent_id: id, revision: item.revision, configuration: cfg(item.name, item.publications), capabilities: [] }]; }) as never);
  vi.spyOn(AgentRuntimeTestClient.prototype, 'configuration').mockResolvedValue({ id: 'cfg' } as never);
  vi.spyOn(AgentRuntimeTestClient.prototype, 'availability').mockResolvedValue({ enabled: true, matches: true } as never);
}
async function mount() { render(); h.effects.forEach(effect => effect()); await flush(); return render(); }
beforeEach(() => { h.slots = []; h.effects = []; h.location = '/testing/businesses/x'; });
afterEach(() => vi.restoreAllMocks());

it('shows capability results, related agents and embeds the conversation test for the newest agent version', async () => {
  mocks([{ id: u(30), name: '招聘助手', publications: [u(20)], revision: 2 }, { id: u(31), name: '无关助手', publications: [u(99)], revision: 3 }]);
  const tree = await mount();
  const page = html(tree);
  expect(page).toContain('招聘业务 · 业务测试');
  expect(page).toContain('发起招聘');
  expect(page).toContain('已发布');
  expect(page).toContain('未发布');
  expect(page).toContain('已通过');
  expect(page).toContain('招聘助手');
  expect(page).not.toContain('无关助手');
  expect(page).toContain('对话测试已通过');
  expect(page).toContain('已配置');
  const embedded = [...raw(tree)].find(element => element.type === RealAgentRuntimeTest)!;
  expect(embedded.props).toMatchObject({ agentId: u(30), version: u(702), embedded: true });
  expect(page).toContain('自动测试');
  // the automatic test reads the capabilities and business version of the agent version it tests
  const evaluation = [...raw(tree)].find(element => element.type === AgentRoutingPanel)!;
  expect((evaluation.props.version as { id: string }).id).toBe(u(702));
  expect(evaluation.props.name).toBe('招聘助手'); // the agent's name is only the fallback; the panel seeds with the business name when one business is assembled
  expect(page).toContain('未结束的测试流程');
  const unfinished = [...raw(tree)].find(element => element.type === UnfinishedTestInstances)!;
  expect(unfinished.props.businessId).toBe(BUSINESS);
});

it('offers the generate-agent card instead of a conversation test when no agent includes the business', async () => {
  mocks([{ id: u(31), name: '无关助手', publications: [u(99)], revision: 3 }]);
  const tree = await mount();
  const page = html(tree);
  expect(page).toContain('还没有包含这个业务能力的智能体');
  expect(page).toContain('先生成并冻结智能体');
  expect([...raw(tree)].some(element => element.type === RealAgentRuntimeTest)).toBe(false);
});

const twoVersions = () => vi.spyOn(platform.http.businesses, 'versions').mockResolvedValue([
  { id: u(60), business_id: BUSINESS, revision: 4, status: 'Frozen', frozen_at: 'x', blueprint: { capabilities: [{ id: u(10), name: '发起招聘', kind: 'Action' }] } },
  { id: u(61), business_id: BUSINESS, revision: 5, status: 'Frozen', frozen_at: 'x', blueprint: { capabilities: [{ id: u(10), name: '发起招聘', kind: 'Action' }, { id: u(11), name: '新增查询', kind: 'Query' }] } },
] as never);

it('shows the business version named by ?version=, and the newest one without it', async () => {
  mocks([{ id: u(30), name: '招聘助手', publications: [u(20)], revision: 2 }]);
  twoVersions();
  expect(html(await mount())).toContain('最新冻结版本：修订 5');
  h.slots = []; h.location = '/testing/businesses/x?version=' + u(60);
  const page = html(await mount());
  expect(page).toContain('指定业务版本：修订 4');
  expect(page).not.toContain('新增查询');
  expect(page).not.toContain('已改为显示最新冻结版本');
});

it('falls back to the newest version with an amber note when ?version= is not a version of this business', async () => {
  mocks([{ id: u(30), name: '招聘助手', publications: [u(20)], revision: 2 }]);
  twoVersions();
  h.location = '/testing/businesses/x?version=' + u(999);
  const page = html(await mount());
  expect(page).toContain('最新冻结版本：修订 5');
  expect(page).toContain('指定的业务版本不属于这个业务，已改为显示最新冻结版本。');
});
