import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { loadPublication, loadVersions, listModels, loadModel, processDefinition, saveModel, type QaModel, type QaPublication, type QaVersion } from '../data/data-qa';
import {
  aggregationChoices, aggregationLabels, assistText, baseOptions, buildRequest, canNextPage, captionText, cellText, chartOf, chartable, emptyForm, formFromSelection, formProblem, grainLabels, groupGrains,
  kindLabels, latestAssist, mergeMetric, metricNote, opLabels, pageLabel, reachable, requestAssist, runExplore, suggestMetric, timeOptions,
  type AssistRequest, type ExploreFilterForm, type ExploreForm, type ExploreKind, type ExploreOp, type ExploreResult,
} from '../data/data-qa-explore';
import { loadRevisions } from '../data/datasets';
import { formatDateTime } from '../ui/datetime';
import { Alert, Badge, Button, Card, Empty, Field, Input, PageHeader, Select, Skeleton, Table, Tabs, Textarea } from '../ui/components';
import type { Definitions } from './DataQaTabs';
import { useRuntimeRead } from './RuntimeInteraction';

const message = (error: unknown) => (error instanceof Error ? error.message : '操作失败');
const TABS = (Object.keys(kindLabels) as ExploreKind[]).map(id => ({ id, label: kindLabels[id] }));

function ExploreChart({ result, type }: { result: ExploreResult; type: 'bar' | 'line' | 'pie' }) {
  const element = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const chart = chartOf(result, type);
    if (!chart || !element.current) return undefined;
    let dispose: (() => void) | undefined, live = true;
    void import('./process-chart').then(module => { if (live && element.current) dispose = module.drawChart(element.current, chart.spec, chart.data); }, () => setFailed(true));
    return () => { live = false; dispose?.(); };
  }, [result, type]);
  if (failed) return <Alert tone="amber">图表暂时无法绘制</Alert>;
  return <div ref={element} style={{ width: '100%', height: 320 }} role="img" aria-label="探索图表" />;
}

export function DataQaExplore() {
  const models = useRuntimeRead(useCallback(() => listModels(), []));
  const [modelId, setModelId] = useState('');
  const [draft, setDraft] = useState(false);
  const [publication, setPublication] = useState<QaPublication | undefined>();
  const [versions, setVersions] = useState<QaVersion[]>([]);
  const [model, setModel] = useState<QaModel>();
  const [definitions, setDefinitions] = useState<Definitions>({});
  const [form, setForm] = useState<ExploreForm>(emptyForm());
  const [result, setResult] = useState<ExploreResult>();
  const [view, setView] = useState<'table' | 'bar' | 'line' | 'pie'>('table');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(''), [notice, setNotice] = useState('');
  const [question, setQuestion] = useState('');
  const [assist, setAssist] = useState<AssistRequest>();
  const rows = models.data ?? [];

  useEffect(() => {
    if (!modelId) return undefined;
    let live = true;
    setResult(undefined); setError(''); setNotice(''); setAssist(undefined);
    void Promise.all([loadModel(modelId), loadPublication(modelId).catch(() => undefined), loadVersions(modelId).catch(() => []), latestAssist(modelId).catch(() => undefined)]).then(async ([found, published, history, last]) => {
      if (!live) return;
      setModel(found); setPublication(published); setVersions(history); setAssist(last); setDraft(!published);
      const defs: Definitions = {};
      await Promise.all(found.content.datasets.map(async item => { const revisions = await loadRevisions(item.dataset_id).catch(() => []); defs[item.alias] = revisions.find(r => r.revision === item.revision)?.definition; }));
      for (const item of found.content.processes ?? []) defs[item.alias] = processDefinition(item);
      if (live) { setDefinitions(defs); setForm(emptyForm(baseOptions(found.content)[0]?.alias ?? '')); }
    }, reason => { if (live) setError(message(reason)); });
    return () => { live = false; };
  }, [modelId]);

  useEffect(() => {
    if (!assist || (assist.state !== 'queued' && assist.state !== 'running') || !modelId) return undefined;
    const timer = window.setInterval(() => { void latestAssist(modelId).then(next => { setAssist(next); if (next?.state === 'completed' && next.selection) setForm(formFromSelection(next.selection)); }, () => undefined); }, 2500);
    return () => window.clearInterval(timer);
  }, [assist, modelId]);

  const content = model?.content;
  const options = useMemo(() => (content ? reachable(content, definitions, form.dataset) : []), [content, definitions, form.dataset]);
  const dimensions = options;
  const versionText = publication ? '已发布版本 ' + (versions.find(v => v.id === publication.version_id)?.revision ?? '') : '';
  const problem = formProblem(form);
  const patch = (next: Partial<ExploreForm>) => setForm(current => ({ ...current, ...next, page: next.page ?? 1 }));
  const toggle = (list: string[], item: string) => (list.includes(item) ? list.filter(x => x !== item) : [...list, item]);

  const run = async (page = form.page) => {
    if (!modelId || problem) return;
    setBusy(true); setError(''); setNotice('');
    try {
      const body = { ...buildRequest({ ...form, page }, options), draft };
      setResult(await runExplore(modelId, body)); setForm(current => ({ ...current, page })); setView('table');
    } catch (reason) { setError(message(reason)); setResult(undefined); } finally { setBusy(false); }
  };
  const settle = async () => {
    if (!modelId || !model) return;
    setBusy(true); setError(''); setNotice('');
    try {
      const spec = await suggestMetric(modelId, { ...buildRequest(form, options), draft: true });
      const latest = await loadModel(modelId);
      const saved = await saveModel(modelId, latest.revision, mergeMetric(latest.content, spec));
      setModel(saved);
      setNotice('已加入草稿指标“' + String(spec.label) + '”（' + String(spec.name) + '）。' + metricNote(form) + '需要通过准确性测试并发布后，才会对智能体生效。');
    } catch (reason) { setError(message(reason)); } finally { setBusy(false); }
  };
  const ask = async () => {
    if (!modelId || !question.trim()) return;
    setBusy(true); setError('');
    try { setAssist(await requestAssist(modelId, question.trim(), draft)); } catch (reason) { setError(message(reason)); } finally { setBusy(false); }
  };

  const fieldSelect = (label: string, value: string, onChange: (next: string) => void, list = options, empty = '请选择') => (
    <Field label={label}><Select aria-label={label} value={value} onChange={event => onChange(event.target.value)}><option value="">{empty}</option>{list.map(o => <option key={o.reference} value={o.reference}>{o.label}</option>)}</Select></Field>
  );
  const groupPicker = (max: number) => (
    <div className="stack"><strong>分组维度{max === 2 ? '（先选的作行，后选的作列）' : ''}</strong>
      <div className="actions">{dimensions.map(d => (
        <span key={d.reference} className="actions">
          <label><input type="checkbox" aria-label={d.label} checked={form.groupBy.includes(d.reference)} disabled={!form.groupBy.includes(d.reference) && form.groupBy.length >= max} onChange={() => patch({ groupBy: toggle(form.groupBy, d.reference) })} /> {d.label}</label>
          {form.groupBy.includes(d.reference) && groupGrains(d).length > 0 && <Select aria-label={'粒度 ' + d.label} value={form.grains[d.reference] ?? ''} onChange={event => patch({ grains: { ...form.grains, [d.reference]: event.target.value } })}><option value="">原值</option>{groupGrains(d).map(g => <option key={g} value={g}>按{grainLabels[g]}</option>)}</Select>}
        </span>
      ))}</div>
    </div>
  );
  const aggregateBuilder = (
    <div className="stack">
      <div className="actions">
        {fieldSelect('度量字段（不选则数行数）', form.measure, next => patch({ measure: next, aggregation: next && !aggregationChoices(options.find(o => o.reference === next)?.type).includes(form.aggregation) ? 'count' : form.aggregation }), options.filter(o => o.alias === form.dataset), '数行数')}
        <Field label="汇总方式"><Select aria-label="汇总方式" value={form.aggregation} onChange={event => patch({ aggregation: event.target.value as ExploreForm['aggregation'] })}>{aggregationChoices(options.find(o => o.reference === form.measure)?.type).map(a => <option key={a} value={a}>{aggregationLabels[a]}</option>)}</Select></Field>
      </div>
      {groupPicker(form.kind === 'pivot' ? 2 : 3)}
    </div>
  );
  const builder: Record<ExploreKind, React.ReactNode> = {
    aggregate: aggregateBuilder,
    pivot: aggregateBuilder,
    distribution: (
      <div className="actions">
        {fieldSelect('要看分布的字段', form.field, next => patch({ field: next }))}
        <Field label="前几个取值"><Input type="number" aria-label="前几个取值" min={1} max={100} value={String(form.topN)} onChange={event => patch({ topN: Number(event.target.value) })} /></Field>
        <Field label="数值分段数"><Input type="number" aria-label="数值分段数" min={2} max={50} value={String(form.buckets)} onChange={event => patch({ buckets: Number(event.target.value) })} /></Field>
        {groupGrains(options.find(o => o.reference === form.field)).length > 0 && <Select aria-label="分布粒度" value={form.grains[form.field] ?? ''} onChange={event => patch({ grains: { ...form.grains, [form.field]: event.target.value } })}><option value="">原值</option>{groupGrains(options.find(o => o.reference === form.field)).map(g => <option key={g} value={g}>按{grainLabels[g]}</option>)}</Select>}
      </div>
    ),
    detail: (
      <div className="stack">
        <strong>明细字段</strong>
        <div className="actions">{options.map(o => <label key={o.reference}><input type="checkbox" aria-label={o.label} checked={form.fields.includes(o.reference)} onChange={() => patch({ fields: toggle(form.fields, o.reference) })} /> {o.label}</label>)}</div>
        <div className="actions">
          {fieldSelect('排序字段', form.sort[0]?.field ?? '', next => patch({ sort: next ? [{ field: next, direction: form.sort[0]?.direction ?? 'asc' }] : [] }), options, '默认（按主键）')}
          <Field label="方向"><Select aria-label="排序方向" value={form.sort[0]?.direction ?? 'asc'} disabled={!form.sort.length} onChange={event => patch({ sort: form.sort.map(s => ({ ...s, direction: event.target.value as 'asc' | 'desc' })) })}><option value="asc">升序</option><option value="desc">降序</option></Select></Field>
          <Field label="每页行数"><Input type="number" aria-label="每页行数" min={1} max={1000} value={String(form.pageSize)} onChange={event => patch({ pageSize: Number(event.target.value) })} /></Field>
        </div>
        <p className="muted">每次最多 1,000 行，最多翻 10 页。敏感、受限字段对有使用权限的人照常显示。</p>
      </div>
    ),
  };
  const setFilter = (index: number, next: Partial<ExploreFilterForm>) => patch({ filters: form.filters.map((f, i) => (i === index ? { ...f, ...next } : f)) });
  const filtersEditor = (
    <div className="stack">
      <strong>过滤条件</strong>
      {form.filters.map((f, index) => (
        <div className="actions" key={index}>
          {fieldSelect('过滤字段 ' + (index + 1), f.field, next => setFilter(index, { field: next }), options, '选择字段')}
          <Field label="条件"><Select aria-label={'条件 ' + (index + 1)} value={f.op} onChange={event => setFilter(index, { op: event.target.value as ExploreOp })}>{(Object.keys(opLabels) as ExploreOp[]).map(op => <option key={op} value={op}>{opLabels[op]}</option>)}</Select></Field>
          <Field label={f.op === 'in' ? '值（逗号分隔）' : f.op === 'between' ? '起，止' : '值'}><Input aria-label={'值 ' + (index + 1)} value={f.value} onChange={event => setFilter(index, { value: event.target.value })} /></Field>
          <Button variant="secondary" onClick={() => patch({ filters: form.filters.filter((_, i) => i !== index) })}>删除</Button>
        </div>
      ))}
      <div><Button variant="secondary" disabled={form.filters.length >= 20} onClick={() => patch({ filters: [...form.filters, { field: '', op: 'eq', value: '' }] })}>添加过滤条件</Button></div>
      <div className="actions">
        {fieldSelect('时间字段', form.timeField, next => patch({ timeField: next }), timeOptions(options), '不限时间')}
        <Field label="开始时间"><Input type="datetime-local" aria-label="开始时间" value={form.start} onChange={event => patch({ start: event.target.value })} /></Field>
        <Field label="结束时间"><Input type="datetime-local" aria-label="结束时间" value={form.end} onChange={event => patch({ end: event.target.value })} /></Field>
      </div>
    </div>
  );

  return <>
    <PageHeader title="探索" description="在一个问数模型的范围内临时汇总、看分布、查明细或做透视；照常执行使用权限、租户和行级规则，不能写 SQL。" />
    {models.loading ? <Skeleton /> : models.error ? <Alert tone="red">{models.error}</Alert> : !rows.length ? <Empty title="还没有可探索的问数模型" description="先在“问数模型”里创建并发布一个模型。" /> : <>
      <Card title="选择问数模型">
        <div className="actions">
          <Field label="问数模型"><Select aria-label="问数模型" value={modelId} onChange={event => setModelId(event.target.value)}><option value="">请选择</option>{rows.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}</Select></Field>
          {model && <Field label="探索对象"><Select aria-label="探索对象" value={draft ? 'draft' : 'published'} onChange={event => { setDraft(event.target.value === 'draft'); setResult(undefined); }}>{publication && <option value="published">已发布版本（{versionText}，{formatDateTime(publication.published_at)}）</option>}<option value="draft">当前草稿（需要模型编辑权限）</option></Select></Field>}
        </div>
        {model && !publication && <Alert tone="amber">这个模型还没有发布，只能探索草稿（需要模型编辑权限）。</Alert>}
      </Card>
      {model && content && <>
        <Card title="AI 辅助探索">
          <p className="muted">用一句话描述想看的内容，AI 只把它翻译成下面的探索选择，不会直接执行；发给模型的只有数据字典，没有任何数据值。</p>
          <Field label="想看什么"><Textarea aria-label="想看什么" maxLength={500} value={question} onChange={event => setQuestion(event.target.value)} /></Field>
          <div className="actions"><Button disabled={busy || !question.trim() || assist?.state === 'queued' || assist?.state === 'running'} onClick={() => void ask()}>翻译成探索选择</Button></div>
          {assist && <Alert tone={assist.state === 'failed' ? 'amber' : assist.state === 'completed' ? 'green' : 'blue'} title={'“' + assist.question + '”'}>{assistText(assist)}{assist.state === 'completed' && assist.selection && <div><Button variant="secondary" onClick={() => setForm(formFromSelection(assist.selection ?? {}))}>重新填入表单</Button></div>}</Alert>}
        </Card>
        <Card title="探索条件">
          <div className="stack">
            {baseOptions(content).length > 1 && <Field label="基准数据集（统计的是它的行）"><Select aria-label="基准数据集" value={form.dataset} onChange={event => setForm({ ...emptyForm(event.target.value), kind: form.kind })}>{baseOptions(content).map(d => <option key={d.alias} value={d.alias}>{d.alias}</option>)}</Select></Field>}
            <Tabs tabs={TABS} value={form.kind} onChange={id => patch({ kind: id as ExploreKind })} />
            {builder[form.kind]}
            {filtersEditor}
            {problem && <p className="muted">{problem}</p>}
            <div className="actions"><Button busy={busy} disabled={busy || !!problem} onClick={() => void run(1)}>执行探索</Button></div>
          </div>
          {error && <Alert tone="red">{error}</Alert>}
          {notice && <Alert tone="green">{notice}</Alert>}
        </Card>
        {result && <Card title="结果" actions={<div className="actions">
          {chartable(result) && <Select aria-label="展示方式" value={view} onChange={event => setView(event.target.value as typeof view)}><option value="table">表格</option><option value="bar">柱状图</option><option value="line">折线图</option><option value="pie">饼图</option></Select>}
          {result.kind === 'aggregate' && <Button variant="secondary" disabled={busy} onClick={() => void settle()}>沉淀为指标</Button>}
        </div>}>
          <p className="muted">{captionText(result, model.name, versionText)}</p>
          {result.kind === 'aggregate' && <p className="muted">沉淀为指标需要模型编辑权限，只会加入草稿；{metricNote(form) || '区间过滤沉淀时会被去掉。'}</p>}
          {result.caption.live && <Badge tone="blue">实时取数</Badge>}
          {view === 'table' || !chartable(result) ? <Table caption="探索结果" rows={result.rows.map((cells, index) => ({ cells, index }))} rowKey={row => String(row.index)} columns={result.columns.map((column, position) => ({ key: column.key, title: column.label, render: (row: { cells: unknown[] }) => cellText(row.cells[position], column) }))} /> : <ExploreChart result={result} type={view} />}
          {result.kind === 'detail' && <div className="actions spaced"><Button variant="secondary" disabled={busy || result.page <= 1} onClick={() => void run(result.page - 1)}>上一页</Button><span>{pageLabel(result)}</span><Button variant="secondary" disabled={busy || !canNextPage(result)} onClick={() => void run(result.page + 1)}>下一页</Button></div>}
        </Card>}
      </>}
    </>}
  </>;
}
