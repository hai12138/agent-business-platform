import { renderToStaticMarkup } from 'react-dom/server';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { access } from '../data/access';
import type { BusinessVersion } from '../data/business-modeling-contract';
import { BusinessTestPublicationClient } from '../data/business-test-publication';
import { AttachmentClient } from '../data/attachments';
import { ContentClient } from '../data/content';
import { runtimeClient } from '../data/runtime-client';
import { platform } from '../data/service';
import { PublishAllCapabilities, buildPublishAllDeps, publishError } from './PublishAllCapabilities';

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
  useMemo: (factory: () => unknown) => factory(),
  useContext: () => ({ notice: null, blocked: () => false }),
  useId: () => 'test-id',
}));

const u = (n: number) => 'a9100000-0000-4000-8000-' + String(n).padStart(12, '0');
const ME = u(900), BUSINESS = u(1), VERSION = u(2), ROLE_A = u(101), ROLE_B = u(102);
const validation = { minimum: null, maximum: null, min_length: null, max_length: null, choices: [] };
function version(): BusinessVersion {
  const requirement = { scope: 'all', action: 'action', resource_ids: [], resource_type: 'business_capability', workflow_operation: 'start', any_of_roles: [{ resource_id: ROLE_A, version: '1' }] };
  return {
    id: VERSION, business_id: BUSINESS, revision: 3, status: 'Frozen', integrity_hash: 'a'.repeat(64), dependencies: [],
    blueprint: {
      schema_version: '4',
      workflow: { id: u(5), revision: 1, bpmn_xml: '<d/>', nodes: [{ id: u(10), name: '审批', kind: 'human_task' }] },
      fields: [{ id: u(30), name: '姓名', field_type: 'text', required: true, validation, classification: 'Internal', source: { kind: 'PlatformOwned', source: null, external_key: null, sync_direction: null }, egress_policy: null, code: null }],
      ui_fields: [{ field_id: u(30), label: '姓名', section: 'x', order: 0, visible: true, editable: true, node_ids: [] }],
      capabilities: [{ id: u(200), kind: 'Action', name: '发起「测试」', intent: 'sync', version: '1.0.0', semantics: '', input_fields: [u(30)], side_effects: [], output_fields: [], authorization_requirement: requirement, capability_requirement_ids: [] }],
      runtime_definition: { human_tasks: [{ node_id: u(10), assignment: { mode: 'pool', user_ids: [], scope: { role_ids: [ROLE_A, ROLE_B], organization_unit_ids: [] } }, actions: [{ action: 'approve', actor: 'assignee', outcome: null, target_node_id: null, confirmation: true }], forbid_self_approval: false, editable_field_ids: [] }], status_mappings: [] },
    },
  } as unknown as BusinessVersion;
}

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
const buttons = (tree: ReactNode, label: string) => [...live(tree)].filter(element => element.type === 'button' && text(element.props.children).includes(label)).map(element => element.props as { disabled?: boolean; onClick?: () => void });
const checkbox = (tree: ReactNode) => [...live(tree)].find(element => element.type === 'input' && element.props.type === 'checkbox')!.props as { checked: boolean; onChange: (event: { target: { checked: boolean } }) => void };
const flush = async () => { for (let i = 0; i < 40; i++) await Promise.resolve(); };
const render = () => { h.cursor = 0; h.effects = []; return PublishAllCapabilities({ businessId: BUSINESS, versionId: VERSION }); };
const html = (tree: ReactNode) => renderToStaticMarkup(<>{tree}</>);

let held: Record<string, boolean>;
let assign: ReturnType<typeof vi.fn>;
beforeEach(() => {
  h.slots = []; h.effects = [];
  held = { [ROLE_A]: false, [ROLE_B]: false };
  vi.spyOn(platform.http.businesses, 'versions').mockResolvedValue([version()]);
  vi.spyOn(platform.http.businesses, 'resources').mockResolvedValue([{ id: ROLE_A, name: '审核员' }, { id: ROLE_B, name: '复核员' }] as never);
  vi.spyOn(access, 'session').mockResolvedValue({ subject_id: ME, subject_type: 'human' } as never);
  vi.spyOn(BusinessTestPublicationClient.prototype, 'list').mockResolvedValue([]);
  vi.spyOn(runtimeClient, 'deployments').mockResolvedValue([]);
  vi.spyOn(platform.http, 'roleAssignments').mockImplementation((async (_module: string, id: string) => held[id] ? [{ status: 'active', platform_user_id: ME }] : []) as never);
  assign = vi.fn(async (_module: string, id: string) => { held[id] = true; return {}; });
  vi.spyOn(platform.http, 'assignRole').mockImplementation(assign as never);
});
afterEach(() => vi.restoreAllMocks());

async function mount() {
  render(); h.effects.forEach(effect => effect()); await flush();
  return render();
}

it('shows the pre-check plan with test-data labels and the permanence warning', async () => {
  const page = html(await mount());
  expect(page).toContain('一键发布全部能力');
  expect(page).toContain('发起「测试」');
  expect(page).toContain('发起业务');
  expect(page).toContain('将自动创建此版本的测试部署');
  expect(page).toContain('主流程 1 条（通过路径）+ 独立实例 0 条');
  expect(page).toContain('以下均为测试数据');
  expect(page).toContain('测试流程、待办和填写的数据会保留在测试环境，目前无法删除。');
  expect(page).toContain('我确认按以上计划在测试环境执行测试并发布这些能力');
});

it('blocks the run while roles are missing and assigns them through the existing API on click', async () => {
  let tree = await mount();
  expect(html(tree)).toContain('你尚未持有');
  checkbox(tree).onChange({ target: { checked: true } });
  tree = render();
  expect(buttons(tree, '开始一键发布')[0].disabled).toBe(true);
  buttons(tree, '为我分配所需业务角色')[0].onClick!();
  await flush();
  expect(assign.mock.calls.map(call => [call[0], call[1], call[2]])).toEqual([['business-roles', ROLE_A, ME], ['business-roles', ROLE_B, ME]]);
  h.effects.forEach(effect => effect()); await flush();
  tree = render();
  expect(html(tree)).toContain('你已持有');
  expect(buttons(tree, '为我分配所需业务角色')).toHaveLength(0);
  expect(buttons(tree, '开始一键发布')[0].disabled).toBe(false);
});

it('requires the confirmation checkbox before the run can start', async () => {
  held[ROLE_A] = held[ROLE_B] = true;
  let tree = await mount();
  expect(checkbox(tree).checked).toBe(false);
  expect(buttons(tree, '开始一键发布')[0].disabled).toBe(true);
  checkbox(tree).onChange({ target: { checked: true } });
  tree = render();
  expect(buttons(tree, '开始一键发布')[0].disabled).toBe(false);
  expect(buttons(tree, '前往装配智能体')).toHaveLength(0);
});

it('creates a test deployment when none exists, then waits until it is ready', async () => {
  const receipt = vi.fn(async () => ({ state: 'succeeded', id: 'c1', error_code: null }));
  const deploy = vi.spyOn(runtimeClient.repository, 'deploy').mockResolvedValue({ id: 'c1' } as never);
  vi.spyOn(runtimeClient.repository, 'receipt').mockImplementation(receipt as never);
  const deployments = vi.spyOn(runtimeClient, 'deployments');
  deployments.mockResolvedValueOnce([]).mockResolvedValueOnce([{ id: 'd1', version_id: VERSION, ready: false }] as never).mockResolvedValue([{ id: 'd1', version_id: VERSION, ready: true }] as never);
  const deps = buildPublishAllDeps({ version: version(), ownerId: ME, client: new BusinessTestPublicationClient(platform.http), data: [], wait: 0 }, () => undefined);
  await expect(deps.ensureDeployment()).resolves.toBe('d1');
  expect(deploy).toHaveBeenCalledTimes(1);
  expect(deploy.mock.calls[0].slice(0, 2)).toEqual([BUSINESS, VERSION]);
  expect(String(deploy.mock.calls[0][2])).toMatch(/^publish-all-deploy-/);

  deploy.mockClear();
  deployments.mockReset().mockResolvedValue([{ id: 'd2', version_id: VERSION, ready: true }] as never);
  await expect(deps.ensureDeployment()).resolves.toBe('d2');
  expect(deploy).not.toHaveBeenCalled();
});

it('reports readable errors without raw codes', () => {
  expect(publishError(new Error('测试流程没有走到「驳回」所在的步骤。'))).toBe('测试流程没有走到「驳回」所在的步骤。');
  expect(publishError('x')).toContain('结果待核实');
});

const detail = (tasks: unknown[], state = 'running') => ({ summary: { workflow_state: state }, tasks }) as never;

it('stops with a readable reason at an unassignable task and does not wait for it', async () => {
  const deps = buildPublishAllDeps({ version: version(), ownerId: ME, client: new BusinessTestPublicationClient(platform.http), data: [], wait: 0 }, () => undefined);
  const read = vi.spyOn(runtimeClient, 'detail').mockResolvedValue(detail([{ id: u(5), node_id: 'n1', state: 'intervention_required', error_code: 'required_human_unavailable', pending_command_id: null, revision: 1 }]));
  await expect(deps.openTask(u(7))).rejects.toThrow(/指定的处理人当前不可用/);
  expect(read).toHaveBeenCalledTimes(1);
});

it('ends only for completed or cancelled instances and otherwise reports the missing task', async () => {
  const deps = buildPublishAllDeps({ version: version(), ownerId: ME, client: new BusinessTestPublicationClient(platform.http), data: [], wait: 0 }, () => undefined);
  const read = vi.spyOn(runtimeClient, 'detail');
  read.mockResolvedValue(detail([], 'completed'));
  await expect(deps.openTask(u(7))).resolves.toBeUndefined();
  read.mockResolvedValue(detail([], 'cancelled'));
  await expect(deps.openTask(u(7))).resolves.toBeUndefined();
  read.mockResolvedValue(detail([], 'running'));
  await expect(deps.openTask(u(7))).rejects.toThrow(/没有产生下一个待办/);
});

describe_file_fields();
function describe_file_fields() {
  const FILE = u(31), INSTANCE = u(77), ATTACHMENT = u(88);
  const withFile = () => {
    const base = version();
    const blueprint = base.blueprint as unknown as { fields: unknown[]; ui_fields: unknown[]; capabilities: { input_fields: string[] }[]; runtime_definition: { human_tasks: { editable_field_ids?: string[] }[] } };
    blueprint.fields.push({ id: FILE, name: '简历附件', field_type: 'file', required: true, validation, classification: 'Internal', source: { kind: 'PlatformOwned', source: null, external_key: null, sync_direction: null }, egress_policy: null, code: null });
    blueprint.ui_fields.push({ field_id: FILE, label: '简历附件', section: 'x', order: 1, visible: true, editable: true, node_ids: [] });
    blueprint.capabilities[0].input_fields.push(FILE);
    return base;
  };
  const taskView = () => ({ task: { id: u(60), nodeId: u(10), state: 'assigned' as const, revision: 3 }, actions: [{ action: 'approve' as const, enabled: true }], editableFieldIds: [u(30), FILE], instanceId: INSTANCE });
  const build = () => buildPublishAllDeps({ version: withFile(), ownerId: ME, client: new BusinessTestPublicationClient(platform.http), data: [], wait: 0 }, () => undefined);
  function attachmentMocks(media: string[] = ['text/plain', 'text/markdown']) {
    vi.spyOn(ContentClient.prototype, 'capabilities').mockResolvedValue({ media_types: media } as never);
    vi.spyOn(AttachmentClient.prototype, 'currentRevision').mockResolvedValue(5);
    const upload = vi.spyOn(AttachmentClient.prototype, 'upload').mockResolvedValue(undefined as never);
    const attach = vi.spyOn(AttachmentClient.prototype, 'attach').mockResolvedValue(undefined as never);
    const page = vi.spyOn(AttachmentClient.prototype, 'page').mockResolvedValue([{ id: ATTACHMENT, purpose: '测试-简历附件', state: 'attached' }] as never);
    return { upload, attach, page };
  }

  it('uploads 测试-简历附件.txt, attaches it and sends its id on the ordinary task path', async () => {
    const mocks = attachmentMocks();
    const action = vi.spyOn(runtimeClient.repository, 'action').mockResolvedValue({ id: 'c1' } as never);
    vi.spyOn(runtimeClient.repository, 'receipt').mockResolvedValue({ state: 'succeeded', id: 'c1', error_code: null } as never);
    const deps = build();
    await deps.plainTask(taskView(), 'approve', 'key-1');
    const [file, caps, revision] = mocks.upload.mock.calls[0] as unknown as [File, { media_types: string[] }, number];
    expect(file.name).toBe('测试-简历附件.txt');
    expect(file.type).toBe('text/plain');
    expect(await file.text()).toBe('Agent业务产出平台一键发布测试生成的示例文件，仅用于测试环境。');
    expect(revision).toBe(5);
    expect(caps.media_types).toContain('text/plain');
    expect(mocks.attach).toHaveBeenCalledWith('测试-简历附件');
    const body = action.mock.calls[0][1] as { fields: Record<string, unknown>; action: string };
    expect(body.action).toBe('approve');
    expect(body.fields[FILE]).toBe(ATTACHMENT);
    await deps.plainTask(taskView(), 'approve', 'key-2');
    expect(mocks.upload).toHaveBeenCalledTimes(1);
  });

  it('sends the same attachment id through the capability task test', async () => {
    const mocks = attachmentMocks();
    const intent = { id: 'intent-1' };
    const submit = vi.fn(async () => intent);
    const actionClient = vi.spyOn(BusinessTestPublicationClient.prototype, 'action').mockReturnValue({ submit } as never);
    vi.spyOn(BusinessTestPublicationClient.prototype, 'prepare').mockResolvedValue({ id: 'cand-1', declaration: { input_fields: [u(30), FILE] } } as never);
    vi.spyOn(BusinessTestPublicationClient.prototype, 'receipt').mockResolvedValue({ state: 'succeeded', id: 'c1', error_code: null } as never);
    vi.spyOn(BusinessTestPublicationClient.prototype, 'evidence').mockResolvedValue({ state: 'passed' } as never);
    const deps = build();
    const candidate = await deps.prepare({ capabilityId: u(200), operation: 'start', nodeId: null, taskAction: null } as never);
    await deps.taskTest(candidate, taskView(), 'approve', 'key-3');
    expect(mocks.upload).toHaveBeenCalledTimes(1);
    const input = actionClient.mock.calls[0][2] as { fields: Record<string, unknown>; kind: string };
    expect(input.kind).toBe('task_action');
    expect(input.fields[FILE]).toBe(ATTACHMENT);
  });

  it('sends the resolved target user on a parameterized action test', async () => {
    const intent = { id: 'intent-2' };
    const submit = vi.fn(async () => intent);
    const actionClient = vi.spyOn(BusinessTestPublicationClient.prototype, 'action').mockReturnValue({ submit } as never);
    vi.spyOn(BusinessTestPublicationClient.prototype, 'prepare').mockResolvedValue({ id: 'cand-1', declaration: { input_fields: [] } } as never);
    vi.spyOn(BusinessTestPublicationClient.prototype, 'receipt').mockResolvedValue({ state: 'succeeded', id: 'c1', error_code: null } as never);
    vi.spyOn(BusinessTestPublicationClient.prototype, 'evidence').mockResolvedValue({ state: 'passed' } as never);
    const deps = build();
    const candidate = await deps.prepare({ capabilityId: u(200), operation: 'start', nodeId: null, taskAction: null } as never);
    await deps.taskTest(candidate, taskView(), 'transfer', 'key-9', u(90));
    const input = actionClient.mock.calls[0][2] as { action: string; target_user_id: string | null };
    expect(input.action).toBe('transfer');
    expect(input.target_user_id).toBe(u(90));
  });

  it('does not upload for claim, and fails the step in Chinese when text/plain is not allowed', async () => {
    const mocks = attachmentMocks(['application/pdf']);
    vi.spyOn(runtimeClient.repository, 'action').mockResolvedValue({ id: 'c1' } as never);
    vi.spyOn(runtimeClient.repository, 'receipt').mockResolvedValue({ state: 'succeeded', id: 'c1', error_code: null } as never);
    const deps = build();
    await deps.plainTask({ ...taskView(), actions: [{ action: 'claim' as const, enabled: true }] }, 'claim', 'key-4');
    expect(mocks.upload).not.toHaveBeenCalled();
    await expect(deps.plainTask(taskView(), 'approve', 'key-5')).rejects.toThrow('当前环境不允许上传纯文本测试文件，无法自动填写附件字段「简历附件」。');
    expect(mocks.upload).not.toHaveBeenCalled();
  });
}
