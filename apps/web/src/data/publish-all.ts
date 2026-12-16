import { HttpResponseError } from './contracts';
import type { BusinessVersion, DataField } from './business-modeling-contract';
import { publicationDeclaration, type PublicationMapping, type PublicationOperation } from './business-test-publication';
import { UNREACHABLE_REASON, type PathStep } from './publish-coverage';
import type { RuntimeActionName, RuntimeValue } from './workflow-runtime-contract';

/* ------------------------------------------------------------------ planning (pure) */

type Declaration = BusinessVersion['blueprint']['capabilities'][number];
type HumanTask = NonNullable<BusinessVersion['blueprint']['runtime_definition']>['human_tasks'][number];

export interface NodeChoice { nodeId: string; name: string }
export interface CapabilityPlanRow {
  capabilityId: string;
  name: string;
  kind: 'Query' | 'Action';
  operation: PublicationOperation | null;
  taskAction: RuntimeActionName | null;
  nodeId: string | null;
  decidedBy: '唯一' | '按名称' | '按角色' | null;
  candidates: NodeChoice[];
  blocked: string | null;
  published: boolean;
}

const FORWARD: RuntimeActionName[] = ['approve', 'complete', 'submit'];
export const FORWARD_ACTIONS: readonly RuntimeActionName[] = FORWARD;
/** Actions that fork or end the tested instance; each gets a dedicated test instance. */
export const SIDE_ACTIONS: ReadonlySet<RuntimeActionName> = new Set(['reject', 'return', 'withdraw', 'cancel', 'transfer', 'delegate', 'add_participant']);
/** Actions whose submission must name a receiving person inside the declared scope. */
export const TARGET_ACTIONS: ReadonlySet<RuntimeActionName> = new Set(['transfer', 'delegate', 'add_participant']);

/** A capability authorization requirement, inline (schema 4) or resolved from its referenced policy version. */
export interface ResolvedRequirement { workflow_operation?: string | null; any_of_roles?: readonly { resource_id: string }[] }
export type ResolvedRequirements = ReadonlyMap<string, ResolvedRequirement>;
const requirementOf = (declaration: Declaration, resolved?: ResolvedRequirements): ResolvedRequirement | undefined =>
  (declaration as { authorization_requirement?: ResolvedRequirement }).authorization_requirement ?? resolved?.get(declaration.id);
const operationOf = (declaration: Declaration, resolved?: ResolvedRequirements): RuntimeActionName | 'start' | null =>
  requirementOf(declaration, resolved)?.workflow_operation as RuntimeActionName | 'start' | null ?? null;
const rolesOf = (declaration: Declaration, resolved?: ResolvedRequirements): string[] =>
  (requirementOf(declaration, resolved)?.any_of_roles ?? []).map(role => role.resource_id);

/** Exact policy versions that declarations without an inline requirement authorize through. */
export function policyReferencesOf(version: BusinessVersion): { capabilityId: string; policyId: string; version: number }[] {
  return version.blueprint.capabilities.flatMap(declaration => {
    const value = declaration as { authorization?: { resource_id: string; version: string }; authorization_requirement?: unknown };
    const number = Number(value.authorization?.version);
    return value.authorization && !value.authorization_requirement && Number.isInteger(number) && number > 0
      ? [{ capabilityId: declaration.id, policyId: value.authorization.resource_id, version: number }] : [];
  });
}
export const taskRoles = (task: HumanTask): string[] => task.assignment.scope?.role_ids ?? [];

/** The node role as the backend derives it (runtime/task_service.py `_node_role`): one confirmed ROLE requirement. */
export function nodeRole(blueprint: BusinessVersion['blueprint'], nodeId: string): string | null {
  const needs = (blueprint.requirements ?? []).filter(need => need.source_node_id === nodeId && need.kind === 'business_role' && need.confirmed);
  if (needs.length !== 1) return null;
  return (blueprint.bindings ?? []).find(binding => binding.requirement_id === needs[0].id)?.reference.resource_id ?? null;
}

/** Roles the runner needs for a node: scope roles plus the node role; applicants are the runner in TEST. */
export const requiredNodeRoles = (blueprint: BusinessVersion['blueprint'], task: HumanTask): string[] => {
  const role = nodeRole(blueprint, task.node_id);
  return [...new Set([...taskRoles(task), ...(role ? [role] : [])])];
};

/** Deterministic mapping per capability; ambiguity is left for an explicit pick. */
export function planCapabilities(version: BusinessVersion, resolved?: ResolvedRequirements): CapabilityPlanRow[] {
  const blueprint = version.blueprint;
  const tasks = blueprint.runtime_definition?.human_tasks ?? [];
  const nodeName = (id: string) => blueprint.workflow?.nodes.find(node => node.id === id)?.name ?? id;
  const visible = new Set(blueprint.ui_fields.filter(field => field.visible).map(field => field.field_id));
  return blueprint.capabilities.map(declaration => {
    const row: CapabilityPlanRow = {
      capabilityId: declaration.id, name: declaration.name, kind: declaration.kind === 'Query' ? 'Query' : 'Action',
      operation: null, taskAction: null, nodeId: null, decidedBy: null, candidates: [], blocked: null, published: false,
    };
    try { publicationDeclaration(version, declaration.id); }
    catch (reason) { return { ...row, blocked: reason instanceof Error ? reason.message : '此声明无法自动发布' }; }
    if (declaration.kind === 'Query') {
      if (blueprint.runtime_definition?.capability_queries?.some(item => item.declaration_id === declaration.id)) return { ...row, operation: 'enterprise_query' };
      if (declaration.input_fields.length) return { ...row, blocked: '该查询声明了输入字段，当前查询映射不支持。' };
      if (!declaration.output_fields.every(id => visible.has(id))) return { ...row, blocked: '该查询的输出字段不在可见界面字段内，无法映射。' };
      return { ...row, operation: 'instance' };
    }
    if (declaration.kind !== 'Action') return { ...row, blocked: '暂不支持发布此类型的能力。' };
    if (blueprint.runtime_definition?.capability_actions?.some(item => item.declaration_id === declaration.id)) return { ...row, operation: 'enterprise_action' };
    if (declaration.output_fields.length) return { ...row, blocked: '该操作声明了输出字段，当前操作映射不支持。' };
    const operation = operationOf(declaration, resolved);
    if (operation === null) return { ...row, blocked: '缺少明确的工作流操作，无法确定执行映射。' };
    if (operation === 'start') return { ...row, operation: 'start' };
    let candidates = tasks.filter(task => task.actions.some(item => item.action === operation));
    if (!candidates.length) return { ...row, blocked: '流程中没有声明该动作的人工步骤。' };
    const base: CapabilityPlanRow = { ...row, operation: 'task_action', taskAction: operation as RuntimeActionName };
    if (candidates.length === 1) return { ...base, nodeId: candidates[0].node_id, decidedBy: '唯一', candidates: [{ nodeId: candidates[0].node_id, name: nodeName(candidates[0].node_id) }] };
    const quoted = [...declaration.name.matchAll(/「([^」]+)」/g)].map(match => match[1]);
    const byName = candidates.filter(task => quoted.includes(nodeName(task.node_id)));
    if (byName.length) candidates = byName;
    if (byName.length === 1) return { ...base, nodeId: byName[0].node_id, decidedBy: '按名称', candidates: [{ nodeId: byName[0].node_id, name: nodeName(byName[0].node_id) }] };
    const required = rolesOf(declaration, resolved);
    const byRole = candidates.filter(task => taskRoles(task).length > 0 && taskRoles(task).some(role => required.includes(role)) && taskRoles(task).every(role => required.includes(role)));
    if (byRole.length) candidates = byRole;
    if (byRole.length === 1) return { ...base, nodeId: byRole[0].node_id, decidedBy: '按角色', candidates: [{ nodeId: byRole[0].node_id, name: nodeName(byRole[0].node_id) }] };
    return { ...base, candidates: candidates.map(task => ({ nodeId: task.node_id, name: nodeName(task.node_id) })) };
  });
}

/** Mark rows already published for the same capability and mapping. */
export function markPublished(rows: CapabilityPlanRow[], published: { capabilityId: string; mapping: Pick<PublicationMapping, 'operation' | 'node_id' | 'task_action'> }[]): CapabilityPlanRow[] {
  return rows.map(row => ({
    ...row,
    published: !!row.operation && published.some(item => item.capabilityId === row.capabilityId && item.mapping.operation === row.operation
      && (item.mapping.node_id ?? null) === (row.nodeId ?? null) && (item.mapping.task_action ?? null) === (row.taskAction ?? null)),
  }));
}

export const rowRunnable = (row: CapabilityPlanRow): boolean => !!row.operation && !row.blocked && !row.published && (row.operation !== 'task_action' || !!row.nodeId);
export const rowNeedsChoice = (row: CapabilityPlanRow): boolean => row.operation === 'task_action' && !row.blocked && !row.nodeId;

/**
 * Test data fields: inputs of the rows to run first, then every other declared input and every
 * field a step lets its handler edit. A dedicated or retried test instance is driven through
 * steps whose capabilities are not being run (or are already published), and those steps still
 * require their fields.
 */
export function testFieldIds(version: BusinessVersion, rows: readonly CapabilityPlanRow[]): string[] {
  const blueprint = version.blueprint, runnable = new Set(rows.filter(rowRunnable).map(row => row.capabilityId));
  return [...new Set([
    ...blueprint.capabilities.filter(item => runnable.has(item.id)).flatMap(item => item.input_fields),
    ...blueprint.capabilities.flatMap(item => item.input_fields),
    ...(blueprint.runtime_definition?.human_tasks ?? []).flatMap(task => task.editable_field_ids),
  ])];
}

export interface PublishPlanSummary { runnable: number; main: number; rejectInstances: number; skipped: number; roles: string[] }
export function summarizePlan(version: BusinessVersion, rows: CapabilityPlanRow[]): PublishPlanSummary {
  const tasks = version.blueprint.runtime_definition?.human_tasks ?? [];
  const runnable = rows.filter(rowRunnable);
  const side = runnable.filter(row => !!row.taskAction && SIDE_ACTIONS.has(row.taskAction));
  const roles = [...new Set(tasks.flatMap(task => requiredNodeRoles(version.blueprint, task)))];
  return { runnable: runnable.length, main: runnable.length > side.length ? 1 : 0, rejectInstances: side.length, skipped: rows.length - runnable.length, roles };
}

/* ------------------------------------------------------------------ test data */

export interface TestDatum { fieldId: string; label: string; value: RuntimeValue | undefined; skipped: string | null }
const pad = (value: number) => String(value).padStart(2, '0');

export function testValueFor(field: Pick<DataField, 'name' | 'field_type' | 'validation'>, today = new Date()): RuntimeValue | undefined {
  const { validation } = field;
  const name = field.name;
  switch (field.field_type) {
    case 'text': {
      let value = /电话|手机|phone/i.test(name) ? '13800000000' : /邮箱|邮件|email/i.test(name) ? 'test@example.invalid' : '测试-' + name;
      if (validation.max_length !== null && value.length > validation.max_length) value = value.slice(0, Math.max(validation.max_length, 0));
      if (validation.min_length !== null && value.length < validation.min_length) value = value.padEnd(validation.min_length, '测');
      return value;
    }
    case 'integer': case 'decimal': {
      let value = 1;
      if (validation.minimum !== null && value < validation.minimum) value = validation.minimum;
      if (validation.maximum !== null && value > validation.maximum) value = validation.maximum;
      return field.field_type === 'integer' ? Math.ceil(value) : value;
    }
    case 'boolean': return true;
    case 'date': return `${today.getFullYear()}-${pad(today.getMonth() + 1)}-${pad(today.getDate())}`;
    case 'datetime': return today.toISOString();
    case 'choice': return validation.choices[0];
    default: return undefined;
  }
}

/** Test data for the given field ids; unsupported types are skipped with a reason. */
export function generateTestData(version: BusinessVersion, fieldIds: readonly string[], today = new Date()): TestDatum[] {
  const labels = new Map(version.blueprint.ui_fields.map(field => [field.field_id, field.label]));
  return [...new Set(fieldIds)].map(fieldId => {
    const field = version.blueprint.fields.find(item => item.id === fieldId);
    if (!field) return { fieldId, label: fieldId.slice(0, 8), value: undefined, skipped: '字段定义不存在，已跳过' };
    const label = labels.get(fieldId) ?? field.name;
    const value = testValueFor(field, today);
    if (value === undefined) return { fieldId, label, value, skipped: field.field_type === 'file' ? '将自动上传测试文件 ' + testFileName(label) : '没有可用的测试值，已留空' };
    return { fieldId, label, value, skipped: null };
  });
}

export const dataRecord = (data: readonly TestDatum[]): Record<string, RuntimeValue> =>
  Object.fromEntries(data.filter(item => item.value !== undefined).map(item => [item.fieldId, item.value as RuntimeValue]));

/* ------------------------------------------------------------------ execution */

export type RowStatus = 'pending' | 'preparing' | 'testing' | 'published' | 'failed' | 'skipped' | 'dependent';
export const ROW_STATUS_TEXT: Record<RowStatus, string> = {
  pending: '等待执行', preparing: '准备中', testing: '测试中', published: '已发布', failed: '失败', skipped: '已跳过', dependent: '依赖的测试流程未完成',
};
export interface RowState { status: RowStatus; reason?: string }

/** What the person can do about a row that did not pass; only for causes that are configuration, not transient. */
export function recoveryHint(reason: string | undefined): string {
  if (!reason) return '';
  if (reason.includes('带条件的动作') || reason.includes('没有走到') || reason.includes('流程已结束')) return '请在业务设计器中检查流程，确认该步骤可由前面的动作到达。';
  if (reason.includes('办理人') || reason.includes('没有可处理的人员') || reason.includes('处理人')) return '请在第 3 步“处理人和资源”中调整该步骤的处理人。';
  return '';
}

export interface PublishCandidate { id: string }
export interface OpenTask { id: string; nodeId: string; state: 'unclaimed' | 'assigned' | 'in_progress'; revision: number; handlerIds?: string[] }
export interface TaskOption { action: RuntimeActionName; enabled: boolean; eligibleTargetIds?: string[]; failure?: { code: string } | null }

const NO_FORWARD = '当前步骤没有可执行的前进动作，测试流程无法继续。';
/** Why a step cannot be advanced: its name, the real reason from the action failures, and who may handle it. */
export function stuckMessage(view: TaskView, stepName: string, handlerNames: readonly string[]): string {
  const step = '「' + stepName + '」';
  const paren = handlerNames.length ? '（' + handlerNames.slice(0, 3).join('、') + (handlerNames.length > 3 ? ' 等 ' + handlerNames.length + ' 人' : '') + '）' : '';
  const failures = view.actions.filter(item => !item.enabled && item.failure).map(item => item.failure!.code);
  const claim = view.task.state === 'unclaimed' ? view.actions.find(item => item.action === 'claim')?.failure?.code : undefined;
  const code = claim ?? failures[0];
  if (!code) return step + '没有可执行的前进动作，测试流程无法继续。';
  const reason = (({
    access_denied: '只能由指定办理人' + paren + '办理，当前测试人不是该步骤的办理人',
    task_action_not_available: '只能由指定办理人' + paren + '办理，当前测试人不是该步骤的办理人',
    current_action_denied: '只能由指定办理人' + paren + '办理，当前测试人没有办理该步骤的权限',
    self_approval_denied: '不允许发起人审批自己的申请，需要由其他办理人' + paren + '办理',
    task_rule_not_satisfied: '尚未满足该步骤的办理条件（规则），请先补全测试数据',
    task_revision_or_state_conflict: '步骤状态刚刚发生变化，请稍后重试',
    instance_command_pending: '上一个操作还在处理中，请稍后重试',
    target_human_not_eligible: '没有合格的接收对象可选',
    task_not_claimable: '该步骤不能认领',
    delegation_pending: '该步骤已委托他人，正在等待对方处理',
    participant_not_ready: '办理人' + paren + '尚未轮到办理',
  } as Record<string, string>)[code]) ?? '当前不能办理（原因代码：' + code + '）';
  return step + reason + '，测试流程无法继续。';
}
export interface TaskView { task: OpenTask; actions: TaskOption[]; editableFieldIds: string[]; instanceId?: string }
export const TEST_FILE_CONTENT = 'Agent业务产出平台一键发布测试生成的示例文件，仅用于测试。';
export const testFileName = (fieldName: string) => '测试-' + fieldName + '.txt';
export const testFilePurpose = (fieldName: string) => '测试-' + fieldName;

export interface PublishAllDeps {
  newKey(): string;
  ensureDeployment(): Promise<string>;
  prepare(row: CapabilityPlanRow): Promise<PublishCandidate>;
  publish(candidate: PublishCandidate): Promise<void>;
  queryTest(candidate: PublishCandidate, instanceId: string): Promise<void>;
  enterpriseTest(candidate: PublishCandidate, row: CapabilityPlanRow): Promise<void>;
  /** Submit a capability action test, wait for the command, record evidence; resolves the command target. */
  startTest(candidate: PublishCandidate, deploymentId: string, key: string): Promise<{ instanceId: string }>;
  taskTest(candidate: PublishCandidate, view: TaskView, action: RuntimeActionName, key: string, targetUserId?: string): Promise<void>;
  /** Ordinary runtime start / task action (no evidence); waits for the command. */
  plainStart(deploymentId: string, key: string): Promise<{ instanceId: string }>;
  plainTask(view: TaskView, action: RuntimeActionName, key: string): Promise<void>;
  /** Open tasks of an instance as the server reports them, waiting briefly for the next one. */
  openTask(instanceId: string): Promise<TaskView | undefined>;
  /** A readable reason when a step offers no action to advance with (optional; names the step and the handler). */
  explainStuck?(view: TaskView): Promise<string>;
  /** The action path from the first step to a node (data/publish-coverage.ts); undefined when it cannot be walked automatically. */
  pathTo?(nodeId: string): PathStep[] | undefined;
  format(reason: unknown): string;
  onRow(rowId: string, state: RowState): void;
}

const MAX_STEPS = 40;

export const VERSION_BLOCKED_MESSAGE = '测试版本的依赖当前无法核验（例如字段外发规则不可用），未发起任何测试流程。';
export const isVersionBlocked = (reason: unknown) =>
  reason instanceof HttpResponseError && reason.status === 409 && reason.reasonCode === 'authoritative_dependencies_required';

/** A task the engine could not assign stops the run; the reason names the step and the cause. */
export function interventionReason(errorCode: string | null | undefined, stepName: string): string {
  const step = '「' + stepName + '」';
  if (errorCode === 'required_human_unavailable') return step + '指定的处理人当前不可用（未启用、资料不全或没有该步骤所需的业务角色），测试流程无法继续。';
  if (errorCode === 'no_eligible_human') return step + '没有可处理的人员（无人持有所需业务角色），测试流程无法继续。';
  if (errorCode === 'assignment_rule_unresolved' || errorCode === 'assignment_rule_not_unique') return step + '的分配规则无法确定处理人，测试流程无法继续。';
  return step + '需要人工介入，测试流程无法继续。';
}

/**
 * Sequential, server-driven execution. The next step is always read from the server;
 * rejecting, cancelling or withdrawing is only ever done for a reject capability's own test.
 */
export async function runPublishAll(deps: PublishAllDeps, rows: CapabilityPlanRow[], only?: ReadonlySet<string>): Promise<Record<string, RowState>> {
  const result: Record<string, RowState> = {};
  const set = (row: CapabilityPlanRow, state: RowState) => { result[row.capabilityId] = state; deps.onRow(row.capabilityId, state); };
  const todo = new Map<string, CapabilityPlanRow>();
  for (const row of rows) {
    if (row.published) set(row, { status: 'published' });
    else if (!rowRunnable(row)) set(row, { status: 'skipped', reason: row.blocked ?? '需要先选择对应的人工步骤' });
    else if (!only || only.has(row.capabilityId)) { todo.set(row.capabilityId, row); set(row, { status: 'pending' }); }
    else set(row, { status: 'skipped', reason: '本次未选择重试' });
  }
  if (!todo.size) return result;

  const fail = (row: CapabilityPlanRow, reason: unknown) => set(row, { status: 'failed', reason: deps.format(reason) });
  const dependentOnRest = (reason: string, group: readonly CapabilityPlanRow[]) => { for (const row of group) if (result[row.capabilityId].status === 'pending') set(row, { status: 'dependent', reason }); };

  async function passed(row: CapabilityPlanRow, candidate: PublishCandidate) {
    await deps.publish(candidate);
    set(row, { status: 'published' });
  }
  let versionBlocked = false;
  async function prepared(row: CapabilityPlanRow): Promise<PublishCandidate | undefined> {
    set(row, { status: 'preparing' });
    try { const candidate = await deps.prepare(row); set(row, { status: 'testing' }); return candidate; }
    catch (reason) { if (isVersionBlocked(reason)) versionBlocked = true; fail(row, reason); return undefined; }
  }
  const pendingFor = (action: RuntimeActionName | 'start', nodeId: string | null) => {
    for (const row of todo.values()) {
      if (result[row.capabilityId].status !== 'pending') continue;
      if (action === 'start' ? row.operation === 'start' : row.operation === 'task_action' && row.taskAction === action && row.nodeId === nodeId) return row;
    }
    return undefined;
  };
  /** One task step: through its capability test when one is pending, otherwise the ordinary action. */
  async function stepTask(view: TaskView, action: RuntimeActionName): Promise<boolean> {
    const row = pendingFor(action, view.task.nodeId);
    const key = deps.newKey();
    if (!row) { await deps.plainTask(view, action, key); return true; }
    const candidate = await prepared(row);
    if (!candidate) { await deps.plainTask(view, action, deps.newKey()); return false; }
    try { await deps.taskTest(candidate, view, action, key); await passed(row, candidate); return true; }
    catch (reason) { fail(row, reason); throw reason; }
  }
  const usable = (view: TaskView, action: RuntimeActionName) => view.actions.some(item => item.action === action && item.enabled);
  async function advance(view: TaskView): Promise<void> {
    if (view.task.state === 'unclaimed' && usable(view, 'claim')) { await stepTask(view, 'claim'); return; }
    const forward = FORWARD.find(action => usable(view, action));
    if (!forward) throw new Error(deps.explainStuck ? await deps.explainStuck(view) : NO_FORWARD);
    await stepTask(view, forward);
  }

  let deploymentId: string;
  try { deploymentId = await deps.ensureDeployment(); }
  catch (reason) { for (const row of todo.values()) fail(row, reason); return result; }

  const first = pendingFor('start', null) ?? [...todo.values()].find(row => result[row.capabilityId].status === 'pending');
  if (first) {
    try { await deps.prepare(first); }
    catch (reason) {
      if (isVersionBlocked(reason)) {
        for (const row of todo.values()) set(row, { status: 'failed', reason: VERSION_BLOCKED_MESSAGE });
        return result;
      }
    }
  }

  for (const row of [...todo.values()].filter(item => item.operation === 'enterprise_query' || item.operation === 'enterprise_action')) {
    if (result[row.capabilityId].status !== 'pending') continue;
    const candidate = await prepared(row);
    if (!candidate) continue;
    try { await deps.enterpriseTest(candidate, row); await passed(row, candidate); } catch (reason) { fail(row, reason); }
  }
  const isTaskRow = (row: CapabilityPlanRow) => row.operation === 'task_action';
  const mainRows = [...todo.values()].filter(row => row.operation !== 'enterprise_query' && row.operation !== 'enterprise_action' && (!row.taskAction || !SIDE_ACTIONS.has(row.taskAction)));
  // A run of single rows (重新测试) goes straight to their paths; the main instance is for starts and queries.
  const needsMain = !only || mainRows.some(row => !isTaskRow(row));

  if (mainRows.length && needsMain) {
    let instanceId: string | undefined;
    const startRow = pendingFor('start', null);
    try {
      if (startRow) {
        const candidate = await prepared(startRow);
        if (candidate) {
          try { instanceId = (await deps.startTest(candidate, deploymentId, deps.newKey())).instanceId; await passed(startRow, candidate); }
          catch (reason) { fail(startRow, reason); }
        }
      }
      if (versionBlocked) throw new Error(VERSION_BLOCKED_MESSAGE);
      if (!instanceId) instanceId = (await deps.plainStart(deploymentId, deps.newKey())).instanceId;
    } catch (reason) {
      for (const row of mainRows) if (result[row.capabilityId].status === 'pending') fail(row, reason);
      instanceId = undefined;
    }
    if (instanceId) {
      for (const row of mainRows.filter(item => item.operation === 'instance')) {
        if (result[row.capabilityId].status !== 'pending') continue;
        const candidate = await prepared(row);
        if (!candidate) continue;
        try { await deps.queryTest(candidate, instanceId); await passed(row, candidate); } catch (reason) { fail(row, reason); }
      }
      try {
        for (let step = 0; step < MAX_STEPS; step++) {
          const view = await deps.openTask(instanceId);
          if (!view) break;
          await advance(view);
        }
      } catch (reason) {
        dependentOnRest('依赖的测试流程未完成：' + deps.format(reason), mainRows);
      }
    }
  }

  // Every step action the main instance did not reach gets one instance that follows its path.
  const blockedAt = new Map<string, string>();
  const pathOf = (row: CapabilityPlanRow) => (row.nodeId && deps.pathTo ? deps.pathTo(row.nodeId) : undefined);
  const remaining = [...todo.values()].filter(row => isTaskRow(row) && result[row.capabilityId].status === 'pending')
    .map((row, index) => ({ row, index, length: pathOf(row)?.length ?? Infinity }))
    .sort((a, b) => a.length - b.length || a.index - b.index);
  for (const { row } of remaining) {
    if (result[row.capabilityId].status !== 'pending' || !row.taskAction || !row.nodeId) continue;
    const action = row.taskAction, nodeId = row.nodeId;
    const path = pathOf(row);
    if (!path) { set(row, { status: 'failed', reason: UNREACHABLE_REASON }); continue; }
    const blocker = path.map(step => blockedAt.get(step.nodeId)).find(Boolean);
    if (blocker) { set(row, { status: 'failed', reason: blocker }); continue; }
    let walked = 0;
    try {
      if (versionBlocked) throw new Error(VERSION_BLOCKED_MESSAGE);
      const { instanceId } = await deps.plainStart(deploymentId, deps.newKey());
      for (let step = 0; step < MAX_STEPS; step++) {
        const view = await deps.openTask(instanceId);
        if (!view) throw new Error('测试流程已结束，没有走到此能力所在的步骤。');
        const atTarget = walked >= path.length;
        const expected = atTarget ? nodeId : path[walked].nodeId, wanted = atTarget ? action : path[walked].action;
        if (view.task.nodeId !== expected) throw new Error('测试流程没有走到此能力所在的步骤。');
        if (view.task.state === 'unclaimed' && wanted !== 'claim' && usable(view, 'claim')) { await stepTask(view, 'claim'); continue; }
        const option = view.actions.find(item => item.action === action);
        const targetUserId = TARGET_ACTIONS.has(action) ? option?.eligibleTargetIds?.[0] : undefined;
        if (atTarget && TARGET_ACTIONS.has(action) && !targetUserId) throw new Error('目标范围内没有合格的接收人（需要除本人以外的可用对象），无法自动测试。');
        if (!usable(view, wanted)) {
          const reason = deps.explainStuck ? await deps.explainStuck(view) : NO_FORWARD;
          if (!atTarget) blockedAt.set(expected, reason);
          throw new Error(reason);
        }
        if (!atTarget) { await stepTask(view, wanted); walked += 1; continue; }
        const candidate = await prepared(row);
        if (!candidate) break;
        await deps.taskTest(candidate, view, action, deps.newKey(), targetUserId);
        await passed(row, candidate);
        break;
      }
    } catch (reason) {
      if (result[row.capabilityId].status !== 'failed') fail(row, reason);
    }
    if (result[row.capabilityId].status === 'pending') set(row, { status: 'failed', reason: '测试流程没有走到此能力所在的步骤。' });
  }
  for (const row of todo.values()) if (result[row.capabilityId].status === 'pending') set(row, { status: 'failed', reason: '测试流程已结束，但没有走到此步骤' });
  return result;
}
