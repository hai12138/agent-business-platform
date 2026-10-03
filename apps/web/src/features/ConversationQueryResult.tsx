import type { RuntimeProjection } from '../data/workflow-runtime';
import { Card, Empty, Status, Table } from '../ui/components';
import { Link } from '../ui/router';
import { RuntimeFields } from './RuntimeInteraction';
import { runtimeLabel } from './runtime-labels';

/** Read-only S3 facts. Model prose and a Query receipt never grant an Action. */
export function ConversationQueryResult({ projection }: { projection: RuntimeProjection }) {
  if (projection.kind === 'instances') return <Card title="查询结果">
    {projection.value.items.length ? <Table rows={projection.value.items} rowKey={row => row.id} columns={[
      { key: 'name', title: '业务 / 实例', render: row => <Link href={'/my-work/instances/' + row.id}>{row.business_name} · {row.id}</Link> },
      { key: 'business', title: '业务状态', render: row => <Status value={row.business_status_label} /> },
      { key: 'workflow', title: '流程状态', render: row => runtimeLabel(row.workflow_state) },
      { key: 'integration', title: '集成状态', render: row => runtimeLabel(row.integration_status) },
    ]} /> : <Empty title="当前授权范围内没有记录" />}
    {projection.value.next_cursor && <p className="muted spaced">还有可见记录，请从 My Work 继续查询。</p>}
  </Card>;
  if (projection.kind === 'start') return null;
  const value = projection.value, summary = value.summary;
  return <Card title={summary.business_name}><p>实例 {summary.id} · 固定版本 {summary.version_id}</p>
    <div className="user-state-facts"><span>业务：{summary.business_status_label}</span><span>流程：{runtimeLabel(summary.workflow_state)}</span><span>集成：{runtimeLabel(summary.integration_status)}</span></div>
    {projection.kind === 'task' && <p>Human Task {projection.value.task.id} · {projection.value.node_name} · {runtimeLabel(projection.value.task.state)}</p>}
    <RuntimeFields fields={value.fields} values={{}} />
    <Link className="button button-secondary spaced" href={'/my-work/instances/' + summary.id}>查看同一业务事实</Link>
  </Card>;
}
