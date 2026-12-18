import type { BusinessBlueprint } from './business-modeling-contract';

/** The one verb table of the task actions (names as the backend allows them). */
export const ACTION_TEXT: Record<string, string> = { claim: '认领', release: '释放', approve: '批准', reject: '驳回', complete: '完成', submit: '提交', return: '退回', withdraw: '撤回', cancel: '取消', transfer: '转交', delegate: '委派', add_participant: '加签' };

/**
 * Business rules a change relaxes: a removed or no longer required field, a removed step, an action
 * a step no longer offers, a step that now allows approving one's own request, a removed time limit.
 * An automatic repair may never make such a change; adding or tightening is not listed.
 */
export function relaxedRules(before: BusinessBlueprint, after: BusinessBlueprint): string[] {
  const found: string[] = [];
  const afterFields = new Map(after.fields.map(field => [field.id, field]));
  for (const field of before.fields) {
    const next = afterFields.get(field.id);
    if (!next) found.push('删除了字段「' + field.name + '」');
    else if (field.required && !next.required) found.push('「' + field.name + '」由必填改为可选');
  }
  const afterNodes = new Set((after.workflow?.nodes ?? []).map(node => node.id));
  const nodeName = new Map((before.workflow?.nodes ?? []).map(node => [node.id, node.name]));
  for (const node of before.workflow?.nodes ?? []) {
    if ((node.kind === 'human_task' || node.kind === 'capability') && !afterNodes.has(node.id)) found.push('删除了步骤「' + node.name + '」');
  }
  const afterTasks = new Map((after.runtime_definition?.human_tasks ?? []).map(task => [task.node_id, task]));
  for (const task of before.runtime_definition?.human_tasks ?? []) {
    const next = afterTasks.get(task.node_id);
    if (!next) continue;
    const step = nodeName.get(task.node_id) ?? task.node_id;
    const offered = new Set(next.actions.map(item => item.action));
    for (const action of new Set(task.actions.map(item => item.action))) {
      if (!offered.has(action)) found.push('「' + step + '」去掉了「' + (ACTION_TEXT[action] ?? action) + '」');
    }
    if (task.forbid_self_approval && !next.forbid_self_approval) found.push('「' + step + '」允许本人审批自己的申请');
    if (task.time_limit && !next.time_limit) found.push('「' + step + '」去掉了办理时限');
  }
  return found;
}
