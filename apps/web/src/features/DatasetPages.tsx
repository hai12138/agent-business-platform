import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  analysisLabel, analysisReminder, bindingLabel, suggestedName, relationKinds, sourceKindOf, suggestedFields, confirmSuggestions, attributeLabel, datasetChangeText, datasetKeyLabel, fieldChangeText, metricText, bindingChoices, latestAnalysis, loadLatestJob, droppedDataset, droppedFor, generalIssues, reasonText, classificationLabels, confirmRevision, createDataset, decodeProposal, definitionProblems, describeRest, fetchModeLabels, grainLabels, jobFailure,
  kindLabels, listDatasets, listRelations, loadDataset, loadJob, loadRevisions, loadSnapshot, mergeProposal, parseEnumValues, parseJson, proposalKeys, readStructure, relationsOf, roleLabels,
  saveDraft, startAnalysis, archiveDataset, statusText, timeSemanticsLabels, toWire, typeLabels,
  type Classification, type DatasetDefinition, type DatasetField, type DatasetJob, type DatasetKind, type DatasetRecord, type DatasetRevision, type FieldRole, type FieldType, type Proposal, type Relation, type Snapshot,
} from '../data/datasets';
import { platform } from '../data/service';
import { formatDateTime } from '../ui/datetime';
import { useTenantColumn } from '../ui/use-tenant-column';
import { Alert, Badge, Button, Card, Checkbox, Empty, Field, Input, Modal, PageHeader, Select, Skeleton, Status, Table, Textarea } from '../ui/components';
import { Link, navigate } from '../ui/router';
import { useRuntimeRead } from './RuntimeInteraction';
import { DatasetLive } from './DatasetLive';
import { DatasetSync } from './DatasetSync';

const message = (error: unknown) => (error instanceof Error ? error.message : '操作失败');

/** Polls one job until it finishes; the worker runs outside the request. */
function useJob(onDone: (job: DatasetJob) => void) {
  const [job, setJob] = useState<DatasetJob>();
  const done = useRef(onDone);
  done.current = onDone;
  useEffect(() => {
    if (!job || job.state === 'completed' || job.state === 'failed') return undefined;
    let active = true;
    const timer = setInterval(() => {
      void loadJob(job.id).then(next => { if (active) { setJob(next); if (next.state === 'completed' || next.state === 'failed') done.current(next); } }).catch(() => undefined);
    }, 1500);
    return () => { active = false; clearInterval(timer); };
  }, [job]);
  return [job, setJob] as const;
}

export function DatasetList() {
  const read = useCallback(() => listDatasets(), []);
  const state = useRuntimeRead(read);
  const rows = state.data ?? [];
  const tenant = useTenantColumn<DatasetRecord>('dataset', rows, row => row.id);
  const [revisions, setRevisions] = useState<Record<string, DatasetRevision[]>>({});
  useEffect(() => { for (const row of rows) if (!revisions[row.id]) void loadRevisions(row.id).then(list => setRevisions(current => ({ ...current, [row.id]: list }))).catch(() => undefined); }, [rows]);
  return <>
    <PageHeader title="数据集" description="把其他系统的数据库表或接口整理成可以提问的数据集。" actions={<Button onClick={() => navigate('/data-qa/datasets/new')}>新建数据集</Button>} />
    {state.loading ? <Skeleton /> : state.error ? <Alert tone="red">{state.error}</Alert> : !rows.length ? <Empty title="还没有数据集" description="新建数据集，选择数据源中的一张表或一个接口。" /> :
      <Table caption="数据集" rows={rows} rowKey={row => row.id} columns={[
        { key: 'name', title: '名称', render: row => <Link href={'/data-qa/datasets/' + row.id}>{row.name}</Link> },
        { key: 'source', title: '数据源', render: row => <span className="muted">{row.source_id.slice(0, 8)}</span> },
        { key: 'kind', title: '类型', render: row => kindLabels[row.kind] },
        { key: 'mode', title: '取数方式', render: row => { const latest = revisions[row.id]?.[(revisions[row.id]?.length ?? 1) - 1]; return latest ? fetchModeLabels[latest.definition.fetch_mode] : '—'; } },
        { key: 'state', title: '状态', render: row => <Status value={statusText(row, revisions[row.id] ?? [])} /> },
        ...tenant,
      ]} />}
  </>;
}

interface SourceRow { id: string; name: string; kind: string }
interface BindingRow { id: string; revision: number; kind: string; environment?: string; [key: string]: unknown }

export function DatasetCreate() {
  const [sources, setSources] = useState<SourceRow[]>([]);
  const [sourceId, setSourceId] = useState('');
  const [bindings, setBindings] = useState<BindingRow[]>([]);
  const [kind, setKind] = useState<DatasetKind>('postgresql_relation');
  const [bindingKey, setBindingKey] = useState('');
  const [relations, setRelations] = useState<Relation[]>([]);
  const [relation, setRelation] = useState('');
  const [text, setText] = useState('');
  const [endpoint, setEndpoint] = useState('/');
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [job, setJob] = useJob(finished => { if (finished.state === 'completed') setRelations(relationsOf(finished)); });
  useEffect(() => { void platform.http.request('/data-sources').then(rows => setSources(Array.isArray(rows) ? (rows as SourceRow[]) : [])).catch(failure => setError(message(failure))); }, []);
  useEffect(() => {
    setBindings([]); setBindingKey('');
    if (sourceId) void platform.http.request('/data-sources/' + sourceId + '/bindings').then(rows => setBindings(Array.isArray(rows) ? (rows as BindingRow[]) : [])).catch(failure => setError(message(failure)));
  }, [sourceId]);
  const choices = useMemo(() => bindingChoices(bindings, kind), [bindings, kind]);
  const chosen = choices.find(item => item.id + '@' + item.revision === bindingKey);
  const eligibleSources = sources.filter(source => source.kind === sourceKindOf(kind));
  const isRelation = relationKinds.includes(kind);
  const run = async (task: () => Promise<void>) => { setBusy(true); setError(''); try { await task(); } catch (failure) { setError(message(failure)); } finally { setBusy(false); } };
  const create = () => run(async () => {
    if (!chosen) throw new Error('请选择连接');
    const locator = isRelation ? { schema: relation.split('.')[0], relation: relation.split('.').slice(1).join('.') } : { method: 'GET', path: endpoint.trim() };
    const created = await createDataset({ name: name.trim(), description: description.trim(), source_id: sourceId, binding_id: chosen.id, binding_revision: chosen.revision, kind, locator });
    if (isRelation) await readStructure(created.id);
    else if (text.trim()) await describeRest(created.id, { ...(text.trimStart().startsWith('{') && /"openapi"\s*:/.test(text) ? { openapi: parseJson(text) } : { sample: parseJson(text) }), ...(endpoint.trim() !== '/' ? { endpoint: endpoint.trim() } : {}) });
    navigate('/data-qa/datasets/' + created.id);
  });
  const ready = !!name.trim() && !!chosen && (isRelation ? !!relation : endpoint.startsWith('/'));
  return <>
    <PageHeader title="新建数据集" description="选择数据源与连接，再选择一张表或一个接口。" />
    <Card title="来源"><div className="stack">
      {error && <Alert tone="red">{error}</Alert>}
      <Field label="类型"><Select value={kind} onChange={event => { setKind(event.target.value as DatasetKind); setSourceId(''); setRelations([]); setRelation(''); }}><option value="postgresql_relation">数据库表 / 视图（PostgreSQL）</option><option value="mysql_relation">数据库表 / 视图（MySQL）</option><option value="rest_endpoint">接口（JSON）</option></Select></Field>
      {!sources.length && <Alert tone="amber">还没有任何数据源。<Link href="/resources/data-sources">去“数据与集成”添加数据源</Link>（数据库账号密码在页面录入，不需要运维写环境变量）。</Alert>}
      {!!sources.length && !eligibleSources.length && <Alert tone="amber">没有{kind === 'rest_endpoint' ? '接口（REST）' : kind === 'mysql_relation' ? 'MySQL' : 'PostgreSQL'}类型的数据源。<Link href="/resources/data-sources">去“数据与集成”添加</Link>。</Alert>}
      <Field label="数据源"><Select value={sourceId} onChange={event => setSourceId(event.target.value)}><option value="">请选择</option>{eligibleSources.map(source => <option key={source.id} value={source.id}>{source.name}</option>)}</Select></Field>
      {!!sourceId && !bindings.length && <Alert tone="amber">这个数据源还没有保存连接配置。<Link href="/resources/data-sources">去“数据与集成”编辑它，保存连接</Link>后再回来。</Alert>}
      <Field label="连接"><Select value={bindingKey} onChange={event => { setBindingKey(event.target.value); setRelations([]); }}><option value="">请选择</option>{choices.map(item => <option key={item.id + item.revision} value={item.id + '@' + item.revision}>{bindingLabel(item)}</option>)}</Select></Field>
      {isRelation ? <>
        <div><Button variant="secondary" disabled={!chosen || busy || job?.state === 'queued' || job?.state === 'running'} onClick={() => void run(async () => setJob(await listRelations(sourceId, chosen!.id, chosen!.revision)))}>读取表清单</Button>
          {job && (job.state === 'queued' || job.state === 'running') && <span className="muted"> 正在读取…</span>}
          {job?.state === 'failed' && <Alert tone="red">{jobFailure(job.error_code, job.validation_errors)}</Alert>}</div>
        {!!relations.length && <Field label="表或视图"><Select value={relation} onChange={event => { setRelation(event.target.value); if (!name.trim()) setName(suggestedName(relations, event.target.value)); }}><option value="">请选择</option>{relations.map(item => <option key={item.schema + '.' + item.name} value={item.schema + '.' + item.name}>{item.schema}.{item.name}（{item.kind === 'view' ? '视图' : '表'}{item.comment ? ' · ' + item.comment : ''}{item.estimated_rows >= 0 ? ' · 约 ' + item.estimated_rows + ' 行' : ''}）</option>)}</Select></Field>}
      </> : <>
        <Field label="接口路径（GET）"><Input value={endpoint} onChange={event => setEndpoint(event.target.value)} placeholder="/orders" /></Field>
        <Field label="OpenAPI 文档或样例返回（JSON，可上传文件或粘贴）"><Textarea rows={8} value={text} onChange={event => setText(event.target.value)} /></Field>
        <input type="file" accept="application/json,.json" aria-label="上传 JSON 文件" onChange={event => { const file = event.target.files?.[0]; if (file) void file.text().then(setText); }} />
      </>}
      <Field label="数据集名称" required><Input value={name} maxLength={120} onChange={event => setName(event.target.value)} /></Field>
      <Field label="说明"><Textarea value={description} maxLength={2000} onChange={event => setDescription(event.target.value)} /></Field>
      <div className="actions"><Button disabled={!ready || busy} busy={busy} onClick={() => void create()}>创建并读取结构</Button><Button variant="secondary" onClick={() => navigate('/data-qa/datasets')}>取消</Button></div>
    </div></Card>
  </>;
}

export function DatasetDetail({ id }: { id: string }) {
  const read = useCallback(async () => { const [dataset, revisions, snapshot, analysis] = await Promise.all([loadDataset(id), loadRevisions(id), loadSnapshot(id), loadLatestJob(id, 'analyze').catch(() => undefined)]); return { dataset, revisions, snapshot, analysis }; }, [id]);
  const state = useRuntimeRead(read);
  const [definition, setDefinition] = useState<DatasetDefinition>();
  const [expected, setExpected] = useState(0);
  const [dirty, setDirty] = useState(false);
  const [note, setNote] = useState<{ tone: 'green' | 'red' | 'amber'; text: string }>();
  const [busy, setBusy] = useState(false);
  const [proposal, setProposal] = useState<Proposal>();
  const [accepted, setAccepted] = useState<Set<string>>(new Set());
  const [confirming, setConfirming] = useState(false);
  const [history, setHistory] = useState<DatasetRevision>();
  const data = state.data;
  const latest = data?.revisions[data.revisions.length - 1];
  useEffect(() => { if (latest && !dirty) { setDefinition(latest.definition); setExpected(latest.revision); } }, [latest, dirty]);
  const [structureJob, setStructureJob] = useJob(finished => { setNote(finished.state === 'completed' ? { tone: 'green', text: '结构已读取' } : { tone: 'red', text: jobFailure(finished.error_code, finished.validation_errors) }); setDirty(false); state.reload(); });
  const [staleProposal, setStaleProposal] = useState(false);
  const [analysisJob, setAnalysisJob] = useJob(finished => {
    if (finished.state === 'completed') { const next = decodeProposal(finished); setProposal(next); setStaleProposal(false); setAccepted(new Set()); setNote({ tone: 'green', text: 'AI 已给出提议，请逐项确认' }); }
    else setNote({ tone: 'red', text: jobFailure(finished.error_code, finished.validation_errors) });
  });
  const restored = useRef(false);
  useEffect(() => {
    if (restored.current || !data) return;
    restored.current = true;
    const found = latestAnalysis(data.analysis, data.dataset, data.snapshot);
    if (found.state === 'running' && found.job) setAnalysisJob(found.job);
    if (found.state === 'proposal' && found.proposal) { setProposal(found.proposal); setAccepted(new Set()); setStaleProposal(found.stale); }
  }, [data, setAnalysisJob]);
  const run = async (task: () => Promise<void>) => { setBusy(true); try { await task(); } catch (failure) { setNote({ tone: 'red', text: message(failure) }); } finally { setBusy(false); } };
  if (state.loading && !data) return <Skeleton />;
  if (state.error || !data) return <Alert tone="red">{state.error ?? '读取失败'}</Alert>;
  const { dataset, revisions, snapshot } = data;
  const editable = latest?.state !== 'confirmed' || true;
  const change = (patch: Partial<DatasetDefinition>) => { setDefinition(current => (current ? { ...current, ...patch } : current)); setDirty(true); };
  const changeField = (name: string, patch: Partial<DatasetField>) => change({ fields: definition!.fields.map(field => (field.source_name === name ? { ...field, ...patch, ...('classification' in patch ? { classification_suggested: false } : {}) } : field)) });
  const suggested = suggestedFields(definition);
  const problems = definition ? definitionProblems(definition) : [];
  const save = () => run(async () => { const saved = await saveDraft(id, expected, toWire(definition!)); setExpected(saved.revision); setDirty(false); setNote({ tone: 'green', text: '草稿已保存（修订 ' + saved.revision + '）' }); state.reload(); });
  const confirm = () => run(async () => { await confirmRevision(id, expected); setDirty(false); setNote({ tone: 'green', text: '修订 ' + expected + ' 已确认' }); state.reload(); });
  const reminder = definition ? analysisReminder(definition.fields) : '';
  const pending = (job?: DatasetJob) => job?.state === 'queued' || job?.state === 'running';
  const accept = (key: string, on: boolean) => setAccepted(current => { const next = new Set(current); if (on) next.add(key); else next.delete(key); return next; });
  const apply = (keys: ReadonlySet<string>) => { setDefinition(current => (current && proposal ? mergeProposal(current, proposal, keys) : current)); setDirty(true); setProposal(undefined); setNote({ tone: 'amber', text: '已合并到草稿，请检查后保存' }); };
  return <>
    <PageHeader title={dataset.name} description={kindLabels[dataset.kind] + ' · ' + statusText(dataset, revisions)} actions={<><Button variant="secondary" onClick={() => navigate('/data-qa/datasets')}>返回列表</Button><Button variant="ghost" onClick={() => { if (window.confirm('归档后数据集不再出现在列表和问数模型的选择中，同步暂停，已同步的数据保留。被问数模型引用时不能归档。确定归档？')) void archiveDataset(dataset.id).then(() => navigate('/data-qa/datasets'), reason => window.alert(message(reason))); }}>归档</Button></>} />
    {note && <Alert tone={note.tone}>{note.text}</Alert>}
    <Card title="结构" actions={<div className="actions">
      {relationKinds.includes(dataset.kind) && <Button variant="secondary" disabled={busy || pending(structureJob)} onClick={() => void run(async () => setStructureJob(await readStructure(id)))}>读取结构</Button>}
      <Button variant="secondary" disabled={busy || !snapshot || pending(analysisJob) || suggestedFields(definition).length > 0 || dirty} onClick={() => setConfirming(true)}>AI 分析</Button></div>}>
      <p className="muted">{snapshot ? '最近读取：' + formatDateTime(snapshot.read_at) + '（' + ({ catalog: '数据库目录', openapi: '接口文档', sample: '样例返回' }[snapshot.source]) + '）' : '尚未读取结构。'}{pending(structureJob) ? ' 正在读取…' : ''}{pending(analysisJob) ? ' AI 正在分析…' : ''}</p>
    </Card>
    {definition && <Card title="数据集属性">
      <div className="form-layout">
        <Field label="取数方式"><Select value={definition.fetch_mode} onChange={event => change({ fetch_mode: event.target.value as DatasetDefinition['fetch_mode'] })}>{Object.entries(fetchModeLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</Select></Field>
        <Field label="时间含义"><Select value={definition.time_semantics} onChange={event => change({ time_semantics: event.target.value as DatasetDefinition['time_semantics'] })}>{Object.entries(timeSemanticsLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</Select></Field>
        <Field label="时间字段"><Select value={definition.time_field ?? ''} onChange={event => change({ time_field: event.target.value || null, ...(event.target.value ? {} : { grain: null }) })}><option value="">无</option>{definition.fields.filter(field => field.type === 'date' || field.type === 'datetime').map(field => <option key={field.source_name} value={field.source_name}>{field.label}</option>)}</Select></Field>
        <Field label="时间粒度"><Select value={definition.grain ?? ''} disabled={!definition.time_field} onChange={event => change({ grain: (event.target.value || null) as DatasetDefinition['grain'] })}><option value="">未设置</option>{Object.entries(grainLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</Select></Field>
        <Field label="主键（源字段名，逗号分隔）"><Input value={definition.primary_key.join(',')} onChange={event => change({ primary_key: event.target.value.split(/[,，]/).map(part => part.trim()).filter(Boolean) })} /></Field>
      </div>
    </Card>}
    {!!suggested.length && <Alert tone="amber" title="请先复核字段分级"><p>读取结构时按字段名自动建议了分级：{suggested.map(field => field.label + '（' + classificationLabels[field.classification] + '）').join('、')}。分级决定取值是否会发给模型、是否进入问数结果，请逐项确认或修改；确认并保存草稿后才能做 AI 分析。</p><div className="actions"><Button variant="secondary" disabled={busy} onClick={() => change(confirmSuggestions(definition!))}>确认这些分级</Button></div></Alert>}
    {definition && <Card title="字段" actions={<div className="actions"><Button disabled={busy || !dirty || !!problems.length} busy={busy} onClick={() => void save()}>保存草稿</Button><Button variant="secondary" disabled={busy || dirty || latest?.state !== 'draft' || !!problems.length} onClick={() => void confirm()}>确认修订</Button></div>}>
      {!!problems.length && <Alert tone="amber">{problems.join('；')}</Alert>}
      {latest?.state === 'confirmed' && <Alert>当前为已确认修订；修改字段后保存会生成新的草稿修订。</Alert>}
      <Table caption="字段" rows={definition.fields} rowKey={field => field.source_name} columns={[
        { key: 'name', title: '源字段', render: field => <code>{field.source_name}</code> },
        { key: 'label', title: '业务名称', render: field => <Input aria-label={'业务名称 ' + field.source_name} value={field.label} maxLength={80} disabled={!editable} onChange={event => changeField(field.source_name, { label: event.target.value })} /> },
        { key: 'type', title: '类型', render: field => <Select aria-label={'类型 ' + field.source_name} value={field.type} onChange={event => changeField(field.source_name, { type: event.target.value as FieldType, ...(event.target.value === 'enum' ? {} : { enum_values: [] }) })}>{Object.entries(typeLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</Select> },
        { key: 'unit', title: '单位', render: field => <Input aria-label={'单位 ' + field.source_name} value={field.unit ?? ''} maxLength={20} onChange={event => changeField(field.source_name, { unit: event.target.value })} /> },
        { key: 'enum', title: '枚举值', render: field => field.type === 'enum' ? <Input aria-label={'枚举值 ' + field.source_name} value={field.enum_values.join('、')} onChange={event => changeField(field.source_name, { enum_values: parseEnumValues(event.target.value) })} /> : '—' },
        { key: 'class', title: '分级', render: field => <Select aria-label={'分级 ' + field.source_name} value={field.classification} onChange={event => changeField(field.source_name, { classification: event.target.value as Classification })}>{Object.entries(classificationLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</Select> },
        { key: 'role', title: '维度 / 度量', render: field => <Select aria-label={'角色 ' + field.source_name} value={field.role} onChange={event => changeField(field.source_name, { role: event.target.value as FieldRole })}>{Object.entries(roleLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</Select> },
        { key: 'row', title: '行级权限字段', render: field => <Checkbox label="" aria-label={'行级权限 ' + field.source_name} checked={field.row_permission} onChange={event => changeField(field.source_name, { row_permission: event.target.checked })} /> },
      ]} />
    </Card>}
    {proposal && data?.analysis && !analysisJob && <p className="muted">{analysisLabel(data.analysis, formatDateTime)}</p>}
    {proposal && staleProposal && <Alert tone="amber">结构或草稿已在分析后变更；提议仍可查看，合并前请核对。</Alert>}
    {proposal && <ProposalReview proposal={proposal} definition={definition!} accepted={accepted} onToggle={accept} onApply={apply} onClose={() => setProposal(undefined)} />}
    {data && (() => { const confirmed = [...data.revisions].reverse().find(row => row.state === 'confirmed'); return confirmed && confirmed?.definition.fetch_mode === 'live' ? <DatasetLive dataset={data.dataset} /> : confirmed && confirmed.definition.fetch_mode === 'synced' ? <DatasetSync dataset={data.dataset} definition={confirmed.definition} /> : null; })()}
    <Card title="修订历史"><Table caption="修订" rows={[...revisions].reverse()} rowKey={row => String(row.revision)} columns={[
      { key: 'rev', title: '修订', render: row => row.revision },
      { key: 'state', title: '状态', render: row => <Badge tone={row.state === 'confirmed' ? 'green' : 'amber'}>{row.state === 'confirmed' ? '已确认' : '草稿'}</Badge> },
      { key: 'at', title: '时间', render: row => formatDateTime(row.confirmed_at ?? row.created_at) },
      { key: 'view', title: '查看', render: row => <Button variant="secondary" onClick={() => setHistory(row)}>查看字段</Button> },
    ]} /></Card>
    <Modal open={confirming} title="AI 分析" onClose={() => setConfirming(false)} footer={<><Button variant="secondary" onClick={() => setConfirming(false)}>取消</Button><Button busy={busy} onClick={() => { setConfirming(false); void run(async () => setAnalysisJob(await startAnalysis(id))); }}>开始分析</Button></>}>
      <Alert tone="amber">{reminder}</Alert>
      <p className="muted">默认所有字段分级为“公开”；如不希望某字段的取值被发送，请先在字段表中把分级改为“内部”或更高并保存草稿。</p>
    </Modal>
    <Modal open={!!history} title={'修订 ' + (history?.revision ?? '') + ' 的字段'} scrollBody onClose={() => setHistory(undefined)}>
      {history && <Table caption="修订字段" rows={history.definition.fields} rowKey={field => field.source_name} columns={[
        { key: 'n', title: '源字段', render: field => field.source_name }, { key: 'l', title: '业务名称', render: field => field.label }, { key: 't', title: '类型', render: field => typeLabels[field.type] }, { key: 'c', title: '分级', render: field => classificationLabels[field.classification] },
      ]} />}
    </Modal>
  </>;
}

function ProposalReview({ proposal, definition, accepted, onToggle, onApply, onClose }: { proposal: Proposal; definition: DatasetDefinition; accepted: ReadonlySet<string>; onToggle: (key: string, on: boolean) => void; onApply: (keys: ReadonlySet<string>) => void; onClose: () => void }) {
  const keys = proposalKeys(proposal);
  const current = (name: unknown) => definition.fields.find(field => field.source_name === name);
  return <Card title="AI 提议" actions={<div className="actions"><Button disabled={!keys.length} onClick={() => onApply(new Set(keys))}>全部接受</Button><Button variant="secondary" disabled={!accepted.size} onClick={() => onApply(accepted)}>合并已选项</Button><Button variant="secondary" onClick={onClose}>忽略</Button></div>}>
    <p className="muted">本次发送了取值统计的字段：{proposal.analyzed_fields.length ? proposal.analyzed_fields.map(name => { const label = current(name)?.label; return label && label !== name ? label + '（' + name + '）' : name; }).join('、') : '无'}。提议只是建议，合并后还需保存草稿才生效。</p>
    {proposal.items.fields.map((change, index) => {
      const key = 'field:' + index + ':' + String(change.source_name);
      const existing = current(change.source_name);
      return <div key={key} className="proposal-item"><Checkbox label={existing ? existing.label + '（' + existing.source_name + '）' : String(change.source_name)} checked={accepted.has(key)} onChange={event => onToggle(key, event.target.checked)} />
        <ul>{Object.entries(change).filter(([name]) => name !== 'source_name').map(([name, value]) => <li key={name}>{fieldChangeText(name, existing ? (existing as unknown as Record<string, unknown>)[name] : undefined, !!existing, value)}</li>)}
          {droppedFor(proposal, change.source_name).map(item => <li key={'drop-' + item.attribute} className="muted">已忽略 {attributeLabel(item.attribute ?? '')}：{reasonText(item.error ?? item.errors[0] ?? '')}</li>)}</ul></div>;
    })}
    {Object.entries(proposal.items.dataset).map(([name, value]) => <div key={name}><Checkbox label={'数据集 · ' + datasetChangeText(name, value, definition)} checked={accepted.has('dataset:' + name)} onChange={event => onToggle('dataset:' + name, event.target.checked)} /></div>)}
    {!!proposal.items.candidate_metrics.length && <><h4>候选指标（只读，供后续问数模型使用）</h4><ul>{proposal.items.candidate_metrics.map((metric, index) => <li key={index}>{metricText(metric, definition)}</li>)}</ul></>}
    {!!droppedDataset(proposal).length && <Alert tone="amber" title="数据集建议中已忽略的项">{droppedDataset(proposal).map(item => <div key={item.key}>{datasetKeyLabel(item.key ?? '')}：{reasonText(item.error ?? item.errors[0] ?? '')}</div>)}</Alert>}
    {!!generalIssues(proposal).length && <Alert tone="amber" title="校验未通过的项">{generalIssues(proposal).map((item, index) => <div key={index}>{item.kind}{item.index !== undefined ? ' #' + item.index : ''}{item.source_name ? ' ' + item.source_name : ''}{item.key ? ' ' + item.key : ''}：{item.errors.map(reasonText).join('，')}</div>)}</Alert>}
  </Card>;
}
export type { Snapshot };
