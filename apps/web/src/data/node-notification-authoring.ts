import { decodeBlueprint, proposalDefinition, realBlueprint } from './business-api';
import { canonicalCapabilityValue } from './business-capability-authoring';
import type { BusinessBlueprint, Interview } from './business-modeling-contract';
import { DataError, type RecordModel } from './contracts';
import { randomId } from './webcrypto';

export type NotificationRecipient =
  | { kind: 'applicant' } | { kind: 'applicant_unit_leader' } | { kind: 'participants' }
  | { kind: 'node_handlers'; node_ids: string[] } | { kind: 'person'; user_ids: string[] }
  | { kind: 'org_unit'; unit_ids: string[]; include_descendants: boolean };
export interface NodeCompletionNotification { enabled: boolean; recipients: NotificationRecipient[] }

const equal = (a: unknown, b: unknown) => canonicalCapabilityValue(a) === canonicalCapabilityValue(b);
const fail = (message = '节点通知提案无法核实') => new DataError('validation', message);
type Task = { node_id: string; completion_notification?: NodeCompletionNotification };

export function humanNodeIds(blueprint: BusinessBlueprint): string[] {
  return (blueprint.runtime_definition?.human_tasks ?? []).map(task => task.node_id);
}

export function currentNodeNotification(blueprint: BusinessBlueprint, nodeId: string): NodeCompletionNotification | null {
  const task = (blueprint.runtime_definition?.human_tasks as Task[] | undefined)?.find(item => item.node_id === nodeId);
  return task?.completion_notification ?? null;
}

/** Validates the recipient list the same way the server blueprint validator does. */
export function validateNodeNotification(config: NodeCompletionNotification, nodeIds: readonly string[]): void {
  const { recipients } = config;
  if (typeof config.enabled !== 'boolean' || recipients.length < 1 || recipients.length > 20) throw fail('请至少选择一类收件人（最多 20 项）');
  for (const item of recipients) {
    if (item.kind === 'node_handlers' && (!item.node_ids.length || item.node_ids.length > 50 || new Set(item.node_ids).size !== item.node_ids.length || item.node_ids.some(id => !nodeIds.includes(id)))) throw fail('指定节点必须是本业务的人工节点');
    if (item.kind === 'person' && (!item.user_ids.length || item.user_ids.length > 50)) throw fail('请选择人员');
    if (item.kind === 'org_unit' && (!item.unit_ids.length || item.unit_ids.length > 50)) throw fail('请选择部门');
  }
}

function withNotification(blueprint: BusinessBlueprint, nodeId: string, config: NodeCompletionNotification | null) {
  const value = structuredClone(blueprint.runtime_definition!);
  const task = (value.human_tasks as Task[]).find(item => item.node_id === nodeId);
  if (!task) throw fail('节点不是人工任务');
  if (config) task.completion_notification = config; else delete task.completion_notification;
  return value;
}

export function nextWorkflowRevision(record: RecordModel, history: RecordModel[]): number {
  const before = realBlueprint(record), workflow = before.workflow;
  if (!workflow || !history.length || history.some(row => row.source !== 'api' || row.module !== 'revisions' || row.fields.target !== record.id)) throw fail('无法核实完整业务修订历史');
  const numbers = history.map(row => decodeBlueprint(JSON.parse(String(row.fields.s2_blueprint)))).filter(item => item.workflow?.id === workflow.id).map(item => item.workflow!.revision);
  const revision = Math.max(workflow.revision, ...numbers) + 1;
  if (numbers.some(value => !Number.isSafeInteger(value) || value < 1) || !Number.isSafeInteger(revision)) throw fail('流程修订无效');
  return revision;
}

export function nodeNotificationInterview(record: RecordModel, nodeId: string, config: NodeCompletionNotification | null, history: RecordModel[]): Interview {
  const before = realBlueprint(record);
  if (record.status !== 'Draft' || before.schema_version === '1' || before.requirements.some(need => !need.confirmed) || !before.runtime_definition) throw fail('仅可编辑已确认需求的当前草稿');
  if (config) validateNodeNotification(config, humanNodeIds(before));
  const value = withNotification(before, nodeId, config);
  if (equal(value, before.runtime_definition)) throw fail('节点通知未变化');
  decodeBlueprint({ ...before, runtime_definition: value });
  const revision = nextWorkflowRevision(record, history);
  return { statement: '配置节点 ' + nodeId + ' 的完成后通知（不含业务字段值）；流程工件修订 ' + before.workflow!.revision + ' → ' + revision + '。\n请求标识：' + randomId(), operations: [{ kind: 'set_runtime_definition', value }, { kind: 'set_workflow', value: { ...before.workflow!, revision } }] };
}

export function nodeNotificationProposal(base: RecordModel, interview: Interview, proposal: RecordModel, actor: string): BusinessBlueprint {
  const d = proposalDefinition(proposal), before = realBlueprint(base), [op, flow] = interview.operations;
  if (interview.operations.length !== 2 || op.kind !== 'set_runtime_definition' || flow.kind !== 'set_workflow' || !before.workflow || flow.value.revision <= before.workflow.revision || !equal({ ...flow.value, revision: before.workflow.revision }, before.workflow) || d.actor_id !== actor || d.business_id !== base.id || d.base_revision !== base.revision || !equal(d.interview, interview)) throw fail();
  const expected = decodeBlueprint({ ...before, runtime_definition: op.value, workflow: flow.value });
  const strip = (value: BusinessBlueprint['runtime_definition']) => ({ ...value!, human_tasks: (value!.human_tasks as Task[]).map(task => { const copy = { ...task }; delete copy.completion_notification; return copy; }) });
  if (!equal(d.proposed, expected) || !equal(strip(op.value), strip(before.runtime_definition))
    || d.diff.some(part => part.section !== 'runtime_definition' && part.section !== 'workflow')) throw fail('提案含未审阅的其他定义变更');
  return expected;
}
