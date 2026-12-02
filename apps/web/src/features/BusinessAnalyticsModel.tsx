import { formatDateTime } from '../ui/datetime';
import { useCallback, useEffect, useState } from 'react';
import type { BusinessField } from '../data/business-workspace';
import {
  ACCURACY_THRESHOLD, MIN_EXAMPLES, adoptProposal, basisLabels, canPublish, conflictMessage, coverageText, describeExpected,
  emptyContent, freezeModel, loadEvaluation, loadModel, loadProposal, loadVersions, metricTypeLabels, proposalFailure, publishVersion, relativeLabels,
  removeAt, roleLabels, runSummary, saveModel, setAttribute, startEvaluation, startProposal,
  type EvaluationCase, type EvaluationRun, type Example, type FieldRole, type MetricType, type ModelContent, type ModelVersion, type Proposal, type RelativeRange, type TimeBasis,
} from '../data/analytics-model';
import { Alert, Badge, Button, Card, Checkbox, Empty, Field, Input, Select, Skeleton, Table } from '../ui/components';
import { useRuntimeRead } from './RuntimeInteraction';

const STANDARD_METRICS: [string, string][] = [['instance_count', '流程数量'], ['completed_count', '完成数'], ['completion_rate', '完成率'], ['avg_duration_hours', '平均处理时长'], ['median_duration_hours', '中位处理时长'], ['node_avg_duration_hours', '节点平均处理时长'], ['node_backlog_count', '节点积压数'], ['return_count', '退回次数'], ['transfer_count', '转交次数']];
const DIMENSIONS: [string, string][] = [['time', '时间'], ['department', '发起人部门'], ['applicant', '发起人'], ['status', '状态'], ['node', '节点']];

const slug = (text: string) => text.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 24);

export function BusinessAnalyticsModel({ businessId, fields, live }: { businessId: string; fields: BusinessField[]; live: boolean }) {
  const readDraft = useCallback(() => (live ? loadModel(businessId) : Promise.reject(new Error('unavailable'))), [businessId, live]);
  const readVersions = useCallback(() => (live ? loadVersions(businessId) : Promise.reject(new Error('unavailable'))), [businessId, live]);
  const draftState = useRuntimeRead(readDraft);
  const versionsState = useRuntimeRead(readVersions);
  const [content, setContent] = useState<ModelContent>(() => draftState.data?.content ?? emptyContent());
  const [revision, setRevision] = useState(() => draftState.data?.revision ?? 0);
  const [dirty, setDirty] = useState(false);
  const [message, setMessage] = useState<{ tone: 'green' | 'red' | 'amber'; text: string }>();
  const [busy, setBusy] = useState(false);
  const [proposal, setProposal] = useState<Proposal>();
  const [run, setRun] = useState<{ detail: EvaluationRun & { cases: EvaluationCase[] } }>();
  const [runId, setRunId] = useState<string>();
  const [proposalId, setProposalId] = useState<string>();
  const draft = draftState.data;
  useEffect(() => { if (draft) { setContent(draft.content); setRevision(draft.revision); setDirty(false); } }, [draft]);

  useEffect(() => {
    if (!runId) return undefined;
    let active = true;
    const tick = async () => {
      try {
        const detail = await loadEvaluation(businessId, runId);
        if (!active) return;
        setRun({ detail });
        if (detail.state === 'queued' || detail.state === 'running') timer = setTimeout(() => void tick(), 2000);
        else versionsState.reload();
      } catch (error) { if (active) setMessage({ tone: 'red', text: conflictMessage(error) }); }
    };
    let timer: ReturnType<typeof setTimeout> | undefined;
    void tick();
    return () => { active = false; if (timer) clearTimeout(timer); };
  }, [businessId, runId]);

  useEffect(() => {
    if (!proposalId) return undefined;
    let active = true, timer: ReturnType<typeof setTimeout> | undefined;
    const tick = async () => {
      try {
        const status = await loadProposal(businessId, proposalId);
        if (!active) return;
        if (status.state === 'completed' && status.proposal) { setProposal(status.proposal); setProposalId(undefined); setMessage({ tone: 'green', text: '已生成提议，请逐项确认' }); }
        else if (status.state === 'failed') { setProposalId(undefined); setMessage({ tone: 'red', text: proposalFailure(status.error_code) }); }
        else timer = setTimeout(() => void tick(), 2000);
      } catch (error) { if (active) { setProposalId(undefined); setMessage({ tone: 'red', text: conflictMessage(error) }); } }
    };
    void tick();
    return () => { active = false; if (timer) clearTimeout(timer); };
  }, [businessId, proposalId]);

  if (!live) return <Alert>仅真实业务提供数据分析模型。</Alert>;
  if (draftState.loading && !draft) return <Skeleton />;
  if (draftState.error && !draft) return <Alert tone="amber">暂时无法读取数据分析模型</Alert>;

  const change = (next: ModelContent) => { setContent(next); setDirty(true); setMessage(undefined); };
  const act = async (work: () => Promise<void>, done: string) => {
    setBusy(true);
    try { await work(); setMessage({ tone: 'green', text: done }); } catch (error) { setMessage({ tone: 'red', text: conflictMessage(error) }); } finally { setBusy(false); }
  };
  const save = () => act(async () => { setRevision(await saveModel(businessId, revision, content)); setDirty(false); draftState.reload(); }, '草稿已保存');
  const freeze = () => act(async () => { await freezeModel(businessId, revision); versionsState.reload(); draftState.reload(); }, '已冻结为新版本');
  const propose = () => act(async () => { setProposal(undefined); setProposalId((await startProposal(businessId)).id); }, 'AI 起草已开始，完成后会显示提议');
  const evaluate = (version: ModelVersion) => act(async () => { const started = await startEvaluation(businessId, version.id); setRunId(started.id); }, '准确性测试已开始');
  const publish = (version: ModelVersion) => act(async () => { await publishVersion(businessId, version.id); versionsState.reload(); draftState.reload(); }, '已发布，智能体将使用该版本的业务指标与同义词');

  const roleOf = (fieldId: string) => content.attributes.find(item => item.field_id === fieldId);
  const metricOptions = [...STANDARD_METRICS, ...content.metrics.map(metric => [metric.id, metric.name] as [string, string])];
  const versions = versionsState.data ?? [];

  return <div className="stack">
    {message && <Alert tone={message.tone}>{message.text}</Alert>}
    <Card title="数据分析模型草稿" description="按字段 ID 引用业务字段，跨流程版本生效；修改分析模型不需要重新发布业务流程。" actions={<>
      <Button variant="secondary" disabled={busy || !!proposalId} onClick={() => void propose()}>{proposalId ? 'AI 起草中…' : 'AI 起草'}</Button>
      <Button variant="secondary" disabled={busy || !dirty} onClick={() => void save()}>保存草稿</Button>
      <Button disabled={busy || dirty || revision === 0} onClick={() => void freeze()}>冻结版本</Button></>}>
      <p className="muted">草稿修订 {revision}{dirty ? ' · 有未保存的修改' : ''}；标准指标始终可用，业务指标发布后才对智能体生效。</p>
    </Card>

    {proposal && <ProposalCard proposal={proposal} onAdopt={(kind, item) => change(adoptProposal(content, kind, item))} onClose={() => setProposal(undefined)} />}

    <Card title="字段属性">
      {fields.length ? <Table rows={fields} rowKey={field => field.id} columns={[
        { key: 'name', title: '字段', render: field => field.name },
        { key: 'role', title: '分析属性', render: field => <Select aria-label={'分析属性：' + field.name} value={roleOf(field.id)?.role ?? ''} onChange={event => change(setAttribute(content, field.id, event.target.value as FieldRole | ''))}>
          <option value="">未设置</option>{(Object.keys(roleLabels) as FieldRole[]).map(role => <option key={role} value={role}>{roleLabels[role]}</option>)}</Select> },
        { key: 'unit', title: '单位', render: field => <Input aria-label={'单位：' + field.name} value={roleOf(field.id)?.unit ?? ''} disabled={!roleOf(field.id)} onChange={event => change(setAttribute(content, field.id, roleOf(field.id)!.role, event.target.value))} /> },
      ]} /> : <Empty title="业务尚未定义字段" />}
      <Field label="默认统计时间"><Select aria-label="默认统计时间" value={content.default_time_basis} onChange={event => change({ ...content, default_time_basis: event.target.value as TimeBasis })}>
        {(Object.keys(basisLabels) as TimeBasis[]).map(basis => <option key={basis} value={basis}>{basisLabels[basis]}</option>)}</Select></Field>
    </Card>

    <MetricsCard content={content} fields={fields} onChange={change} />
    <SynonymsCard content={content} metricOptions={metricOptions} onChange={change} />
    <ExamplesCard content={content} metricOptions={metricOptions} onChange={change} />

    <Card title="冻结版本与准确性测试" description={'发布门槛：至少 ' + MIN_EXAMPLES + ' 条示例问答、每个业务指标至少 1 条、至少 1 条反例；选择正确率 ≥ ' + Math.round(ACCURACY_THRESHOLD * 100) + '%，数值一致，权限用例通过。测试固定使用平台默认模型。'}>
      {draft && draft.coverage_issues.length > 0 && <Alert tone="amber"><ul>{draft.coverage_issues.map(code => <li key={code}>{coverageText(code)}</li>)}</ul></Alert>}
      {versionsState.loading && !versionsState.data ? <Skeleton /> : versions.length ? <Table rows={versions} rowKey={version => version.id} columns={[
        { key: 'number', title: '版本', render: version => <>V{version.number} {version.published && <Badge tone="green">已发布</Badge>}</> },
        { key: 'created', title: '冻结时间', render: version => formatDateTime(version.created_at) },
        { key: 'evidence', title: '测试证据', render: version => version.latest_run ? <>{runSummary(version.latest_run)}{version.latest_run.passed && !version.evidence_valid && <Badge tone="amber">证据已失效，需重测</Badge>}</> : '尚未测试' },
        { key: 'actions', title: '操作', render: version => <>
          <Button variant="secondary" disabled={busy} onClick={() => void evaluate(version)}>准确性测试</Button>
          <Button disabled={busy || !canPublish(version)} onClick={() => void publish(version)}>发布</Button></> },
      ]} /> : <Empty title="还没有冻结版本" description="保存草稿并冻结后才能测试和发布。" />}
      {run && <EvaluationDetail detail={run.detail} examples={content.examples} />}
    </Card>
  </div>;
}

function MetricsCard({ content, fields, onChange }: { content: ModelContent; fields: BusinessField[]; onChange(next: ModelContent): void }) {
  const [name, setName] = useState(''), [type, setType] = useState<MetricType>('count'), [field, setField] = useState(''), [basis, setBasis] = useState<TimeBasis>('started');
  const [numerator, setNumerator] = useState(''), [denominator, setDenominator] = useState('');
  const identity = slug(name) || 'metric_' + (content.metrics.length + 1);
  const ratio = type === 'ratio', needsField = type !== 'count' && !ratio;
  const ready = name.trim() && (!needsField || field) && (!ratio || (numerator && denominator && numerator !== denominator));
  const add = () => {
    onChange({ ...content, metrics: [...content.metrics, { id: /^[a-z]/.test(identity) ? identity : 'm_' + identity, name: name.trim(), type, measure_field_id: needsField ? field : null, numerator: ratio ? numerator : null, denominator: ratio ? denominator : null, filters: [], time_basis: basis }] });
    setName(''); setField(''); setNumerator(''); setDenominator('');
  };
  const known = [...STANDARD_METRICS, ...content.metrics.map(metric => [metric.id, metric.name] as [string, string])];
  return <Card title="业务指标">
    {content.metrics.length ? <Table rows={content.metrics.map((metric, index) => ({ metric, index }))} rowKey={row => row.metric.id} columns={[
      { key: 'name', title: '指标', render: row => row.metric.name }, { key: 'type', title: '类型', render: row => metricTypeLabels[row.metric.type] },
      { key: 'field', title: '度量字段', render: row => fields.find(item => item.id === row.metric.measure_field_id)?.name ?? (row.metric.numerator ? row.metric.numerator + ' / ' + row.metric.denominator : '—') },
      { key: 'basis', title: '统计时间', render: row => basisLabels[row.metric.time_basis] },
      { key: 'x', title: '', render: row => <Button variant="secondary" onClick={() => onChange(removeAt(content, 'metrics', row.index))}>删除</Button> },
    ]} /> : <Empty title="还没有业务指标" />}
    <div className="form-layout">
      <Field label="指标名称"><Input aria-label="指标名称" value={name} onChange={event => setName(event.target.value)} /></Field>
      <Field label="类型"><Select aria-label="指标类型" value={type} onChange={event => setType(event.target.value as MetricType)}>{(Object.keys(metricTypeLabels) as MetricType[]).map(key => <option key={key} value={key}>{metricTypeLabels[key]}</option>)}</Select></Field>
      {needsField && <Field label="度量字段"><Select aria-label="度量字段" value={field} onChange={event => setField(event.target.value)}><option value="">请选择</option>{fields.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</Select></Field>}
      {ratio && <><Field label="分子指标"><Select aria-label="分子指标" value={numerator} onChange={event => setNumerator(event.target.value)}><option value="">请选择</option>{known.map(([id, label]) => <option key={id} value={id}>{label}</option>)}</Select></Field>
        <Field label="分母指标"><Select aria-label="分母指标" value={denominator} onChange={event => setDenominator(event.target.value)}><option value="">请选择</option>{known.map(([id, label]) => <option key={id} value={id}>{label}</option>)}</Select></Field></>}
      <Field label="统计时间"><Select aria-label="指标统计时间" value={basis} onChange={event => setBasis(event.target.value as TimeBasis)}>{(Object.keys(basisLabels) as TimeBasis[]).map(key => <option key={key} value={key}>{basisLabels[key]}</option>)}</Select></Field>
      <Button disabled={!ready} onClick={add}>添加业务指标</Button>
    </div>
  </Card>;
}

function SynonymsCard({ content, metricOptions, onChange }: { content: ModelContent; metricOptions: [string, string][]; onChange(next: ModelContent): void }) {
  const [term, setTerm] = useState(''), [target, setTarget] = useState('');
  return <Card title="同义词">
    {content.synonyms.length ? <Table rows={content.synonyms.map((synonym, index) => ({ synonym, index }))} rowKey={row => row.synonym.term + row.index} columns={[
      { key: 'term', title: '说法', render: row => row.synonym.term },
      { key: 'target', title: '对应指标', render: row => metricOptions.find(([id]) => id === row.synonym.target)?.[1] ?? row.synonym.target },
      { key: 'x', title: '', render: row => <Button variant="secondary" onClick={() => onChange(removeAt(content, 'synonyms', row.index))}>删除</Button> },
    ]} /> : <Empty title="还没有同义词" description="例如“报修量”对应“流程数量”。" />}
    <div className="form-layout">
      <Field label="说法"><Input aria-label="同义词说法" value={term} onChange={event => setTerm(event.target.value)} /></Field>
      <Field label="对应指标"><Select aria-label="同义词指标" value={target} onChange={event => setTarget(event.target.value)}><option value="">请选择</option>{metricOptions.map(([id, label]) => <option key={id} value={id}>{label}</option>)}</Select></Field>
      <Button disabled={!term.trim() || !target} onClick={() => { onChange({ ...content, synonyms: [...content.synonyms, { term: term.trim(), target_kind: 'metric', target }] }); setTerm(''); setTarget(''); }}>添加同义词</Button>
    </div>
  </Card>;
}

function ExamplesCard({ content, metricOptions, onChange }: { content: ModelContent; metricOptions: [string, string][]; onChange(next: ModelContent): void }) {
  const [question, setQuestion] = useState(''), [negative, setNegative] = useState(false), [metrics, setMetrics] = useState<string[]>([]), [groups, setGroups] = useState<string[]>([]);
  const [grain, setGrain] = useState('month'), [range, setRange] = useState<RelativeRange | ''>('');
  const toggle = (list: string[], set: (value: string[]) => void, value: string) => set(list.includes(value) ? list.filter(item => item !== value) : [...list, value]);
  const ready = question.trim().length >= 2 && (negative || metrics.length > 0);
  const add = () => {
    const example: Example = negative
      ? { id: 'q' + (content.examples.length + 1), question: question.trim(), negative: true }
      : { id: 'q' + (content.examples.length + 1), question: question.trim(), negative: false, expected: { metrics, group_by: groups, ...(groups.includes('time') ? { grain } : {}), time_basis: 'started', ...(range ? { time_range: { relative: range } } : {}), filters: [] } };
    onChange({ ...content, examples: [...content.examples, example] });
    setQuestion(''); setNegative(false); setMetrics([]); setGroups([]); setRange('');
  };
  return <Card title="示例问答" description={'已有 ' + content.examples.length + ' 条，至少需要 ' + MIN_EXAMPLES + ' 条；其中至少 1 条无法回答的反例。'}>
    {content.examples.length ? <Table rows={content.examples.map((example, index) => ({ example, index }))} rowKey={row => row.example.id} columns={[
      { key: 'q', title: '问题', render: row => row.example.question }, { key: 'e', title: '期望选择', render: row => describeExpected(row.example) },
      { key: 'x', title: '', render: row => <Button variant="secondary" onClick={() => onChange(removeAt(content, 'examples', row.index))}>删除</Button> },
    ]} /> : <Empty title="还没有示例问答" />}
    <div className="form-layout">
      <Field label="问题"><Input aria-label="示例问题" value={question} onChange={event => setQuestion(event.target.value)} /></Field>
      <Checkbox label="这是一条无法回答的反例" checked={negative} onChange={event => setNegative(event.target.checked)} />
      {!negative && <><Field label="期望指标"><div>{metricOptions.map(([id, label]) => <Checkbox key={id} label={label} checked={metrics.includes(id)} onChange={() => toggle(metrics, setMetrics, id)} />)}</div></Field>
        <Field label="期望分组"><div>{DIMENSIONS.map(([id, label]) => <Checkbox key={id} label={label} checked={groups.includes(id)} onChange={() => toggle(groups, setGroups, id)} />)}</div></Field>
        {groups.includes('time') && <Field label="粒度"><Select aria-label="期望粒度" value={grain} onChange={event => setGrain(event.target.value)}>{[['day', '按日'], ['week', '按周'], ['month', '按月'], ['quarter', '按季度'], ['year', '按年']].map(([id, label]) => <option key={id} value={id}>{label}</option>)}</Select></Field>}
        <Field label="时间范围"><Select aria-label="期望时间范围" value={range} onChange={event => setRange(event.target.value as RelativeRange | '')}><option value="">不限</option>{(Object.keys(relativeLabels) as RelativeRange[]).map(key => <option key={key} value={key}>{relativeLabels[key]}</option>)}</Select></Field></>}
      <Button disabled={!ready} onClick={add}>添加示例问答</Button>
    </div>
  </Card>;
}

const kindLabels: Record<string, string> = { attributes: '字段属性', metrics: '业务指标', synonyms: '同义词', examples: '示例问答' };

function ProposalCard({ proposal, onAdopt, onClose }: { proposal: Proposal; onAdopt(kind: 'attributes' | 'metrics' | 'synonyms' | 'examples', item: unknown): void; onClose(): void }) {
  const [done, setDone] = useState<Set<string>>(new Set());
  const rows = (['attributes', 'metrics', 'synonyms', 'examples'] as const).flatMap(kind => (proposal.items[kind] ?? []).map((item, index) => ({ kind, item: item as unknown as Record<string, unknown>, key: kind + index })));
  const label = (kind: string, item: Record<string, unknown>) => kind === 'attributes' ? '字段属性：' + String(item.field_id) + ' → ' + roleLabels[item.role as FieldRole] : kind === 'metrics' ? '业务指标：' + String(item.name) : kind === 'synonyms' ? '同义词：' + String(item.term) : '示例问答：' + String(item.question);
  return <Card title="AI 起草的提议" description={proposal.note} actions={<Button variant="secondary" onClick={onClose}>关闭</Button>}>
    {proposal.invalid.length > 0 && <Alert tone="amber" title={'有 ' + proposal.invalid.length + ' 项提议不符合要求，不能采纳'}><ul>{proposal.invalid.map(row => <li key={row.kind + row.index}>{kindLabels[row.kind] ?? row.kind} #{row.index + 1}：{row.errors.join('；')}</li>)}</ul></Alert>}
    {rows.length ? <ul>{rows.map(row => <li key={row.key}>{label(row.kind, row.item)}{' '}
      <Button variant="secondary" disabled={done.has(row.key)} onClick={() => { onAdopt(row.kind, row.item); setDone(new Set(done).add(row.key)); }}>{done.has(row.key) ? '已采纳' : '采纳'}</Button></li>)}</ul> : <Empty title="没有可采纳的提议" />}
  </Card>;
}

function EvaluationDetail({ detail, examples }: { detail: EvaluationRun & { cases: EvaluationCase[] }; examples: Example[] }) {
  const question = (id: string) => examples.find(example => example.id === id)?.question ?? id;
  return <div className="spaced">
    <Alert tone={detail.state === 'completed' ? (detail.passed ? 'green' : 'amber') : 'blue'}>{runSummary(detail)}</Alert>
    {detail.cases.length > 0 && <Table rows={detail.cases} rowKey={row => row.example_id} columns={[
      { key: 'q', title: '问题', render: row => question(row.example_id) }, { key: 'k', title: '类型', render: row => (row.negative ? '反例' : '正例') },
      { key: 's', title: '选择', render: row => (row.selection_ok ? '正确' : '错误') },
      { key: 'n', title: '数值', render: row => (row.numeric_ok === null ? '—' : row.numeric_ok ? '一致' : '不一致') },
      { key: 'd', title: '说明', render: row => row.detail || '—' },
    ]} />}
  </div>;
}
