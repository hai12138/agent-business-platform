import { useState } from 'react';
import { agentReleaseRows, deploymentStateText } from '../data/release-agents';
import { ReleaseCenterClient, ReleaseJournal, releaseErrorMessage, type Candidate, type Channel, type Deployment, type TestVersion } from '../data/release-center';
import { Alert, Badge, Button, Card, Empty, Table } from '../ui/components';
import { CopyOpen } from './ReleaseWizard';
import { runReleaseCommand } from './release-commands';

type Lifecycle = 'pause' | 'resume' | 'disable';
const lifecycleText: Record<Lifecycle, string> = { pause: '暂停', resume: '恢复', disable: '停用' };
const kindText = { web: '网页', h5: 'H5', wechat: '微信', wecom: '企业微信', feishu: '飞书', api: 'API' } as const;

export function AgentReleaseOverview({ client, journal, actor, deployments, channels, candidates, tests, truncated = false, disabled, onChanged }: {
  client: ReleaseCenterClient; journal: ReleaseJournal; actor: string; deployments: readonly Deployment[]; channels: readonly Channel[]; candidates: readonly Candidate[]; tests: readonly TestVersion[]; truncated?: boolean; disabled: boolean; onChanged: () => void;
}) {
  const [ask, setAsk] = useState<{ deployment: Deployment; action: Lifecycle; name: string }>();
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [notice, setNotice] = useState('');
  const rows = agentReleaseRows(window.location.origin, deployments, channels, candidates, tests);
  async function apply() {
    if (!ask || busy) return;
    setBusy(true); setError(''); setNotice('');
    try {
      await runReleaseCommand(client, journal, actor, ask.action, ask.deployment.id, { expected_revision: ask.deployment.revision }, '发布概览：' + lifecycleText[ask.action]);
      setNotice(ask.name + '：已' + lifecycleText[ask.action]); setAsk(undefined); onChanged();
    } catch (reason) { setError(releaseErrorMessage(reason)); }
    finally { setBusy(false); }
  }
  return <Card title="智能体发布概览">
    {truncated && <Alert tone="amber">列表过长，仅显示部分</Alert>}{!rows.length && truncated ? null : !rows.length ? <Empty title="还没有已发布的智能体" description="在业务测试页完成发布前检查后，点“去发布”。" /> : <Table caption="智能体发布概览" rows={rows} rowKey={row => row.agentId} columns={[
      { key: 'name', title: '智能体', render: row => row.name },
      { key: 'deployment', title: '测试环境部署', render: row => row.deployment ? <span>{row.versionText} <Badge tone={row.deployment.state === 'active' ? 'green' : row.deployment.state === 'paused' ? 'amber' : 'muted'}>{deploymentStateText[row.deployment.state]}</Badge></span> : '未发布' },
      { key: 'channels', title: '渠道', render: row => row.channels.length ? row.channels.map(channel => <div key={channel.id}>{kindText[channel.configuration.settings.kind]} · {channel.enabled ? '已启用' : '未启用'} · {channel.deployment_id ? '已绑定' : '未绑定'}</div>) : '无渠道' },
      { key: 'address', title: '访问地址', render: row => row.addresses.length ? row.addresses.map(item => <div key={item.kind}><strong>{kindText[item.kind]}</strong> <CopyOpen url={item.url} /></div>) : '—' },
      { key: 'action', title: '操作', render: row => row.deployment && row.deployment.state !== 'disabled' ? <span className="actions">
        {row.deployment.state === 'active' ? <Button variant="secondary" disabled={disabled} onClick={() => setAsk({ deployment: row.deployment!, action: 'pause', name: row.name })}>暂停</Button> : <Button variant="secondary" disabled={disabled} onClick={() => setAsk({ deployment: row.deployment!, action: 'resume', name: row.name })}>恢复</Button>}
        <Button variant="danger" disabled={disabled} onClick={() => setAsk({ deployment: row.deployment!, action: 'disable', name: row.name })}>停用</Button></span> : '—' },
    ]} />}
    {ask && <Alert tone="amber" title={'确认' + lifecycleText[ask.action] + '：' + ask.name}><p>{ask.action === 'disable' ? '停用后记录保留，可再恢复。' : '随时可以改回。'}</p>
      <div className="actions"><Button busy={busy} onClick={() => void apply()}>确认{lifecycleText[ask.action]}</Button><Button variant="secondary" disabled={busy} onClick={() => setAsk(undefined)}>取消</Button></div></Alert>}
    {notice && <Alert tone="green">{notice}</Alert>}{error && <Alert tone="red">{error}</Alert>}
  </Card>;
}
