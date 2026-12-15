import type { BusinessVersion } from './business-modeling-contract';
import { AttachmentClient } from './attachments';
import { accessToken } from './access';
import { ContentClient } from './content';
import { laneNamesOf } from './business-lanes';
import { loadDirectoryData } from './organization-directory';
import { interventionReason, stuckMessage, TEST_FILE_CONTENT, testFileName, testFilePurpose, type TaskView } from './publish-all';
import { platform } from './service';
import { runtimeClient } from './runtime-client';
import type { RuntimeActionName, RuntimeValue } from './workflow-runtime-contract';
import { randomId } from './webcrypto';

export const sleep = (ms: number) => new Promise<void>(resolve => setTimeout(resolve, ms));
const OPEN = new Set(['unclaimed', 'assigned', 'in_progress']);
const FILE_ACTIONS = new Set<RuntimeActionName>(['submit', 'approve', 'complete']);

export async function pollCommand<T extends { state: string; error_code?: string | null }>(read: () => Promise<T>, tries = 60, wait = 1000): Promise<T> {
  for (let i = 0; i < tries; i++) {
    const receipt = await read();
    if (receipt.state === 'succeeded') return receipt;
    if (receipt.state === 'failed') throw new Error('测试命令执行失败' + (receipt.error_code ? '（' + receipt.error_code + '）' : '') + '。');
    if (receipt.state === 'outcome_unknown') throw new Error('测试命令结果未知，请先到运行时核对，不要重复执行。');
    await sleep(wait);
  }
  throw new Error('等待测试命令完成超时，请稍后重试。');
}

export interface TestRuntimeDriverContext {
  version: BusinessVersion; ownerId: string; values?: Record<string, RuntimeValue>; wait?: number; comment?: string; keyPrefix?: string;
}

/** Shared by 一键发布 and the routing-evaluation preparation: start, advance, claim, upload test files. */
export function buildTestRuntimeDriver(context: TestRuntimeDriverContext) {
  const { version, ownerId } = context, wait = context.wait ?? 1000, values = context.values ?? {};
  const repository = runtimeClient.repository;
  const stepName = (nodeId: string) => version.blueprint.workflow?.nodes.find(node => node.id === nodeId)?.name ?? nodeId;
  const pick = (ids: readonly string[]) => Object.fromEntries(ids.filter(id => id in values).map(id => [id, values[id]])) as Record<string, RuntimeValue>;
  const view = async (taskId: string, revisionHint?: number): Promise<TaskView> => {
    const interaction = await runtimeClient.interaction(taskId);
    return {
      task: {
        id: interaction.task.id, nodeId: interaction.task.node_id, state: interaction.task.state as 'unclaimed', revision: revisionHint ?? interaction.task.revision,
        handlerIds: interaction.task.state === 'unclaimed' ? interaction.task.candidate_ids : interaction.task.participants.filter(item => ['active', 'waiting', 'delegated', 'awaiting_confirmation'].includes(item.state)).map(item => item.user_id),
      },
      actions: interaction.actions.map(item => ({ action: item.action, enabled: item.enabled, eligibleTargetIds: item.eligible_target_ids, failure: item.failure ? { code: item.failure.code } : null })),
      editableFieldIds: interaction.fields.filter(field => !field.readonly).map(field => field.id),
      instanceId: interaction.task.instance_id,
    };
  };
  const memory = new Map<string, string>();
  const storage = { getItem: (key: string) => memory.get(key) ?? null, setItem: (key: string, value: string) => { memory.set(key, value); } };
  const uploaded = new Map<string, string>();
  /** Test files live only in memory-backed recovery storage; nothing is left in localStorage. */
  const testFiles = async (current: TaskView, action: RuntimeActionName, ids: readonly string[]) => {
    const out: Record<string, RuntimeValue> = {};
    const fields = version.blueprint.fields.filter(field => field.field_type === 'file' && ids.includes(field.id));
    if (!fields.length || !FILE_ACTIONS.has(action)) return out;
    if (!current.instanceId) throw new Error('无法确定流程实例，不能上传测试附件。');
    const caps = await new ContentClient(platform.http).capabilities();
    for (const field of fields) {
      const cacheKey = current.instanceId + ':' + field.id;
      if (!uploaded.has(cacheKey)) {
        if (!caps.media_types.includes('text/plain')) throw new Error('当前环境不允许上传纯文本测试文件，无法自动填写附件字段「' + field.name + '」。');
        const attachments = new AttachmentClient(platform.http, current.instanceId, ownerId, storage, accessToken, 'instance');
        const revision = await attachments.currentRevision();
        if (revision === null) throw new Error('流程状态已变化，无法上传测试附件。');
        await attachments.upload(new File([TEST_FILE_CONTENT], testFileName(field.name), { type: 'text/plain' }), caps, revision);
        await attachments.attach(testFilePurpose(field.name));
        const row = (await attachments.page()).find(item => item.purpose === testFilePurpose(field.name) && item.state === 'attached');
        if (!row) throw new Error('测试附件未能关联到流程。');
        uploaded.set(cacheKey, row.id);
      }
      out[field.id] = uploaded.get(cacheKey)!;
    }
    return out;
  };
  const startFields = async (deploymentId: string) => {
    const start = await runtimeClient.startInteraction(deploymentId);
    return pick(start.fields.filter(field => !field.readonly).map(field => field.id));
  };
  const taskBody = (current: TaskView, action: RuntimeActionName, key: string, fields: Record<string, RuntimeValue>, targetUserId: string | null = null) => ({
    action, expected_revision: current.task.revision, idempotency_key: key, confirmed: true as const, comment: context.comment ?? '一键发布测试', target_user_id: targetUserId, fields,
  });
  return {
    pick, view, testFiles, taskBody, stepName,
    /** Names the step and its handler(s); the directory is read once and only when a step is stuck. */
    async explainStuck(current: TaskView): Promise<string> {
      let names: string[] = [];
      try {
        const lane = laneNamesOf(await loadDirectoryData());
        names = (current.task.handlerIds ?? []).map(id => lane.person(id)).filter((name): name is string => !!name);
      } catch { /* the message falls back to 指定办理人 */ }
      return stuckMessage(current, stepName(current.task.nodeId), names);
    },
    async ensureDeployment() {
      const find = async () => (await runtimeClient.deployments(version.business_id)).find(item => item.version_id === version.id);
      const existing = await find();
      if (existing?.ready) return existing.id;
      if (!existing) {
        const command = await repository.deploy(version.business_id, version.id, (context.keyPrefix ?? 'publish-all') + '-deploy-' + randomId());
        await pollCommand(() => repository.receipt(command.id), 90, wait);
      }
      for (let i = 0; i < 60; i++) {
        const current = await find();
        if (current?.ready) return current.id;
        await sleep(wait);
      }
      throw new Error('测试部署尚未就绪，请稍后重试。');
    },
    async plainStart(deploymentId: string, key: string) {
      const command = await repository.start(deploymentId, await startFields(deploymentId), key);
      await pollCommand(() => repository.receipt(command.id), 90, wait);
      return { instanceId: command.target_id };
    },
    async plainTask(current: TaskView, action: RuntimeActionName, key: string) {
      const command = await repository.action(current.task.id, taskBody(current, action, key, { ...pick(current.editableFieldIds), ...(await testFiles(current, action, current.editableFieldIds)) }));
      await pollCommand(() => repository.receipt(command.id), 90, wait);
    },
    /** The next open task of an instance; stops with a readable reason at an unassignable task. */
    async openTask(instanceId: string): Promise<TaskView | undefined> {
      for (let i = 0; i < 30; i++) {
        const detail = await runtimeClient.detail(instanceId);
        const open = detail.tasks.find(task => OPEN.has(task.state) && !task.pending_command_id);
        if (open) return view(open.id, open.revision);
        const stuck = detail.tasks.find(task => task.state === 'intervention_required');
        if (stuck) throw Object.assign(new Error(interventionReason(stuck.error_code, stepName(stuck.node_id))), { interventionCode: String(stuck.error_code ?? 'unknown').replace(/[^A-Za-z0-9_.-]/g, '_').slice(0, 64) || 'unknown' });
        if (detail.summary.workflow_state === 'completed' || detail.summary.workflow_state === 'cancelled') return undefined;
        await sleep(wait);
      }
      throw new Error('测试流程在等待时间内没有产生下一个待办，请到运行时核对。');
    },
  };
}
export type TestRuntimeDriver = ReturnType<typeof buildTestRuntimeDriver>;

export interface RoleState { id: string; name: string; held: boolean; result?: string }

/** Which of the required business roles the tester holds; names come from the business resources. */
export async function readRoleStates(businessId: string, ownerId: string, ids: readonly string[]): Promise<RoleState[]> {
  const rows = await platform.http.businesses.resources(businessId, 'business_role').catch(() => []);
  return Promise.all(ids.map(async id => {
    const assignments = await platform.http.roleAssignments('business-roles', id).catch(() => []);
    return { id, name: rows.find(row => row.id === id)?.name ?? id.slice(0, 8), held: assignments.some(row => row.status === 'active' && row.platform_user_id === ownerId) };
  }));
}

/** Assigns every missing role to the tester through the existing API; per-role results. */
export async function assignMissingRoles(states: readonly RoleState[], ownerId: string, format: (reason: unknown) => string): Promise<RoleState[]> {
  const next: RoleState[] = [];
  for (const role of states) {
    if (role.held) { next.push(role); continue; }
    try { await platform.http.assignRole('business-roles', role.id, ownerId); next.push({ ...role, held: true, result: '已分配' }); }
    catch (reason) { next.push({ ...role, result: format(reason) }); }
  }
  return next;
}

/** The tester's own open tasks of this business version at the given nodes, with their enabled actions. */
export async function listExistingTasks(driver: TestRuntimeDriver, version: BusinessVersion, ownerId: string, nodeIds: readonly string[]): Promise<import('./routing-preparation').ExistingTask[]> {
  const instances = (await runtimeClient.instances(version.business_id)).filter(item => item.version_id === version.id && item.workflow_state !== 'completed' && item.workflow_state !== 'cancelled');
  if (!instances.length) return [];
  const known = new Set(instances.map(item => item.id));
  const tasks = (await runtimeClient.tasks({ businessId: version.business_id })).filter(task => known.has(task.instance_id) && OPEN.has(task.state) && !task.pending_command_id && nodeIds.includes(task.node_id));
  const found: import('./routing-preparation').ExistingTask[] = [];
  for (const task of tasks) {
    try {
      const view = await driver.view(task.id);
      found.push({
        taskId: task.id, nodeId: task.node_id, state: task.state as 'unclaimed' | 'assigned' | 'in_progress',
        mine: task.participants.some(participant => participant.user_id === ownerId && (participant.state === 'active' || participant.state === 'waiting')),
        enabledActions: view.actions.filter(item => item.enabled).map(item => item.action),
      });
    } catch { /* an unreadable task is simply not reused */ }
  }
  return found;
}
