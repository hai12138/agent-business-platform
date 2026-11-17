import type { BusinessVersion } from '../data/business-modeling-contract';
import { formatDateTime } from '../ui/datetime';
import { useEffect, useRef, useState } from 'react';
import { AgentAssemblyClient, type AgentDraft } from '../data/agent-assembly';
import { AgentRuntimeTestClient } from '../data/agent-runtime-test';
import {
  AGENT_TEST_STATE_TEXT, capabilityResults, loadAgentTestFacts, newestVersion, type AgentTestSummary, type CapabilityResultRow,
} from '../data/business-testing';
import { BusinessTestPublicationClient } from '../data/business-test-publication';
import { existingAgentsWithBusiness } from '../data/generate-agent';
import { platform } from '../data/service';
import { Alert, Button, Card, ErrorState, Field, PageHeader, Select, Skeleton, Status, Table } from '../ui/components';
import { Link } from '../ui/router';
import { GenerateAgentFromBusiness } from './GenerateAgentFromBusiness';
import { PreReleaseChecklist } from './PreReleaseChecklist';
import { RealAgentRuntimeTest } from './RealAgentRuntimeTest';
import { RoutingEvaluationPanel } from './RoutingEvaluationPanel';
import { UnfinishedTestInstances } from './TerminateTestInstances';

const formatTime = formatDateTime;

interface Loaded { businessVersion?: BusinessVersion; name: string; versionId?: string; revision?: number; caps: CapabilityResultRow[]; agents: AgentTestSummary[]; drafts: AgentDraft[] }

export function BusinessTestingDetail({ businessId }: { businessId: string }) {
  const [state, setState] = useState<Loaded>();
  const [error, setError] = useState('');
  const [selected, setSelected] = useState('');
  const [reload, setReload] = useState(0);
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);

  useEffect(() => {
    (async () => {
      try {
        const [record, versions] = await Promise.all([platform.http.businesses.get(businessId), platform.http.businesses.versions(businessId)]);
        const version = newestVersion(versions);
        const items = version ? await new BusinessTestPublicationClient(platform.http).list(version) : [];
        const facts = await loadAgentTestFacts(new AgentAssemblyClient(platform.http), new AgentRuntimeTestClient(platform.http));
        const ids = new Set(items.filter(item => item.publication.enabled).map(item => item.publication.id));
        const related = existingAgentsWithBusiness(facts.agents, facts.agentVersions, ids);
        if (!mounted.current) return;
        setState({
          businessVersion: version, name: record.name, versionId: version?.id, revision: version?.revision, caps: version ? capabilityResults(version, items) : [],
          agents: related.map(agent => facts.agentTests[agent.id]), drafts: facts.agents,
        });
        setError('');
      } catch (reason) { if (mounted.current) setError(reason instanceof Error ? reason.message : '业务测试读取失败'); }
    })();
  }, [businessId, reload]);

  if (error) return <ErrorState message={error} onRetry={() => setReload(value => value + 1)} />;
  if (!state) return <Skeleton />;
  const chosen = state.agents.find(agent => agent.agentId === selected) ?? [...state.agents].filter(agent => agent.latestVersion).sort((a, b) => (b.latestVersion?.revision ?? 0) - (a.latestVersion?.revision ?? 0))[0];
  return <><PageHeader title={state.name + ' · 业务测试'} description={state.versionId ? '最新冻结版本：修订 ' + state.revision : '这个业务还没有冻结版本'} actions={<Link href={'/businesses/' + businessId + '/capabilities'}>前往能力页重新运行发布测试</Link>} />
    <div className="stack">
      <Card title="能力测试结果">
        {!state.caps.length ? <Alert tone="amber">尚无已冻结版本的能力，请先在业务向导完成并生成测试版本。</Alert> : <Table caption="能力测试结果" rows={state.caps} rowKey={row => row.capabilityId} columns={[
          { key: 'name', title: '能力', render: row => row.name },
          { key: 'kind', title: '类型', render: row => row.kind === 'Query' ? '查询' : '操作' },
          { key: 'state', title: '发布状态', render: row => <Status value={row.published ? (row.enabled ? '已发布' : '已停用') : '未发布'} /> },
          { key: 'result', title: '最近测试', render: row => row.published ? '已通过 · ' + formatTime(row.publishedAt) : '尚无通过的测试' },
          { key: 'flow', title: '测试流程', render: row => row.testId ? '测试 ' + row.testId.slice(0, 8) : '—' },
        ]} />}
        <p className="muted">仅显示通过测试并发布的结果；失败的测试不会保留为发布记录。</p>
      </Card>

      <Card title="关联智能体">
        {state.agents.length ? <Table caption="关联智能体" rows={state.agents} rowKey={row => row.agentId} columns={[
          { key: 'name', title: '智能体', render: row => row.name },
          { key: 'version', title: '最新版本', render: row => row.latestVersion ? '修订 ' + row.latestVersion.revision : '尚未冻结' },
          { key: 'entry', title: '测试入口', render: row => row.configured ? '已配置' : '未配置' },
          { key: 'result', title: '对话测试', render: row => AGENT_TEST_STATE_TEXT[row.state] },
          { key: 'avail', title: '测试环境', render: row => row.availabilityEnabled ? '已启用' : '未启用' },
          { key: 'action', title: '操作', render: row => <span className="actions"><Button variant="secondary" disabled={!row.latestVersion} onClick={() => setSelected(row.agentId)}>对话测试</Button><Link href={'/agents/' + row.agentId}>查看智能体</Link></span> },
        ]} /> : <Alert tone="blue">还没有包含这个业务能力的智能体。</Alert>}
      </Card>
      {!state.agents.length && <GenerateAgentFromBusiness businessId={businessId} />}

      {chosen?.latestVersion && <PreReleaseChecklist key={chosen.latestVersion.id} version={chosen.latestVersion} rows={state.caps} onOpenAutomaticTest={() => document.getElementById('auto-test-card')?.scrollIntoView?.({ behavior: 'smooth', block: 'start' })} />}

      <Card title="对话测试">
        {chosen?.latestVersion ? <>
          <Field label="智能体版本"><Select aria-label="对话测试的智能体" value={chosen.agentId} onChange={event => setSelected(event.target.value)}>{state.agents.filter(agent => agent.latestVersion).map(agent => <option key={agent.agentId} value={agent.agentId}>{agent.name} · 修订 {agent.latestVersion!.revision}</option>)}</Select></Field>
          <RealAgentRuntimeTest key={chosen.agentId + ':' + chosen.latestVersion.id} agentId={chosen.agentId} version={chosen.latestVersion.id} embedded />
        </> : <Alert tone="blue">先生成并冻结智能体，再在这里做对话测试。</Alert>}
      </Card>

      <Card title="未结束的测试流程"><UnfinishedTestInstances businessId={businessId} /></Card>

      <div id="auto-test-card"><Card title="自动测试">
        {chosen?.latestVersion ? <RoutingEvaluationPanel key={chosen.latestVersion.id} businessName={state.name} version={chosen.latestVersion} rows={state.caps} businessVersion={state.businessVersion} /> : <Alert tone="blue">先生成并冻结智能体，再运行自动测试。</Alert>}
      </Card></div></div></>;
}
