import { useCallback, useEffect, useState } from 'react';
import {
  accuracyText, bucketLabels, caseLabel, describeItem, draftFailure, draftKeys, evalFailure, gateBlockers, gateLabels, loadDraft, loadEvaluation, loadGate, mergeDraftItems, requestDraft, requestEvaluation,
  type DraftRequest, type EvalRun, type Gate, type QaContent, type QaVersion,
} from '../data/data-qa';
import { Alert, Badge, Button, Card, Checkbox, Empty, Select, Table } from '../ui/components';

const message = (error: unknown) => (error instanceof Error ? error.message : '操作失败');

function usePolling(active: boolean, tick: () => void) {
  useEffect(() => {
    if (!active) return undefined;
    const timer = setInterval(tick, 2500);
    return () => clearInterval(timer);
  }, [active, tick]);
}

/** AI 起草: a queued worker job; the latest proposal is restored after a reload and merged client-side. */
export function AiDraftCard({ modelId, content, onMerge, disabled }: { modelId: string; content: QaContent; onMerge: (next: QaContent) => void; disabled?: boolean }) {
  const [request, setRequest] = useState<DraftRequest>();
  const [accepted, setAccepted] = useState<Set<string>>(new Set());
  const [error, setError] = useState('');
  const refresh = useCallback(() => { void loadDraft(modelId).then(setRequest).catch(reason => setError(message(reason))); }, [modelId]);
  useEffect(refresh, [refresh]);
  usePolling(request?.state === 'queued' || request?.state === 'running', refresh);
  const start = () => { setError(''); setAccepted(new Set()); void requestDraft(modelId).then(setRequest).catch(reason => setError(message(reason))); };
  const items = request?.state === 'completed' ? request.items : undefined;
  const keys = items ? draftKeys(items) : [];
  const merge = (picked: ReadonlySet<string>) => { if (items) { onMerge(mergeDraftItems(content, items, picked)); setRequest(undefined); } };
  const toggle = (key: string, on: boolean) => setAccepted(current => { const next = new Set(current); if (on) next.add(key); else next.delete(key); return next; });
  return <Card title="AI 起草" actions={<Button variant="secondary" disabled={disabled || request?.state === 'queued' || request?.state === 'running'} onClick={start}>AI 起草</Button>}>
    <p className="muted">只把数据字典（字段名称、类型、分级、角色、枚举值）和当前草稿结构发给模型，不发送任何数据值。提议逐项确认后合并到草稿，保存后才生效。</p>
    {error && <Alert tone="red">{error}</Alert>}
    {(request?.state === 'queued' || request?.state === 'running') && <p>AI 正在起草…</p>}
    {request?.state === 'failed' && <Alert tone="red">{draftFailure(request.error_code)}</Alert>}
    {items && <>
      <div className="actions"><Button disabled={!keys.length} onClick={() => merge(new Set(keys))}>全部接受</Button><Button variant="secondary" disabled={!accepted.size} onClick={() => merge(accepted)}>合并已选项</Button><Button variant="secondary" onClick={() => setRequest(undefined)}>忽略</Button></div>
      {(Object.keys(bucketLabels) as (keyof typeof bucketLabels)[]).map(bucket => !!items[bucket].length && <div key={bucket}><h4>{bucketLabels[bucket]}</h4>
        {items[bucket].map((item, index) => <Checkbox key={bucket + index} label={describeItem(bucket, item as unknown as Record<string, unknown>)} checked={accepted.has(bucket + ':' + index)} onChange={event => toggle(bucket + ':' + index, event.target.checked)} />)}</div>)}
    </>}
    {!!request?.invalid.length && <Alert tone="amber" title="校验未通过的项">{request.invalid.map((item, index) => <div key={index}>{bucketLabels[item.bucket as keyof typeof bucketLabels] ?? item.bucket} #{item.index + 1}：{item.reasons.join('；')}</div>)}</Alert>}
  </Card>;
}

/** 准确性测试 of one frozen version and its publish gate. */
export function AccuracyCard({ modelId, versions, onGate }: { modelId: string; versions: QaVersion[]; onGate: (gate: Gate | undefined, versionId: string) => void }) {
  const [versionId, setVersionId] = useState(versions[versions.length - 1]?.id ?? '');
  const [run, setRun] = useState<EvalRun>();
  const [gate, setGate] = useState<Gate>();
  const [error, setError] = useState('');
  const refresh = useCallback(() => {
    if (!versionId) return;
    void Promise.all([loadEvaluation(modelId, versionId), loadGate(modelId, versionId)]).then(([latest, facts]) => { setRun(latest); setGate(facts); onGate(facts, versionId); }).catch(reason => setError(message(reason)));
  }, [modelId, versionId, onGate]);
  useEffect(refresh, [refresh]);
  usePolling(run?.state === 'queued' || run?.state === 'running', refresh);
  if (!versions.length) return <Empty title="还没有冻结的版本" description="先冻结一个版本，再做准确性测试。" />;
  const blockers = gateBlockers(gate);
  return <>
    <Card title="准确性测试" actions={<div className="actions"><Select aria-label="测试的版本" value={versionId} onChange={event => setVersionId(event.target.value)}>{versions.map(v => <option key={v.id} value={v.id}>版本 {v.revision}</option>)}</Select>
      <Button disabled={run?.state === 'queued' || run?.state === 'running'} onClick={() => { setError(''); void requestEvaluation(modelId, versionId).then(refresh).catch(reason => setError(message(reason))); }}>开始测试</Button></div>}>
      {error && <Alert tone="red">{error}</Alert>}
      {(run?.state === 'queued' || run?.state === 'running') && <p>正在测试…（调用模型，会产生费用）</p>}
      {run?.state === 'failed' && <Alert tone="red">{evalFailure(run.error_code)}</Alert>}
      {run?.state === 'completed' && <p>选择正确率 {accuracyText(run)} · 数值{run.numeric_ok ? '一致' : '存在不一致'} · 权限用例{run.permission_ok ? '通过' : '未通过'}{run.permission_detail.length ? '：' + run.permission_detail.join('；') : ''}</p>}
    </Card>
    <Card title="发布门槛">{gate ? <Table caption="发布门槛" rows={gate.facts} rowKey={f => f.key} columns={[{ key: 'k', title: '检查项', render: f => gateLabels[f.key] ?? f.key }, { key: 'd', title: '情况', render: f => f.detail }, { key: 's', title: '结果', render: f => <Badge tone={f.ok ? 'green' : 'red'}>{f.ok ? '通过' : '未通过'}</Badge> }]} /> : <Empty title="未读取" />}
      <p className="muted">{gate?.passed ? '该版本已满足发布门槛。' : '未满足：' + blockers.join('；')}</p></Card>
    {run?.state === 'completed' && <Card title="逐题结果"><Table caption="逐题结果" rows={run.cases} rowKey={c => String(c.position)} columns={[
      { key: 'q', title: '问题', render: c => c.question }, { key: 'r', title: '结果', render: c => caseLabel(c) }, { key: 'd', title: '说明', render: c => c.detail || '—' },
    ]} /></Card>}
  </>;
}
