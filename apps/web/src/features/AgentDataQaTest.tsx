import { useCallback, useEffect, useState } from 'react';
import { caseOutcomeLabel, deployWithDataQa, evidenceSummary, evidenceUsable, loadAvailabilityRevision, loadDataQaTests, runDataQaTest, type DataQaTestEvidence } from '../data/agent-dataqa-test';
import { testChannels, type AgentTestConfiguration } from '../data/agent-runtime-test';
import { agentTestSignal } from '../data/agent-test-signal';
import { AgentTestChat } from './AgentTestChat';
import { Alert, Badge, Button, Card, Table } from '../ui/components';

const message = (error: unknown) => (error instanceof Error ? error.message : '操作失败');

/** 问数测试: the tester runs every assembled model's published examples; passing evidence supports 启用测试入口. */
export function AgentDataQaTest({ configuration, resultId, onDeployed }: { configuration: AgentTestConfiguration; resultId?: string; onDeployed?: () => void }) {
  const models = configuration.version.configuration.data_qa_models ?? [];
  const [evidence, setEvidence] = useState<DataQaTestEvidence>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(''), [notice, setNotice] = useState('');
  const refresh = useCallback(() => { void loadDataQaTests(configuration.id).then(rows => setEvidence(rows[0])).catch(reason => setError(message(reason))); }, [configuration.id]);
  useEffect(() => { if (models.length) refresh(); }, [models.length, refresh]);
  useEffect(() => agentTestSignal.subscribe(configuration.version.id, refresh), [configuration.version.id, refresh]);
  if (!models.length) return null;
  const hasCapabilities = configuration.version.capabilities.length > 0;
  const usable = evidenceUsable(evidence, configuration.revision, configuration.version.id, models);
  const run = async () => {
    setBusy(true); setError(''); setNotice('');
    try { setEvidence(await runDataQaTest(configuration.id, configuration.revision, testChannels(configuration.channels)[0] ?? 'web')); agentTestSignal.notify(configuration.version.id); } catch (reason) { setError(message(reason)); } finally { setBusy(false); }
  };
  const deploy = async () => {
    if (!evidence) return;
    setBusy(true); setError(''); setNotice('');
    try { await deployWithDataQa(configuration.id, configuration.revision, await loadAvailabilityRevision(configuration.id), evidence.id, hasCapabilities ? resultId : undefined); setNotice('已启用测试入口；下方的对话测试已可使用。上方“测试入口可用性”请点“重新读取可用性”刷新。'); onDeployed?.(); agentTestSignal.notify(configuration.version.id); }
    catch (reason) { setError(message(reason)); } finally { setBusy(false); }
  };
  return <Card title="问数测试" actions={<Button busy={busy} onClick={() => void run()}>运行问数测试</Button>}>
    <p className="muted">以当前测试人的身份，按各问数模型当前已发布版本的示例（每个模型最多 5 个）执行查询：使用权限、租户和行级规则都会生效，不调用模型。</p>
    {evidence ? <>
      <Alert tone={evidence.state === 'passed' ? 'green' : 'amber'} title={evidenceSummary(evidence)}>{usable ? '证据与当前配置一致，可以启用测试入口。' : '证据与当前配置不一致或未通过，不能启用测试入口。'}</Alert>
      <Table caption="问数测试用例" rows={evidence.cases.map((c, index) => ({ ...c, index }))} rowKey={row => String(row.index)} columns={[
        { key: 'model', title: '问数模型', render: row => row.model_name }, { key: 'q', title: '问题', render: row => row.question || '—' },
        { key: 'r', title: '结果', render: row => <Badge tone={row.outcome === 'passed' ? 'green' : 'red'}>{caseOutcomeLabel(row)}</Badge> },
      ]} />
      <div className="actions spaced"><Button disabled={busy || !usable || (hasCapabilities && !resultId)} onClick={() => void deploy()}>确认启用测试入口（问数）</Button></div>
      {hasCapabilities && !resultId && <p className="muted">该智能体同时有业务能力：请先完成业务能力的智能体测试，再启用。</p>}
    </> : <p className="muted">尚未运行问数测试。</p>}
    {notice && <Alert tone="green">{notice}</Alert>}{error && <Alert tone="red">{error}</Alert>}
  </Card>;
}

/** 问数测试 card and the test chat; the chat is re-mounted after a deployment so it reads the new availability. */
export function DataQaTestAndChat({ configuration, resultId, channel }: { configuration: AgentTestConfiguration; resultId?: string; channel: 'web' | 'h5' }) {
  const [nonce, setNonce] = useState(0);
  return <><AgentDataQaTest configuration={configuration} resultId={resultId} onDeployed={() => setNonce(value => value + 1)} /><AgentTestChat key={nonce} configurationId={configuration.id} channel={channel} /></>;
}
