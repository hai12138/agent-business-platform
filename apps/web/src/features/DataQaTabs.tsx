import { useEffect, useState } from 'react';
import {
  aliasFor, cacheLabel, cacheSeconds, candidateMetricsOf, captionText, exampleGate, withCacheSeconds, formatCell, loadSuggestions, metricKindLabels, newMetric, opLabels, parseValues, queryDimensions, reachableFields, relationCodeText,
  addProcess, modelAliases, processGrainLabels, loadProcessSources, removeDataset, ruleFields, ruleKindLabels, runQuery, validAlias, valuesText, type DimensionOption, type FilterOp, type MetricKind, type QaContent, type QaFilter, type QaMetric, type QaResult, type QaProcess, type QaProcessSource, type QaRowRule, type RelationSuggestions,
} from '../data/data-qa';
import { decodeProposal, loadLatestJob, listDatasets, loadRevisions, type DatasetDefinition, type DatasetRecord } from '../data/datasets';
import { loadSync, type SyncOverview } from '../data/dataset-sync';
import { DataSpaceClient, type DataTable } from '../data/data-spaces';
import { emptySubjectForm, type SubjectForm } from '../data/subjects';
import { formatDateTime } from '../ui/datetime';
import { Alert, Badge, Button, Card, Checkbox, Empty, Field, Input, Radio, Select, Table } from '../ui/components';
import { SubjectPicker } from './SubjectPicker';

export type Definitions = Record<string, DatasetDefinition | undefined>;
export interface TabProps { content: QaContent; setContent: (next: QaContent) => void; definitions: Definitions; modelId: string; disabled?: boolean }
const message = (error: unknown) => (error instanceof Error ? error.message : '操作失败');
const KINDS = Object.entries(metricKindLabels) as [MetricKind, string][];
const OPS = Object.entries(opLabels) as [FilterOp, string][];

export function DatasetsTab({ content, setContent, modelId, disabled }: TabProps) {
  const [all, setAll] = useState<DatasetRecord[]>([]);
  const [ready, setReady] = useState<Record<string, { revision: number; sync: SyncOverview | undefined; live?: boolean; read?: boolean }>>({});
  const [tables, setTables] = useState<(DataTable & { spaceName: string })[]>([]);
  const [error, setError] = useState('');
  useEffect(() => {
    let live = true;
    (async () => {
      const rows = await listDatasets();
      const found: typeof ready = {};
      for (const row of rows) {
        const revisions = await loadRevisions(row.id);
        const confirmed = [...revisions].reverse().find(r => r.state === 'confirmed');
        if (!confirmed) continue;
        if (confirmed.definition.fetch_mode === 'live') found[row.id] = { revision: confirmed.revision, sync: undefined, live: true, read: (await loadLatestJob(row.id, 'read_structure').catch(() => undefined))?.state === 'completed' };
        else found[row.id] = { revision: confirmed.revision, sync: await loadSync(row.id).catch(() => undefined) };
      }
      if (live) { setAll(rows); setReady(found); }
    })().catch(reason => { if (live) setError(message(reason)); });
    // platform data tables (资料库) answer as synced datasets; linked tables are offered as their dataset
    const spaces = new DataSpaceClient();
    spaces.spaces().then(list => Promise.all(list.map(space => spaces.space(space.id)))).then(details => {
      if (live) setTables(details.flatMap(space => space.tables.filter(table => !table.linked).map(table => ({ ...table, spaceName: space.name }))));
    }).catch(() => undefined);
    return () => { live = false; };
  }, []);
  const chosen = new Set(content.datasets.map(d => d.dataset_id));
  const add = (row: DatasetRecord) => setContent({ ...content, datasets: [...content.datasets, { alias: aliasFor(row.name, content.datasets.map(d => d.alias)), dataset_id: row.id, revision: ready[row.id].revision }] });
  const rename = (alias: string, next: string) => setContent({ ...content, datasets: content.datasets.map(d => (d.alias === alias ? { ...d, alias: next } : d)) });
  const table = (id: string) => tables.find(row => row.id === id);
  const name = (id: string) => all.find(row => row.id === id)?.name ?? (table(id) ? '资料库表：' + table(id)!.name : id.slice(0, 8));
  const addTable = (row: DataTable) => setContent({ ...content, datasets: [...content.datasets, { alias: aliasFor(row.name, content.datasets.map(d => d.alias)), dataset_id: row.id, revision: row.revision }] });
  const run = (id: string) => ready[id]?.sync?.runs.find(r => r.state === 'completed');
  return <>
    {error && <Alert tone="red">{error}</Alert>}
    <Card title="已选用的数据集">
      {!content.datasets.length ? <Empty title="还没有选用数据集" description="从下方选择已确认且为“同步”型的数据集。" /> :
        <Table caption="已选数据集" rows={content.datasets} rowKey={row => row.alias} columns={[
          { key: 'alias', title: '别名（用于引用字段）', render: row => <><Input aria-label={'别名 ' + row.alias} value={row.alias} disabled={disabled} maxLength={30} onChange={event => rename(row.alias, event.target.value)} />{!validAlias(row.alias) && <span className="muted"> 只能用小写字母、数字和单下划线</span>}</> },
          { key: 'name', title: '数据集', render: row => name(row.dataset_id) + '（修订 ' + row.revision + '）' },
          { key: 'sync', title: '取数', render: row => { if (table(row.dataset_id)) return <><Badge tone="green">资料库</Badge> 随记录变更自动更新</>; if (ready[row.dataset_id]?.live) return <><Badge tone="blue">实时</Badge> {ready[row.dataset_id].read ? '结构读取成功' : '尚无成功的结构读取'}</>; const last = run(row.dataset_id); return last ? '数据截至 ' + (last.data_as_of ? formatDateTime(last.data_as_of) : '—') + ' · 主键重复 ' + (last.schema_check?.key_check?.duplicates ?? '—') : '尚未完成同步'; } },
          { key: 'remove', title: '操作', render: row => <Button variant="secondary" disabled={disabled} onClick={() => setContent(removeDataset(content, row.alias))}>移除</Button> },
        ]} />}
    </Card>
    <Card title="查询设置">
      <Field label="结果缓存（秒；0 表示关闭，每次取最新）"><Input type="number" aria-label="结果缓存秒数" min={0} max={3600} value={String(cacheSeconds(content))} disabled={disabled} onChange={event => setContent(withCacheSeconds(content, Number(event.target.value)))} /></Field>
      <p className="muted">当前：{cacheLabel(cacheSeconds(content))}。同一模型版本、同一选择、同一权限范围内才会复用结果，不会在不同权限的人之间共享。</p>
    </Card>
    <ProcessSources content={content} setContent={setContent} modelId={modelId} disabled={disabled} />
    <Card title="可选用的数据集">
      <Table caption="可选用的数据集" rows={all.filter(row => ready[row.id] && !chosen.has(row.id))} rowKey={row => row.id} columns={[
        { key: 'name', title: '名称', render: row => row.name }, { key: 'rev', title: '最新已确认修订', render: row => ready[row.id].revision },
        { key: 'sync', title: '取数', render: row => (ready[row.id].live ? '实时（' + (ready[row.id].read ? '结构读取成功' : '尚无成功的结构读取') + '）' : ready[row.id].sync?.runs.some(r => r.state === 'completed') ? '已同步' : '尚未同步') },
        { key: 'add', title: '操作', render: row => <Button disabled={disabled} onClick={() => add(row)}>选用</Button> },
      ]} />
    </Card>
    {tables.some(row => !chosen.has(row.id)) && <Card title="可选用的资料库数据表" description="保存在平台中的数据表，记录变更后自动更新问数使用的数据；字段增加后，请在这里重新选用以使用新修订。">
      <Table caption="可选用的资料库数据表" rows={tables.filter(row => !chosen.has(row.id))} rowKey={row => row.id} columns={[
        { key: 'name', title: '名称', render: row => row.spaceName + ' / ' + row.name }, { key: 'rev', title: '字段修订', render: row => row.revision },
        { key: 'rows', title: '记录数', render: row => row.rowCount ?? '—' },
        { key: 'add', title: '操作', render: row => <Button disabled={disabled} onClick={() => addTable(row)}>选用</Button> },
      ]} />
    </Card>}
  </>;
}

function ProcessSources({ content, setContent, modelId, disabled }: Pick<TabProps, 'content' | 'setContent' | 'modelId' | 'disabled'>) {
  const [sources, setSources] = useState<QaProcessSource[]>([]);
  const [error, setError] = useState('');
  const [business, setBusiness] = useState('');
  const [grain, setGrain] = useState<QaProcess['grain']>('instance');
  const [picked, setPicked] = useState<string[]>([]);
  useEffect(() => {
    let live = true;
    loadProcessSources(modelId).then(rows => { if (live) setSources(rows); }).catch(reason => { if (live) setError(message(reason)); });
    return () => { live = false; };
  }, [modelId]);
  const chosen = content.processes ?? [];
  const source = sources.find(s => s.business_id === business);
  const nameOf = (id: string) => sources.find(s => s.business_id === id)?.name ?? id.slice(0, 8);
  const select = (id: string) => { setBusiness(id); setPicked(sources.find(s => s.business_id === id)?.fields.map(f => f.field_id) ?? []); };
  const toggle = (id: string) => setPicked(picked.includes(id) ? picked.filter(x => x !== id) : [...picked, id]);
  return <>
    {error && <Alert tone="red">{error}</Alert>}
    <Card title="已引用的流程数据">
      {!chosen.length ? <Empty title="还没有引用流程数据" description="可引用本租户业务的流程数据，与数据集按字段关联；查询时仍按查询人的流程数据权限过滤。" /> :
        <Table caption="已引用的流程数据" rows={chosen} rowKey={row => row.alias} columns={[
          { key: 'alias', title: '别名（用于引用字段）', render: row => row.alias },
          { key: 'name', title: '业务', render: row => nameOf(row.business_id) },
          { key: 'grain', title: '粒度', render: row => processGrainLabels[row.grain] },
          { key: 'fields', title: '表单字段', render: row => row.fields.map(f => f.label).join('、') || '—' },
          { key: 'remove', title: '操作', render: row => <Button variant="secondary" disabled={disabled} onClick={() => setContent(removeDataset(content, row.alias))}>移除</Button> },
        ]} />}
    </Card>
    <Card title="引用流程数据">
      {!sources.length ? <p className="muted">本租户还没有可引用的流程数据（业务需要已冻结的版本并已产生流程投影）。</p> : <>
        <Field label="业务"><Select aria-label="流程数据业务" value={business} disabled={disabled} onChange={event => select(event.target.value)}><option value="">请选择</option>{sources.map(s => <option key={s.business_id} value={s.business_id}>{s.name}</option>)}</Select></Field>
        <Field label="粒度">{(Object.keys(processGrainLabels) as QaProcess['grain'][]).map(g => <Radio key={g} name="process-grain" label={processGrainLabels[g]} checked={grain === g} disabled={disabled} onChange={() => setGrain(g)} />)}</Field>
        {source && grain === 'node' && <p className="muted">节点办理：每个待办一行，自动带上节点、办理人、办理状态、耗时、退回 / 转交次数；不含表单字段（需要表单字段请用流程实例）。</p>}
        {source && grain === 'instance' && <Field label="表单字段（发起人、状态、节点、时间等流程字段会自动带上）">{source.fields.length ? source.fields.map(f => <Checkbox key={f.field_id} label={f.label} checked={picked.includes(f.field_id)} disabled={disabled} onChange={() => toggle(f.field_id)} />) : <span className="muted">这个业务没有可引用的表单字段</span>}</Field>}
        <p className="muted">查询时：只包含查询人有权查看的流程（默认是自己发起或办理过的），本人未办理节点的字段为空；业务“数据权限”规则放宽的按规则放宽。</p>
        <Button disabled={disabled || !source} onClick={() => { if (source) { setContent(addProcess(content, source, grain, picked)); setBusiness(''); } }}>引用</Button>
      </>}
    </Card>
  </>;
}

export function RelationsTab({ content, setContent, definitions, modelId, disabled }: TabProps) {
  const [suggestions, setSuggestions] = useState<RelationSuggestions>();
  const [error, setError] = useState('');
  const [draft, setDraft] = useState({ from: '', field: '', to: '' });
  const problems = suggestions?.problems ?? [];
  const aliases = modelAliases(content);
  const add = (relation: QaContent['relations'][number]) => {
    if (content.relations.some(r => r.from_alias === relation.from_alias && r.to_alias === relation.to_alias)) return;
    setContent({ ...content, relations: [...content.relations, relation] });
  };
  return <>
    {error && <Alert tone="red">{error}</Alert>}
    <Card title="引用关系" actions={<Button variant="secondary" disabled={disabled} onClick={() => void loadSuggestions(modelId).then(setSuggestions).catch(reason => setError(message(reason)))}>建议关系</Button>}>
      <p className="muted">关系只能指向对方数据集的主键，对方最近一次同步的主键必须唯一。保存草稿后会检查关系是否有效。</p>
      <Table caption="引用关系" rows={content.relations} rowKey={row => row.from_alias + '>' + row.to_alias} columns={[
        { key: 'from', title: '来源', render: row => row.from_alias + '.' + row.from_fields.join('、') },
        { key: 'to', title: '指向（主键）', render: row => row.to_alias + '.' + (definitions[row.to_alias]?.primary_key.join('、') ?? '') },
        { key: 'state', title: '状态', render: row => { const found = problems.find(p => p.from_alias === row.from_alias && p.to_alias === row.to_alias); return found ? <Badge tone="red">{found.codes.map(relationCodeText).join('；')}</Badge> : suggestions ? <Badge tone="green">有效</Badge> : '—'; } },
        { key: 'remove', title: '操作', render: row => <Button variant="secondary" disabled={disabled} onClick={() => setContent({ ...content, relations: content.relations.filter(r => r !== row) })}>移除</Button> },
      ]} />
    </Card>
    {!!suggestions?.suggestions.length && <Card title="建议（同名且类型一致的字段）"><Table caption="建议关系" rows={suggestions.suggestions} rowKey={row => row.from_alias + '>' + row.to_alias} columns={[
      { key: 'rel', title: '关系', render: row => row.from_alias + '.' + row.from_fields.join('、') + ' → ' + row.to_alias }, { key: 'accept', title: '操作', render: row => <Button disabled={disabled} onClick={() => add(row)}>接受</Button> },
    ]} /></Card>}
    <Card title="手动添加">
      <div className="actions">
        <Select aria-label="来源数据集" value={draft.from} onChange={event => setDraft({ ...draft, from: event.target.value, field: '' })}><option value="">来源数据集</option>{aliases.map(a => <option key={a} value={a}>{a}</option>)}</Select>
        <Select aria-label="来源字段" value={draft.field} onChange={event => setDraft({ ...draft, field: event.target.value })}><option value="">来源字段</option>{(definitions[draft.from]?.fields ?? []).map(f => <option key={f.source_name} value={f.source_name}>{f.label}</option>)}</Select>
        <Select aria-label="目标数据集" value={draft.to} onChange={event => setDraft({ ...draft, to: event.target.value })}><option value="">目标数据集</option>{aliases.filter(a => a !== draft.from).map(a => <option key={a} value={a}>{a}</option>)}</Select>
        <Button disabled={disabled || !draft.from || !draft.field || !draft.to} onClick={() => { add({ from_alias: draft.from, from_fields: [draft.field], to_alias: draft.to }); setDraft({ from: '', field: '', to: '' }); }}>添加关系</Button>
      </div>
    </Card>
  </>;
}

export function MetricsTab({ content, setContent, definitions, disabled }: TabProps) {
  const [error, setError] = useState('');
  const [editing, setEditing] = useState<number>(-1);
  const update = (index: number, patch: Partial<QaMetric>) => setContent({ ...content, metrics: content.metrics.map((m, i) => (i === index ? { ...m, ...patch } : m)) });
  const names = content.metrics.map(m => m.name);
  const importCandidates = async () => {
    setError('');
    try {
      let added: QaMetric[] = [];
      for (const dataset of content.datasets) {
        const job = await loadLatestJob(dataset.dataset_id, 'analyze').catch(() => undefined);
        if (job?.state === 'completed') added = [...added, ...candidateMetricsOf(decodeProposal(job).items.candidate_metrics, dataset.alias, [...names, ...added.map(m => m.name)])];
      }
      if (!added.length) setError('引用的数据集还没有可带入的候选指标（先在数据集页做 AI 分析）');
      else setContent({ ...content, metrics: [...content.metrics, ...added] });
    } catch (reason) { setError(message(reason)); }
  };
  return <>
    {error && <Alert tone="amber">{error}</Alert>}
    <Card title="指标" actions={<div className="actions">
      <Button disabled={disabled || !modelAliases(content).length} onClick={() => { setContent({ ...content, metrics: [...content.metrics, newMetric(modelAliases(content)[0], names)] }); setEditing(content.metrics.length); }}>新增指标</Button>
      <Button variant="secondary" disabled={disabled || !content.datasets.length} onClick={() => void importCandidates()}>带入 AI 候选指标</Button></div>}>
      {!content.metrics.length ? <Empty title="还没有指标" /> : content.metrics.map((metric, index) => {
        const options = reachableFields(content, definitions, metric.dataset);
        const open = editing === index;
        const simple = content.metrics.filter(m => m.kind !== 'ratio' && m.dataset === metric.dataset && m !== metric);
        return <div key={index} className="proposal-item">
          <div className="actions"><strong>{metric.label}</strong><span className="muted">{metric.name} · {metricKindLabels[metric.kind]} · {metric.dataset}</span>
            <Button variant="secondary" onClick={() => setEditing(open ? -1 : index)}>{open ? '收起' : '编辑'}</Button>
            <Button variant="secondary" disabled={disabled} onClick={() => setContent({ ...content, metrics: content.metrics.filter((_, i) => i !== index) })}>删除</Button></div>
          {open && <div className="form-layout">
            <Field label="名称（小写字母、数字、下划线，至少 2 位）"><Input aria-label="指标名称" value={metric.name} disabled={disabled} onChange={event => update(index, { name: event.target.value })} /></Field>
            <Field label="显示名称"><Input aria-label="指标显示名称" value={metric.label} disabled={disabled} onChange={event => update(index, { label: event.target.value })} /></Field>
            <Field label="类型"><Select aria-label="指标类型" value={metric.kind} disabled={disabled} onChange={event => update(index, { kind: event.target.value as MetricKind, field: null, numerator: null, denominator: null })}>{KINDS.map(([key, label]) => <option key={key} value={key}>{label}</option>)}</Select></Field>
            <Field label="所属数据集"><Select aria-label="指标数据集" value={metric.dataset} disabled={disabled} onChange={event => update(index, { dataset: event.target.value, field: null, time_field: null, filters: [] })}>{modelAliases(content).map(a => <option key={a} value={a}>{a}</option>)}</Select></Field>
            {metric.kind !== 'count' && metric.kind !== 'ratio' && <Field label="度量字段"><Select aria-label="度量字段" value={metric.field ?? ''} disabled={disabled} onChange={event => update(index, { field: event.target.value || null })}><option value="">请选择</option>{options.map(o => <option key={o.reference} value={o.reference}>{o.label}（{o.reference}）</option>)}</Select></Field>}
            {metric.kind === 'ratio' && <>
              <Field label="分子指标"><Select aria-label="分子指标" value={metric.numerator ?? ''} disabled={disabled} onChange={event => update(index, { numerator: event.target.value || null })}><option value="">请选择</option>{simple.map(m => <option key={m.name} value={m.name}>{m.label}</option>)}</Select></Field>
              <Field label="分母指标"><Select aria-label="分母指标" value={metric.denominator ?? ''} disabled={disabled} onChange={event => update(index, { denominator: event.target.value || null })}><option value="">请选择</option>{simple.map(m => <option key={m.name} value={m.name}>{m.label}</option>)}</Select></Field></>}
            <Field label="统计时间字段" hint="不选则用所属数据集的时间字段；数据集也没有时，按时间筛选或分组的问题会明确提示缺少时间字段，不再按同步时间计算。"><Select aria-label="统计时间字段" value={metric.time_field ?? ''} disabled={disabled} onChange={event => update(index, { time_field: event.target.value || null })}><option value="">默认（数据集的时间字段）</option>{options.filter(o => o.type === 'date' || o.type === 'datetime').map(o => <option key={o.reference} value={o.reference}>{o.label}</option>)}</Select></Field>
            <FiltersEditor filters={metric.filters} options={options} disabled={disabled} onChange={filters => update(index, { filters })} />
          </div>}
        </div>;
      })}
    </Card>
  </>;
}

function FiltersEditor({ filters, options, disabled, onChange }: { filters: QaFilter[]; options: ReturnType<typeof reachableFields>; disabled?: boolean; onChange: (next: QaFilter[]) => void }) {
  const set = (index: number, patch: Partial<QaFilter>) => onChange(filters.map((f, i) => (i === index ? { ...f, ...patch } : f)));
  return <div className="stack"><strong>过滤条件</strong>
    {filters.map((filter, index) => <div key={index} className="actions">
      <Select aria-label="过滤字段" value={filter.field} disabled={disabled} onChange={event => set(index, { field: event.target.value })}><option value="">字段</option>{options.map(o => <option key={o.reference} value={o.reference}>{o.label}</option>)}</Select>
      <Select aria-label="运算符" value={filter.op} disabled={disabled} onChange={event => set(index, { op: event.target.value as FilterOp })}>{OPS.map(([key, label]) => <option key={key} value={key}>{label}</option>)}</Select>
      <Input aria-label="过滤值" value={Array.isArray(filter.value) ? filter.value.join('、') : String(filter.value)} disabled={disabled}
        onChange={event => { const type = options.find(o => o.reference === filter.field)?.type ?? 'text'; const values = parseValues(event.target.value, type); set(index, { value: filter.op === 'in' ? values : (values[0] ?? event.target.value) }); }} />
      <Button variant="secondary" disabled={disabled} onClick={() => onChange(filters.filter((_, i) => i !== index))}>删除</Button></div>)}
    <div><Button variant="secondary" disabled={disabled || !options.length} onClick={() => onChange([...filters, { field: options[0].reference, op: 'eq', value: '' }])}>添加过滤</Button></div></div>;
}

export function DimensionsTab({ content, setContent, definitions, disabled }: TabProps) {
  const [draft, setDraft] = useState({ term: '', kind: 'metric' as 'metric' | 'dimension', target: '' });
  const everyMetric = content.metrics.map(m => m.name);
  const dimensions: DimensionOption[] = queryDimensions(content, definitions, everyMetric.length ? [everyMetric[0]] : []);
  const targets = draft.kind === 'metric' ? content.metrics.map(m => ({ value: m.name, label: m.label })) : modelAliases(content).flatMap(a => (definitions[a]?.fields ?? []).map(f => ({ value: a + '.' + f.source_name, label: a + ' · ' + f.label })));
  return <>
    <Card title="可查询的维度（按指标所在数据集）">
      {content.metrics.length ? content.metrics.map(metric => <p key={metric.name}><strong>{metric.label}</strong>：{queryDimensions(content, definitions, [metric.name]).map(d => d.label + (d.kind === 'time' ? '（可按日/周/月/季/年）' : '')).join('、') || '无'}</p>) : <Empty title="先添加指标" />}
      {!!dimensions.length && <p className="muted">维度来自数据集中标为“维度”的字段和日期/时间字段。</p>}
    </Card>
    <Card title="同义词">
      <Table caption="同义词" rows={content.synonyms} rowKey={row => row.term + row.target} columns={[
        { key: 'term', title: '说法', render: row => row.term }, { key: 'kind', title: '指向', render: row => (row.target_kind === 'metric' ? '指标' : '维度') + '：' + row.target },
        { key: 'remove', title: '操作', render: row => <Button variant="secondary" disabled={disabled} onClick={() => setContent({ ...content, synonyms: content.synonyms.filter(s => s !== row) })}>删除</Button> },
      ]} />
      <div className="actions">
        <Input aria-label="同义词" placeholder="用户说法" value={draft.term} maxLength={40} onChange={event => setDraft({ ...draft, term: event.target.value })} />
        <Select aria-label="同义词类型" value={draft.kind} onChange={event => setDraft({ term: draft.term, kind: event.target.value as 'metric' | 'dimension', target: '' })}><option value="metric">指标</option><option value="dimension">维度</option></Select>
        <Select aria-label="同义词目标" value={draft.target} onChange={event => setDraft({ ...draft, target: event.target.value })}><option value="">目标</option>{targets.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}</Select>
        <Button disabled={disabled || !draft.term.trim() || !draft.target} onClick={() => { setContent({ ...content, synonyms: [...content.synonyms, { term: draft.term.trim(), target_kind: draft.kind, target: draft.target }] }); setDraft({ term: '', kind: draft.kind, target: '' }); }}>添加</Button>
      </div>
    </Card>
  </>;
}

export function ExamplesTab({ content, setContent, definitions, disabled }: TabProps) {
  const [question, setQuestion] = useState(''), [negative, setNegative] = useState(false);
  const [metrics, setMetrics] = useState<string[]>([]), [groups, setGroups] = useState<string[]>([]);
  const [filters, setFilters] = useState<QaFilter[]>([]), [start, setStart] = useState(''), [end, setEnd] = useState('');
  const dimensions = queryDimensions(content, definitions, metrics);
  const firstDataset = content.metrics.find(m => m.name === metrics[0])?.dataset;
  const filterOptions = firstDataset ? reachableFields(content, definitions, firstDataset) : [];
  const reset = () => { setQuestion(''); setNegative(false); setMetrics([]); setGroups([]); setFilters([]); setStart(''); setEnd(''); };
  const gate = exampleGate(content);
  return <>
    <Alert>准确性门槛在后续阶段启用，这里仅供参考：示例问答 {gate.total.have}/{gate.total.need}；反例 {gate.negative.have}/{gate.negative.need}；{gate.uncovered.length ? '尚无示例的指标：' + gate.uncovered.join('、') : '每个指标都有示例'}。</Alert>
    <Card title="示例问答">
      <Table caption="示例问答" rows={content.examples} rowKey={row => row.question} columns={[
        { key: 'q', title: '问题', render: row => row.question }, { key: 'n', title: '类型', render: row => (row.negative ? '无法回答（反例）' : row.expected ? '可回答（期望：' + row.expected.metrics.join('、') + (row.expected.group_by.length ? ' 按 ' + row.expected.group_by.join('、') : '') + (row.expected.filters.length ? '；条件 ' + row.expected.filters.map(f => f.field + ' ' + (opLabels[f.op] ?? f.op) + ' ' + (Array.isArray(f.value) ? f.value.join('、') : String(f.value))).join('，') : '') + (row.expected.start || row.expected.end ? '；时间 ' + (row.expected.start ?? '…') + ' 至 ' + (row.expected.end ?? '…') : '') + '）' : '可回答（未设置期望选择）') },
        { key: 'remove', title: '操作', render: row => <Button variant="secondary" disabled={disabled} onClick={() => setContent({ ...content, examples: content.examples.filter(e => e !== row) })}>删除</Button> },
      ]} />
      <div className="stack"><div className="actions"><Input aria-label="示例问题" value={question} maxLength={300} onChange={event => setQuestion(event.target.value)} /><Checkbox label="反例（无法回答）" checked={negative} onChange={event => setNegative(event.target.checked)} /></div>
        {!negative && <><strong>期望选择（准确性测试按它评分）</strong>
          <div className="actions">{content.metrics.map(m => <Checkbox key={m.name} label={m.label} checked={metrics.includes(m.name)} onChange={() => { setMetrics(metrics.includes(m.name) ? metrics.filter(x => x !== m.name) : [...metrics, m.name]); setGroups([]); }} />)}</div>
          <div className="actions">{dimensions.map(d => <Checkbox key={d.reference} label={d.label + (d.kind === 'time' ? '（按月）' : '')} checked={groups.includes(d.kind === 'time' ? d.reference + '__month' : d.reference)} onChange={() => { const ref = d.kind === 'time' ? d.reference + '__month' : d.reference; setGroups(groups.includes(ref) ? groups.filter(x => x !== ref) : [...groups, ref]); }} />)}</div>
          {metrics.length > 0 && <><span className="muted">期望的过滤条件（可选）</span><FiltersEditor filters={filters} options={filterOptions} disabled={disabled} onChange={setFilters} /></>}
          <div className="actions"><Field label="期望时间范围：开始（可选）"><Input type="date" aria-label="期望开始日期" value={start} disabled={disabled} onChange={event => setStart(event.target.value)} /></Field><Field label="结束（可选）"><Input type="date" aria-label="期望结束日期" value={end} disabled={disabled} onChange={event => setEnd(event.target.value)} /></Field></div></>}
        <div><Button disabled={disabled || !question.trim() || (!negative && !metrics.length) || (!!start && !!end && start > end)} onClick={() => { setContent({ ...content, examples: [...content.examples, { question: question.trim(), negative, ...(negative ? {} : { expected: { metrics, group_by: groups, filters, ...(start ? { start } : {}), ...(end ? { end } : {}) } }) }] }); reset(); }}>添加</Button></div></div>
    </Card>
  </>;
}

export function RowRulesTab({ content, setContent, definitions, disabled }: TabProps) {
  const fields = ruleFields(content, definitions);
  const [kind, setKind] = useState<QaRowRule['subject']['kind']>('person');
  const [form, setForm] = useState<SubjectForm>(emptySubjectForm());
  const [field, setField] = useState(''), [text, setText] = useState('');
  const picked = fields.find(f => f.reference === field);
  const ids = kind === 'person' ? form.persons : form.units;
  const values = picked ? parseValues(text, picked.type) : [];
  const add = () => {
    const made = ids.map(id => ({ subject: { kind, id, include_descendants: kind === 'org_unit' ? form.descendants : true }, field, values }));
    setContent({ ...content, row_rules: [...content.row_rules, ...made] });
    setForm(emptySubjectForm()); setText('');
  };
  return <>
    <Alert>未配置规则时，可使用的人可查询全部行；配置后只按规则：没有任何一条规则匹配到的人查询不到任何行。同一个人匹配多条规则时，取各规则允许值的并集。</Alert>
    <Card title="行级规则（谁 × 字段 = 允许的值）">
      <Table caption="行级规则" rows={content.row_rules} rowKey={row => JSON.stringify(row)} columns={[
        { key: 'who', title: '对象', render: row => ruleKindLabels[row.subject.kind] + ' ' + row.subject.id.slice(0, 8) + (row.subject.kind === 'org_unit' && row.subject.include_descendants ? '（含下级）' : '') },
        { key: 'f', title: '字段', render: row => row.field }, { key: 'v', title: '允许的值', render: row => valuesText(row.values) },
        { key: 'remove', title: '操作', render: row => <Button variant="secondary" disabled={disabled} onClick={() => setContent({ ...content, row_rules: content.row_rules.filter(r => r !== row) })}>删除</Button> },
      ]} />
    </Card>
    <Card title="添加规则">
      {!fields.length && <Alert tone="amber">引用的数据集里没有标为“行级权限字段”的字段；请先在数据集字段表中勾选。</Alert>}
      <div className="stack">
        <div className="actions">{(Object.entries(ruleKindLabels) as [QaRowRule['subject']['kind'], string][]).map(([key, label]) => <Radio key={key} name="rule-kind" label={label} checked={kind === key} onChange={() => { setKind(key); setForm(emptySubjectForm()); }} />)}</div>
        <SubjectPicker form={form} onChange={next => setForm(next)} disabled={disabled} allowLeader={false} />
        <Select aria-label="规则字段" value={field} onChange={event => setField(event.target.value)}><option value="">字段</option>{fields.map(f => <option key={f.reference} value={f.reference}>{f.label}（{f.reference}）</option>)}</Select>
        <Input aria-label="允许的值" placeholder="多个值用逗号或顿号分隔" value={text} onChange={event => setText(event.target.value)} />
        <div><Button disabled={disabled || !ids.length || !picked || !values.length} onClick={add}>添加规则</Button></div>
      </div>
    </Card>
  </>;
}

export function QueryTab({ content, definitions, modelId, published }: TabProps & { published: boolean }) {
  const [metrics, setMetrics] = useState<string[]>([]), [groups, setGroups] = useState<{ reference: string; grain: string }[]>([]);
  const [filters, setFilters] = useState<QaFilter[]>([]), [start, setStart] = useState(''), [end, setEnd] = useState('');
  const [usePublished, setUsePublished] = useState(published);
  const [result, setResult] = useState<QaResult>(), [error, setError] = useState(''), [busy, setBusy] = useState(false);
  const dimensions = queryDimensions(content, definitions, metrics);
  const options = metrics.length ? reachableFields(content, definitions, content.metrics.find(m => m.name === metrics[0])?.dataset ?? '') : [];
  const run = async () => {
    setBusy(true); setError('');
    try {
      const body = { metrics, group_by: groups.map(g => g.reference + (g.grain ? '__' + g.grain : '')), filters: filters.filter(f => f.field), ...(start ? { start } : {}), ...(end ? { end } : {}) };
      setResult(await runQuery(modelId, body, usePublished));
    } catch (reason) { setError(message(reason)); setResult(undefined); } finally { setBusy(false); }
  };
  const toggle = <T,>(list: T[], item: T) => (list.includes(item) ? list.filter(x => x !== item) : [...list, item]);
  return <>
    <Card title="试查询" actions={published ? <div className="actions"><Radio name="query-source" label="已发布版本" checked={usePublished} onChange={() => setUsePublished(true)} /><Radio name="query-source" label="当前草稿" checked={!usePublished} onChange={() => setUsePublished(false)} /></div> : <span className="muted">尚未发布，使用当前草稿（需已保存）</span>}>
      <div className="stack">
        <strong>指标</strong>
        <div className="actions">{content.metrics.map(m => <Checkbox key={m.name} label={m.label} checked={metrics.includes(m.name)} onChange={() => { setMetrics(toggle(metrics, m.name)); setGroups([]); setFilters([]); }} />)}</div>
        <strong>分组维度</strong>
        <div className="actions">{dimensions.map(d => <span key={d.reference} className="actions"><Checkbox label={d.label} checked={groups.some(g => g.reference === d.reference)} onChange={() => setGroups(groups.some(g => g.reference === d.reference) ? groups.filter(g => g.reference !== d.reference) : [...groups, { reference: d.reference, grain: d.kind === 'time' ? 'month' : '' }])} />
          {d.kind === 'time' && groups.some(g => g.reference === d.reference) && <Select aria-label={'粒度 ' + d.label} value={groups.find(g => g.reference === d.reference)?.grain} onChange={event => setGroups(groups.map(g => (g.reference === d.reference ? { ...g, grain: event.target.value } : g)))}>{d.grains.map(grain => <option key={grain} value={grain}>{{ day: '日', week: '周', month: '月', quarter: '季', year: '年' }[grain]}</option>)}</Select>}</span>)}
          {!dimensions.length && <span className="muted">{metrics.length ? '所选指标没有共同可用的维度' : '先选择指标'}</span>}</div>
        <FiltersEditorPublic filters={filters} options={options} onChange={setFilters} />
        <div className="actions"><Field label="开始时间"><Input type="datetime-local" aria-label="开始时间" value={start} onChange={event => setStart(event.target.value)} /></Field><Field label="结束时间"><Input type="datetime-local" aria-label="结束时间" value={end} onChange={event => setEnd(event.target.value)} /></Field></div>
        <div><Button busy={busy} disabled={!metrics.length || busy} onClick={() => void run()}>查询</Button></div>
        {error && <Alert tone="red">{error}</Alert>}
      </div>
    </Card>
    {result && <Card title="结果">
      <p className="muted">{captionText(result)}</p>
      <Table caption="查询结果" rows={result.rows.map((cells, index) => ({ cells, index }))} rowKey={row => String(row.index)} columns={result.columns.map((column, position) => ({ key: column.key, title: column.label, render: (row: { cells: unknown[] }) => formatCell(row.cells[position], column, result.masked_columns.includes(column.key)) }))} />
    </Card>}
  </>;
}
const FiltersEditorPublic = (props: { filters: QaFilter[]; options: ReturnType<typeof reachableFields>; onChange: (next: QaFilter[]) => void }) => <FiltersEditor {...props} />;
