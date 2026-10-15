import { useCallback, useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from 'react';
import { access, accessToken } from '../data/access';
import { AgentAssemblyClient, type AgentDraft, type FrozenAgentVersion } from '../data/agent-assembly';
import { AgentRuntimeTestClient, agentWriteUncertain, decodeAgentEntryPolicy, type AgentEntryPolicy, type AgentModelEvidence, type AgentTestAvailability, type AgentTestClaim, type AgentTestConfiguration, type AgentTestReadback } from '../data/agent-runtime-test';
import { AgentTestPendingStore, type PendingAgentTest } from '../data/agent-test-pending';
import { platform } from '../data/service';
import { Alert, Button, Card, Checkbox, Empty, Field, Modal, PageHeader, Select, Skeleton, Textarea } from '../ui/components';
import { Link, navigate, useLocation } from '../ui/router';
import { useRuntimeRead } from './RuntimeInteraction';
import './resources.css';
import './agent-test-lifecycle.css';

const errorText = (reason: unknown) => reason instanceof Error ? reason.message : '测试请求未完成';
const modelEvidenceLabels: Record<AgentModelEvidence, string> = { test_adapter: '测试适配器；不代表真实模型质量。', real_provider: '真实模型单次意图分类（TEST）；不代表模型质量评估。' };
const labels = { requested: '测试已受理，等待 Worker', accepted: '消息已受理', routing: '正在生成回复', failed: '本轮回复失败', cancelled: '本轮回复已取消', routing_completed: '回复已生成，尚无执行通过证据', outcome_unproven: '执行结果待核实', passed: '所选 Query 测试通过' };

export function RealAgentRuntimeTest({ agentId }: { agentId: string }) {
  const generation = useSyncExternalStore(accessToken.subscribe, accessToken.snapshot, accessToken.snapshot);
  const location = useLocation();
  return <AgentTestSession key={agentId + ':' + generation + ':' + location} agentId={agentId} />;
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
    <div className="test-workspace agent-test-lifecycle"><Card title="目标候选版本">
      {state.loading ? <Skeleton /> : state.error ? <Alert tone="red">{state.error}</Alert> : <><p>{state.data?.draft.configuration.name}</p><p>Agent {agentId}</p><p>当前草稿修订 {state.data?.draft.revision}</p>
        <Field label="Agent Version"><Select value={version?.id ?? ''} disabled={!!retainedId} onChange={event => { setSelected(event.target.value); navigate('/testing?agent=' + agentId + '&version=' + event.target.value); }}><option value="">请选择精确冻结版本</option>{versions.map(item => <option key={item.id} value={item.id}>修订 {item.revision} · {item.id}</option>)}</Select></Field>
        {!version && <Alert tone="amber">该草稿修订尚无可测试的精确冻结版本。请先完成 Agent 版本与 TEST 配置。</Alert>}</>}
    </Card>{version && state.data ? <ConfiguredTest key={version.id + ':' + retainedId} version={version} draft={state.data.draft} ownerId={state.data.ownerId} client={client} retainedId={retainedId} /> : <Card title="调试 Playground"><Empty title="等待精确 Agent 版本" description="草稿、冻结版本和可用入口分别核验。" /></Card>}</div>
  </>;
}

function ConfiguredTest({ version, draft, ownerId, client, retainedId }: { version: FrozenAgentVersion; draft: AgentDraft; ownerId: string; client: AgentRuntimeTestClient; retainedId: string | null }) {
  const read = useCallback(() => client.configuration(version), [client, version]);
  const config = useRuntimeRead(read);
  const [saved, setSaved] = useState<AgentTestConfiguration>();
  const [editing, setEditing] = useState(false);
  const configuration = saved ?? config.data;
  if (config.loading) return <Card title="TEST 入口配置"><Skeleton /></Card>;
  if (config.error) return <Card title="TEST 入口配置"><Alert tone="red">{config.error}</Alert><Button onClick={config.reload}>重新读取配置</Button></Card>;
  const panel = <Card title="TEST 入口配置"><p>固定 Agent Version {version.id}</p>
    <p>{configuration ? '已保存配置 ' + configuration.id + ' · 修订 ' + configuration.revision : '尚未配置入口，不能申请 TEST'}</p>
    <p>访问选择器、明确的 TEST Human 受众及渠道取交集；保存不启用入口，也不授予 Business 权限。</p>
    {configuration && <><p>访问对象：{configuration.policy.access.kind === 'users' ? configuration.policy.access.user_ids.join('、') : configuration.policy.access.role_ids.join('、')}</p><p>TEST 受众：{configuration.policy.test_audience_user_ids.join('、')}</p><p>渠道：{configuration.channels.join(' / ')}</p></>}
    <Button variant="secondary" onClick={() => setEditing(true)}>配置 TEST 入口</Button>
    {!!version.configuration.extra_knowledge.length && <Alert tone="amber">此版本包含 Extra Knowledge；当前 Agent TEST 尚不能解析这些知识引用，测试与启用会被拒绝。请等待知识引擎接入，或在草稿明确修改后重新冻结。</Alert>}
  </Card>;
  return <>{editing && <EntryEditor version={version} initial={configuration ?? null} ownerId={ownerId} client={client} onClose={() => setEditing(false)} onSaved={value => { setSaved(value); setEditing(false); }} />}
  {configuration ? <TestForm key={configuration.id + ':' + configuration.revision} configuration={configuration} draft={draft} ownerId={ownerId} client={client} retainedId={retainedId} configurationPanel={panel} /> : <><div className="stack agent-test-column">{panel}<Card title="调试 Playground"><Empty title="等待 TEST 入口配置" description="配置保存、实际测试和启用分别确认。" /></Card></div><Card title="执行链路 · Execution Trace"><Empty title="等待 TEST 申请" description="入口配置不会生成执行通过证据。" /></Card></>}</>;
}

export function EntryEditor({ version, initial, ownerId, client, onClose, onSaved }: { version: FrozenAgentVersion; initial: AgentTestConfiguration | null; ownerId: string; client: AgentRuntimeTestClient; onClose: () => void; onSaved: (value: AgentTestConfiguration) => void }) {
  const [base, setBase] = useState(initial), [latest, setLatest] = useState<AgentTestConfiguration | null | undefined>();
  const [kind, setKind] = useState<'users' | 'business_roles'>(initial?.policy.access.kind ?? 'users');
  const [selectors, setSelectors] = useState(initial ? (initial.policy.access.kind === 'users' ? initial.policy.access.user_ids : initial.policy.access.role_ids).join('\n') : ownerId);
  const [audience, setAudience] = useState(initial?.policy.test_audience_user_ids.join('\n') ?? ownerId);
  const [channels, setChannels] = useState<('web' | 'h5')[]>(initial?.channels ?? [...version.configuration.channel_intent]);
  const [error, setError] = useState(''), [busy, setBusy] = useState(false);
  const pending = useRef<{ base: AgentTestConfiguration | null; policy: AgentEntryPolicy } | undefined>(undefined);
  const active = useRef(true), inFlight = useRef(false), generation = useRef(accessToken.snapshot());
  const current = () => active.current && generation.current === accessToken.snapshot();
  useEffect(() => { active.current = true; return () => { active.current = false; }; }, []);
  const ids = (value: string) => value.split(/[\s,，]+/).filter(Boolean);
  async function run(operation: () => Promise<void>) {
    if (inFlight.current || !current()) return;
    inFlight.current = true; setBusy(true); setError('');
    try { await operation(); } catch (reason) { if (current()) setError(errorText(reason)); }
    finally { inFlight.current = false; if (current()) setBusy(false); }
  }
  async function save() {
    if (pending.current) return;
    const policy = decodeAgentEntryPolicy({ access: kind === 'users' ? { kind, user_ids: ids(selectors) } : { kind, role_ids: ids(selectors) }, test_audience_user_ids: ids(audience), channels }, version);
    pending.current = { base, policy };
    try { const value = await client.configure(version, base, policy); if (current()) onSaved(value); }
    catch (reason) { if (!agentWriteUncertain(reason)) pending.current = undefined; throw reason; }
  }
  const locked = !!pending.current;
  return <Modal open title="配置 TEST 入口" dismissible={!busy} onClose={onClose} footer={<><Button variant="secondary" disabled={busy} onClick={onClose}>关闭</Button><Button busy={busy} disabled={locked || !channels.length || !selectors.trim() || !audience.trim()} onClick={() => void run(save)}>保存 TEST 入口</Button></>}>
    <p>Agent 冻结修订 {version.revision}；当前配置修订 {base?.revision ?? 0}。默认列出当前 Human，只有明确保存才提交。</p>
    <Field label="访问选择方式"><Select disabled={busy || locked} value={kind} onChange={event => { setKind(event.target.value as typeof kind); setSelectors(''); }}><option value="users">指定 Human</option><option value="business_roles">已有 Business Role</option></Select></Field>
    <Field label="访问对象 ID" hint="每行一个平台 ID；不是外部账号或 Platform Role。"><Textarea value={selectors} disabled={busy || locked} onChange={event => setSelectors(event.target.value)} /></Field>
    <Field label="TEST Human 受众 ID" hint="每行一个已启用 Human 的平台 ID；还需满足访问选择器。"><Textarea value={audience} disabled={busy || locked} onChange={event => setAudience(event.target.value)} /></Field>
    {version.configuration.channel_intent.map(channel => <Checkbox key={channel} label={'TEST 渠道 ' + channel} checked={channels.includes(channel)} disabled={busy || locked} onChange={event => setChannels(previous => event.target.checked ? [...previous, channel] : previous.filter(item => item !== channel))} />)}
    <Alert tone="amber">修改配置后，旧测试证据不能启用新配置。这里只保存 TEST 入口规则，不发送外部通知。</Alert>
    {error && <Alert tone="red">{error}；输入已保留。</Alert>}
    {locked && <><Alert tone="amber">写入结果待核实；不会重新发送保存请求。</Alert><Button busy={busy} onClick={() => void run(async () => { const p = pending.current!; const value = await client.recoverConfiguration(version, p.base, p.policy); if (current()) onSaved(value); })}>读取本次配置结果</Button></>}
    <Button variant="secondary" disabled={busy} onClick={() => void run(async () => { const value = await client.configuration(version); if (current()) setLatest(value); })}>读取最新配置并保留输入</Button>
    {latest !== undefined && <Alert tone="amber" title={'修订对比：原 ' + (base?.revision ?? 0) + ' / 最新 ' + (latest?.revision ?? 0)}><p>本地输入仍保留。最新访问对象：{latest ? JSON.stringify(latest.policy.access) : '未配置'}；最新 TEST 受众：{latest?.policy.test_audience_user_ids.join('、') ?? '无'}；渠道：{latest?.channels.join(' / ') ?? '无'}</p><Button variant="secondary" disabled={busy} onClick={() => { setBase(latest); setLatest(undefined); pending.current = undefined; setError('已采用最新修订作为基线，请核对保留输入后明确保存。'); }}>以最新修订重新确认</Button></Alert>}
  </Modal>;
}

export function TestForm({ configuration, draft, ownerId, client, retainedId, configurationPanel }: { configuration: AgentTestConfiguration; configurationPanel?: ReactNode; draft: AgentDraft; ownerId: string; client: AgentRuntimeTestClient; retainedId: string | null }) {
  const [persistence] = useState(() => { try { return { store: new AgentTestPendingStore(sessionStorage), error: '' }; } catch { return { store: null, error: '浏览器无法保留 TEST 申请标识，不能提交测试；请恢复会话存储后重新读取。' }; } });
  const store = persistence.store;
  const [restored] = useState(() => { if (!store) return { pending: null, error: persistence.error }; try { return { pending: store.load(ownerId, configuration.version.id), error: '' }; } catch (reason) { return { pending: null, error: errorText(reason) }; } });
  const [input, setInput] = useState(''), [channel, setChannel] = useState<'web' | 'h5'>(restored.pending?.channel ?? configuration.channels[0]);
  const [claim, setClaim] = useState<AgentTestClaim>(), [result, setResult] = useState<AgentTestReadback>();
  const [error, setError] = useState(restored.error), [busy, setBusy] = useState(false);
  const active = useRef(true), request = useRef<PendingAgentTest | null>(restored.pending), readSequence = useRef(0), inFlight = useRef(false), generation = useRef(accessToken.snapshot());
  const current = () => active.current && generation.current === accessToken.snapshot();
  const claimId = retainedId ?? claim?.id ?? restored.pending?.claimId;
  useEffect(() => { active.current = true; return () => { active.current = false; }; }, []);
  useEffect(() => {
    if (!claimId) return;
    let valid = true; const sequence = ++readSequence.current;
    void client.read(claimId, configuration, ownerId).then(value => { if (valid && sequence === readSequence.current && active.current && generation.current === accessToken.snapshot()) { setClaim(value.claim); setResult(value); setInput(value.claim.input); setChannel(value.claim.channel); } }, reason => { if (valid && sequence === readSequence.current && active.current && generation.current === accessToken.snapshot()) setError(errorText(reason)); });
    return () => { valid = false; };
  }, [claimId, client, configuration, ownerId]);
  async function submit() {
    if (!store || inFlight.current || claimId || restored.error || !current()) return;
    const hadPending = !!request.current;
    inFlight.current = true; setBusy(true); setError('');
    try {
      const pending = await store.prepare(configuration, ownerId, channel, input);
      if (!current()) return;
      request.current = pending;
      const saved = await client.request(configuration, ownerId, pending.channel, input.trim(), pending.key);
      if (!current()) return;
      store.accepted(pending, saved.id); setClaim(saved);
      navigate('/testing?agent=' + configuration.version.agent_id + '&version=' + configuration.version.id + '&claim=' + saved.id);
    } catch (reason) { if (current()) {
      if (!hadPending && !agentWriteUncertain(reason)) {
        try { store.clear(ownerId, configuration.version.id); request.current = null; setError(errorText(reason) + '；本次请求明确被拒绝，输入保留，可核对前置条件后重新提交。'); }
        catch { setError(errorText(reason) + '；本次请求被拒绝，但浏览器未能清理申请标识。输入和原标识保留，请恢复会话存储后核对。'); }
      }
      else setError(errorText(reason) + (request.current ? '；请求标识已保留，重试必须使用同一输入与标识。' : '；未发送测试申请，输入已保留。'));
    } }
    finally { inFlight.current = false; if (current()) setBusy(false); }
  }
  async function refresh() {
    if (!claimId || inFlight.current || !current()) return;
    const sequence = ++readSequence.current;
    inFlight.current = true; setBusy(true); setError(''); setResult(undefined);
    try { const value = await client.read(claimId, configuration, ownerId); if (current() && sequence === readSequence.current) { setClaim(value.claim); setResult(value); setInput(value.claim.input); setChannel(value.claim.channel); } }
    catch (reason) { if (current()) setError(errorText(reason)); }
    finally { inFlight.current = false; if (current()) setBusy(false); }
  }
  const blockedKnowledge = configuration.version.configuration.extra_knowledge.length > 0;
  const oldPending = request.current && !request.current.claimId && (request.current.revision !== configuration.revision || request.current.digest !== configuration.digest);
  const newTest = () => navigate('/testing?agent=' + configuration.version.agent_id + '&version=' + configuration.version.id + '&new_test=' + crypto.randomUUID());
  const beginNewTest = () => {
    if (!store) { setError(persistence.error); return; }
    try { const pending = store.load(ownerId, configuration.version.id); if (!pending || pending.key === result?.claim.key && (!pending.claimId || pending.claimId === result.claim.id)) store.clear(ownerId, configuration.version.id); newTest(); }
    catch (reason) { setError(errorText(reason)); }
  };
  return <><div className="stack agent-test-column">{configurationPanel}<Card title="调试 Playground"><p>Agent Version {configuration.version.id}</p><p>配置 {configuration.id} · 修订 {configuration.revision}</p>
    {draft.revision !== configuration.version.revision && <Alert tone="amber">当前选择为历史冻结修订 {configuration.version.revision}，不代表当前草稿修订 {draft.revision}。</Alert>}
    <Field label="测试渠道"><Select value={channel} disabled={!!request.current || !!claimId || busy} onChange={event => setChannel(event.target.value as 'web' | 'h5')}>{configuration.channels.map(item => <option key={item} value={item}>{item}</option>)}</Select></Field>
    <Field label="测试输入"><Textarea value={input} maxLength={16000} disabled={!!claimId || busy} onChange={event => setInput(event.target.value)} /></Field>
    <p>当前 Platform User {ownerId}；执行独立核验当前权限。</p>
    {request.current && !claimId && <Alert tone="amber">已保留同一申请 {request.current.key}。刷新后请重新输入原文核对；本地只保存输入摘要，没有保存输入明文。</Alert>}
    {oldPending && <Alert tone="amber">未知申请固定在旧配置修订 {request.current?.revision}，不能自动用于当前修订 {configuration.revision}。<Button variant="secondary" disabled={busy} onClick={() => { if (!store) return; try { store.retainForNewConfiguration(configuration, ownerId); newTest(); } catch (reason) { setError(errorText(reason)); } }}>保留旧申请并开始当前配置测试</Button></Alert>}
    {!claimId && <Button busy={busy} disabled={!input.trim() || blockedKnowledge || !!restored.error || !!oldPending} onClick={() => void submit()}>{request.current ? '核对同一测试申请' : '确认提交 Agent TEST'}</Button>}
    {claimId && <><Button variant="secondary" busy={busy} onClick={() => void refresh()}>读取测试证据</Button><Button variant="secondary" disabled={busy || !result} onClick={beginNewTest}>开始新测试</Button></>}
    {error && <Alert tone="red">{error}</Alert>}
  </Card></div><div className="stack agent-test-column"><Card title="执行链路 · Execution Trace">
    {result ? <><Alert tone={result.state === 'passed' && result.matches ? 'green' : 'amber'} title={labels[result.state]}>{result.matches ? '证据与当前配置一致' : '配置已变化，原证据不能证明当前配置通过'}</Alert><p>Claim {result.claim.id}</p><p>固定版本 {result.claim.versionId}</p>{result.resultId && <><p>Result {result.resultId}</p><p>证据 Hash {result.resultHash}</p><p>覆盖：selected_query；仅本次所选 Query，不代表全部 Action。</p></>}<p>模型证据：{modelEvidenceLabels[result.claim.modelEvidence]}</p></> : <Empty title={claimId ? '等待读取保留证据' : '等待测试申请'} description="受理、回复、执行结果与可用状态分别核验。" />}
    <Alert tone="amber">当前 TEST 仅覆盖所选 Query；纯 Action 装配尚无该类通过证据。缺少 Worker 或模型绑定时保持未就绪，合成测试不代表真实模型或外部集成通过。</Alert>
  </Card><AvailabilityPanel configuration={configuration} result={result} client={client} /></div></>;
}

export function AvailabilityPanel({ configuration, result, client }: { configuration: AgentTestConfiguration; result?: AgentTestReadback; client: AgentRuntimeTestClient }) {
  const read = useCallback(() => client.availability(configuration), [client, configuration]), state = useRuntimeRead(read);
  const [saved, setSaved] = useState<AgentTestAvailability>(), [error, setError] = useState(''), [notice, setNotice] = useState(''), [busy, setBusy] = useState(false);
  const pending = useRef<{ kind: 'deploy'; previous: AgentTestAvailability | null; result: AgentTestReadback } | { kind: 'disable'; previous: AgentTestAvailability } | undefined>(undefined);
  const active = useRef(true), inFlight = useRef(false), generation = useRef(accessToken.snapshot());
  const current = () => active.current && generation.current === accessToken.snapshot();
  useEffect(() => { active.current = true; return () => { active.current = false; }; }, []);
  const availability = saved ?? state.data;
  async function change(kind: 'deploy' | 'disable', recover = false) {
    if (inFlight.current || !current() || !recover && pending.current) return;
    inFlight.current = true; setBusy(true); setError(''); setNotice('');
    try {
      if (!recover) {
        if (kind === 'deploy') { if (!result || availability === undefined) return; pending.current = { kind, previous: availability, result }; }
        else { if (!availability) return; pending.current = { kind, previous: availability }; }
      }
      const action = pending.current; if (!action) return;
      const value = action.kind === 'deploy' ? await (recover ? client.recoverDeploy(configuration, action.previous, action.result) : client.deploy(configuration, action.previous, action.result)) : await (recover ? client.recoverDisable(configuration, action.previous) : client.disable(configuration, action.previous));
      if (current()) { setSaved(value); pending.current = undefined; setNotice((recover ? '已读回匹配状态：' : '已保存：') + (value.enabled ? 'TEST 启用' : 'TEST 停用') + ' · 修订 ' + value.revision); }
    } catch (reason) { if (current()) { if (!recover && !agentWriteUncertain(reason)) pending.current = undefined; setError(errorText(reason)); } }
    finally { inFlight.current = false; if (current()) setBusy(false); }
  }
  const ready = !state.loading && !state.error && availability !== undefined;
  return <Card title="TEST 可用性"><p>启用必须引用本配置的通过证据，且服务端重新检查依赖与当前授权。</p>
    {state.loading ? <Skeleton /> : state.error ? <Alert tone="red">{state.error}</Alert> : availability ? <><p>保存的状态：{availability.enabled ? '已启用 TEST' : '已停用 TEST'} · 可用性修订 {availability.revision}</p><p>配置修订 {availability.configurationRevision} · Result {availability.resultId}</p>{!availability.matches && <Alert tone="amber">保存的启用记录对应旧配置；不能证明当前入口可用。停用操作仍可执行。</Alert>}</> : <p>尚无 TEST 启用记录</p>}
    <Alert>保存的启用状态不保证当前可进入；每次请求仍检查 Human、受众、Business 权限和全部依赖。TEST 不代表 PROD 发布。</Alert>
    <div className="actions spaced"><Button busy={busy} disabled={!ready || !!pending.current || result?.state !== 'passed' || !result.matches || !result.resultId || configuration.version.configuration.extra_knowledge.length > 0} onClick={() => void change('deploy')}>确认启用 TEST</Button><Button variant="danger" disabled={!ready || !availability?.enabled || !!pending.current || busy} onClick={() => void change('disable')}>确认停用 TEST</Button></div>
    {notice && <Alert>{notice}</Alert>}{error && <Alert tone="red">{error}</Alert>}
    {pending.current && <><Alert tone="amber">操作结果待核实；只读取原请求对应状态，不重复发送启停。</Alert><Button busy={busy} onClick={() => void change(pending.current!.kind, true)}>读取本次可用性结果</Button></>}
    <Button variant="secondary" disabled={busy} onClick={() => { setSaved(undefined); setNotice(''); state.reload(); }}>重新读取可用性</Button>
  </Card>;
}
