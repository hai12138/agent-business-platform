import wizardSteps from './BusinessWizardSteps.tsx?raw';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { ReactNode } from 'react';
import { adaptBusiness, proposalDefinition, realBlueprint } from '../data/business-api';
import type { BusinessVersion, Readiness } from '../data/business-modeling-contract';
import { businessWorkspace } from '../data/business-workspace';
import { access, accessToken } from '../data/access';
import { platform } from '../data/service';
import { frozenVersionFor } from '../data/business-wizard';
import { BusinessWizard, DescribeStep } from './BusinessWizard';
import { tenantSelection } from '../data/tenant-selection';
import { CapabilitiesStep, CompleteStep, ProcessStep, ResourcesStep, completionFactLabel, stepFillNames, type WizardContext } from './BusinessWizardSteps';
import { EgressSection } from './BusinessWizardEgress';
import { HttpResponseError } from '../data/contracts';
import { ModelApprovalsClient } from '../data/model-approvals';
import { ModelGovernanceClient } from '../data/model-governance';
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
vi.mock('./BusinessAgentShared', () => ({ BlueprintProjection: () => null, useLaneNames: () => undefined, ExpandableDiagram: ({ children }: { children: unknown }) => children }));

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
    sendBlocked: false, inputBlocked: false, canStop: false, canContinue: false, canStartNewRound: false, canEndTurn: false,
    dispatchIssue: false, readIssue: false, pollingPaused: false, executionStatus: undefined, reading: false,
    readFeedback: undefined, historicalRoundReleased: false,
    send: vi.fn(async () => true), decide: vi.fn(async () => true), bindRole: vi.fn(),
    readAnalysis: vi.fn(), continueAnalysis: vi.fn(), startNewRound: vi.fn(), endCurrentTurn: vi.fn(), setModelId: vi.fn(), setDraft: vi.fn(),
    sessionKey: 'test-session',
    conversation: { id: CONVERSATION, business_id: BUSINESS, owner_id: OWNER, revision: 1, status: 'active' },
    draft: draftRecord(), turn: undefined, proposal: undefined,
    analyst: { resources: vi.fn(), readiness: vi.fn(), bind: vi.fn(), freeze: vi.fn(), get: vi.fn() },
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
  return h.interview.analyst as { resources: ReturnType<typeof vi.fn>; readiness: ReturnType<typeof vi.fn>; bind: ReturnType<typeof vi.fn>; freeze: ReturnType<typeof vi.fn>; get: ReturnType<typeof vi.fn> };
}

it('gates later steps until a workflow or pending proposal exists and derives the resume step', () => {
  h.interview = interviewState({ draft: EMPTY_DRAFT });
  fresh();
  const emptyTree = render(() => BusinessWizard());
  const emptySteps = stepButtons(emptyTree);
  expect(emptySteps.map(step => step.label)).toEqual(['1 描述业务', '2 确认流程', '3 处理人和资源', '4 能力列表', '完成']);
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
  expect(midSteps.find(step => step.label === '3 处理人和资源')?.current).toBe('step');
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
  expect(stepButtons(tree).find(step => step.label === '3 处理人和资源')?.current).toBe('step');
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
  expect(page).toContain('需要填写');
  expect(page).toContain('可查看：前面步骤填写的内容（自动）');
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
  expect(page).toContain('处理人清单');expect(page).toContain('资源需求清单');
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

  const { freeze, get } = analystMocks();
  // The wizard copy is one revision behind the server (e.g. a confirmed egress change); freeze must use the fresh revision.
  const serverDraft = draftRecord(draft.revision + 1);
  vi.spyOn(platform, 'get').mockResolvedValue(serverDraft);
  get.mockResolvedValue({ id: CONVERSATION, business_id: BUSINESS, owner_id: OWNER, revision: 2, status: 'active' });
  freeze.mockResolvedValue({ id: id(99), revision: serverDraft.revision, integrity_hash: 'abc123' } as unknown as BusinessVersion);
  const readyCtx = ctxFor(draft, { readiness: { ...readiness, test_ready: true, facts: readiness.facts.map(fact => fact.state === 'MissingDependency' ? { ...fact, state: 'Ready' as const } : fact) } });
  tree = render(() => CompleteStep({ ctx: readyCtx }));
  expect(buttons(tree, '生成测试版本')[0].disabled).not.toBe(true);
  buttons(tree, '生成测试版本')[0].onClick!();
  await flush();
  expect(freeze).toHaveBeenCalledWith(expect.objectContaining({ id: CONVERSATION, revision: 2 }), serverDraft.revision);
  expect(h.interview.setDraft).toHaveBeenCalledWith(serverDraft);
  tree = render(() => CompleteStep({ ctx: readyCtx }));
  expect(html(tree)).toContain('测试版本已生成');
  expect(html(tree)).toContain('一键发布全部能力');
});

it('explains a freeze revision conflict in Chinese and reloads the draft', async () => {
  const draft = draftRecord();
  const { freeze, get } = analystMocks();
  vi.spyOn(platform, 'get').mockResolvedValue(draft);
  get.mockResolvedValue({ id: CONVERSATION, business_id: BUSINESS, owner_id: OWNER, revision: 1, status: 'active' });
  freeze.mockRejectedValue(new HttpResponseError(409, 'conflict', '服务请求失败（409）'));
  const readyCtx = ctxFor(draft, { readiness: { facts: [{ key: 'workflow', state: 'Ready', detail: '流程已连接', mandatory: true, requirement_state: null }], design_ready: true, test_ready: true, production_ready: false, evidence_origin: 'authoritative' } });
  let tree = render(() => CompleteStep({ ctx: readyCtx }));
  buttons(tree, '生成测试版本')[0].onClick!();
  await flush();
  tree = render(() => CompleteStep({ ctx: readyCtx }));
  expect(html(tree)).toContain('已重新读取最新内容');
  expect(html(tree)).not.toContain('409');
  expect(h.interview.setDraft).toHaveBeenCalledWith(draft);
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


/* ---------------------------------- 敏感数据外发规则 ---------------------------------- */

const POLICY_OWN = id(200), POLICY_PLATFORM = id(201), DESTINATION = id(210);
function sensitiveFields() {
  const base = wireBlueprint().fields[0];
  return [
    base,
    { ...base, id: id(21), name: '候选人姓名', classification: 'Sensitive' },
    { ...base, id: id(22), name: '期望薪资', classification: 'Restricted' },
  ];
}
function egressDraft(revision = 3) {
  return draftRecord(revision, { fields: sensitiveFields(), ui_fields: [] });
}
function policyWire(identity: string, scope: 'business' | 'platform', classifications = ['Public']) {
  return { id: identity, revision: 1, scope, business_id: scope === 'business' ? BUSINESS : null, deployment_id: null, environment: 'TEST', destinations: [DESTINATION], classifications, effect: 'allow', enabled: true };
}
function candidateResource(identity: string) {
  return { id: identity, kind: 'data_egress_policy', name: '出域策略 ' + identity, version: '1', usable: true, published: true, coverage: [], validity_verified: true, access_verified: true, evidence_origin: 'authoritative' };
}
function setupEgress(draft = egressDraft(), candidates = [POLICY_PLATFORM, POLICY_OWN]) {
  h.interview = interviewState({ draft });
  analystMocks().resources.mockResolvedValue({ state: candidates.length > 1 ? 'ambiguous_candidate' : candidates.length ? 'candidate' : 'missing_dependency', candidates: candidates.map(candidateResource), resource: candidates.length === 1 ? candidateResource(candidates[0]) : null });
  vi.spyOn(platform.http, 'request').mockImplementation((async (path: string) => {
    if (path === '/data-egress-policies/' + POLICY_OWN) return policyWire(POLICY_OWN, 'business');
    if (path === '/data-egress-policies/' + POLICY_PLATFORM) return policyWire(POLICY_PLATFORM, 'platform', ['Public', 'Internal']);
    throw new Error('unexpected ' + path);
  }) as never);
  vi.spyOn(ModelGovernanceClient.prototype, 'models').mockResolvedValue([{ id: id(220), configuration: { provider: 'DeepSeek' } }] as never);
  vi.spyOn(ModelApprovalsClient.prototype, 'get').mockResolvedValue({ destination_id: DESTINATION } as never);
  vi.spyOn(access, 'decide').mockResolvedValue({ decision: 'allow', subject_type: 'human', subject_id: OWNER } as never);
  vi.spyOn(platform.http.businesses, 'get').mockResolvedValue(draft);
  vi.spyOn(platform.http.businesses, 'resources').mockResolvedValue([] as never);
  vi.spyOn(platform.http.businesses, 'proposals').mockResolvedValue([]);
  return draft;
}
async function mountEgress(ctx: WizardContext) {
  render(() => EgressSection({ ctx }));
  h.effects.forEach(effect => effect());
  await flush(); await flush();
  return render(() => EgressSection({ ctx }));
}
function selectValues(tree: ReactNode) {
  const found: { label: string; value: unknown; disabled: unknown; options: string[]; onChange: (event: { target: { value: string } }) => void }[] = [];
  for (const element of walkLive(tree)) {
    if (element.type === 'select') {
      const options: string[] = [];
      for (const option of walkLive(element.props.children)) if (option.type === 'option') options.push(textOf(option.props.children));
      found.push({ label: String(element.props['aria-label']), value: element.props.value, disabled: element.props.disabled, options, onChange: element.props.onChange as never });
    }
  }
  return found;
}
function proposalRecord(record: { id: string; revision: number }, interviewValue: unknown) {
  const operation = (interviewValue as { operations: { fields: unknown[]; ui_fields: unknown[] }[] }).operations[0];
  const proposal = {
    id: id(95), business_id: record.id, base_revision: record.revision, interview: interviewValue,
    proposed: { ...realBlueprint(record as never), fields: operation.fields, ui_fields: operation.ui_fields },
    diff: [], actor_id: OWNER, created_at: '2026-10-14T00:00:00Z', trace_id: id(96), status: 'pending', provider: 'deterministic',
  };
  return { id: id(95), module: 'proposals', source: 'api', name: '业务变更提案', description: '外发规则', status: 'Needs Confirmation', revision: record.revision, updatedAt: 'x', links: [record.id], fields: { target: record.id, base_revision: record.revision, s2_proposal: JSON.stringify(proposal), change_kind: 'structured' } } as never;
}

it('hides the egress section unless classified fields lack an egress rule', async () => {
  const draft = setupEgress(draftRecord());
  expect(html(await mountEgress(ctxFor(draft)))).toBe('');
  fresh();
  const done = sensitiveFields().map(field => field.classification === 'Internal' ? field : { ...field, egress_policy: { resource_id: POLICY_OWN, version: '1' } });
  const ctx = ctxFor(draftRecord(3, { fields: done, ui_fields: [] }));
  expect(html(await mountEgress(ctx))).toBe('');
});

it('lists classified fields with levels, readable rules and preselects the business rule', async () => {
  const draft = setupEgress();
  const tree = await mountEgress(ctxFor(draft));
  const page = html(tree);
  expect(page).toContain('敏感数据外发规则');
  expect(page).toContain('以下字段包含个人或敏感信息，需要指定适用的外发规则。外发规则决定这些数据能否发送到外部模型或系统；所选规则只允许公开数据外发时，这些字段不会被发送。');
  expect(page).toContain('候选人姓名');
  expect(page).toContain('期望薪资');
  expect(page).not.toContain('报销金额');
  expect(page).toContain('敏感');
  expect(page).toContain('高度敏感');
  const selects = selectValues(tree);
  expect(selects.map(item => item.label)).toEqual(['候选人姓名外发规则', '期望薪资外发规则']);
  expect(selects.map(item => item.value)).toEqual([POLICY_OWN, POLICY_OWN]);
  expect(selects[0].options).toContain('本业务外发规则：仅允许公开数据，发送至 DeepSeek');
  expect(selects[0].options).toContain('平台外发规则：允许公开、内部数据，发送至 DeepSeek');
});

it('lets 全部使用本业务规则 reset every field to the business rule', async () => {
  const draft = setupEgress();
  const ctx = ctxFor(draft);
  let tree = await mountEgress(ctx);
  selectValues(tree)[0].onChange({ target: { value: POLICY_PLATFORM } });
  tree = render(() => EgressSection({ ctx }));
  expect(selectValues(tree).map(item => item.value)).toEqual([POLICY_PLATFORM, POLICY_OWN]);
  buttons(tree, '全部使用本业务规则')[0].onClick!();
  tree = render(() => EgressSection({ ctx }));
  expect(selectValues(tree).map(item => item.value)).toEqual([POLICY_OWN, POLICY_OWN]);
});

it('proposes a set_data_schema change that only touches egress_policy, then confirms separately', async () => {
  const draft = setupEgress();
  const original = realBlueprint(draft);
  const propose = vi.spyOn(platform.http.businesses, 'propose').mockImplementation(async (record, interviewValue) => proposalRecord(record, interviewValue));
  const confirm = vi.spyOn(platform.http.businesses, 'confirm').mockImplementation(async (record, proposal) => {
    const proposed = proposalDefinition(proposal).proposed;
    return adaptBusiness({ id: BUSINESS, draft_id: id(2), owner_id: OWNER, revision: record.revision + 1, blueprint: wireBlueprint({ fields: proposed.fields, ui_fields: proposed.ui_fields }), created_at: 'x', updated_at: 'x' });
  });
  const ctx = ctxFor(draft);
  let tree = await mountEgress(ctx);
  selectValues(tree)[1].onChange({ target: { value: POLICY_PLATFORM } });
  tree = render(() => EgressSection({ ctx }));
  buttons(tree, '保存外发规则')[0].onClick!();
  await flush(); await flush(); await flush();
  expect(propose).toHaveBeenCalledTimes(1);
  expect(confirm).not.toHaveBeenCalled();
  const sent = propose.mock.calls[0][1] as { statement: string; operations: { kind: string; fields: typeof original.fields; ui_fields: unknown[] }[] };
  expect(sent.operations).toHaveLength(1);
  expect(sent.operations[0].kind).toBe('set_data_schema');
  expect(sent.operations[0].ui_fields).toEqual(original.ui_fields);
  expect(sent.operations[0].fields.map(field => field.egress_policy)).toEqual([null, { resource_id: POLICY_OWN, version: '1' }, { resource_id: POLICY_PLATFORM, version: '1' }]);
  expect(sent.operations[0].fields.map(field => ({ ...field, egress_policy: null }))).toEqual(original.fields.map(field => ({ ...field, egress_policy: null })));
  expect(sent.statement).toContain('候选人姓名');
  tree = render(() => EgressSection({ ctx }));
  expect(html(tree)).toContain('待确认的外发规则变更');
  expect(html(tree)).toContain('候选人姓名：本业务外发规则：仅允许公开数据，发送至 DeepSeek');
  buttons(tree, '确认写入')[0].onClick!();
  await flush(); await flush(); await flush();
  expect(confirm).toHaveBeenCalledTimes(1);
  expect(h.interview.setDraft).toHaveBeenCalledWith(expect.objectContaining({ revision: draft.revision + 1 }));
});

it('reloads the draft and says so when the business changed underneath the confirmation', async () => {
  const draft = setupEgress();
  vi.spyOn(platform.http.businesses, 'propose').mockImplementation(async (record, interviewValue) => proposalRecord(record, interviewValue));
  vi.spyOn(platform.http.businesses, 'confirm').mockRejectedValue(new HttpResponseError(409, 'conflict', '业务修订已变化'));
  const fresher = draftRecord(4, { fields: sensitiveFields(), ui_fields: [] });
  const get = vi.spyOn(platform, 'get').mockResolvedValue(fresher);
  const ctx = ctxFor(draft);
  let tree = await mountEgress(ctx);
  buttons(tree, '保存外发规则')[0].onClick!();
  await flush(); await flush(); await flush();
  tree = render(() => EgressSection({ ctx }));
  buttons(tree, '确认写入')[0].onClick!();
  await flush(); await flush(); await flush();
  render(() => EgressSection({ ctx }));
  h.effects.forEach(effect => effect());
  await flush();
  expect(get).toHaveBeenCalledWith('businesses', BUSINESS);
  expect(h.interview.setDraft).toHaveBeenCalledWith(fresher);
  expect(html(render(() => EgressSection({ ctx })))).toContain('已重新读取最新内容');
});

it('explains when no egress rule exists and stays read-only for non-owners', async () => {
  const draft = setupEgress(egressDraft(), []);
  const empty = html(await mountEgress(ctxFor(draft)));
  expect(empty).toContain('没有可用的外发规则，请联系管理员在资源中心配置');

  fresh();
  setupEgress();
  const tree = await mountEgress(ctxFor(draft, { readOnly: true }));
  expect(selectValues(tree).every(item => item.disabled === true)).toBe(true);
  expect(buttons(tree, '保存外发规则')).toHaveLength(0);
  expect(buttons(tree, '全部使用本业务规则')).toHaveLength(0);
  expect(html(tree)).toContain('仅可查看');
});

it('relabels field egress facts as 外发规则未指定 / 已指定', () => {
  const definition = realBlueprint(egressDraft());
  expect(completionFactLabel('field/' + id(21) + '/egress', definition)).toBe('字段「候选人姓名」外发规则未指定');
  expect(completionFactLabel('field/' + id(21) + '/egress', definition, true)).toBe('字段「候选人姓名」外发规则已指定');
});

it('sends 前往处理 for a field egress fact to step 3 and scrolls to the egress section', () => {
  vi.useFakeTimers();
  const scroll = vi.fn();
  vi.stubGlobal('document', { getElementById: () => ({ scrollIntoView: scroll }) });
  const goStep = vi.fn();
  const readiness: Readiness = { facts: [{ key: 'field/' + id(21) + '/egress', state: 'NeedsConfirmation', detail: 'Classified data requires an explicit egress policy reference', mandatory: true, requirement_state: null }], design_ready: false, test_ready: false, production_ready: false, evidence_origin: 'authoritative' };
  const tree = render(() => CompleteStep({ ctx: ctxFor(egressDraft(), { readiness, goStep }) }));
  const page = html(tree);
  expect(page).toContain('字段「候选人姓名」外发规则未指定');
  expect(page).toContain('包含敏感信息的字段必须指定外发规则');
  expect(page).not.toContain('Classified data');
  buttons(tree, '前往处理')[0].onClick!();
  vi.advanceTimersByTime(100);
  expect(goStep).toHaveBeenCalledWith('resources');
  expect(scroll).toHaveBeenCalled();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe('creating a business under "all tenants"', () => {
  const sync = (tenants: { id: string; name: string }[]) => tenantSelection.sync({ subject_id: 'admin-1', all_tenants: true, tenants });
  const describeStep = () => {
    fresh();
    const props = { interview: h.interview as never, readOnly: false, ui: h.ui as never, input: '你好', setInput: vi.fn(), goStep: vi.fn(), scroll: { current: null } };
    return html(render(() => DescribeStep(props)));
  };
  const sendDisabled = (page: string) => /<button[^>]*disabled[^>]*>(?:(?!<\/button>).)*发送/s.test(page);
  afterEach(() => tenantSelection.clear());

  it('asks for one organization and blocks sending while several exist', () => {
    h.interview = interviewState({ draft: undefined, conversation: undefined });
    sync([{ id: 't1', name: '甲公司' }, { id: 't2', name: '乙公司' }]);
    const page = describeStep();
    expect(page).toContain('请先在右上角“租户”中选择一个具体组织，再执行此操作。');
    expect(page).toContain('甲公司');
    expect(sendDisabled(page)).toBe(true);
  });

  it('changes nothing with exactly one organization or once one is chosen', () => {
    h.interview = interviewState({ draft: undefined, conversation: undefined });
    sync([{ id: 't1', name: '甲公司' }]);
    let page = describeStep();
    expect(page).not.toContain('具体组织');
    expect(sendDisabled(page)).toBe(false);
    sync([{ id: 't1', name: '甲公司' }, { id: 't2', name: '乙公司' }]);
    tenantSelection.select('t2');
    page = describeStep();
    expect(page).not.toContain('具体组织');
    expect(sendDisabled(page)).toBe(false);
  });
});

it('shows why the model call failed, with the Ollama hint for a too-short context, even while the call notice is up', () => {
  h.interview = interviewState({
    draft: undefined, conversation: undefined,
    executionStatus: { execution_state: 'blocked', diagnostic_code: 'provider_rejected', completed_at: '2026-12-16T04:14:49Z', failure_code: 'provider_request_rejected', failure_detail: 'the prompt is longer than the context length currently available to the model' },
  });
  fresh();
  const props = { interview: h.interview as never, readOnly: false, ui: h.ui as never, input: '', setInput: vi.fn(), goStep: vi.fn(), scroll: { current: null } };
  const page = html(render(() => DescribeStep(props)));
  expect(page).toContain('本次调用未完成，已停止自动查询');
  expect(page).toContain('请求参数被模型服务拒绝。');
  expect(page).toContain('the prompt is longer than the context length');
  expect(page).toContain('OLLAMA_CONTEXT_LENGTH=32768');
});

describe('stopping a running analysis', () => {
  const describeStep = () => {
    fresh();
    const props = { interview: h.interview as never, readOnly: false, ui: h.ui as never, input: '', setInput: vi.fn(), goStep: vi.fn(), scroll: { current: null } };
    return html(render(() => DescribeStep(props)));
  };
  it('shows 终止 while a turn runs and not otherwise', () => {
    h.interview = interviewState({ draft: undefined, conversation: undefined, canStop: true });
    expect(describeStep()).toContain('>终止<');
    h.interview = interviewState({ draft: undefined, conversation: undefined, canStop: false });
    expect(describeStep()).not.toContain('>终止<');
  });
  it('keeps the unknown-completion 结束本轮 button next to it', () => {
    h.interview = interviewState({ draft: undefined, conversation: undefined, canStop: true, canEndTurn: true });
    const page = describeStep();
    expect(page).toContain('>终止<');
    expect(page).toContain('结束本轮，保留记录');
  });
});

describe('the light routing call before the analysis', () => {
  const page = (change: Record<string, unknown>) => {
    fresh();
    h.interview = interviewState({ draft: undefined, conversation: undefined, ...change });
    const props = { interview: h.interview as never, readOnly: false, ui: h.ui as never, input: '', setInput: vi.fn(), goStep: vi.fn(), scroll: { current: null } };
    return html(render(() => DescribeStep(props)));
  };
  const running = { turn: { id: 't1', status: 'generating' } };
  it('says what it is doing while the routing call runs, then the analysis status', () => {
    expect(page({ ...running, executionStatus: { phase: 'routing', execution_state: 'pending' } })).toContain('正在理解你的消息…');
    const analysing = page({ ...running, executionStatus: { execution_state: 'pending' } });
    expect(analysing).toContain('业务分析助手正在分析…');
    expect(analysing).not.toContain('正在理解你的消息');
  });
  it('does not ask for answers after a reply, but still does after real questions', () => {
    const reply = { id: 't2', status: 'questions', execution_kind: 'provider_execution', questions: ['你好'], provider_result: { reply: true, response: { kind: 'questions', questions: ['你好'] } } };
    expect(page({ turn: reply })).not.toContain('请继续补充说明，业务分析助手会结合前面的对话继续分析');
    expect(page({ turn: { id: 't3', status: 'questions', questions: ['谁审批？'] } })).toContain('请继续补充说明，业务分析助手会结合前面的对话继续分析');
  });
});

describe('returning to the wizard after a test version was generated', () => {
  const version = (revision: number, frozenAt = '2026-12-15T10:00:00Z', versionId = id(80)) =>
    ({ id: versionId, business_id: BUSINESS, revision, status: 'Frozen', integrity_hash: 'a'.repeat(64), frozen_at: frozenAt }) as unknown as BusinessVersion;
  const mount = async (versions: BusinessVersion[], draft = draftRecord(4)) => {
    const spy = vi.spyOn(platform.http.businesses, 'versions').mockResolvedValue(versions);
    h.interview = interviewState({ draft });
    analystMocks().readiness.mockResolvedValue(undefined);
    fresh();
    render(() => BusinessWizard());
    for (const effect of h.effects.splice(0)) effect();
    await flush();
    const tree = render(() => BusinessWizard());
    return { tree, spy };
  };
  it('opens on 完成 with the version of exactly this revision, and creates nothing', async () => {
    const { tree, spy } = await mount([version(3, '2026-12-14T10:00:00Z', id(79)), version(4)]);
    expect(spy).toHaveBeenCalledWith(draftRecord(4).id);
    expect(findType(tree, CompleteStep)).toBeDefined();
    const props = (findType(tree, CompleteStep) as { props: { ctx: WizardContext } }).props;
    expect(props.ctx.frozenVersion?.id).toBe(id(80));
    expect(analystMocks().freeze).not.toHaveBeenCalled();
  });
  it('shows 测试版本已生成 for that version, and the check card for a newer draft', () => {
    const draft = draftRecord(4);
    fresh();
    expect(html(render(() => CompleteStep({ ctx: ctxFor(draft, { frozenVersion: version(4) }) })))).toContain('测试版本已生成');
    fresh();
    const stale = html(render(() => CompleteStep({ ctx: ctxFor(draft, { frozenVersion: version(3) }) })));
    expect(stale).toContain('完成检查');
    expect(stale).not.toContain('测试版本已生成');
  });
  it('keeps today\'s step when the only version is older than the draft', async () => {
    const { tree } = await mount([version(3)]);
    expect(findType(tree, CompleteStep)).toBeUndefined();
  });
  it('picks the newest version of the revision', () => {
    expect(frozenVersionFor([version(4, '2026-12-14T00:00:00Z', id(1)), version(4, '2026-12-15T00:00:00Z', id(2))], 4)?.id).toBe(id(2));
    expect(frozenVersionFor([version(3)], 4)).toBeUndefined();
  });
});

describe('what each process step asks for and shows (CR-APPROVER-VISIBILITY)', () => {
  const names: Record<string, string> = { a: '事项', b: '金额', c: '审批意见' };
  const name = (id: string) => names[id] ?? id;
  const definition = (human: object[]) => ({
    runtime_definition: { human_tasks: human },
    ui_fields: [{ field_id: 'a', node_ids: ['submit'] }, { field_id: 'b', node_ids: ['submit'], restricted: true }],
  }) as never;
  it('lists the editable fields of the step, and falls back to the fields named for it before a runtime definition', () => {
    expect(stepFillNames(definition([{ node_id: 'approve', editable_field_ids: ['c'] }]), 'approve', name)).toEqual(['审批意见']);
    expect(stepFillNames(definition([]), 'submit', name)).toEqual(['事项']); // a restricted field is not "to fill" by this fallback
  });
  it('tells the designer that later steps see earlier content automatically and which fields are confined', () => {
    const source = wizardSteps;
    expect(source).toContain('需要填写：');
    expect(source).toContain('可查看：前面步骤填写的内容（自动）');
    expect(source).toContain("'；仅限本步骤：'");
    expect(source).not.toContain('需要的资料：');
  });
});
