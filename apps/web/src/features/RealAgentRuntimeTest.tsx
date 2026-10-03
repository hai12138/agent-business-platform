import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { access, accessToken } from '../data/access';
import { AgentAssemblyClient, type AgentDraft, type FrozenAgentVersion } from '../data/agent-assembly';
import { AgentRuntimeTestClient, type AgentTestClaim, type AgentTestConfiguration, type AgentTestReadback } from '../data/agent-runtime-test';
import { platform } from '../data/service';
import { Alert, Button, Card, Empty, Field, PageHeader, Select, Skeleton, Textarea } from '../ui/components';
import { Link, navigate, useLocation } from '../ui/router';
import { useRuntimeRead } from './RuntimeInteraction';
import './resources.css';

const errorText = (reason: unknown) => reason instanceof Error ? reason.message : '测试请求未完成';
const labels = { requested: '测试已受理，等待 Worker', accepted: '消息已受理', routing: '正在生成回复', failed: '本轮回复失败', cancelled: '本轮回复已取消', routing_completed: '回复已生成，尚无执行通过证据', outcome_unproven: '执行结果待核实', passed: '所选 Query 测试通过' };

export function RealAgentRuntimeTest({ agentId }: { agentId: string }) {
  const generation = useSyncExternalStore(accessToken.subscribe, accessToken.snapshot, accessToken.snapshot);
  return <AgentTestSession key={agentId + ':' + generation} agentId={agentId} />;
}

function AgentTestSession({ agentId }: { agentId: string }) {
  const [assembly] = useState(() => new AgentAssemblyClient(platform.http));
  const [client] = useState(() => new AgentRuntimeTestClient(platform.http));
  const location = useLocation(), params = new URLSearchParams(location.split('?')[1]);
  const desiredRevision = params.get('revision'), requestedVersion = params.get('version'), retainedId = params.get('claim');
  const [selected, setSelected] = useState('');
  const read = useCallback(async () => {
    const [draft, versions, session] = await Promise.all([assembly.get(agentId), assembly.versions(agentId), access.session()]);
    if (session.subject_type !== 'human') throw new Error('Agent TEST 需要当前已验证 Human');
    return { draft, versions, ownerId: session.subject_id };
  }, [agentId, assembly]);
  const state = useRuntimeRead(read);
  const versions = state.data?.versions ?? [];
  const version = versions.find(item => item.id === (requestedVersion ?? selected)) ?? (!requestedVersion && !selected ? versions.find(item => item.revision === Number(desiredRevision ?? state.data?.draft.revision)) : undefined);
  return <><PageHeader title="调试与测试" description="核对当前 Agent 的精确版本、TEST 配置与保留证据。" actions={<Link className="button button-secondary" href={'/agents/' + agentId + '/builder'}>返回 Agent 装配</Link>} />
    <div className="test-workspace"><Card title="目标候选版本">
      {state.loading ? <Skeleton /> : state.error ? <Alert tone="red">{state.error}</Alert> : <><p>{state.data?.draft.configuration.name}</p><p>Agent {agentId}</p><p>当前草稿修订 {state.data?.draft.revision}</p>
        <Field label="Agent Version"><Select value={version?.id ?? ''} disabled={!!retainedId} onChange={event => { setSelected(event.target.value); navigate('/testing?agent=' + agentId + '&version=' + event.target.value); }}><option value="">请选择精确冻结版本</option>{versions.map(item => <option key={item.id} value={item.id}>修订 {item.revision} · {item.id}</option>)}</Select></Field>
        {!version && <Alert tone="amber">该草稿修订尚无可测试的精确冻结版本。请先完成 Agent 版本与 TEST 配置。</Alert>}</>}
    </Card>{version && state.data ? <ConfiguredTest key={version.id + ':' + retainedId} version={version} draft={state.data.draft} ownerId={state.data.ownerId} client={client} retainedId={retainedId} /> : <Card title="调试 Playground"><Empty title="等待精确 Agent 版本" description="草稿、冻结版本和可用入口分别核验。" /></Card>}</div>
  </>;
}

function ConfiguredTest({ version, draft, ownerId, client, retainedId }: { version: FrozenAgentVersion; draft: AgentDraft; ownerId: string; client: AgentRuntimeTestClient; retainedId: string | null }) {
  const read = useCallback(() => client.configuration(version), [client, version]);
  const config = useRuntimeRead(read);
  return config.loading ? <Card title="调试 Playground"><Skeleton /></Card> : config.error ? <Card title="调试 Playground"><Alert tone="red">{config.error}</Alert></Card> : config.data ? <TestForm key={config.data.id + ':' + config.data.revision} configuration={config.data} draft={draft} ownerId={ownerId} client={client} retainedId={retainedId} /> : <Card title="调试 Playground"><Alert tone="amber">此 Agent Version 尚未配置 TEST 入口，不能发起测试。</Alert></Card>;
}

function TestForm({ configuration, draft, ownerId, client, retainedId }: { configuration: AgentTestConfiguration; draft: AgentDraft; ownerId: string; client: AgentRuntimeTestClient; retainedId: string | null }) {
  const [input, setInput] = useState(''), [channel, setChannel] = useState<'web' | 'h5'>(configuration.channels[0]);
  const [claim, setClaim] = useState<AgentTestClaim>(), [result, setResult] = useState<AgentTestReadback>();
  const [error, setError] = useState(''), [busy, setBusy] = useState(false);
  const active = useRef(true), request = useRef<{ input: string; channel: 'web' | 'h5'; key: string } | undefined>(undefined), inFlight = useRef(false);
  useEffect(() => { active.current = true; return () => { active.current = false; }; }, []);
  useEffect(() => {
    if (!retainedId) return;
    let valid = true;
    client.read(retainedId, configuration, ownerId).then(value => { if (valid) { setClaim(value.claim); setResult(value); setInput(value.claim.input); setChannel(value.claim.channel); } }, reason => { if (valid) setError(errorText(reason)); });
    return () => { valid = false; };
  }, [retainedId, client, configuration, ownerId]);
  async function submit() {
    if (inFlight.current || claim || retainedId) return;
    request.current ??= { input: input.trim(), channel, key: 'agent-test-' + crypto.randomUUID() };
    inFlight.current = true; setBusy(true); setError('');
    try {
      const saved = await client.request(configuration, ownerId, request.current.channel, request.current.input, request.current.key);
      if (!active.current) return;
      setClaim(saved);
      navigate('/testing?agent=' + configuration.version.agent_id + '&version=' + configuration.version.id + '&claim=' + saved.id);
    } catch (reason) { if (active.current) setError(errorText(reason) + '；输入与请求标识已保留，重试只核对同一测试申请。'); }
    finally { inFlight.current = false; if (active.current) setBusy(false); }
  }
  async function refresh() {
    const id = retainedId ?? claim?.id;
    if (!id || inFlight.current) return;
    inFlight.current = true; setBusy(true); setError(''); setResult(undefined);
    try { const value = await client.read(id, configuration, ownerId); if (active.current) { setClaim(value.claim); setResult(value); } }
    catch (reason) { if (active.current) setError(errorText(reason)); }
    finally { inFlight.current = false; if (active.current) setBusy(false); }
  }
  const locked = !!request.current || !!claim || !!retainedId;
  return <><Card title="调试 Playground"><p>Agent Version {configuration.version.id}</p><p>配置 {configuration.id} · 修订 {configuration.revision}</p>
    {draft.revision !== configuration.version.revision && <Alert tone="amber">当前选择为历史冻结修订 {configuration.version.revision}，不代表当前草稿修订 {draft.revision}。</Alert>}
    <Field label="测试渠道"><Select value={channel} disabled={locked || busy} onChange={event => setChannel(event.target.value as 'web' | 'h5')}>{configuration.channels.map(item => <option key={item} value={item}>{item}</option>)}</Select></Field>
    <Field label="测试输入"><Textarea value={input} maxLength={16000} disabled={locked || busy} onChange={event => setInput(event.target.value)} /></Field>
    <p>当前 Platform User {ownerId}；执行独立核验当前权限。</p>
    {!claim && !retainedId && <Button busy={busy} disabled={!input.trim()} onClick={() => void submit()}>{request.current ? '核对同一测试申请' : '确认提交 Agent TEST'}</Button>}
    {(claim || retainedId) && <Button variant="secondary" busy={busy} onClick={() => void refresh()}>读取测试证据</Button>}
    {error && <Alert tone="red">{error}</Alert>}
  </Card><Card title="执行链路 · Execution Trace">
    {result ? <><Alert tone={result.state === 'passed' && result.matches ? 'green' : 'amber'} title={labels[result.state]}>{result.matches ? '证据与当前配置一致' : '配置已变化，原证据不能证明当前配置通过'}</Alert><p>Claim {result.claim.id}</p><p>固定版本 {result.claim.versionId}</p>{result.resultId && <><p>Result {result.resultId}</p><p>证据 Hash {result.resultHash}</p><p>覆盖：selected_query；仅本次所选 Query，不代表全部 Action。</p></>}<p>模型证据：{result.claim.modelEvidence}；不代表真实模型质量。</p></> : <Empty title={claim || retainedId ? '等待读取保留证据' : '等待测试申请'} description="受理、回复、执行结果与可用状态分别核验。" />}
    <Alert tone="amber">TEST 证据不会自动启用入口或通过 Production Ready。缺少 Worker 或模型配置时保持未就绪。</Alert>
  </Card></>;
}
