import { FORWARD_ACTIONS, type TaskView } from './publish-all';
import { UNREACHABLE_REASON, type PathStep } from './publish-coverage';
import type { EvaluationCase, SeedCapability, TaskActionKind } from './routing-evaluation';
import type { RuntimeActionName } from './workflow-runtime-contract';

export type ContextState = 'unclaimed' | 'mine';

/** One task situation the agent's router needs so that a task-action capability is presented to the model. */
export interface TaskContextNeed {
  key: string; nodeId: string; stepName: string; state: ContextState; actions: TaskActionKind[]; publicationIds: string[];
}
/** `code` is the closed preparation code sent to the failure diagnosis. */
export interface UnresolvedCapability { publicationId: string; reason: string; code?: string }
export const preparationCode = (reason: unknown): string => {
  const code = (reason as { interventionCode?: unknown } | null)?.interventionCode;
  if (typeof code === 'string' && /^[A-Za-z0-9_.-]{1,64}$/.test(code)) return 'intervention:' + code;
  const message = reason instanceof Error ? reason.message : '';
  if (/没有走到|没有可执行的前进动作|推进步骤过多|没有产生下一个待办|无法自动走到/.test(message)) return 'step_unreachable';
  return 'environment';
};
export interface ExistingTask { taskId: string; nodeId: string; state: 'unclaimed' | 'assigned' | 'in_progress'; mine: boolean; enabledActions: string[] }

export const stateForAction = (action: TaskActionKind): ContextState => action === 'claim' ? 'unclaimed' : 'mine';

/** Deduplicated (node, state) needs for the task-action capabilities that the cases expect. */
export function planTaskContexts(
  cases: readonly EvaluationCase[], capabilities: readonly SeedCapability[], nodeIdOf: (stepName: string) => string | null,
): { needs: TaskContextNeed[]; unresolved: UnresolvedCapability[] } {
  const wanted = new Set(cases.map(item => item.expectedPublicationId).filter((id): id is string => !!id));
  const needs = new Map<string, TaskContextNeed>();
  const unresolved: UnresolvedCapability[] = [];
  for (const capability of capabilities) {
    if (!wanted.has(capability.publicationId) || capability.operation !== 'task_action') continue;
    const nodeId = capability.nodeId ?? (capability.stepName ? nodeIdOf(capability.stepName) : null);
    if (!capability.taskAction || !capability.stepName && !capability.nodeId) { unresolved.push({ publicationId: capability.publicationId, reason: '无法确定「' + capability.name + '」的办理步骤或动作', code: 'environment' }); continue; }
    if (!nodeId) { unresolved.push({ publicationId: capability.publicationId, reason: '无法确定「' + capability.stepName + '」对应的流程步骤' }); continue; }
    const state = stateForAction(capability.taskAction), key = nodeId + ':' + state;
    const need = needs.get(key) ?? { key, nodeId, stepName: capability.stepName ?? capability.name, state, actions: [], publicationIds: [] };
    if (!need.actions.includes(capability.taskAction)) need.actions.push(capability.taskAction);
    need.publicationIds.push(capability.publicationId);
    needs.set(key, need);
  }
  return { needs: [...needs.values()], unresolved };
}

export function suitable(task: ExistingTask, need: TaskContextNeed): boolean {
  if (task.nodeId !== need.nodeId) return false;
  if (need.state === 'unclaimed') return task.state === 'unclaimed' && task.enabledActions.includes('claim');
  return task.state !== 'unclaimed' && task.mine && need.actions.every(action => task.enabledActions.includes(action));
}

export interface PreparationPlan { reuse: { need: TaskContextNeed; taskId: string }[]; create: TaskContextNeed[] }

/** Reuse the tester's own suitable tasks first; each task serves one need. */
export function planPreparation(needs: readonly TaskContextNeed[], existing: readonly ExistingTask[]): PreparationPlan {
  const used = new Set<string>();
  const plan: PreparationPlan = { reuse: [], create: [] };
  for (const need of needs) {
    const hit = existing.find(task => !used.has(task.taskId) && suitable(task, need));
    if (hit) { used.add(hit.taskId); plan.reuse.push({ need, taskId: hit.taskId }); } else plan.create.push(need);
  }
  return plan;
}

export const planSummaryText = (plan: PreparationPlan) =>
  '将复用 ' + plan.reuse.length + ' 个现有待办，新建 ' + plan.create.length + ' 个测试流程并推进到对应步骤；评估结束后自动终止新建的流程。';

export interface PreparationDeps {
  ensureDeployment(): Promise<string>;
  start(deploymentId: string, key: string): Promise<{ instanceId: string }>;
  openTask(instanceId: string): Promise<TaskView | undefined>;
  explainStuck?(view: TaskView): Promise<string>;
  /** The action path from the first step to a node (data/publish-coverage.ts); undefined when it cannot be walked automatically. */
  pathTo?(nodeId: string): PathStep[] | undefined;
  act(view: TaskView, action: RuntimeActionName, key: string): Promise<void>;
  interaction(taskId: string): Promise<TaskView>;
  newKey(): string;
}
export interface PreparationResult {
  createdInstanceIds: string[]; unavailable: UnresolvedCapability[]; ready: number; error?: string;
}

const usable = (view: TaskView, action: string) => view.actions.some(item => item.action === action && item.enabled);
const MAX_STEPS = 40;

function checkActions(need: TaskContextNeed, view: TaskView): UnresolvedCapability[] {
  const missing = need.actions.filter(action => !usable(view, action));
  return missing.length
    ? need.publicationIds.map(id => ({ publicationId: id, code: 'action_not_offered', reason: '无法准备待办：「' + need.stepName + '」的待办当前不提供所需动作' }))
    : [];
}

/** Drive one new instance to the need's node; stops before claiming for an unclaimed need. */
async function drive(deps: PreparationDeps, deploymentId: string, need: TaskContextNeed, created: string[]): Promise<TaskView> {
  // With the workflow's action paths, follow the one leading to the step (e.g. 驳回 then 补充并重新提交) instead of always moving forward.
  const path = deps.pathTo ? deps.pathTo(need.nodeId) : undefined;
  if (deps.pathTo && !path) throw new Error('「' + need.stepName + '」' + UNREACHABLE_REASON);
  const { instanceId } = await deps.start(deploymentId, deps.newKey());
  created.push(instanceId);
  let walked = 0;
  for (let step = 0; step < MAX_STEPS; step++) {
    const view = await deps.openTask(instanceId);
    if (!view) throw new Error('测试流程已结束，没有走到「' + need.stepName + '」。');
    if (path && walked < path.length) {
      const { nodeId, action } = path[walked];
      if (view.task.nodeId !== nodeId) throw new Error('测试流程没有按预期路线走到「' + need.stepName + '」。');
      if (view.task.state === 'unclaimed' && usable(view, 'claim')) { await deps.act(view, 'claim', deps.newKey()); continue; }
      if (!usable(view, action)) throw new Error(deps.explainStuck ? await deps.explainStuck(view) : '「' + view.task.nodeId + '」当前不能执行路线上的动作，测试流程无法继续。');
      await deps.act(view, action, deps.newKey());
      walked += 1;
      continue;
    }
    if (path && view.task.nodeId !== need.nodeId) throw new Error('测试流程没有按预期路线走到「' + need.stepName + '」。');
    if (view.task.nodeId === need.nodeId) {
      if (need.state === 'unclaimed') return view;
      if (view.task.state === 'unclaimed') {
        if (!usable(view, 'claim')) return view;
        await deps.act(view, 'claim', deps.newKey());
        continue;
      }
      return view;
    }
    const forward = view.task.state === 'unclaimed' && usable(view, 'claim') ? 'claim' as const : FORWARD_ACTIONS.find(action => usable(view, action));
    if (!forward) throw new Error(deps.explainStuck ? await deps.explainStuck(view) : '「' + view.task.nodeId + '」没有可执行的前进动作，测试流程无法继续。');
    await deps.act(view, forward, deps.newKey());
  }
  throw new Error('推进步骤过多，已停止。');
}

/** Creates the planned instances; never throws, reports per-capability reasons and the instances to clean up. */
export async function runPreparation(deps: PreparationDeps, plan: PreparationPlan, format: (reason: unknown) => string, onProgress: (done: number, total: number) => void = () => undefined): Promise<PreparationResult> {
  const result: PreparationResult = { createdInstanceIds: [], unavailable: [], ready: 0 };
  const total = plan.reuse.length + plan.create.length;
  let done = 0;
  const step = () => { done += 1; onProgress(done, total); };
  onProgress(0, total);
  const create = [...plan.create];
  for (const { need, taskId } of plan.reuse) {
    // A reused task may have ended since the plan was read; then the need gets a new instance instead.
    try {
      const missing = checkActions(need, await deps.interaction(taskId));
      if (missing.length) create.push(need); else { result.ready += 1; step(); }
    } catch { create.push(need); }
  }
  if (!create.length) return result;
  let deploymentId: string;
  try { deploymentId = await deps.ensureDeployment(); }
  catch (reason) {
    result.unavailable.push(...create.flatMap(need => need.publicationIds.map(id => ({ publicationId: id, code: 'environment', reason: '无法准备待办：' + format(reason) }))));
    return result;
  }
  for (const need of create) {
    try {
      const view = await drive(deps, deploymentId, need, result.createdInstanceIds);
      const missing = checkActions(need, view);
      if (missing.length) result.unavailable.push(...missing); else result.ready += 1;
    } catch (reason) {
      result.unavailable.push(...need.publicationIds.map(id => ({ publicationId: id, code: preparationCode(reason), reason: '无法准备待办：' + format(reason) })));
    }
    step();
  }
  return result;
}
