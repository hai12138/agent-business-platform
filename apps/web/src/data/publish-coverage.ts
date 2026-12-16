import type { BusinessVersion } from './business-modeling-contract';
import type { RuntimeActionName } from './workflow-runtime-contract';

type Blueprint = BusinessVersion['blueprint'];
export interface PathStep { nodeId: string; action: RuntimeActionName }

export const UNREACHABLE_REASON = '该步骤只能通过带条件的动作到达（或没有任何动作指向它），无法自动走到。请在业务设计器中检查流程。';

/**
 * Which action sequence leads from the first human step to a node. Only actions that name their next
 * step and carry neither a rule nor a receiving-person scope are path edges; claim stays on its node.
 * Shortest path first; ties follow the declared order of steps and actions.
 */
export function buildCoverage(blueprint: Blueprint): { initial: string | null; pathTo(nodeId: string): PathStep[] | undefined } {
  const tasks = blueprint.runtime_definition?.human_tasks ?? [];
  const known = new Set(tasks.map(task => task.node_id));
  const targets = new Map<string, Array<{ action: RuntimeActionName; to: string }>>();
  for (const task of tasks) {
    const out: Array<{ action: RuntimeActionName; to: string }> = [];
    for (const item of task.actions) {
      if (item.action === 'claim' || !item.target_node_id || item.rule_id || item.target_scope || !known.has(item.target_node_id)) continue;
      out.push({ action: item.action, to: item.target_node_id });
    }
    targets.set(task.node_id, out);
  }
  const targeted = new Set([...targets.values()].flatMap(list => list.map(item => item.to)));
  const order = (blueprint.workflow?.nodes ?? []).map(node => node.id).filter(id => known.has(id));
  const ordered = order.length ? order : tasks.map(task => task.node_id);
  const initial = ordered.find(id => !targeted.has(id)) ?? ordered[0] ?? null;
  const paths = new Map<string, PathStep[]>();
  if (initial) {
    paths.set(initial, []);
    const queue = [initial];
    for (let head = 0; head < queue.length; head++) {
      const node = queue[head];
      for (const edge of targets.get(node) ?? []) {
        if (paths.has(edge.to)) continue;
        paths.set(edge.to, [...(paths.get(node) as PathStep[]), { nodeId: node, action: edge.action }]);
        queue.push(edge.to);
      }
    }
  }
  return { initial, pathTo: nodeId => paths.get(nodeId) };
}
