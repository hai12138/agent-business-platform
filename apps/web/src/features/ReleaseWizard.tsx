import { useCallback, useEffect, useRef, useState } from 'react';
import { access } from '../data/access';
import { ADDRESS_NOTE, agentAddress } from '../data/agent-deep-link';
import { ReleaseCenterClient, ReleaseJournal, checkLabels, releaseErrorMessage, type Candidate, type Channel, type Check, type Deployment, type TestVersion } from '../data/release-center';
import { actionLabel, deriveWizard, kindText, type WizardAction } from '../data/release-wizard';
import { platform } from '../data/service';
import { Alert, Badge, Button, Card, Checkbox, Skeleton } from '../ui/components';
import { recoverReleaseCommand, runReleaseCommand } from './release-commands';
import { WechatEnrollmentCard } from './WechatEnrollmentCard';

const STATE_BADGE = { done: { text: '已完成', tone: 'green' }, next: { text: '待执行', tone: 'amber' }, waiting: { text: '等待前一步', tone: 'muted' }, unavailable: { text: '暂不可用', tone: 'muted' } } as const;

interface Records { tests: TestVersion[]; candidates: Candidate[]; deployments: Deployment[]; channels: Channel[] }

export function CopyOpen({ url }: { url: string }) {
  const [copied, setCopied] = useState(false);
  return <span className="actions"><code className="release-address">{url}</code>
    <Button variant="secondary" onClick={() => { void navigator.clipboard?.writeText(url).then(() => setCopied(true)).catch(() => setCopied(false)); }}>{copied ? '已复制' : '复制'}</Button>
    <a className="button button-secondary" href={url} target="_blank" rel="noreferrer">打开</a></span>;
}

export function ReleaseWizard({ configurationId, onChanged }: { configurationId: string; onChanged?: () => void }) {
  const [client] = useState(() => new ReleaseCenterClient(platform.http));
  const [journal] = useState(() => new ReleaseJournal(localStorage));
  const [actor, setActor] = useState('');
  const [records, setRecords] = useState<Records>();
  const [preflight, setPreflight] = useState<{ id: string; checks: Check[] }>();
  const [confirmed, setConfirmed] = useState(false), [busy, setBusy] = useState(''), [error, setError] = useState(''), [pendingNote, setPendingNote] = useState(false);
  const live = useRef(true), running = useRef(false), preflightRef = useRef<string | undefined>(undefined);
  useEffect(() => { live.current = true; return () => { live.current = false; }; }, []);

  const load = useCallback(async () => {
    const [tests, candidates, deployments, channels] = await Promise.all([client.tests(0), client.candidates('TEST', 0), client.deployments('TEST', 0), client.channels('TEST', 0)]);
    if (live.current) setRecords({ tests: tests.items, candidates: candidates.items, deployments: deployments.items, channels: channels.items });
  }, [client]);
  useEffect(() => {
    void access.session().then(session => { if (!live.current) return; setActor(session.subject_id); try { setPendingNote(!!journal.read(session.subject_id)); } catch { setPendingNote(true); } })
      .then(load).catch(reason => { if (live.current) setError(releaseErrorMessage(reason)); });
  }, [journal, load]);

  const test = records?.tests.find(item => item.configuration.id === configurationId);
  const agentId = test?.version.agent_id ?? '';
  const state = records && test ? deriveWizard({ agentId, agentName: test.version.configuration.name, test, candidates: records.candidates, deployments: records.deployments, channels: records.channels, preflightId: preflight?.id }) : undefined;

  async function perform(action: WizardAction): Promise<boolean> {
    if (!actor) return false;
    const reason = '发布向导：' + actionLabel(action);
    let receipt;
    switch (action.kind) {
      case 'capture': receipt = await runReleaseCommand(client, journal, actor, 'capture', null, action.fields, reason); break;
      case 'preflight': {
        receipt = await runReleaseCommand(client, journal, actor, 'preflight', action.candidateId, {}, reason);
        const report = await client.preflight(receipt.result_id);
        preflightRef.current = report.id;
        if (live.current) setPreflight({ id: report.id, checks: report.checks });
        if (report.checks.some(check => !check.passed)) throw new Error('预检未通过，请处理下面未通过的检查项后重试。');
        break;
      }
      case 'promote': receipt = await runReleaseCommand(client, journal, actor, 'promote', action.candidateId, { preflight_id: preflightRef.current }, reason); break;
      case 'channel_create': receipt = await runReleaseCommand(client, journal, actor, 'channel_create', null, { agent_id: agentId, environment: 'TEST', configuration: action.config }, reason); break;
      case 'channel_update': receipt = await runReleaseCommand(client, journal, actor, 'channel_update', action.channelId, { expected_revision: action.revision, configuration: action.config, enabled: action.enabled }, reason); break;
      case 'channel_verify': receipt = await runReleaseCommand(client, journal, actor, 'channel_verify', action.channelId, { expected_revision: action.revision }, reason); break;
      case 'channel_bind': receipt = await runReleaseCommand(client, journal, actor, 'channel_bind', action.channelId, { expected_revision: action.revision, deployment_id: action.deployment.id, expected_deployment_revision: action.deployment.revision }, reason); break;
    }
    return !!receipt;
  }

  async function step(all: boolean) {
    if (running.current || !state) return;
    running.current = true; setBusy(all ? 'all' : 'one'); setError('');
    try {
      let next = state.next;
      for (let guard = 0; next && guard < 12; guard++) {
        await perform(next);
        await load();
        if (!all || !live.current) break;
        const [tests, candidates, deployments, channels] = await Promise.all([client.tests(0), client.candidates('TEST', 0), client.deployments('TEST', 0), client.channels('TEST', 0)]);
        const fresh = tests.items.find(item => item.configuration.id === configurationId);
        if (!fresh) break;
        next = deriveWizard({ agentId, agentName: fresh.version.configuration.name, test: fresh, candidates: candidates.items, deployments: deployments.items, channels: channels.items, preflightId: preflightRef.current }).next;
      }
    } catch (reason) { if (live.current) setError(releaseErrorMessage(reason)); }
    finally { running.current = false; if (live.current) { setBusy(''); onChanged?.(); } }
  }

  async function recover() {
    setBusy('one'); setError('');
    try { await recoverReleaseCommand(client, journal, actor); setPendingNote(false); await load(); }
    catch (reason) { setError(releaseErrorMessage(reason)); }
    finally { if (live.current) setBusy(''); }
  }

  if (error && !records) return <Card title="发布向导"><Alert tone="red">{error}</Alert></Card>;
  if (!records) return <Card title="发布向导"><Skeleton /></Card>;
  if (!test || !state) return <Card title="发布向导"><Alert tone="amber">没有找到这个测试配置，或它的测试环境尚未配置。请回到业务测试页完成发布前检查。</Alert></Card>;
  const origin = window.location.origin;
  return <Card title={'发布向导 · ' + test.version.configuration.name}>
    {pendingNote && <Alert tone="amber">有一个未核实的发布请求。<Button variant="secondary" disabled={!!busy} onClick={() => void recover()}>核实原请求</Button></Alert>}
    <ol className="release-wizard-steps">{state.steps.map(item => <li key={item.id} className="release-wizard-step"><span className="release-wizard-label">{item.label}</span><Badge tone={STATE_BADGE[item.state].tone}>{STATE_BADGE[item.state].text}</Badge><span className="release-wizard-detail">{item.detail}</span></li>)}</ol>
    {preflight && <div className="stack"><h4>预检结果</h4><ul>{preflight.checks.map(check => <li key={check.code}>{check.passed ? '✓' : '✗'} {checkLabels[check.code] ?? check.code}{check.passed ? '' : '：未通过'}</li>)}</ul></div>}
    {state.next && <><Checkbox checked={confirmed} label={"我确认把这个智能体发布到测试环境，并为" + state.kinds.map(kind => kindText[kind]).join("、") + "创建渠道入口"} onChange={event => setConfirmed(event.target.checked)} />
      <div className="actions spaced"><Button disabled={!confirmed || !!busy || pendingNote} busy={busy === 'one'} onClick={() => void step(false)}>{actionLabel(state.next)}</Button>
        <Button variant="secondary" disabled={!confirmed || !!busy || pendingNote} busy={busy === 'all'} onClick={() => void step(true)}>一键完成全部步骤</Button></div></>}
    {error && <Alert tone="red">{error}</Alert>}
    {state.steps.find(item => item.id === 'address')?.state === 'done' && <div className="stack"><h4>访问地址</h4>
      {state.kinds.map(kind => kind === 'wechat' ? <div key={kind}><strong>{kindText[kind]}</strong> 员工在「绑定微信」或通过下方开通码绑定后，在微信里使用</div> : <div key={kind}><strong>{kindText[kind]}</strong> <CopyOpen url={agentAddress(origin, agentId, kind)} /></div>)}
      <p className="muted">{ADDRESS_NOTE}。H5 二维码需要获准的二维码依赖，当前只提供链接。</p></div>}
    <p className="muted">晋升到正式环境将在后续步骤开放。</p>
    <WechatEnrollmentCard agentId={agentId} />
  </Card>;
}
