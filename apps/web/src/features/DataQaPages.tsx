import { useCallback, useEffect, useState } from 'react';
import {
  createModel, emptyContent, freezeModel, gateBlockers, listModels, loadModel, loadPublication, loadReadiness, loadVersions, publishCandidates, publishVersion, qaStatus, readinessText, saveModel,
  type QaContent, type QaModel, type QaPublication, type QaReadiness, type QaVersion,
} from '../data/data-qa';
import { personName } from '../data/dataset-sync';
import { loadRevisions } from '../data/datasets';
import { useAccountLabels } from '../ui/use-account-labels';
import { formatDateTime } from '../ui/datetime';
import { useTenantColumn } from '../ui/use-tenant-column';
import { Alert, Badge, Button, Card, Empty, Field, Input, Modal, PageHeader, Select, Skeleton, Table, Tabs, Textarea } from '../ui/components';
import { Link, navigate } from '../ui/router';
import { AccuracyCard, AiDraftCard } from './DataQaAi';
import { BusinessDataAccess } from './BusinessDataAccess';
import { DatasetsTab, DimensionsTab, ExamplesTab, MetricsTab, QueryTab, RelationsTab, RowRulesTab, type Definitions } from './DataQaTabs';
import { useRuntimeRead } from './RuntimeInteraction';

const message = (error: unknown) => (error instanceof Error ? error.message : '操作失败');

export function DataQaList() {
  const read = useCallback(() => listModels(), []);
  const state = useRuntimeRead(read);
  const rows = state.data ?? [];
  const tenant = useTenantColumn<QaModel>('business', rows, row => row.id);
  const [status, setStatus] = useState<Record<string, string>>({});
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState({ name: '', purpose: '' });
  const [error, setError] = useState('');
  useEffect(() => {
    for (const row of rows) if (!status[row.id]) void Promise.all([loadVersions(row.id), loadPublication(row.id)]).then(([versions, publication]) => setStatus(current => ({ ...current, [row.id]: qaStatus(row, versions, publication) }))).catch(() => undefined);
  }, [rows]);
  const create = async () => {
    setError('');
    try { const made = await createModel(form.name.trim(), form.purpose.trim()); navigate('/data-qa/models/' + made.id); } catch (reason) { setError(message(reason)); }
  };
  return <>
    <PageHeader title="问数模型" description="选用同步型数据集，定义关系、指标和权限，发布后即可按指标提问。" actions={<Button onClick={() => setCreating(true)}>新建问数模型</Button>} />
    {state.loading ? <Skeleton /> : state.error ? <Alert tone="red">{state.error}</Alert> : !rows.length ? <Empty title="还没有问数模型" description="新建一个问数模型，选用已同步的数据集。" /> :
      <Table caption="问数模型" rows={rows} rowKey={row => row.id} columns={[
        { key: 'name', title: '名称', render: row => <Link href={'/data-qa/models/' + row.id}>{row.name}</Link> },
        { key: 'state', title: '状态', render: row => status[row.id] ?? '草稿 修订 ' + row.revision },
        { key: 'count', title: '数据集', render: row => row.content.datasets.length + ' 个' },
        { key: 'metrics', title: '指标', render: row => row.content.metrics.length + ' 个' },
        ...tenant,
      ]} />}
    <Modal open={creating} title="新建问数模型" onClose={() => setCreating(false)} footer={<><Button variant="secondary" onClick={() => setCreating(false)}>取消</Button><Button disabled={!form.name.trim()} onClick={() => void create()}>创建</Button></>}>
      {error && <Alert tone="red">{error}</Alert>}
      <Field label="名称" required><Input value={form.name} maxLength={160} onChange={event => setForm({ ...form, name: event.target.value })} /></Field>
      <Field label="用途说明"><Textarea value={form.purpose} maxLength={4000} onChange={event => setForm({ ...form, purpose: event.target.value })} /></Field>
    </Modal>
  </>;
}

const TABS = [['datasets', '数据集'], ['relations', '关系'], ['metrics', '指标'], ['dimensions', '维度与同义词'], ['examples', '示例问答'], ['accuracy', '准确性测试'], ['rules', '行级规则'], ['access', '数据权限'], ['query', '试查询']].map(([id, label]) => ({ id, label }));

export function DataQaDetail({ id }: { id: string }) {
  const read = useCallback(async () => { const [model, versions, publication] = await Promise.all([loadModel(id), loadVersions(id), loadPublication(id)]); return { model, versions, publication }; }, [id]);
  const state = useRuntimeRead(read);
  const [tab, setTab] = useState('datasets');
  const [content, setContent] = useState<QaContent>(emptyContent());
  const [expected, setExpected] = useState(0);
  const [dirty, setDirty] = useState(false);
  const [definitions, setDefinitions] = useState<Definitions>({});
  const [note, setNote] = useState<{ tone: 'green' | 'red' | 'amber'; text: string }>();
  const [readiness, setReadiness] = useState<QaReadiness>();
  const [publishing, setPublishing] = useState(false);
  const [pick, setPick] = useState('');
  const [busy, setBusy] = useState(false);
  const [gates, setGates] = useState<Record<string, import('../data/data-qa').Gate | undefined>>({});
  const data = state.data;
  useEffect(() => { if (data && !dirty) { setContent(data.model.content); setExpected(data.model.revision); } }, [data, dirty]);
  const datasetKey = JSON.stringify(content.datasets);
  useEffect(() => {
    let live = true;
    (async () => {
      const found: Definitions = {};
      for (const item of content.datasets) found[item.alias] = (await loadRevisions(item.dataset_id)).find(r => r.revision === item.revision)?.definition;
      if (live) setDefinitions(found);
    })().catch(() => undefined);
    return () => { live = false; };
  }, [datasetKey]);
  const change = (next: QaContent) => { setContent(next); setDirty(true); };
  const run = async (task: () => Promise<unknown>, done: string) => {
    setBusy(true);
    try { await task(); setNote({ tone: 'green', text: done }); state.reload(); } catch (reason) { setNote({ tone: 'red', text: message(reason) }); } finally { setBusy(false); }
  };
  if (state.loading && !data) return <Skeleton />;
  if (state.error || !data) return <Alert tone="red">{state.error ?? '读取失败'}</Alert>;
  const { model, versions, publication } = data;
  const published = publication ? versions.find((v: QaVersion) => v.id === publication.version_id) : undefined;
  const props = { content, setContent: change, definitions, modelId: id };
  const save = () => run(async () => { const saved = await saveModel(id, expected, content); setExpected(saved.revision); setDirty(false); }, '草稿已保存');
  const frozenNow = versions.find(v => v.revision === expected);
  const candidates = publishCandidates(versions, publication);
  const pickedId = pick || candidates[0]?.id || '';
  return <>
    <PageHeader title={model.name} description={qaStatus(model, versions, publication)} actions={<div className="actions">
      <Button variant="secondary" onClick={() => navigate('/data-qa/models')}>返回列表</Button>
      <Button disabled={busy || !dirty} busy={busy} onClick={() => void save()}>保存草稿</Button>
      <Button variant="secondary" disabled={busy} onClick={() => void loadReadiness(id).then(setReadiness).catch(reason => setNote({ tone: 'red', text: message(reason) }))}>就绪检查</Button>
      <Button variant="secondary" disabled={busy || dirty || !!frozenNow} onClick={() => void run(() => freezeModel(id, expected), '已冻结修订 ' + expected)}>冻结</Button>
      <Button variant="secondary" disabled={busy || !candidates.length} onClick={() => { setPick(candidates[0].id); setPublishing(true); }}>发布</Button></div>} />
    {note && <Alert tone={note.tone}>{note.text}</Alert>}
    {dirty && <Alert tone="amber">有未保存的修改。关系是否有效、字段是否存在，保存时由服务端检查。</Alert>}
    <PublicationCard publication={publication} version={published} />
    {readiness && <Card title="就绪检查"><Table caption="就绪检查" rows={readiness.facts} rowKey={fact => fact.key} columns={[
      { key: 'k', title: '检查项', render: fact => readinessText(fact).label }, { key: 's', title: '结果', render: fact => <Badge tone={readinessText(fact).met ? 'green' : readinessText(fact).blocking ? 'red' : 'amber'}>{readinessText(fact).met ? '已满足' : readinessText(fact).blocking ? '未满足（阻止冻结）' : '待后续阶段'}</Badge> },
    ]} /><p className="muted">{readiness.test_ready ? '可以冻结。' : '还有未满足的必需项，暂不能冻结。'}</p></Card>}
    <Tabs tabs={TABS} value={tab} onChange={setTab} />
    {tab === 'datasets' && <DatasetsTab {...props} />}
    {tab === 'relations' && <RelationsTab {...props} />}
    {tab === 'metrics' && <MetricsTab {...props} />}
    {tab === 'dimensions' && <DimensionsTab {...props} />}
    {tab === 'examples' && <><AiDraftCard modelId={id} content={content} onMerge={change} disabled={!content.datasets.length} /><ExamplesTab {...props} /></>}
    {tab === 'rules' && <RowRulesTab {...props} />}
    {tab === 'accuracy' && <AccuracyCard modelId={id} versions={versions} onGate={(gate, versionId) => setGates(current => ({ ...current, [versionId]: gate }))} />}
    {tab === 'access' && <><Alert>这里配置谁可以使用这个问数模型；使用时还要满足行级规则。</Alert><BusinessDataAccess businessId={id} /></>}
    {tab === 'query' && <QueryTab {...props} published={!!publication} />}
    <Modal open={publishing} title="发布问数模型" onClose={() => setPublishing(false)} footer={<><Button variant="secondary" onClick={() => setPublishing(false)}>取消</Button><Button busy={busy} disabled={!gates[pickedId]?.passed} onClick={() => { setPublishing(false); void run(() => publishVersion(id, pickedId || undefined), '已发布'); }}>发布</Button></>}>
      <Field label="选择已冻结的版本"><Select value={pick} onChange={event => setPick(event.target.value)}>{candidates.map(v => <option key={v.id} value={v.id}>版本 {v.revision}（{formatDateTime(v.frozen_at)}）</option>)}</Select></Field>
      {!gates[pickedId]?.passed && <Alert tone="amber">该版本还没有通过发布门槛，请先到“准确性测试”页完成测试：{gateBlockers(gates[pickedId]).join('；')}</Alert>}
      <p className="muted">发布会生成该版本的查询视图，之后智能体和用户按该版本提问；发布新版本会取代当前发布版本。</p>
    </Modal>
  </>;
}

function PublicationCard({ publication, version }: { publication: QaPublication | undefined; version: QaVersion | undefined }) {
  const labels = useAccountLabels(publication?.published_by ? [publication.published_by] : [], !!publication?.published_by);
  if (!publication) return <Card title="当前发布"><p className="muted">尚未发布。</p></Card>;
  return <Card title="当前发布"><p>已发布版本 {version?.revision ?? '—'} · 发布人 {personName(publication.published_by, labels)} · 发布时间 {formatDateTime(publication.published_at)}</p></Card>;
}
