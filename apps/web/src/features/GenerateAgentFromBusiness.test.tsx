import type { ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { AgentAssemblyClient, type AgentBusinessGroup } from '../data/agent-assembly';
import { ModelApprovalsClient } from '../data/model-approvals';
import { ModelDefaultsClient } from '../data/model-defaults';
import { ModelGovernanceClient } from '../data/model-governance';
import { platform } from '../data/service';
import { GenerateAgentFromBusiness } from './GenerateAgentFromBusiness';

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
  useContext: () => ({ notice: null, blocked: () => false }),
  useId: () => 'test-id',
}));

const u = (n: number) => 'a9300000-0000-4000-8000-' + String(n).padStart(12, '0');
const BUSINESS = u(1);
const group: AgentBusinessGroup = { key: 'k', businessId: BUSINESS, versionId: u(2), hash: 'a'.repeat(64), revision: 3, name: '招聘', purpose: '招聘流程', selectable: true,
  capabilities: [{ publicationId: u(11), candidateId: u(0), capabilityId: u(0), name: '发起招聘', kind: 'Action', version: '1', operation: 'start', semantics: '', sideEffects: '', inputFields: [], outputFields: [], selectable: true }] };
const config = (name: string, ids: string[]) => ({ name, description: '', instruction: '', model_policy: null, publication_ids: ids, extra_knowledge: [], channel_intent: ['web', 'h5'], router: { mode: 'authorized_intent', ambiguous: 'clarify', no_match: 'clarify' } });
const policyRow = (id: string) => ({ id, revision: 4, selected_revision: 4, disabled: false, configuration: { name: '平台策略', scope: 'platform', pool: 'agent_runtime', environment: 'TEST', agent_id: null } });

function text(node: unknown): string {
  if (node === null || node === undefined || typeof node === 'boolean') return '';
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (Array.isArray(node)) return node.map(text).join('');
  if (typeof node === 'object' && 'props' in (node as object)) return text((node as { props: { children?: unknown } }).props.children);
  return '';
}
function* live(node: unknown): Generator<{ type?: unknown; props: Record<string, unknown> }> {
  if (!node || typeof node !== 'object') return;
  if (Array.isArray(node)) { for (const item of node) yield* live(item); return; }
  const element = node as { type?: unknown; props?: Record<string, unknown> };
  if (!element.props) return;
  if (typeof element.type === 'function') { yield* live((element.type as (props: unknown) => unknown)(element.props)); return; }
  yield element as { type?: unknown; props: Record<string, unknown> };
  for (const value of Object.values(element.props)) yield* live(value);
}
const button = (tree: ReactNode, label: string) => [...live(tree)].find(element => element.type === 'button' && text(element.props.children).includes(label))?.props as { disabled?: boolean; onClick?: () => void } | undefined;
const checkbox = (tree: ReactNode) => [...live(tree)].find(element => element.type === 'input' && element.props.type === 'checkbox')?.props as { onChange: (event: { target: { checked: boolean } }) => void } | undefined;
const flush = async () => { for (let i = 0; i < 60; i++) await Promise.resolve(); };
const render = () => { h.cursor = 0; h.effects = []; return GenerateAgentFromBusiness({ businessId: BUSINESS }); };
const html = (tree: ReactNode) => renderToStaticMarkup(<>{tree}</>);
async function mount() { render(); h.effects.forEach(effect => effect()); await flush(); return render(); }

function mocks(over: { existing?: boolean; approval?: Record<string, unknown> | null; policies?: unknown[]; defaultSet?: boolean } = {}) {
  vi.spyOn(AgentAssemblyClient.prototype, 'businesses').mockResolvedValue([group]);
  vi.spyOn(AgentAssemblyClient.prototype, 'list').mockResolvedValue(over.existing ? [{ id: u(20), revision: 1, configuration: config('已有智能体', [u(11)]) }] as never : []);
  vi.spyOn(AgentAssemblyClient.prototype, 'versions').mockResolvedValue([]);
  vi.spyOn(ModelDefaultsClient.prototype, 'defaults').mockResolvedValue({ items: [{ purpose: 'agent_default', registry_id: over.defaultSet === false ? null : u(70), model_name: 'DeepSeek 对话', type_required: 'Chat', status: over.defaultSet === false ? 'unset' : 'set', revision: 1 }] } as never);
  vi.spyOn(ModelGovernanceClient.prototype, 'models').mockResolvedValue([{ id: u(70), revision: 10, configuration: { name: 'DeepSeek 对话' } }] as never);
  vi.spyOn(ModelGovernanceClient.prototype, 'policies').mockResolvedValue((over.policies ?? [policyRow(u(30))]) as never);
  const approval = over.approval === null ? undefined : { status: 'active', purposes: ['agent'], ...(over.approval ?? {}) };
  vi.spyOn(ModelApprovalsClient.prototype, 'get').mockImplementation((async () => { if (!approval) throw new Error('none'); return approval; }) as never);
}
beforeEach(() => { h.slots = []; h.effects = []; vi.spyOn(platform, 'modeFor').mockReturnValue('api'); });
afterEach(() => vi.restoreAllMocks());

it('shows the pre-check and enables 生成智能体 when everything is available', async () => {
  mocks();
  const tree = await mount();
  const page = html(tree);
  expect(page).toContain('发起招聘');
  expect(page).toContain('DeepSeek 对话（已批准智能体用途）');
  expect(page).toContain('平台策略 · 修订 4');
  expect(page).toContain('网页、移动网页');
  expect(button(tree, '生成智能体')?.disabled).toBe(false);
});

it('blocks with the matching explanation for a missing default, an unapproved model and a missing parent policy', async () => {
  mocks({ defaultSet: false });
  let tree = await mount();
  expect(html(tree)).toContain('请先在系统设置 → 模型配置中设置默认智能体模型');
  expect(button(tree, '生成智能体')?.disabled).toBe(true);
  vi.restoreAllMocks(); h.slots = []; vi.spyOn(platform, 'modeFor').mockReturnValue('api');
  mocks({ approval: { status: 'reapproval_required' } });
  tree = await mount();
  expect(html(tree)).toContain('批准人已停用或失去权限，需重新批准');
  expect(html(tree)).toContain('前往模型配置');
  expect(button(tree, '生成智能体')?.disabled).toBe(true);
  vi.restoreAllMocks(); h.slots = []; vi.spyOn(platform, 'modeFor').mockReturnValue('api');
  mocks({ policies: [] });
  tree = await mount();
  expect(html(tree)).toContain('需要管理员先建立平台智能体模型策略');
  expect(button(tree, '生成智能体')?.disabled).toBe(true);
});

it('requires a choice among several parent policies', async () => {
  mocks({ policies: [policyRow(u(30)), policyRow(u(31))] });
  const tree = await mount();
  expect(html(tree)).toContain('请选择上级平台策略');
  expect(button(tree, '生成智能体')?.disabled).toBe(true);
});

it('gates on the duplicate confirmation when an agent already contains the business', async () => {
  mocks({ existing: true });
  let tree = await mount();
  expect(html(tree)).toContain('已有智能体「已有智能体」包含该业务');
  expect(button(tree, '生成智能体')?.disabled).toBe(true);
  checkbox(tree)!.onChange({ target: { checked: true } });
  tree = render();
  expect(button(tree, '生成智能体')?.disabled).toBe(false);
});

it('runs the five steps through the clients and offers the test and view links', async () => {
  mocks();
  const agentId = u(100);
  let revision = 1, configuration = config('招聘', []);
  vi.spyOn(AgentAssemblyClient.prototype, 'create').mockImplementation((async (value: typeof configuration) => { configuration = value; return { id: agentId, revision, configuration }; }) as never);
  vi.spyOn(AgentAssemblyClient.prototype, 'get').mockImplementation((async () => ({ id: agentId, revision, configuration })) as never);
  vi.spyOn(AgentAssemblyClient.prototype, 'save').mockImplementation((async (_id: string, _expected: number, value: typeof configuration) => { configuration = value; revision += 1; return { id: agentId, revision, configuration }; }) as never);
  const savePolicy = vi.spyOn(ModelGovernanceClient.prototype, 'save').mockResolvedValue({ id: u(200), revision: 1 } as never);
  const freeze = vi.spyOn(AgentAssemblyClient.prototype, 'freeze').mockResolvedValue({ id: u(300), agent_id: agentId, revision } as never);
  let tree = await mount();
  button(tree, '生成智能体')!.onClick!();
  await flush();
  tree = render();
  const page = html(tree);
  for (const label of ['创建智能体：完成', '加入业务能力：完成', '建立模型策略：完成', '绑定模型策略：完成', '生成测试版本：完成']) expect(page).toContain(label);
  expect(savePolicy.mock.calls[0][1]).toMatchObject({ scope: 'agent', bindings: { fast: { resource_id: u(70), version: '10' } } });
  expect(savePolicy.mock.calls[0][2]).toBe('由业务「招聘」一键生成');
  expect(freeze).toHaveBeenCalledWith(agentId, 3);
  expect(page).toContain('前往测试智能体');
  expect(page).toContain('查看智能体');
});
