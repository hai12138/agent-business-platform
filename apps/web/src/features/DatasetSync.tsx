import { useCallback, useEffect, useState } from 'react';
import {
  cursorOptions, cursorText, durationText, elapsedText, formBody, formOf, formProblems, isRunning, loadConsent, loadSync, rejectedText, runKindLabels, runStateLabels, saveSync,
  schemaNote, syncAction, syncState, unitLabels, consentText, type SyncForm, type Unit,
} from '../data/dataset-sync';
import { kindLabels, type DatasetDefinition, type DatasetRecord } from '../data/datasets';
import { formatDateTime } from '../ui/datetime';
import { Alert, Button, Card, Checkbox, Field, Input, Select, Table } from '../ui/components';
import { StorageConsentCard } from './StorageConsentCard';
import { useRuntimeRead } from './RuntimeInteraction';

const UNITS = Object.entries(unitLabels) as [Unit, string][];

/** 同步 section of the dataset detail page: consent, configuration, status, actions, run history. */
export function DatasetSync({ dataset, definition }: { dataset: DatasetRecord; definition: DatasetDefinition }) {
  const readSync = useCallback(() => loadSync(dataset.id), [dataset.id]);
  const readConsent = useCallback(() => loadConsent(dataset.source_id), [dataset.source_id]);
  const sync = useRuntimeRead(readSync);
  const consent = useRuntimeRead(readConsent);
  const overview = sync.data;
  const [form, setForm] = useState<SyncForm>(() => formOf(null, dataset.kind));
  const [dirty, setDirty] = useState(false);
  const [note, setNote] = useState<{ tone: 'green' | 'red'; text: string }>();
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (overview && !dirty) setForm(formOf(overview.config, dataset.kind)); }, [overview, dirty, dataset.kind]);
  const running = isRunning(overview?.runs ?? []);
  useEffect(() => {
    if (!running) return undefined;
    const timer = setInterval(() => sync.reload(), 3000);
    return () => clearInterval(timer);
  }, [running, sync]);
  const rest = dataset.kind === 'rest_endpoint';
  const change = (patch: Partial<SyncForm>) => { setForm(current => ({ ...current, ...patch })); setDirty(true); };
  const problems = formProblems(form, definition, dataset.kind);
  const options = cursorOptions(definition, dataset.kind);
  const run = async (task: () => Promise<unknown>, done: string) => {
    setBusy(true);
    try { await task(); setNote({ tone: 'green', text: done }); setDirty(false); sync.reload(); } catch (failure) { setNote({ tone: 'red', text: failure instanceof Error ? failure.message : '操作失败' }); } finally { setBusy(false); }
  };
  const config = overview?.config ?? null;
  const allowed = consent.data?.allowed === true;
  return <>
    <StorageConsentCard sourceId={dataset.source_id} onChanged={() => consent.reload()} />
    <Card title={'同步（' + kindLabels[dataset.kind] + '）'}>
      {note && <Alert tone={note.tone}>{note.text}</Alert>}
      {!allowed && <Alert tone="amber">数据源{consentText(consent.data)}，不能开启同步；请先设置落库许可。</Alert>}
      <div className="form-layout">
        <Field label="方式"><Select value={form.mode} onChange={event => change({ mode: event.target.value as SyncForm['mode'] })}><option value="full">全量刷新</option><option value="incremental">增量</option></Select></Field>
        {form.mode === 'incremental' && <>
          <Field label="增量字段"><Select value={form.cursorField} onChange={event => change({ cursorField: event.target.value })}><option value="">请选择</option>{options.map(option => <option key={option.source_name} value={option.source_name}>{option.label}</option>)}</Select></Field>
          <Field label="回看窗口"><div className="actions"><Input aria-label="回看数值" value={form.lookbackAmount} onChange={event => change({ lookbackAmount: event.target.value })} /><Select aria-label="回看单位" value={form.lookbackUnit} onChange={event => change({ lookbackUnit: event.target.value as Unit })}>{UNITS.map(([key, label]) => <option key={key} value={key}>{label}</option>)}</Select></div></Field>
        </>}
        <Field label="同步间隔（最短 1 分钟）"><div className="actions"><Input aria-label="间隔数值" value={form.intervalAmount} onChange={event => change({ intervalAmount: event.target.value })} /><Select aria-label="间隔单位" value={form.intervalUnit} onChange={event => change({ intervalUnit: event.target.value as Unit })}>{UNITS.map(([key, label]) => <option key={key} value={key}>{label}</option>)}</Select></div></Field>
        <Field label="保留" hint="有时间字段按时间字段，否则按落库时间"><div className="actions"><Select aria-label="保留方式" value={form.retention} onChange={event => change({ retention: event.target.value as SyncForm['retention'] })}><option value="forever">永久保留</option><option value="days">定期清除</option></Select>{form.retention === 'days' && <><Input aria-label="保留天数" value={form.retentionDays} onChange={event => change({ retentionDays: event.target.value })} /> 天</>}</div></Field>
        <Checkbox label="每周全量核对（发现源端删除，标记删除不物理删除；需要主键）" checked={form.weekly} onChange={event => change({ weekly: event.target.checked })} />
        {rest && <>
          <Field label="每页条数"><Input aria-label="每页条数" value={form.pageSize} onChange={event => change({ pageSize: event.target.value })} /></Field>
          <Field label="每秒请求数"><Input aria-label="每秒请求数" value={form.rps} onChange={event => change({ rps: event.target.value })} /></Field>
        </>}
      </div>
      {!!problems.length && dirty && <Alert tone="amber">{problems.join('；')}</Alert>}
      <div className="actions spaced"><Button busy={busy} disabled={busy || !allowed || !!problems.length} onClick={() => void run(() => saveSync(dataset.id, formBody(form, dataset.kind)), '同步配置已保存')}>保存同步配置</Button></div>
    </Card>
    {config && <Card title="状态" actions={<div className="actions">
      <Button variant="secondary" disabled={busy || !allowed || config.state === 'blocked'} onClick={() => void run(() => syncAction(dataset.id, 'run'), '已排队立即同步')}>立即同步</Button>
      <Button variant="secondary" disabled={busy || !allowed || config.state === 'blocked' || !definition.primary_key.length} onClick={() => void run(() => syncAction(dataset.id, 'reconcile'), '已排队全量核对')}>立即全量核对</Button>
      {config.state === 'active' ? <Button variant="secondary" disabled={busy} onClick={() => void run(() => syncAction(dataset.id, 'pause'), '已暂停')}>暂停</Button> : <Button variant="secondary" disabled={busy || !allowed} onClick={() => void run(() => syncAction(dataset.id, 'resume'), '已恢复')}>恢复</Button>}</div>}>
      <p>状态：{syncState(config, overview?.runs ?? [])} · 数据截至：{overview?.runs.find(item => item.state === 'completed' && item.data_as_of)?.data_as_of ? formatDateTime(overview.runs.find(item => item.state === 'completed' && item.data_as_of)!.data_as_of) : '—'} · 下次运行：{config.next_run_at ? formatDateTime(config.next_run_at) : '—'} · 游标位置：{cursorText(config)} · 间隔：{durationText(config.interval_seconds)}</p>
    </Card>}
    {overview && <Card title="运行历史"><Table caption="同步运行" rows={overview.runs} rowKey={item => item.id} columns={[
      { key: 'time', title: '时间', render: item => formatDateTime(item.started_at ?? item.created_at) },
      { key: 'kind', title: '方式', render: item => runKindLabels[item.kind] },
      { key: 'state', title: '状态', render: item => runStateLabels[item.state] + (item.error_code ? '（' + item.error_code + '）' : '') },
      { key: 'rows', title: '读取 / 写入 / 拒收', render: item => item.rows_read + ' / ' + item.rows_written + ' / ' + item.rows_rejected },
      { key: 'rej', title: '拒收原因', render: item => rejectedText(item.rejected_reasons) },
      { key: 'asof', title: '数据截至', render: item => (item.data_as_of ? formatDateTime(item.data_as_of) : '—') },
      { key: 'took', title: '耗时', render: item => elapsedText(item) },
      { key: 'check', title: '结构检查', render: item => schemaNote(item.schema_check) },
    ]} /></Card>}
  </>;
}
