import { useEffect, useState } from 'react';
import { DataSpaceClient, dataToolError, displayValue, fieldTypes, opLabels, queryCardData, stateLabels, type DataProposal } from '../data/data-spaces';
import { Alert, Button, Card, Table } from '../ui/components';

const client = new DataSpaceClient();
const messageOf = (reason: unknown) => (reason instanceof Error ? reason.message : '操作失败');

/** A data_table_query result: the rows (or grouped figures) the agent read, as a table. */
export function DataTableQueryCard({ status, result, errorCode }: { status: string; result: unknown; errorCode?: string | null }) {
  const data = queryCardData(result);
  if (status !== 'ok' || !data) return <Card title="资料库查询"><Alert tone="amber">{dataToolError(errorCode)}</Alert></Card>;
  const rows = data.rows.map((row, index) => ({ row, index }));
  return <Card title={'资料库：' + data.table}>
    {data.rows.length ? <Table caption={data.table} rows={rows} rowKey={item => String(item.index)} columns={data.columns.map(column => ({ key: column, title: column, render: (item: { row: Record<string, unknown> }) => displayValue(item.row[column]) }))} />
      : <p className="muted">没有符合条件的记录。</p>}
    {data.note && <p className="muted">{data.note}</p>}
  </Card>;
}

/** A change the agent proposed: saved only after the conversation owner confirms it here (or replies “确认” in WeChat). */
export function DataProposalCard({ proposalId, status, errorCode }: { proposalId?: string; status: string; errorCode?: string | null }) {
  const [proposal, setProposal] = useState<DataProposal>();
  const [error, setError] = useState(''), [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!proposalId) return undefined;
    let live = true;
    client.proposal(proposalId).then(next => { if (live) setProposal(next); }, reason => { if (live) setError(messageOf(reason)); });
    return () => { live = false; };
  }, [proposalId]);
  if (status !== 'ok' || !proposalId) return <Card title="资料库"><Alert tone="amber">未生成提议：{dataToolError(errorCode)}</Alert></Card>;
  if (!proposal) return <Card title="资料库">{error ? <Alert tone="amber">{error}</Alert> : <p className="muted">正在读取提议…</p>}</Card>;
  const decide = async (confirm: boolean) => {
    if (busy) return; setBusy(true); setError('');
    try { setProposal(confirm ? await client.confirm(proposal.id) : await client.decline(proposal.id)); } catch (reason) { setError(messageOf(reason)); } finally { setBusy(false); }
  };
  return <DataProposalView proposal={proposal} busy={busy} error={error} onConfirm={() => void decide(true)} onDecline={() => void decide(false)} />;
}

export function DataProposalView({ proposal, busy, error, onConfirm, onDecline }: { proposal: DataProposal; busy: boolean; error: string; onConfirm(): void; onDecline(): void }) {
  const title = proposal.kind === 'create_table' ? `新建数据表「${proposal.tableName}」` : proposal.kind === 'add_fields' ? `给「${proposal.tableName}」增加字段` : `修改数据表「${proposal.tableName}」`;
  return <Card title={title} description={'资料库：' + proposal.spaceName}>
    <p>{stateLabels[proposal.state]}</p>
    {proposal.kind === 'rows' ? <ol>{proposal.changes.map((change, index) => <li key={index}>
      <strong>{opLabels[change.op]}</strong>
      {change.before && <span className="muted">（{Object.entries(change.before).slice(0, 3).map(([k, v]) => k + '：' + displayValue(v)).join('，')}）</span>}
      {change.values && <span> {Object.entries(change.values).map(([k, v]) => k + '：' + displayValue(v)).join('，')}</span>}
    </li>)}</ol> : <>
      {proposal.description && <p>{proposal.description}</p>}
      <ul>{proposal.fields.map(field => <li key={field.label}>{field.label}（{fieldTypes.find(t => t.value === field.type)?.label ?? field.type}{field.required ? '，必填' : ''}{field.enum_values?.length ? '：' + field.enum_values.join('/') : ''}）</li>)}</ul>
      {!!proposal.identity.length && <p className="muted">唯一标识：{proposal.identity.join('、')}</p>}
    </>}
    {proposal.error && <Alert tone="amber">{proposal.error}</Alert>}
    {error && <Alert tone="red">{error}</Alert>}
    {proposal.state === 'proposed' && <p><Button busy={busy} onClick={onConfirm}>确认保存</Button> <Button variant="secondary" disabled={busy} onClick={onDecline}>放弃</Button></p>}
  </Card>;
}
