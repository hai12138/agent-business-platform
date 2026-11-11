import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import type { ReactNode } from 'react';
import { adaptBusiness, realBlueprint } from '../data/business-api';
import type { BusinessVersion, Readiness } from '../data/business-modeling-contract';
import { businessWorkspace } from '../data/business-workspace';
import { access, accessToken } from '../data/access';
import { platform } from '../data/service';
import { BusinessWizard } from './BusinessWizard';
import { CapabilitiesStep, CompleteStep, ProcessStep, ResourcesStep, type WizardContext } from './BusinessWizardSteps';
import type { useAnalystInterview } from './useAnalystInterview';

const h = vi.hoisted(() => ({
  slots: [] as unknown[], cursor: 0,
  effects: [] as (() => void | (() => void))[],
  interview: {} as Record<string, unknown>,
  questions: {} as Record<string, unknown>,
  ui: {} as Record<string, unknown>,
  subjectId: undefined as string | undefined,
}));

vi.mock('react', async original => ({
  ...await original<typeof import('react')>(),
  useState: (initial: unknown) => {
    const i = h.cursor++;
    if (!(i in h.slots)) h.slots[i] = initial;
    return [h.slots[i], (value: unknown) => { h.slots[i] = typeof value === 'function' ? (value as (v: unknown) => unknown)(h.slots[i]) : value; }];
  },
  useRef: (initial: unknown) => { const i = h.cursor++; if (!(i in h.slots)) h.slots[i] = { current: initial }; return h.slots[i]; },
  useEffect: (effect: () => void | (() => void)) => h.effects.push(effect),
  useLayoutEffect: (effect: () => void | (() => void)) => h.effects.push(effect),
  useContext: () => ({ notice: null, blocked: () => false }),
  useId: () => 'test-id',
  useMemo: (factory: () => unknown, deps: unknown[]) => {
    const i = h.cursor++;
    const previous = h.slots[i] as { deps: unknown[]; value: unknown } | undefined;
    if (previous && deps && previous.deps.length === deps.length && deps.every((dep, index) => Object.is(dep, previous.deps[index]))) return previous.value;
    const value = factory();
    h.slots[i] = { deps: [...(deps ?? [])], value };
    return value;
  },
  useCallback: (fn: unknown, deps: unknown[]) => {
    const i = h.cursor++;
    const previous = h.slots[i] as { deps: unknown[]; value: unknown } | undefined;
    if (previous && deps && previous.deps.length === deps.length && deps.every((dep, index) => Object.is(dep, previous.deps[index]))) return previous.value;
    h.slots[i] = { deps: [...(deps ?? [])], value: fn };
    return fn;
  },
  useSyncExternalStore: (_subscribe: unknown, snapshot: () => unknown) => snapshot(),
}));
vi.mock('./useAnalystInterview', () => ({ useAnalystInterview: () => h.interview }));
vi.mock('./useAnalystQuestions', () => ({ useAnalystQuestions: () => h.questions }));
vi.mock('./BusinessWorkspace', () => ({ useInterviewActions: () => h.ui }));
vi.mock('../data/hooks', () => ({ useBusinessRecords: () => ({ rows: [], reload: () => undefined, loading: false, error: '' }), useRecords: () => ({ rows: [], reload: () => undefined, loading: false, error: '' }) }));
vi.mock('../data/use-current-subject', () => ({ useCurrentSubjectId: () => h.subjectId }));
vi.mock('./BusinessAgentShared', () => ({ BlueprintProjection: () => null }));

const id = (n: number) => 'a8900000-0000-4000-8000-' + String(n).padStart(12, '0');
const OWNER = id(3), OTHER = id(9), BUSINESS = id(1), CONVERSATION = id(7);

function wireBlueprint(overrides: Record<string, unknown> = {}) {
  return {
    schema_version: '4',
    metadata: { name: '费用报销', purpose: '员工报销流程' },
    workflow: {
      id: id(10), revision: 1, bpmn_xml: '<definitions/>',
      nodes: [
        { id: id(11), name: '发起申请', kind: 'start', role_requirement_id: null, capability_requirement_id: null, permission_policy: null, knowledge_needs: [], role_need: null, capability_need: null },
        { id: id(12), name: '部门审批', kind: 'human_task', role_requirement_id: null, capability_requirement_id: null, permission_policy: null, knowledge_needs: [], role_need: '部门主管', capability_need: null },
        { id: id(13), name: '财务复核', kind: 'human_task', role_requirement_id: null, capability_requirement_id: null, permission_policy: null, knowledge_needs: ['报销制度'], role_need: '财务专员', capability_need: null },
        { id: id(14), name: '结束', kind: 'end', role_requirement_id: null, capability_requirement_id: null, permission_policy: null, knowledge_needs: [], role_need: null, capability_need: null },
      ],
    },
    fields: [
      { id: id(20), name: '报销金额', code: null, field_type: 'decimal', required: true, validation: { minimum: null, maximum: null, min_length: null, max_length: null, choices: [] }, classification: 'Internal', source: { kind: 'PlatformOwned', source: null, external_key: null, sync_direction: null }, egress_policy: null },
    ],
    ui_fields: [{ field_id: id(20), label: '报销金额', section: '基本', order: 1, visible: true, editable: true, node_ids: [id(12)] }],
    rules: [], statuses: [], transitions: [],
    requirements: [
      { id: id(50), kind: 'business_role', description: '部门主管', source_node_id: id(12), origin: 'business_interview', mandatory: true, confirmed: true },
      { id: id(51), kind: 'knowledge_asset', description: '报销制度', source_node_id: id(13), origin: 'blueprint_analysis', mandatory: true, confirmed: true },
    ],
    bindings: [],
    configuration: { plugins: [], triggers: [], sla: [], notifications: [], metrics: [], views: [] },
    permission_policies: [], capabilities: [],
    runtime_definition: {
      human_tasks: [
        { node_id: id(12), assignment: { mode: 'pool', user_ids: [] }, actions: [{ action: 'approve', actor: 'assignee', outcome: null, target_node_id: null, confirmation: true }], forbid_self_approval: false, editable_field_ids: [id(20)] },
        { node_id: id(13), assignment: { mode: 'pool', user_ids: [] }, actions: [{ action: 'complete', actor: 'assignee', outcome: null, target_node_id: null, confirmation: true }], forbid_self_approval: false, editable_field_ids: [] },
      ],
      status_mappings: [],
    },
    ...overrides,
  };
}

function draftRecord(revision = 3, overrides: Record<string, unknown> = {}) {
  return adaptBusiness({ id: BUSINESS, draft_id: id(2), owner_id: OWNER, revision, blueprint: wireBlueprint(overrides), created_at: '2026-10-14T00:00:00Z', updated_at: '2026-10-14T00:00:00Z' });
}
const EMPTY_DRAFT = adaptBusiness({ id: BUSINESS, draft_id: id(2), owner_id: OWNER, revision: 1, blueprint: { schema_version: '4', metadata: { name: '新业务', purpose: '' }, workflow: null, fields: [], ui_fields: [], rules: [], statuses: [], transitions: [], requirements: [], bindings: [], configuration: { plugins: [], triggers: [], sla: [], notifications: [], metrics: [], views: [] }, permission_policies: [], capabilities: [], runtime_definition: { human_tasks: [], status_mappings: [] } }, created_at: '2026-10-14T00:00:00Z', updated_at: '2026-10-14T00:00:00Z' });

function interviewState(overrides: Record<string, unknown> = {}) {
  return {
    api: true, loading: false, error: '', busy: false, waiting: false, messages: [], roles: [],
    models: [{ id: 'm1', configuration: { name: '业务分析模型', model_id: 'analyst-x' } }],
    modelId: 'm1', modelQualification: { runtime_eligible: true, analyst_execution_profile: 'business-analyst-max/1' },
    modelError: '', modelLoading: false,
    sendBlocked: false, inputBlocked: false, canContinue: false, canStartNewRound: false, canEndTurn: false,
    dispatchIssue: false, readIssue: false, pollingPaused: false, executionStatus: undefined, reading: false,
    readFeedback: undefined, historicalRoundReleased: false,
    send: vi.fn(async () => true), decide: vi.fn(async () => true), bindRole: vi.fn(),
    readAnalysis: vi.fn(), continueAnalysis: vi.fn(), startNewRound: vi.fn(), endCurrentTurn: vi.fn(), setModelId: vi.fn(), setDraft: vi.fn(),
    sessionKey: 'test-session',
    conversation: { id: CONVERSATION, business_id: BUSINESS, owner_id: OWNER, revision: 1, status: 'active' },
    draft: draftRecord(), turn: undefined, proposal: undefined,
    analyst: { resources: vi.fn(), readiness: vi.fn(), bind: vi.fn(), freeze: vi.fn() },
    ...overrides,
  };
}

function ctxFor(draft = draftRecord(), over: Partial<WizardContext> = {}): WizardContext {
  const definition = realBlueprint(draft);
  return {
    interview: h.interview as unknown as ReturnType<typeof useAnalystInterview>,
    draft, definition,
    blueprint: businessWorkspace.blueprint(draft),
    roles: [], capabilities: [], readOnly: false,
    ui: h.ui as unknown as WizardContext['ui'],
    readiness: undefined, readinessError: '', refreshReadiness: () => undefined,
    goStep: vi.fn(), input: '', setInput: vi.fn(),
    ...over,
  };
}

function textOf(node: unknown): string {
  if (node === null || node === undefined || typeof node === 'boolean') return '';
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (Array.isArray(node)) return node.map(textOf).join('');
  if (typeof node === 'object' && 'props' in (node as object)) return textOf((node as { props: { children?: unknown } }).props.children);
  return '';
}
function* walkRaw(node: unknown): Generator<{ type?: unknown; props: Record<string, unknown> }> {
  if (!node || typeof node !== 'object') return;
  if (Array.isArray(node)) { for (const item of node) yield* walkRaw(item); return; }
  const element = node as { type?: unknown; props?: Record<string, unknown> };
  if (!element.props) return;
  yield element as { type?: unknown; props: Record<string, unknown> };
  for (const value of Object.values(element.props)) yield* walkRaw(value);
}
/** Walk that invokes function components so Table cells, modals and nested cards expose their buttons. */
function* walkLive(node: unknown): Generator<{ type?: unknown; props: Record<string, unknown> }> {
  if (!node || typeof node !== 'object') return;
  if (Array.isArray(node)) { for (const item of node) yield* walkLive(item); return; }
  const element = node as { type?: unknown; props?: Record<string, unknown> };
  if (!element.props) return;
  if (typeof element.type === 'function') { yield* walkLive((element.type as (props: unknown) => unknown)(element.props)); return; }
  yield element as { type?: unknown; props: Record<string, unknown> };
  for (const value of Object.values(element.props)) yield* walkLive(value);
}
function findType(tree: ReactNode, type: unknown) {
  for (const element of walkRaw(tree)) if (element.type === type) return element;
  return undefined;
}
function stepButtons(tree: ReactNode) {
  const found: { label: string; disabled?: boolean; current?: string; onClick?: () => void }[] = [];
  for (const element of walkRaw(tree)) {
    const className = element.props.className;
    if (typeof className === 'string' && className.includes('business-wizard-step') && typeof element.props.onClick === 'function') {
      found.push({ label: textOf(element.props.children).trim(), disabled: element.props.disabled as boolean | undefined, current: element.props['aria-current'] as string | undefined, onClick: element.props.onClick as () => void });
    }
  }
  return found;
}
function rawButtons(tree: ReactNode, label: string) {
  const found: Record<string, unknown>[] = [];
  for (const element of walkRaw(tree)) {
    if (typeof element.props.onClick === 'function' && textOf(element.props.children).includes(label)) found.push(element.props);
  }
  return found;
}
function buttons(tree: ReactNode, label: string) {
  const found: { onClick?: () => void; disabled?: boolean; children?: unknown }[] = [];
  for (const element of walkLive(tree)) {
    if (element.type === 'button' && typeof element.props.onClick === 'function' && textOf(element.props.children).includes(label)) {
      found.push(element.props as { onClick?: () => void; disabled?: boolean; children?: unknown });
    }
  }
  return found;
}
async function flush() { for (let i = 0; i < 30; i++) await Promise.resolve(); }
function render<T>(component: () => T): T { h.cursor = 0; h.effects = []; return component(); }
/** Reset the hook realm before rendering a different component tree in the same test. */
function fresh() { h.slots = []; h.cursor = 0; h.effects = []; }
function html(tree: ReactNode) { return renderToStaticMarkup(<>{tree}</>); }

beforeEach(() => {
  h.slots = []; h.effects = []; h.subjectId = OWNER;
  h.interview = interviewState();
  h.questions = { draft: undefined, message: undefined, current: () => false, answer: vi.fn(), show: vi.fn() };
  h.ui = { current: () => true, run: (job: () => Promise<unknown>) => job(), available: true };
  accessToken.accept('synthetic-wizard-owner', 600);
  vi.spyOn(platform, 'modeFor').mockReturnValue('api');
});
afterEach(() => { vi.restoreAllMocks(); accessToken.clear(); });

function analystMocks() {
  return h.interview.analyst as { resources: ReturnType<typeof vi.fn>; readiness: ReturnType<typeof vi.fn>; bind: ReturnType<typeof vi.fn>; freeze: ReturnType<typeof vi.fn> };
}

it('gates later steps until a workflow or pending proposal exists and derives the resume step', () => {
  h.interview = interviewState({ draft: EMPTY_DRAFT });
  fresh();
  const emptyTree = render(() => BusinessWizard());
  const emptySteps = stepButtons(emptyTree);
  expect(emptySteps.map(step => step.label)).toEqual(['1 描述业务', '2 确认流程', '3 角色和资源', '4 能力列表', '完成']);
  expect(emptySteps.map(step => step.disabled)).toEqual([false, true, true, true, true]);
  expect(emptySteps[0].current).toBe('step');
  expect(rawButtons(emptyTree, '下一步')[0]?.disabled).toBe(true);
  expect(rawButtons(emptyTree, '完成检查')[0]?.disabled).toBe(true);
  expect(rawButtons(emptyTree, '业务设计器')).toHaveLength(1);
  expect(findType(emptyTree, ResourcesStep)).toBeUndefined();
  expect([...walkRaw(emptyTree)].some(element => typeof element.type === 'function' && 'interview' in element.props)).toBe(true);

  fresh();
  h.interview = interviewState({ draft: draftRecord() });
  const midTree = render(() => BusinessWizard());
  const midSteps = stepButtons(midTree);
  expect(midSteps.map(step => step.disabled)).toEqual([false, false, false, false, false]);
  expect(midSteps.find(step => step.label === '3 角色和资源')?.current).toBe('step');
  expect(findType(midTree, ResourcesStep)).toBeDefined();
  expect(findType(midTree, ProcessStep)).toBeUndefined();
});

it('lands on the process step with a readable change summary when a proposal is pending', () => {
  const draft = draftRecord();
  const base = realBlueprint(draft);
  const workflow = base.workflow;
  const proposed = workflow
    ? { ...base, workflow: { ...workflow, nodes: [...workflow.nodes, { id: id(70), name: '主管复核', kind: 'human_task', role_requirement_id: null, capability_requirement_id: null, permission_policy: null, knowledge_needs: [], role_need: '部门主管', capability_need: null, execution_mode: 'internal', precondition_rule_id: null }] } }
    : base;
  h.interview = interviewState({
    draft,
    proposal: { id: id(80), status: 'pending', base_revision: draft.revision, proposed, interview: { statement: '把部门审批拆成初审与复核。' } },
  });
  const tree = render(() => BusinessWizard());
  const step = findType(tree, ProcessStep);
  expect(step).toBeDefined();
  fresh();
  const page = html(render(() => ProcessStep({ ctx: (step!.props as { ctx: WizardContext }).ctx })));
  expect(page).toContain('本次变更');
  expect(page).toContain('把部门审批拆成初审与复核。');
  expect(page).toContain('新增步骤「主管复核」');
  expect(page).toContain('接受本次变更');
  expect(page).toContain('退回修改');
});

it('navigates between enabled steps through the stepper', () => {
  h.interview = interviewState({ draft: draftRecord() });
  let tree = render(() => BusinessWizard());
  expect(stepButtons(tree).find(step => step.label === '3 角色和资源')?.current).toBe('step');
  const processButton = stepButtons(tree).find(step => step.label === '2 确认流程');
  expect(processButton?.disabled).toBe(false);
  processButton!.onClick!();
  tree = render(() => BusinessWizard());
  expect(stepButtons(tree).find(step => step.label === '2 确认流程')?.current).toBe('step');
  const step = findType(tree, ProcessStep);
  expect(step).toBeDefined();
  fresh();
  const page = html(render(() => ProcessStep({ ctx: (step!.props as { ctx: WizardContext }).ctx })));
  expect(page).toContain('流程步骤');
  expect(page).toContain('需要的资料');
});

it('confirms a pending proposal through the existing decide path and rejects with a reason handoff', async () => {
  const draft = draftRecord();
  const proposed = realBlueprint(draft);
  h.interview = interviewState({
    draft,
    proposal: { id: id(80), status: 'pending', base_revision: draft.revision, proposed, interview: { statement: '调整流程。' } },
  });
  const goStep = vi.fn();
  const ctx = ctxFor(draft, { goStep });
  let tree = render(() => ProcessStep({ ctx }));
  buttons(tree, '接受本次变更')[0].onClick!();
  expect(h.interview.decide).toHaveBeenCalledWith(true);

  const rejectButtons = buttons(tree, '退回修改');
  rejectButtons[0].onClick!();
  tree = render(() => ProcessStep({ ctx }));
  expect(html(tree)).toContain('退回本次变更');
  buttons(tree, '确认退回')[0].onClick!();
  await flush();
  expect(h.interview.decide).toHaveBeenCalledWith(false);
  expect(goStep).toHaveBeenCalledWith('describe');
});

it('lists every requirement with kind, step, mandatory flag and resolution state', async () => {
  const draft = draftRecord();
  const roleResource = { id: id(90), kind: 'business_role', name: '部门主管', version: '2.0.0', usable: true, published: true, coverage: [], validity_verified: true, access_verified: true, evidence_origin: 'authoritative' };
  analystMocks().resources
    .mockImplementation(async (_c: unknown, kind: string) => kind === 'business_role'
      ? { state: 'candidate', candidates: [roleResource], resource: roleResource }
      : { state: 'missing_dependency', candidates: [], resource: null });
  const ctx = ctxFor(draft);
  render(() => ResourcesStep({ ctx }));
  h.effects.forEach(effect => effect());
  await flush();
  const tree = render(() => ResourcesStep({ ctx }));
  const page = html(tree);
  expect(page).toContain('角色和资源');
  expect(page).toContain('部门主管');
  expect(page).toContain('部门审批');
  expect(page).toContain('必需');
  expect(page).toContain('有推荐');
  expect(page).toContain('缺少');
  expect(page).toContain('去创建知识中心');
  expect(page).toContain('采用推荐');
  expect(page).toContain('全部采用推荐');
});

it('adopts recommendations sequentially and stops on the first conflict', async () => {
  const draft = draftRecord();
  const roleResource = { id: id(90), kind: 'business_role', name: '部门主管', version: '2.0.0', usable: true, published: true, coverage: [], validity_verified: true, access_verified: true, evidence_origin: 'authoritative' };
  const knowledgeResource = { id: id(91), kind: 'knowledge_asset', name: '报销制度库', version: '1.4.0', usable: true, published: true, coverage: [], validity_verified: true, access_verified: true, evidence_origin: 'authoritative' };
  analystMocks().resources.mockImplementation(async (_c: unknown, kind: string) => ({
    state: 'candidate',
    candidates: [kind === 'business_role' ? roleResource : knowledgeResource],
    resource: kind === 'business_role' ? roleResource : knowledgeResource,
  }));
  const bind = analystMocks().bind;
  bind.mockImplementation(async (_c: unknown, revision: number, requirementId: string) => {
    if (requirementId === id(51)) throw new Error('DataError: revision_conflict');
    return { id: BUSINESS, draft_id: id(2), owner_id: OWNER, revision: revision + 1, blueprint: wireBlueprint({ bindings: [{ requirement_id: requirementId, reference: { resource_id: id(90), version: '2.0.0' }, confirmed_by: OWNER, confirmed_at: 'x' }] }), created_at: 'x', updated_at: 'x' };
  });
  const getSpy = vi.spyOn(platform, 'get').mockResolvedValue(draftRecord(4));
  const ctx = ctxFor(draft);
  render(() => ResourcesStep({ ctx }));
  h.effects.forEach(effect => effect());
  await flush();
  const tree = render(() => ResourcesStep({ ctx }));
  buttons(tree, '全部采用推荐')[0].onClick!();
  await flush(); await flush();
  expect(bind).toHaveBeenCalledTimes(2);
  expect(bind.mock.calls[0].slice(1)).toEqual([draft.revision, id(50), expect.objectContaining({ id: id(90) })]);
  expect(bind.mock.calls[1].slice(1)).toEqual([draft.revision + 1, id(51), expect.objectContaining({ id: id(91) })]);
  expect(h.interview.setDraft).toHaveBeenCalled();
  expect(getSpy).toHaveBeenCalledWith('businesses', BUSINESS);
});

it('offers capability suggestions and saves through the proposal confirm path', async () => {
  const draft = draftRecord(3, {
    bindings: [{ requirement_id: id(50), reference: { resource_id: id(60), version: '2.0.0' }, confirmed_by: OWNER, confirmed_at: 'x' }],
  });
  h.interview = interviewState({ draft });
  vi.spyOn(access, 'decide').mockResolvedValue({ decision: 'allow', subject_type: 'human', subject_id: OWNER } as never);
  vi.spyOn(platform.http.businesses, 'get').mockResolvedValue(draft);
  vi.spyOn(platform.http.businesses, 'resources').mockResolvedValue([{ id: id(60), module: 'business-roles', name: '部门主管', description: '', status: 'enabled', revision: 1, updatedAt: 'x', source: 'api', links: [], fields: { version: '2.0.0', evidence_origin: 'authoritative' } }] as never);
  vi.spyOn(platform.http.businesses, 'proposals').mockResolvedValue([]);
  let sentCapabilities: unknown[] = [];
  const propose = vi.spyOn(platform.http.businesses, 'propose').mockImplementation(async (record, interviewValue) => {
    const operation = (interviewValue as { operations: { kind: string; value: unknown[] }[] }).operations[0];
    sentCapabilities = operation.value;
    const proposal = {
      id: id(95), business_id: record.id, base_revision: record.revision,
      interview: interviewValue, proposed: { ...realBlueprint(record), capabilities: operation.value },
      diff: [], actor_id: OWNER, created_at: '2026-10-14T00:00:00Z', trace_id: id(96), status: 'pending', provider: 'deterministic',
    };
    return { id: id(95), module: 'proposals', source: 'api', name: '业务变更提案', description: '调整业务能力声明列表。', status: 'Needs Confirmation', revision: record.revision, updatedAt: 'x', links: [record.id], fields: { target: record.id, base_revision: record.revision, s2_proposal: JSON.stringify(proposal), change_kind: 'structured' } } as never;
  });
  const confirm = vi.spyOn(platform.http.businesses, 'confirm').mockImplementation(async record => {
    return adaptBusiness({ id: BUSINESS, draft_id: id(2), owner_id: OWNER, revision: record.revision + 1, blueprint: wireBlueprint({ bindings: [{ requirement_id: id(50), reference: { resource_id: id(60), version: '2.0.0' }, confirmed_by: OWNER, confirmed_at: 'x' }], capabilities: sentCapabilities }), created_at: 'x', updated_at: 'x' });
  });
  const ctx = ctxFor(draft);
  render(() => CapabilitiesStep({ ctx }));
  h.effects.forEach(effect => effect());
  await flush(); await flush();
  let tree = render(() => CapabilitiesStep({ ctx }));
  expect(html(tree)).toContain('尚无能力声明');
  buttons(tree, '按流程生成建议')[0].onClick!();
  tree = render(() => CapabilitiesStep({ ctx }));
  expect(html(tree)).toContain('发起「费用报销」');
  expect(html(tree)).toContain('查询「费用报销」进度');
  expect(html(tree)).toContain('办理「部门审批」');
  buttons(tree, '采用全部建议')[0].onClick!();
  tree = render(() => CapabilitiesStep({ ctx }));
  buttons(tree, '保存能力变更')[0].onClick!();
  await flush(); await flush(); await flush();
  expect(propose).toHaveBeenCalledTimes(1);
  const sent = propose.mock.calls[0][1] as { operations: { kind: string; value: { name: string; kind: string }[] }[] };
  expect(sent.operations[0].kind).toBe('set_capabilities');
  expect(sent.operations[0].value.map(item => item.name)).toEqual(['发起「费用报销」', '查询「费用报销」进度', '办理「部门审批」']);
  tree = render(() => CapabilitiesStep({ ctx }));
  expect(html(tree)).toContain('审阅能力变更');
  buttons(tree, '确认写入')[0].onClick!();
  await flush(); await flush(); await flush();
  expect(confirm).toHaveBeenCalledTimes(1);
});

it('groups readiness facts and freezes a test-ready business', async () => {
  const draft = draftRecord();
  const readiness: Readiness = {
    facts: [
      { key: 'workflow', state: 'Ready', detail: '流程已连接', mandatory: true, requirement_state: null },
      { key: 'requirement/' + id(50), state: 'MissingDependency', detail: '缺少绑定', mandatory: true, requirement_state: null },
      { key: 'data_schema', state: 'Confirmed', detail: 'ok', mandatory: true, requirement_state: null },
    ],
    design_ready: false, test_ready: false, production_ready: false, evidence_origin: 'authoritative',
  };
  const ctx = ctxFor(draft, { readiness });
  let tree = render(() => CompleteStep({ ctx }));
  const page = html(tree);
  expect(page).toContain('完成检查');
  expect(page).toContain('还有 1 项必需检查未完成');
  expect(page).toContain('前往处理');
  expect(buttons(tree, '生成测试版本')[0].disabled).toBe(true);

  const freeze = analystMocks().freeze;
  freeze.mockResolvedValue({ id: id(99), revision: 4, integrity_hash: 'abc123' } as unknown as BusinessVersion);
  const readyCtx = ctxFor(draft, { readiness: { ...readiness, test_ready: true, facts: readiness.facts.map(fact => fact.state === 'MissingDependency' ? { ...fact, state: 'Ready' as const } : fact) } });
  tree = render(() => CompleteStep({ ctx: readyCtx }));
  expect(buttons(tree, '生成测试版本')[0].disabled).not.toBe(true);
  buttons(tree, '生成测试版本')[0].onClick!();
  await flush();
  expect(freeze).toHaveBeenCalledWith(expect.objectContaining({ id: CONVERSATION }), draft.revision);
  tree = render(() => CompleteStep({ ctx: readyCtx }));
  expect(html(tree)).toContain('测试版本已生成');
  expect(html(tree)).toContain('前往装配智能体');
});

it('keeps non-owner views read-only across steps', async () => {
  h.subjectId = OTHER;
  const draft = draftRecord();
  h.interview = interviewState({ draft });
  const roleResource = { id: id(90), kind: 'business_role', name: '部门主管', version: '2.0.0', usable: true, published: true, coverage: [], validity_verified: true, access_verified: true, evidence_origin: 'authoritative' };
  analystMocks().resources.mockResolvedValue({ state: 'candidate', candidates: [roleResource], resource: roleResource });
  fresh();
  const page = html(render(() => BusinessWizard()));
  expect(page).toContain('此分析由其他人员创建');

  fresh();
  const ctx = ctxFor(draft, { readOnly: true });
  const proposed = realBlueprint(draft);
  (h.interview as Record<string, unknown>).proposal = { id: id(80), status: 'pending', base_revision: draft.revision, proposed, interview: { statement: 'x' } };
  const processPage = html(render(() => ProcessStep({ ctx })));
  expect(processPage).not.toContain('接受本次变更');
  expect(processPage).toContain('仅可查看');

  fresh();
  render(() => ResourcesStep({ ctx }));
  h.effects.forEach(effect => effect());
  await flush();
  const tree = render(() => ResourcesStep({ ctx }));
  const resourcesPage = html(tree);
  expect(resourcesPage).toContain('采用推荐');
  for (const button of buttons(tree, '采用推荐')) expect(button.disabled).toBe(true);
  for (const button of buttons(tree, '全部采用推荐')) expect(button.disabled).toBe(true);
});
