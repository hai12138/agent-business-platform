import type { ReactNode } from 'react';
import { Table } from '../ui/components';
import { formatDateTime } from '../ui/datetime';

/** The value the platform puts where a field may not be sent to the model. */
const WITHHELD = '已屏蔽';

type Row = Record<string, unknown>;
interface Cell { id: string; label: string; value: unknown; file: boolean }
const record = (value: unknown): Row | undefined => value && typeof value === 'object' && !Array.isArray(value) ? value as Row : undefined;
const records = (value: unknown): Row[] | undefined => Array.isArray(value) ? value.map(record).filter((item): item is Row => !!item) : undefined;
const text = (value: unknown) => typeof value === 'string' ? value : '';

/** A scalar as a person reads it; anything structured is never printed. */
function read(value: unknown): string {
  if (value === null || value === undefined || value === '') return '—';
  if (typeof value === 'boolean') return value ? '是' : '否';
  return typeof value === 'object' ? '—' : String(value);
}
const cells = (value: unknown): Cell[] => (records(value) ?? []).filter(item => text(item.label)).map((item, index) => ({
  id: text(item.id) || String(index), label: text(item.label), value: item.value, file: item.field_type === 'file',
}));
const shown = (cell: Cell) => cell.file && cell.value !== null && cell.value !== undefined && cell.value !== '' ? '已附加文件' : read(cell.value);

function Matches({ matches, more }: { matches: Row[]; more: boolean }) {
  if (matches.length === 0) return <p>没有找到相关流程</p>;
  return <>
    <p>找到 {matches.length} 条相关流程{more ? '，仅显示最近的' : ''}</p>
    <details><summary>查看列表</summary><ul>{matches.map((match, index) => <li key={index}>{text(match.label) || '未命名流程'}</li>)}</ul></details>
  </>;
}

/** An external list: one column per field label. */
function Rows({ rows }: { rows: Row[] }) {
  if (rows.length === 0) return <p>没有找到相关记录</p>;
  const data = rows.map((row, index) => ({ index, cells: cells(row.fields) }));
  const labels = [...new Set(data.flatMap(row => row.cells.map(cell => cell.label)))];
  return <Table rows={data} rowKey={row => String(row.index)} columns={labels.map(label => ({
    key: label, title: label, render: (row: (typeof data)[number]) => { const cell = row.cells.find(item => item.label === label); return cell ? cell.value === WITHHELD ? '未发给智能体' : shown(cell) : '—'; },
  }))} />;
}

function Instances({ items }: { items: Row[] }) {
  if (items.length === 0) return <p>没有找到相关记录</p>;
  return <Table rows={items.map((item, index) => ({ item, index }))} rowKey={row => String(row.index)} columns={[
    { key: 'business', title: '业务', render: ({ item }) => read(item.business_name) },
    { key: 'applicant', title: '申请人', render: ({ item }) => read(item.applicant_name) },
    { key: 'status', title: '状态', render: ({ item }) => read(item.business_status_label) },
    { key: 'updated', title: '更新时间', render: ({ item }) => formatDateTime(text(item.updated_at)) },
  ]} />;
}

function Summary({ summary, node }: { summary: Row; node: string }) {
  const lines: [string, string][] = [
    ['业务', text(summary.business_name)], ['申请人', text(summary.applicant_name)], ['当前节点', text(summary.current_node_name) || node],
    ['状态', text(summary.business_status_label)], ['发起时间', summary.created_at ? formatDateTime(text(summary.created_at)) : ''],
  ];
  return <dl>{lines.filter(([, value]) => value).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>;
}

/** What one Query tool returned, as the person reads it; never the raw payload. */
export function SessionQueryResult({ result }: { result: unknown }) {
  const data = record(result) ?? {};
  const withheld = Array.isArray(data.withheld) ? data.withheld.filter((item): item is string => typeof item === 'string') : [];
  const matches = records(data.matches), rows = records(data.rows), items = records(data.items), summary = record(data.summary);
  let body: ReactNode = null;
  if (matches) body = <Matches matches={matches} more={data.more === true} />;
  else if (rows) body = <Rows rows={rows} />;
  else if (items) body = <Instances items={items} />;
  else {
    const visible = cells(data.fields).filter(cell => cell.value !== WITHHELD);
    if (visible.length) body = <dl>{visible.map(cell => <div key={cell.id}><dt>{cell.label}</dt><dd>{shown(cell)}</dd></div>)}</dl>;
    else if (summary) body = <Summary summary={summary} node={text(data.node_name)} />;
  }
  return <div>
    {body ?? (withheld.length === 0 && <p>查询已完成，结果见智能体的回复。</p>)}
    {withheld.length > 0 && <p className="muted">以下字段按数据外发规则没有发给智能体：{withheld.join('、')}。可在待办页查看。</p>}
  </div>;
}
