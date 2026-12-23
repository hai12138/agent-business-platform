import type { ReturnInfo, RuntimeTask } from '../data/workflow-runtime-contract';
import { Alert } from '../ui/components';
import { formatDateTime } from '../ui/datetime';
import { runtimeLabel } from './runtime-labels';

export const RETURNED_LABEL = '被退回，待处理';

/** The state a task shows: an open task that was sent back says so instead of 已分配 and the like. */
export function taskStateLabel(state: RuntimeTask['state'], returned: unknown): string {
  return returned && state !== 'completed' && state !== 'cancelled' ? RETURNED_LABEL : runtimeLabel(state);
}

/** Which step sent the work back, who and why. */
export function ReturnedAlert({ returned }: { returned: ReturnInfo }) {
  return <Alert tone="amber" title={'已被退回：' + returned.node_name}>
    {returned.items.map((item, index) => <div key={index}>
      <p>{item.handler_name ?? '处理人'} · {formatDateTime(item.at)}</p>
      <p style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>退回原因：{item.comment}</p>
    </div>)}
    {returned.outcome && <p>处理结果：{returned.outcome}</p>}
  </Alert>;
}
