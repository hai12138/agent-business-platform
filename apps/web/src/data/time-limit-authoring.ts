import { decodeBlueprint, proposalDefinition, realBlueprint } from './business-api';
import { canonicalCapabilityValue } from './business-capability-authoring';
import type { BusinessBlueprint, Interview } from './business-modeling-contract';
import { DataError, type RecordModel } from './contracts';
import { nextWorkflowRevision } from './node-notification-authoring';
import { isTimeLimit, timeLimitText, type TimeLimit } from './time-limit';
import { randomId } from './webcrypto';

type Runtime = NonNullable<BusinessBlueprint['runtime_definition']>;
type Task = { node_id: string; time_limit?: TimeLimit };
export type TimeLimitTarget = { kind: 'node'; nodeId: string } | { kind: 'process' };

const equal = (a: unknown, b: unknown) => canonicalCapabilityValue(a) === canonicalCapabilityValue(b);
const fail = (message = '办理时限提案无法核实') => new DataError('validation', message);

export function currentTimeLimit(blueprint: BusinessBlueprint, target: TimeLimitTarget): TimeLimit | null {
  const runtime = blueprint.runtime_definition;
  if (target.kind === 'process') return runtime?.process_time_limit ?? null;
  return (runtime?.human_tasks as Task[] | undefined)?.find(task => task.node_id === target.nodeId)?.time_limit ?? null;
}

/** Wizard step-card lines; empty when no limit is set. */
export function stepTimeLimitLine(blueprint: BusinessBlueprint, nodeId: string): string {
  const limit = currentTimeLimit(blueprint, { kind: 'node', nodeId });
  return limit ? '办理时限：' + timeLimitText(limit) : '';
}
export function processTimeLimitLine(blueprint: BusinessBlueprint): string {
  const limit = currentTimeLimit(blueprint, { kind: 'process' });
  return limit ? '流程整体时限：' + timeLimitText(limit) : '';
}

/** Same rule as the server definition: an integer 1–9999 and minute / hour / day / week. */
export function validateTimeLimit(limit: TimeLimit): void {
  if (!isTimeLimit(limit)) throw fail('时限需为 1–9999 的整数，单位为分钟、小时、天或周');
}

function withLimit(blueprint: BusinessBlueprint, target: TimeLimitTarget, limit: TimeLimit | null): Runtime {
  const value = structuredClone(blueprint.runtime_definition!) as Runtime;
  if (target.kind === 'process') {
    if (limit) value.process_time_limit = limit; else delete value.process_time_limit;
    return value;
  }
  const task = (value.human_tasks as Task[]).find(item => item.node_id === target.nodeId);
  if (!task) throw fail('节点不是人工任务');
  if (limit) task.time_limit = limit; else delete task.time_limit;
  return value;
}

export function timeLimitInterview(record: RecordModel, target: TimeLimitTarget, limit: TimeLimit | null, history: RecordModel[]): Interview {
  const before = realBlueprint(record);
  if (record.status !== 'Draft' || before.schema_version === '1' || before.requirements.some(need => !need.confirmed) || !before.runtime_definition) throw fail('仅可编辑已确认需求的当前草稿');
  if (limit) validateTimeLimit(limit);
  const value = withLimit(before, target, limit);
  if (equal(value, before.runtime_definition)) throw fail('办理时限未变化');
  decodeBlueprint({ ...before, runtime_definition: value });
  const revision = nextWorkflowRevision(record, history);
  const label = target.kind === 'process' ? '流程整体' : '节点 ' + target.nodeId;
  return { statement: '配置' + label + '的办理时限；流程工件修订 ' + before.workflow!.revision + ' → ' + revision + '。\n请求标识：' + randomId(), operations: [{ kind: 'set_runtime_definition', value }, { kind: 'set_workflow', value: { ...before.workflow!, revision } }] };
}

function stripLimits(value: Runtime) {
  const copy = { ...value, human_tasks: (value.human_tasks as Task[]).map(task => { const item = { ...task }; delete item.time_limit; return item; }) } as Record<string, unknown>;
  delete copy.process_time_limit;
  return copy;
}

export function timeLimitProposal(base: RecordModel, interview: Interview, proposal: RecordModel, actor: string): BusinessBlueprint {
  const d = proposalDefinition(proposal), before = realBlueprint(base), [op, flow] = interview.operations;
  if (interview.operations.length !== 2 || op.kind !== 'set_runtime_definition' || flow.kind !== 'set_workflow' || !before.workflow || flow.value.revision <= before.workflow.revision || !equal({ ...flow.value, revision: before.workflow.revision }, before.workflow) || d.actor_id !== actor || d.business_id !== base.id || d.base_revision !== base.revision || !equal(d.interview, interview)) throw fail();
  const expected = decodeBlueprint({ ...before, runtime_definition: op.value, workflow: flow.value });
  if (!equal(d.proposed, expected) || !equal(stripLimits(op.value as Runtime), stripLimits(before.runtime_definition!))
    || d.diff.some(part => part.section !== 'runtime_definition' && part.section !== 'workflow')) throw fail('提案含未审阅的其他定义变更');
  return expected;
}
