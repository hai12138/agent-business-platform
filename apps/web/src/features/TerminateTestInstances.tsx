import { useEffect, useState } from 'react';
import { formatDateTime } from '../ui/datetime';
import { isOpenInstance, terminateAll, terminateError, terminateInstance, type BatchResult } from '../data/runtime-terminate';
import { runtimeClient } from '../data/runtime-client';
import type { RuntimeSummary } from '../data/workflow-runtime-contract';
import { Alert, Button, Checkbox, Field, Modal, Table, Textarea } from '../ui/components';
import { runtimeLabel } from './runtime-labels';
import { ProgressBlock } from '../ui/Progress';

function ReasonDialog({ title, summary, busy, error, onCancel, onConfirm }: { title: string; summary: string; busy: boolean; error: string; onCancel: () => void; onConfirm: (reason: string) => void }) {
  const [reason, setReason] = useState(''), [confirmed, setConfirmed] = useState(false);
  return <Modal open title={title} onClose={onCancel} dismissible={!busy} footer={<><Button variant="secondary" disabled={busy} onClick={onCancel}>取消</Button><Button disabled={busy || !confirmed || !reason.trim()} onClick={() => onConfirm(reason.trim())}>确认终止</Button></>}>
    <div className="stack"><p>{summary}</p><p className="muted">终止后流程不可恢复，未办理的待办会被取消；仅限测试环境，操作会被审计。</p>
      {error && <Alert tone="red">{error}</Alert>}
      <Field label="终止原因" required><Textarea aria-label="终止原因" value={reason} maxLength={500} disabled={busy} onChange={event => setReason(event.target.value)} /></Field>
      <Checkbox label="我已确认终止测试流程" checked={confirmed} disabled={busy} onChange={event => setConfirmed(event.target.checked)} /></div>
  </Modal>;
}

export function TerminateTestInstance({ instance, onDone }: { instance: Pick<RuntimeSummary, 'id' | 'revision' | 'workflow_state'>; onDone?: () => void }) {
  const [open, setOpen] = useState(false), [busy, setBusy] = useState(false), [error, setError] = useState('');
  if (!isOpenInstance(instance)) return null;
  async function run(reason: string) {
    setOpen(false); setBusy(true); setError('');
    try { await terminateInstance(instance, reason); onDone?.(); }
    catch (failure) { setError(terminateError(failure)); }
    finally { setBusy(false); }
  }
  return <><Button variant="secondary" busy={busy} onClick={() => setOpen(true)}>{busy ? '终止中…' : '终止测试流程'}</Button>
    {busy && <ProgressBlock stage="终止测试流程" done={0} total={1} />}
    {error && <Alert tone="red">{error}</Alert>}
    {open && <ReasonDialog title="终止测试流程" summary={'将终止测试流程 ' + instance.id.slice(0, 8) + '。'} busy={false} error="" onCancel={() => setOpen(false)} onConfirm={reason => void run(reason)} />}</>;
}

export function UnfinishedTestInstances({ businessId }: { businessId: string }) {
  const [rows, setRows] = useState<RuntimeSummary[]>([]), [error, setError] = useState(''), [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false), [results, setResults] = useState<Record<string, BatchResult>>({}), [tick, setTick] = useState(0);
  const [targets, setTargets] = useState<RuntimeSummary[]>([]);
  useEffect(() => {
    let live = true;
    runtimeClient.instances(businessId).then(items => { if (live) setRows(items.filter(isOpenInstance).sort((a, b) => b.updated_at.localeCompare(a.updated_at))); }).catch(reason => { if (live) setError(terminateError(reason)); });
    return () => { live = false; };
  }, [businessId, tick]);
  async function run(reason: string) {
    const queue = rows.filter(row => !results[row.id]?.ok);
    setTargets(queue); setOpen(false); setBusy(true);
    await terminateAll(queue, reason, result => setResults(current => ({ ...current, [result.id]: result })));
    setBusy(false); setTick(value => value + 1);
  }
  const queued = new Set(targets.map(row => row.id));
  const current = busy ? targets.find(row => !results[row.id]) : undefined;
  const finished = targets.filter(row => results[row.id]).length;
  const resultCell = (row: RuntimeSummary) => busy && queued.has(row.id) && !results[row.id]
    ? <span><span className="spinner" aria-hidden="true" />{row.id === current?.id ? ' 终止中…' : ' 排队中'}</span>
    : results[row.id]?.message ?? '—';
  const failed = rows.filter(row => results[row.id] && !results[row.id].ok);
  return <div className="stack">
    {error && <Alert tone="red">{error}</Alert>}
    {busy && <ProgressBlock stage="终止测试流程" done={finished} total={targets.length} />}
    {!rows.length && !error ? <p className="muted">没有未结束的测试流程。</p> : <>
      <Table rows={rows} rowKey={row => row.id} columns={[
        { key: 'id', title: '流程', render: row => row.id.slice(0, 8) },
        { key: 'version', title: '版本', render: row => row.version_id.slice(0, 8) },
        { key: 'state', title: '状态', render: row => runtimeLabel(row.workflow_state) },
        { key: 'updated', title: '更新时间', render: row => formatDateTime(row.updated_at) },
        { key: 'result', title: '终止结果', render: row => resultCell(row) },
      ]} />
      <div><Button variant="secondary" disabled={busy} onClick={() => setOpen(true)}>{failed.length ? '重试失败项' : '全部终止'}</Button></div></>}
    {open && <ReasonDialog title="全部终止" summary={'将依次终止本业务的 ' + rows.length + ' 个未结束测试流程。'} busy={false} error="" onCancel={() => setOpen(false)} onConfirm={reason => void run(reason)} />}
  </div>;
}
