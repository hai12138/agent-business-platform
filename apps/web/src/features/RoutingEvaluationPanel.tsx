import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { FrozenAgentVersion } from '../data/agent-assembly';
import { AgentRuntimeTestClient, type AgentTestConfiguration } from '../data/agent-runtime-test';
import type { CapabilityResultRow } from '../data/business-testing';
import {
  MAX_EVALUATION_CASES, RoutingEvaluationClient, evaluationErrorText, evaluationRequestError, passRate, seedCapabilities, seedCases,
  type EvaluationCase, type EvaluationListItem, type EvaluationOutcome, type EvaluationReadback,
} from '../data/routing-evaluation';
import { platform } from '../data/service';
import { Alert, Button, Checkbox, Input, Select, Skeleton, Status, Table } from '../ui/components';
import { Link } from '../ui/router';

const POLL_MS = 2000;
const NONE = '';
const OUTCOME_TEXT: Record<EvaluationOutcome, string> = {
  single_match: '选中了能力', ambiguous: '识别为多个能力', no_match: '没有匹配任何能力', clarification_required: '要求补充信息',
};
const formatTime = (value: string) => { const date = new Date(value); return Number.isNaN(date.getTime()) ? value : date.toLocaleString(); };

export function RoutingEvaluationPanel({ businessName, version, rows }: { businessName: string; version: FrozenAgentVersion; rows: readonly CapabilityResultRow[] }) {
  const tests = useMemo(() => new AgentRuntimeTestClient(platform.http), []);
  const client = useMemo(() => new RoutingEvaluationClient(platform.http), []);
  const capabilities = useMemo(() => seedCapabilities(version, rows), [version, rows]);
  const names = useMemo(() => new Map(capabilities.map(item => [item.publicationId, item.name])), [capabilities]);
  const [configuration, setConfiguration] = useState<AgentTestConfiguration | null | undefined>();
  const [cases, setCases] = useState<EvaluationCase[]>(() => seedCases(businessName, capabilities));
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [active, setActive] = useState<EvaluationReadback>();
  const [previous, setPrevious] = useState<EvaluationListItem[]>([]);
  const mounted = useRef(true);
  const polling = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; clearTimeout(polling.current); }; }, []);

  const refreshList = useCallback(async (value: AgentTestConfiguration) => {
    const items = await client.list(value).catch(() => []);
    if (mounted.current) setPrevious(items);
  }, [client]);

  useEffect(() => {
    setConfiguration(undefined);
    tests.configuration(version).then(async value => {
      if (!mounted.current) return;
      setConfiguration(value);
      if (value) await refreshList(value);
    }).catch(reason => { if (mounted.current) { setConfiguration(null); setError(reason instanceof Error ? reason.message : '测试入口读取失败'); } });
  }, [tests, version, refreshList]);

  const follow = useCallback((id: string, value: AgentTestConfiguration) => {
    clearTimeout(polling.current);
    const tick = async () => {
      try {
        const readback = await client.read(id);
        if (!mounted.current) return;
        setActive(readback);
        if (readback.state === 'completed') { setBusy(false); await refreshList(value); return; }
      } catch (reason) {
        if (!mounted.current) return;
        setError(reason instanceof Error ? reason.message : '读取测试进度失败');
      }
      polling.current = setTimeout(() => void tick(), POLL_MS);
    };
    void tick();
  }, [client, refreshList]);

  if (configuration === undefined) return <Skeleton />;
  if (!configuration) return <Alert tone="blue">这个智能体版本还没有配置测试入口。请先在 <Link href={'/agents/' + version.agent_id}>智能体页</Link> 配置测试入口，再回来运行自动测试。{error && ' ' + error}</Alert>;

  const trimmed = cases.map(item => item.utterance.trim());
  const valid = cases.length > 0 && cases.length <= MAX_EVALUATION_CASES && trimmed.every(text => text && text.length <= 2000) &&
    new Set(trimmed).size === trimmed.length && cases.some(item => item.expectedPublicationId !== null);
  const update = (index: number, patch: Partial<EvaluationCase>) => setCases(list => list.map((item, position) => position === index ? { ...item, ...patch } : item));
  const submit = async () => {
    setBusy(true); setError(''); setActive(undefined);
    try {
      const run = await client.request(configuration, configuration.channels[0], cases, 'routing-eval:' + crypto.randomUUID());
      follow(run.id, configuration);
    } catch (reason) { if (mounted.current) { setError(evaluationRequestError(reason)); setBusy(false); } }
  };
  const open = async (id: string) => {
    setError('');
    try { const readback = await client.read(id); if (mounted.current) { setActive(readback); if (readback.state !== 'completed') follow(id, configuration); } }
    catch (reason) { if (mounted.current) setError(reason instanceof Error ? reason.message : '读取测试失败'); }
  };
  const label = (id: string | null) => id === null ? '不应匹配任何能力' : (names.get(id) ?? '未知能力');
  const failures = active ? active.results.filter(item => item.verdict !== 'passed') : [];

  return <div className="stack">
    <Alert tone="amber">每条用例会调用一次模型做意图识别（产生费用），只判断是否选中预期能力，不会执行任何查询或操作。</Alert>
    <Table caption="自动测试用例" rows={cases.map((item, index) => ({ ...item, index }))} rowKey={row => String(row.index)} columns={[
      { key: 'utterance', title: '用户话术', render: row => <Input aria-label={'话术 ' + (row.index + 1)} value={row.utterance} maxLength={2000} onChange={event => update(row.index, { utterance: event.target.value })} /> },
      { key: 'expected', title: '预期能力', render: row => <Select aria-label={'预期能力 ' + (row.index + 1)} value={row.expectedPublicationId ?? NONE} onChange={event => update(row.index, { expectedPublicationId: event.target.value || null })}>
        {capabilities.map(item => <option key={item.publicationId} value={item.publicationId}>{item.name}</option>)}<option value={NONE}>不应匹配任何能力</option></Select> },
      { key: 'remove', title: '操作', render: row => <Button variant="secondary" onClick={() => setCases(list => list.filter((_, position) => position !== row.index))}>删除</Button> },
    ]} />
    <div className="actions">
      <Button variant="secondary" disabled={cases.length >= MAX_EVALUATION_CASES} onClick={() => setCases(list => [...list, { utterance: '', expectedPublicationId: capabilities[0]?.publicationId ?? null }])}>添加用例</Button>
      <Button variant="secondary" onClick={() => setCases(seedCases(businessName, capabilities))}>恢复模板用例</Button>
    </div>
    {!valid && <p className="muted">用例需非空且不重复（最多 {MAX_EVALUATION_CASES} 条），并且至少一条应匹配某个能力。</p>}
    <p>将进行 {cases.length} 次模型调用（产生费用）</p>
    <Checkbox label={'我确认运行 ' + cases.length + ' 次模型调用并接受产生的费用'} checked={confirmed} onChange={event => setConfirmed(event.target.checked)} />
    <Button disabled={!confirmed || !valid || busy} onClick={() => void submit()}>{busy ? '测试进行中…' : '开始自动测试'}</Button>
    {error && <Alert tone="red">{error}</Alert>}
    {active && <>
      <h4>{active.state === 'completed' ? '测试结果' : '测试进行中：已完成 ' + (active.summary.total - active.summary.pending) + ' / ' + active.summary.total}</h4>
      <p>总体通过率 {passRate(active.summary)}%（通过 {active.summary.passed}，未通过 {active.summary.failed}，出错 {active.summary.error}，等待 {active.summary.pending}）</p>
      <Table caption="按能力通过率" rows={[...active.summary.byCapability.map(item => ({ key: item.publicationId, name: label(item.publicationId), total: item.total, passed: item.passed })), ...(active.summary.negatives.total ? [{ key: 'negatives', name: '反例（不应匹配）', total: active.summary.negatives.total, passed: active.summary.negatives.passed }] : [])]} rowKey={row => row.key} columns={[
        { key: 'name', title: '能力', render: row => row.name },
        { key: 'passed', title: '通过', render: row => row.passed + ' / ' + row.total },
      ]} />
      {failures.length > 0 && <Table caption="未通过与出错的用例" rows={failures} rowKey={row => String(row.caseIndex)} columns={[
        { key: 'utterance', title: '用户话术', render: row => active.run.cases[row.caseIndex].utterance },
        { key: 'expected', title: '预期', render: row => label(active.run.cases[row.caseIndex].expectedPublicationId) },
        { key: 'actual', title: '实际', render: row => row.verdict === 'error' ? evaluationErrorText(row.errorCode) : (row.outcome ? OUTCOME_TEXT[row.outcome] : '—') + (row.selectedPublicationIds.length ? '：' + row.selectedPublicationIds.map(label).join('、') : '') },
        { key: 'verdict', title: '判定', render: row => <Status value={row.verdict === 'error' ? '出错' : '未通过'} /> },
      ]} />}
    </>}
    {previous.length > 0 && <Table caption="历史自动测试" rows={previous} rowKey={row => row.run.id} columns={[
      { key: 'time', title: '时间', render: row => formatTime(row.run.createdAt) },
      { key: 'rate', title: '通过率', render: row => row.state === 'completed' ? passRate(row.summary) + '%' : '进行中' },
      { key: 'count', title: '用例数', render: row => row.summary.total },
      { key: 'open', title: '操作', render: row => <Button variant="secondary" onClick={() => void open(row.run.id)}>查看</Button> },
    ]} />}
  </div>;
}
