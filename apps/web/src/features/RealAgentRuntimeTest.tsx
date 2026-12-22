import { DataQaTestAndChat } from './AgentDataQaTest';
import { AgentRoutingPanel, hasRoutingTargets } from './AgentRoutingPanel';
import { PreReleaseChecklist } from './PreReleaseChecklist';
import { loadRoutingContext, type RoutingContext } from '../data/routing-context';
import { useCallback, useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from 'react';
import { access, accessToken, platformId } from '../data/access';
import { accountName, type AccountLabel } from '../data/account-labels';
import { AgentAssemblyClient, type AgentDraft, type FrozenAgentVersion } from '../data/agent-assembly';
import { unusableKnowledge, testChannels, isKnowledgeOnly, AgentRuntimeTestClient, agentDeploymentReference, agentWriteUncertain, decodeAgentEntryPolicy, type AgentEntryPolicy, type AgentTestAvailability, type AgentTestClaim, type AgentTestConfiguration, type AgentTestReadback } from '../data/agent-runtime-test';
import { AgentAvailabilityJournal, type AgentAvailabilityPending } from '../data/agent-availability-pending';
import { AgentTestPendingStore, type PendingAgentTest } from '../data/agent-test-pending';
import { agentTestSignal } from '../data/agent-test-signal';
import { platform } from '../data/service';
import { Alert, Button, Card, Checkbox, Empty, Field, Input, Modal, PageHeader, Select, Skeleton, Textarea } from '../ui/components';
import { Link, navigate, useLocation } from '../ui/router';
import { AgentTabs } from './BusinessAgentShared';
import { useAccountLabels } from '../ui/use-account-labels';
import { PeoplePicker, RolePicker, RoleNames } from './EntryPickers';
import { useRuntimeRead } from './RuntimeInteraction';
import { displayAgentChannel, displayAgentError, displayAgentModelEvidence, displayAgentTestState } from './agent-display';
import { randomId } from '../data/webcrypto';
import './resources.css';
import './agent-test-lifecycle.css';

const errorText = (reason: unknown) => reason instanceof Error ? reason.message : '测试请求未完成';
function savedHumanIds(configuration?: AgentTestConfiguration | null): string[] {
  const access = configuration?.policy.access;
  return [...new Set([...(access?.kind === 'users' ? access.user_ids : []), ...(configuration?.policy.test_audience_user_ids ?? [])])];
}
function AccountPeople({ ids, labels }: { ids: readonly string[]; labels: ReadonlyMap<string, AccountLabel> }) {
  return <>{ids.map((id, index) => <span key={id}>{index > 0 && '、'}<strong>{accountName(id, labels)}</strong><small className="muted"> · {id}</small></span>)}</>;
}
function HumanAccountPeople({ ids, enabled }: { ids: readonly string[]; enabled: boolean }) {
  const labels = useAccountLabels(ids, enabled);
  return <AccountPeople ids={ids} labels={labels} />;
}

/** Stays inside the agent tabs when the test page is opened from `/agents/:id/testing`. */
/** The one standard agent test address. */
export function testingHref(agentId: string, query: string): string {
  return '/agents/' + agentId + '/testing' + (query ? '?' + query : '');
}

/** Without an explicit `revision` the latest frozen version is the default, here and on the business test page. */
export const defaultVersion = (versions: readonly FrozenAgentVersion[], revision: string | null): FrozenAgentVersion | undefined =>
  revision === null ? [...versions].sort((a, b) => b.revision - a.revision)[0] : versions.find(item => item.revision === Number(revision));

/** `/testing?agent=X&…` is the old form of the standard address: go there and keep the other parameters. */
export function legacyTestingTarget(search: string): string | null {
  const params = new URLSearchParams(search);
  const agent = params.get('agent');
  if (!agent) return null;
  params.delete('agent');
  return testingHref(encodeURIComponent(agent), params.toString());
}
export function AgentTestingRedirect({ search }: { search: string }) {
  const target = legacyTestingTarget(search);
  useEffect(() => { if (target) navigate(target, true); }, [target]);
  return <Skeleton />;
}

export function RealAgentRuntimeTest({ agentId, version, embedded = false, scopedTabs = false }: { agentId: string; version?: string; embedded?: boolean; scopedTabs?: boolean }) {
  const generation = useSyncExternalStore(accessToken.subscribe, accessToken.snapshot, accessToken.snapshot);
  const location = useLocation();
  return <AgentTestSession key={agentId + ':' + generation + ':' + (embedded ? version : location)} agentId={agentId} forcedVersion={version} embedded={embedded} scopedTabs={scopedTabs} />;
}

function AgentTestSession({ agentId, forcedVersion, embedded = false, scopedTabs = false }: { agentId: string; forcedVersion?: string; embedded?: boolean; scopedTabs?: boolean }) {
  const [assembly] = useState(() => new AgentAssemblyClient(platform.http));
  const [client] = useState(() => new AgentRuntimeTestClient(platform.http));
  const location = useLocation(), params = new URLSearchParams(location.split('?')[1]);
  const desiredRevision = embedded ? null : params.get('revision'), requestedVersion = forcedVersion ?? (embedded ? null : params.get('version')), retainedId = embedded ? null : params.get('claim');
  const [selected, setSelected] = useState('');
  const read = useCallback(async () => {
    const [draft, versions, session] = await Promise.all([assembly.get(agentId), assembly.versions(agentId), access.session()]);
    if (session.subject_type !== 'human') throw new Error('智能体测试需要当前已验证人员');
    return { draft, versions, ownerId: session.subject_id };
  }, [agentId, assembly]);
  const state = useRuntimeRead(read);
  const versions = state.data?.versions ?? [];
  const version = versions.find(item => item.id === (requestedVersion ?? selected)) ?? (!requestedVersion && !selected ? defaultVersion(versions, desiredRevision) : undefined);
  const [routingContext, setRoutingContext] = useState<RoutingContext>();
  useEffect(() => {
    setRoutingContext(undefined);
    if (embedded || !version) return;
    let live = true;
    void loadRoutingContext(version).then(next => { if (live) setRoutingContext(next); });
    return () => { live = false; };
  }, [embedded, version]);
  return <><PageHeader title="调试与测试" description="配置、测试并启用智能体。" actions={<Link className="button button-secondary" href={'/agents/' + agentId + '/builder'}>返回智能体装配</Link>} />{scopedTabs && <AgentTabs id={agentId} view="testing" />}
    <div className="test-workspace agent-test-lifecycle"><Card title="目标候选版本">
      {state.loading ? <Skeleton /> : state.error ? <Alert tone="red">{displayAgentError(state.error)}</Alert> : <><p>{state.data?.draft.configuration.name}</p><p>智能体 {agentId}</p><p>当前草稿修订 {state.data?.draft.revision}</p>
        <Field label="智能体版本"><Select value={version?.id ?? ''} disabled={!!retainedId || embedded} onChange={event => { setSelected(event.target.value); if (!embedded) navigate(testingHref(agentId, 'version=' + event.target.value)); }}><option value="">请选择精确冻结版本</option>{versions.map(item => <option key={item.id} value={item.id}>修订 {item.revision} · {item.id}</option>)}</Select></Field>
        {!version && <Alert tone="amber">当前草稿尚未冻结，请先完成版本配置。</Alert>}</>}
    </Card>{version && state.data ? <ConfiguredTest key={version.id + ':' + retainedId} version={version} draft={state.data.draft} ownerId={state.data.ownerId} client={client} retainedId={retainedId} advancedCollapsed={embedded} inPlace={embedded} /> : <Card title="调试工作台"><Empty title="等待精确智能体版本" description="核对智能体版本与入口状态。" /></Card>}</div>
    {!embedded && version && state.data && <div className="stack">
      {routingContext ? <PreReleaseChecklist key={version.id} version={version} rows={routingContext.rows} onOpenAutomaticTest={() => document.getElementById('auto-test-card')?.scrollIntoView?.({ behavior: 'smooth', block: 'start' })} /> : <Card title="发布前检查"><Skeleton /></Card>}
      {hasRoutingTargets(version) && <div id="auto-test-card"><Card title="自动测试（路由评估）">{routingContext ? <AgentRoutingPanel key={version.id} name={state.data.draft.configuration.name} version={version} context={routingContext} /> : <Skeleton />}</Card></div>}</div>}
  </>;
}

function ConfiguredTest({ version, draft, ownerId, client, retainedId, advancedCollapsed = false, inPlace = false }: { version: FrozenAgentVersion; draft: AgentDraft; ownerId: string; client: AgentRuntimeTestClient; retainedId: string | null; advancedCollapsed?: boolean; inPlace?: boolean }) {
  const read = useCallback(() => client.configuration(version), [client, version]);
  const config = useRuntimeRead(read);
  const [saved, setSaved] = useState<AgentTestConfiguration>();
  const [editing, setEditing] = useState(false);
  const configuration = saved ?? config.data;
  const people = !config.loading && !config.error ? savedHumanIds(configuration) : [];
  const labels = useAccountLabels(people, people.length > 0);
  const [knowledge, setKnowledge] = useState<{ state: 'loading' } | { state: 'failed' } | { state: 'ready'; unusable: { id: string; name: string }[] }>({ state: 'loading' });
  const references = version.configuration.extra_knowledge;
  useEffect(() => {
    let live = true;
    if (!references.length) return;
    new AgentAssemblyClient(platform.http).knowledgeOptions().then(options => {
      if (live) setKnowledge({ state: 'ready', unusable: unusableKnowledge(references, options).map(reference => ({ id: reference.resource_id, name: options.find(option => option.assetId === reference.resource_id)?.name ?? reference.resource_id.slice(0, 8) })) });
    }).catch(() => { if (live) setKnowledge({ state: 'failed' }); });
    return () => { live = false; };
  }, [version.id, references]);
  if (config.loading) return <Card title="测试入口配置"><Skeleton /></Card>;
  if (config.error) return <Card title="测试入口配置"><Alert tone="red">{displayAgentError(config.error)}</Alert><Button onClick={config.reload}>重新读取配置</Button></Card>;
  const panel = <Card title="测试入口配置"><p>固定智能体版本 {version.id}</p>
    <p>{configuration ? '已保存配置 ' + configuration.id + ' · 修订 ' + configuration.revision : '尚未配置入口，不能申请测试'}</p>
    <p>发布前，只有同时在访问对象和测试人员里的人可以测试；发布后，访问对象里的人都可以使用（发布渠道另设了人员范围时以渠道为准）。保存后仍需启用。</p>
    {configuration && <><p>访问对象：{configuration.policy.access.kind === 'users' ? <AccountPeople ids={configuration.policy.access.user_ids} labels={labels} /> : configuration.policy.access.kind === 'subjects' ? <>按人员 / 部门（{configuration.policy.access.subjects.length} 项）</> : <RoleNames ids={configuration.policy.access.role_ids} />}</p><p>测试人员：<AccountPeople ids={configuration.policy.test_audience_user_ids} labels={labels} /></p><p>渠道：{configuration.channels.map(displayAgentChannel).join(' / ')}</p></>}
    <Button variant="secondary" onClick={() => setEditing(true)}>配置测试入口</Button>
    {!!references.length && knowledge.state === 'ready' && knowledge.unusable.length > 0 && <Alert tone="amber">装配的知识库已停止发布或你无权访问（{knowledge.unusable.length} 个：{knowledge.unusable.map(item => item.name).join('、')}），测试和启用会被拒绝；请回到智能体装配更换或移除。</Alert>}
    {!!references.length && knowledge.state === 'failed' && <p className="muted">已装配知识库；知识库停止发布或你失去访问权限时，测试和启用会被拒绝。</p>}
  </Card>;
  return <>{editing && <EntryEditor version={version} initial={configuration ?? null} ownerId={ownerId} client={client} onClose={() => setEditing(false)} onSaved={value => { setSaved(value); setEditing(false); agentTestSignal.notify(version.id); }} />}
  {configuration ? <TestForm key={configuration.id + ':' + configuration.revision} configuration={configuration} draft={draft} ownerId={ownerId} client={client} retainedId={retainedId} configurationPanel={panel} advancedCollapsed={advancedCollapsed} inPlace={inPlace} /> : <><div className="stack agent-test-column">{panel}<Card title="调试工作台"><Empty title="等待测试入口配置"  /></Card></div><Card title="测试证据详情"><Empty title="等待测试申请"  /></Card></>}</>;
}

import { formOfSubjects, type SubjectModel } from '../data/subjects';
import { SubjectPicker } from './SubjectPicker';

export function EntryEditor({ version, initial, ownerId, client, onClose, onSaved }: { version: FrozenAgentVersion; initial: AgentTestConfiguration | null; ownerId: string; client: AgentRuntimeTestClient; onClose: () => void; onSaved: (value: AgentTestConfiguration) => void }) {
  const [base, setBase] = useState(initial), [latest, setLatest] = useState<AgentTestConfiguration | null | undefined>();
  const [kind, setKind] = useState<'users' | 'business_roles' | 'subjects'>(initial?.policy.access.kind ?? 'users');
  const [subjects, setSubjects] = useState<SubjectModel[]>(initial?.policy.access.kind === 'subjects' ? initial.policy.access.subjects : []);
  const [selectors, setSelectors] = useState<string[]>(initial ? [...(initial.policy.access.kind === 'users' ? initial.policy.access.user_ids : initial.policy.access.kind === 'business_roles' ? initial.policy.access.role_ids : [])] : [ownerId]);
  const [audience, setAudience] = useState<string[]>(initial?.policy.test_audience_user_ids ? [...initial.policy.test_audience_user_ids] : [ownerId]);
  const [channels, setChannels] = useState<('web' | 'h5' | 'wechat')[]>(initial?.channels ?? [...version.configuration.channel_intent]);
  const [publicVisitor, setPublicVisitor] = useState(initial?.policy.public_visitor === true);
  const [error, setError] = useState(''), [busy, setBusy] = useState(false);
  const pending = useRef<{ base: AgentTestConfiguration | null; policy: AgentEntryPolicy } | undefined>(undefined);
  const active = useRef(true), inFlight = useRef(false), generation = useRef(accessToken.snapshot());
  const current = () => active.current && generation.current === accessToken.snapshot();
  const latestPeople = current() ? savedHumanIds(latest) : [];
  useEffect(() => { active.current = true; return () => { active.current = false; }; }, []);
  async function run(operation: () => Promise<void>) {
    if (inFlight.current || !current()) return;
    inFlight.current = true; setBusy(true); setError('');
    try { await operation(); } catch (reason) { if (current()) setError(errorText(reason)); }
    finally { inFlight.current = false; if (current()) setBusy(false); }
  }
  async function save() {
    if (pending.current) return;
    const policy = decodeAgentEntryPolicy({ access: kind === 'users' ? { kind, user_ids: selectors } : kind === 'subjects' ? { kind, subjects } : { kind, role_ids: selectors }, test_audience_user_ids: audience, channels, ...(publicVisitor ? { public_visitor: true } : {}) }, version);
    pending.current = { base, policy };
    try { const value = await client.configure(version, base, policy); if (current()) onSaved(value); }
    catch (reason) { if (!agentWriteUncertain(reason)) pending.current = undefined; throw reason; }
  }
  const locked = !!pending.current;
  return <Modal open title="配置测试入口" dismissible={!busy} onClose={onClose} footer={<><Button variant="secondary" disabled={busy} onClick={onClose}>关闭</Button><Button busy={busy} disabled={locked || !channels.length || (kind === 'subjects' ? !subjects.length : !selectors.length) || !audience.length} onClick={() => void run(save)}>保存测试入口</Button></>}>
    <p>智能体冻结修订 {version.revision}；当前配置修订 {base?.revision ?? 0}。默认列出当前人员，只有明确保存才提交。</p>
    <Field label="访问选择方式"><Select disabled={busy || locked} value={kind} onChange={event => { setKind(event.target.value as typeof kind); setSelectors([]); }}><option value="users">指定人员</option><option value="subjects">按人员 / 部门</option>{kind === 'business_roles' && <option value="business_roles">旧版业务角色（已下线，仅保留现有配置）</option>}</Select></Field>
    <p className="muted">决定谁可以使用这个智能体：「指定人员」只允许列出的人员；「按人员 / 部门」还可以选择部门（可含下级），部门成员变动后自动生效。</p>
    <Field label={kind === 'users' ? '访问人员' : kind === 'subjects' ? '访问人员 / 部门' : '访问业务角色'}>{kind === 'subjects' ? <SubjectPicker form={formOfSubjects(subjects)} allowLeader={false} disabled={busy || locked} onChange={(_form, next) => setSubjects(next)} /> : kind === 'users' ? <PeoplePicker label="访问人员" ids={selectors} disabled={busy || locked} onChange={setSelectors} /> : <RolePicker label="访问业务角色" ids={selectors} disabled onChange={setSelectors} />}</Field>
    <Field label="测试人员"><PeoplePicker label="测试人员" ids={audience} disabled={busy || locked} onChange={setAudience} /></Field>
    <p className="muted">发布前可以进入对话测试的人员，必须同时满足上面的访问条件。发布后不再按这里限制，访问对象里的人都可以使用。</p>
    {version.configuration.channel_intent.map(channel => <Checkbox key={channel} label={'测试渠道 ' + displayAgentChannel(channel)} checked={channels.includes(channel)} disabled={busy || locked} onChange={event => setChannels(previous => event.target.checked ? [...previous, channel] : previous.filter(item => item !== channel))} />)}
    <Checkbox label="对外开放（访客可用）" checked={publicVisitor} disabled={busy || locked} onChange={event => setPublicVisitor(event.target.checked)} />
    <p className="muted">开启后，发布中心可以为这个智能体生成公开链接，任何人无需登录即可咨询。开启要求这个版本只装配“公开”的知识库、交互说明和常见问题，不能装配业务能力、问数模型、附件、流程分析或浏览器；不满足时保存会被拒绝。</p>
    <Alert tone="amber">配置变更后需重新测试；旧结果不能用于启用新配置。</Alert>
    {error && <Alert tone="red">{displayAgentError(error)}；输入已保留。</Alert>}
    {locked && <><Alert tone="amber">保存结果待核实，请读取原请求。</Alert><Button busy={busy} onClick={() => void run(async () => { const p = pending.current!; const value = await client.recoverConfiguration(version, p.base, p.policy); if (current()) onSaved(value); })}>读取本次配置结果</Button></>}
    <Button variant="secondary" disabled={busy} onClick={() => void run(async () => { const value = await client.configuration(version); if (current()) setLatest(value); })}>读取最新配置并保留输入</Button>
    {latest !== undefined && <Alert tone="amber" title={'修订对比：原 ' + (base?.revision ?? 0) + ' / 最新 ' + (latest?.revision ?? 0)}><p>本地输入仍保留。最新访问对象：{latest ? (latest.policy.access.kind === 'users' ? <HumanAccountPeople ids={latest.policy.access.user_ids} enabled={current()} /> : latest.policy.access.kind === 'subjects' ? <>按人员 / 部门（{latest.policy.access.subjects.length} 项）</> : <RoleNames ids={latest.policy.access.role_ids} />) : '未配置'}；最新测试人员：{latest ? <HumanAccountPeople ids={latest.policy.test_audience_user_ids} enabled={current()} /> : '无'}；渠道：{latest?.channels.map(displayAgentChannel).join(' / ') ?? '无'}</p><Button variant="secondary" disabled={busy} onClick={() => { setBase(latest); setLatest(undefined); pending.current = undefined; setError('已采用最新修订，请核对输入后保存。'); }}>以最新修订重新确认</Button></Alert>}
    {latest && latestPeople.length > 0 && <p>已保存最新人员账号：<HumanAccountPeople ids={latestPeople} enabled={current()} /></p>}
  </Modal>;
}

/** `inPlace` (embedded in another page): an accepted test stays on that page and its result renders there; otherwise the standard test address carries the claim. */
export function TestForm({ configuration, draft, ownerId, client, retainedId, configurationPanel, advancedCollapsed = false, inPlace = false }: { configuration: AgentTestConfiguration; configurationPanel?: ReactNode; draft: AgentDraft; ownerId: string; client: AgentRuntimeTestClient; retainedId: string | null; advancedCollapsed?: boolean; inPlace?: boolean }) {
  const [persistence] = useState(() => { try { return { store: new AgentTestPendingStore(sessionStorage), error: '' }; } catch { return { store: null, error: '浏览器无法保留测试申请标识，不能提交测试；请恢复会话存储后重新读取。' }; } });
  const store = persistence.store;
  const [restored] = useState(() => { if (!store) return { pending: null, error: persistence.error }; try { return { pending: store.load(ownerId, configuration.version.id), error: '' }; } catch (reason) { return { pending: null, error: errorText(reason) }; } });
  const [input, setInput] = useState(''), [channel, setChannel] = useState<'web' | 'h5'>(restored.pending?.channel ?? testChannels(configuration.channels)[0] ?? 'web');
  const [claim, setClaim] = useState<AgentTestClaim>(), [result, setResult] = useState<AgentTestReadback>();
  const [error, setError] = useState(restored.error), [busy, setBusy] = useState(false);
  const active = useRef(true), request = useRef<PendingAgentTest | null>(restored.pending), readSequence = useRef(0), inFlight = useRef(false), generation = useRef(accessToken.snapshot());
  const current = () => active.current && generation.current === accessToken.snapshot();
  const claimId = retainedId ?? claim?.id ?? restored.pending?.claimId;
  const lastState = useRef<string | undefined>(undefined);
  const observe = (state: string) => {
    const before = lastState.current;
    lastState.current = state;
    if (before !== undefined && ['requested', 'accepted', 'routing'].includes(before) && !['requested', 'accepted', 'routing'].includes(state)) agentTestSignal.notify(configuration.version.id);
  };
  useEffect(() => { active.current = true; return () => { active.current = false; }; }, []);
  useEffect(() => {
    if (!claimId) return;
    let valid = true; const sequence = ++readSequence.current;
    void client.read(claimId, configuration, ownerId).then(value => { if (valid && sequence === readSequence.current && active.current && generation.current === accessToken.snapshot()) { setClaim(value.claim); setResult(value); observe(value.state); setInput(value.claim.input); setChannel(value.claim.channel); } }, reason => { if (valid && sequence === readSequence.current && active.current && generation.current === accessToken.snapshot()) setError(errorText(reason)); });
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
      store.accepted(pending, saved.id); setClaim(saved); lastState.current = 'requested'; agentTestSignal.notify(configuration.version.id);
      if (!inPlace) navigate(testingHref(configuration.version.agent_id, 'version=' + configuration.version.id + '&claim=' + saved.id));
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
    try { const value = await client.read(claimId, configuration, ownerId); if (current() && sequence === readSequence.current) { setClaim(value.claim); setResult(value); observe(value.state); setInput(value.claim.input); setChannel(value.claim.channel); } }
    catch (reason) { if (current()) setError(errorText(reason)); }
    finally { inFlight.current = false; if (current()) setBusy(false); }
  }
  const oldPending = request.current && !request.current.claimId && (request.current.revision !== configuration.revision || request.current.digest !== configuration.digest);
  const newTest = () => navigate(testingHref(configuration.version.agent_id, 'version=' + configuration.version.id + '&new_test=' + randomId()));
  const beginNewTest = () => {
    if (!store) { setError(persistence.error); return; }
    try { const pending = store.load(ownerId, configuration.version.id); if (!pending || pending.key === result?.claim.key && (!pending.claimId || pending.claimId === result.claim.id)) store.clear(ownerId, configuration.version.id); newTest(); }
    catch (reason) { setError(errorText(reason)); }
  };
  const debugCard = <Card title="调试工作台"><p>智能体版本 {configuration.version.id}</p><p>配置 {configuration.id} · 修订 {configuration.revision}</p>
    {draft.revision !== configuration.version.revision && <Alert tone="amber">当前选择为历史冻结修订 {configuration.version.revision}，不代表当前草稿修订 {draft.revision}。</Alert>}
    <Field label="测试渠道"><Select value={channel} disabled={!!request.current || !!claimId || busy} onChange={event => setChannel(event.target.value as 'web' | 'h5')}>{testChannels(configuration.channels).map(item => <option key={item} value={item}>{displayAgentChannel(item)}</option>)}</Select></Field>
    <Field label="测试输入"><Textarea value={input} maxLength={16000} disabled={!!claimId || busy} onChange={event => setInput(event.target.value)} /></Field>
    <p>当前平台用户 <HumanAccountPeople ids={[ownerId]} enabled={current()} />；执行独立核验当前权限。</p>
    {request.current && !claimId && <Alert tone="amber">已保留同一申请 {request.current.key}。刷新后请重新输入原文核对；本地只保存输入摘要，没有保存输入明文。</Alert>}
    {oldPending && <Alert tone="amber">未知申请固定在旧配置修订 {request.current?.revision}，不能自动用于当前修订 {configuration.revision}。<Button variant="secondary" disabled={busy} onClick={() => { if (!store) return; try { store.retainForNewConfiguration(configuration, ownerId); newTest(); } catch (reason) { setError(errorText(reason)); } }}>保留旧申请并开始当前配置测试</Button></Alert>}
    {!claimId && <Button busy={busy} disabled={!input.trim() || !!restored.error || !!oldPending} onClick={() => void submit()}>{request.current ? '核对同一测试申请' : '确认提交智能体测试'}</Button>}
    {claimId && <><Button variant="secondary" busy={busy} onClick={() => void refresh()}>读取测试证据</Button><Button variant="secondary" disabled={busy || !result} onClick={beginNewTest}>开始新测试</Button></>}
    {error && <Alert tone="red">{displayAgentError(error)}</Alert>}
  </Card>;
  const detailCards = <><Card title="测试证据详情">
    {result?.session && !result.resultId && <Alert tone="amber" title={result.session.reason === 'no_query_call' ? '智能体没有调用查询能力' : result.session.reason === 'query_error' ? '查询调用没有成功' : '智能体正在处理'}>{result.session.reason === 'no_query_call' ? '本次没有产生发布证据：智能体只回复了文字，没有调用所选查询能力。' : result.session.reason === 'query_error' ? '本次没有产生发布证据：查询调用返回了错误。' : '处理完成后这里会显示结果。'}{result.session.reply && <p>智能体回复：{result.session.reply}</p>}</Alert>}
    {result ? <><Alert tone={result.state === 'passed' && result.matches ? 'green' : 'amber'} title={displayAgentTestState(result.state)}>{result.matches ? '证据与当前配置一致' : '配置已变化，原证据不能证明当前配置通过'}</Alert><p>测试申请 {result.claim.id}</p><p>固定版本 {result.claim.versionId}</p>{result.resultId && <><p>结果 {result.resultId}</p><p>证据摘要 {result.resultHash}</p><p>仅覆盖本次所选查询。</p></>}<p>模型证据：{displayAgentModelEvidence(result.claim.modelEvidence)}</p></> : <Empty title={claimId ? '等待读取保留证据' : '等待测试申请'}  />}
    <Alert tone="amber">仅测试所选查询，不覆盖纯操作。缺少执行器或模型时无法测试；合成结果须另做真实验证。</Alert>
  </Card><AvailabilityPanel configuration={configuration} result={result} client={client} ownerId={ownerId} externalReferenceAllowed={!claimId && !request.current} /></>;
  const chat = <DataQaTestAndChat configuration={configuration} resultId={result?.state === 'passed' && result.matches ? result.resultId : undefined} channel={channel} />;
  if (advancedCollapsed) return <><div className="stack agent-test-column">{chat}<details className="advanced-section"><summary>手动调试与高级操作</summary><div className="stack">{configurationPanel}{debugCard}{detailCards}</div></details></div></>;
  return <><div className="stack agent-test-column">{configurationPanel}{debugCard}{chat}</div><div className="stack agent-test-column">{detailCards}</div></>;
}

type AvailabilityProps = { configuration: AgentTestConfiguration; result?: AgentTestReadback; client: AgentRuntimeTestClient; ownerId: string; externalReferenceAllowed?: boolean };
export function AvailabilityPanel(props: AvailabilityProps) {
  const config = props.configuration;
  return <AvailabilityControls key={[props.ownerId, config.version.id, config.id, config.revision, config.digest].join(':')} {...props} />;
}

export function AvailabilityControls({ configuration, result, client, ownerId, externalReferenceAllowed = true }: AvailabilityProps) {
  const read = useCallback(() => client.availability(configuration), [client, configuration]), state = useRuntimeRead(read);
  const [journal] = useState(() => new AgentAvailabilityJournal());
  const [initial] = useState(() => { try { return { pending: journal.read(ownerId, configuration), error: '' }; } catch (reason) { return { pending: undefined, error: errorText(reason) }; } });
  const [saved, setSaved] = useState<AgentTestAvailability>(), [error, setError] = useState(''), [notice, setNotice] = useState(''), [busy, setBusy] = useState(false);
  const [storageError, setStorageError] = useState(initial.error), [retained, setRetained] = useState(initial.pending);
  const [externalId, setExternalId] = useState(''), [confirmed, setConfirmed] = useState(false);
  const pending = useRef(initial.pending), active = useRef(true), inFlight = useRef(false), generation = useRef(accessToken.snapshot());
  const current = () => active.current && generation.current === accessToken.snapshot();
  useEffect(() => { active.current = true; return () => { active.current = false; }; }, []);
  const availability = saved ?? state.data;
  const ownChange = useRef(false);
  const announce = () => { ownChange.current = true; try { agentTestSignal.notify(configuration.version.id); } finally { ownChange.current = false; } };
  const reloadRead = state.reload;
  useEffect(() => agentTestSignal.subscribe(configuration.version.id, () => { if (ownChange.current) return; setSaved(undefined); reloadRead(); }), [configuration.version.id, reloadRead]);
  // A verified mutation/readback supersedes the earlier initial GET, including its error.
  // Explicit refresh drops saved below, so a subsequent denial still closes both controls.
  const loading = saved === undefined && state.loading, readError = saved === undefined ? state.error : undefined;
  const ready = !loading && !readError && availability !== undefined && !storageError;
  const localPassed = result?.state === 'passed' && result.matches && !!result.resultId && !!result.resultHash;
  let validExternal = false;
  try { validExternal = platformId(externalId.trim()) === externalId.trim(); } catch { /* Unsaved input is not a result reference. */ }
  const knowledgeOnly = isKnowledgeOnly(configuration.version);
  const canDeploy = ready && !retained && !busy && (knowledgeOnly || (result ? localPassed : externalReferenceAllowed && validExternal && confirmed));
  function retain(record: AgentAvailabilityPending | undefined) { pending.current = record; if (current()) setRetained(record); }
  function settle(record: AgentAvailabilityPending) {
    try { journal.clear(record, configuration); retain(journal.read(ownerId, configuration)); }
    catch (reason) {
      try { retain(journal.read(ownerId, configuration)); } catch { /* Keep the last lock if storage cannot be read. */ }
      if (current()) setStorageError(errorText(reason));
      throw reason;
    }
  }
  async function enableKnowledgeOnly() {
    if (inFlight.current || !current() || !canDeploy || pending.current) return;
    inFlight.current = true; setBusy(true); setError(''); setNotice('');
    try {
      const value = await client.deployWithoutResult(configuration, availability ?? null, ownerId);
      if (current()) { setSaved(value); setNotice('已保存：测试入口启用 · 修订 ' + value.revision); }
      announce();
    } catch (reason) { if (current()) setError(errorText(reason)); }
    finally { inFlight.current = false; if (current()) setBusy(false); }
  }
  async function change(kind: 'deploy' | 'disable', recover = false) {
    if (kind === 'deploy' && !recover && knowledgeOnly) { await enableKnowledgeOnly(); return; }
    if (inFlight.current || !current() || storageError || !recover && (pending.current || !ready || kind === 'deploy' && !canDeploy || kind === 'disable' && !availability?.enabled)) return;
    inFlight.current = true; setBusy(true); setError(''); setNotice('');
    let action: AgentAvailabilityPending | undefined;
    try {
      if (recover) { action = journal.read(ownerId, configuration); retain(action); }
      else {
        const reference = kind === 'deploy' ? result ? agentDeploymentReference(configuration, result) : { resultId: platformId(externalId.trim()), lineage: null } : { resultId: availability!.resultId, lineage: { resultHash: availability!.resultHash, claimId: availability!.claimId, claimHash: availability!.claimHash, modelHash: availability!.modelHash } };
        action = journal.begin(ownerId, configuration, kind, availability ?? null, reference); retain(action); setConfirmed(false);
      }
      if (!action) return;
      if (action.revision !== configuration.revision || action.digest !== configuration.digest) throw new Error('配置已变化；原启停请求仍保留，不能借用到当前配置或重复提交。');
      const value = action.operation === 'deploy'
        ? await (recover ? client.recoverDeployReference(configuration, action.previous?.revision ?? 0, action.reference, ownerId) : result ? client.deploy(configuration, action.previous, result) : client.deployReference(configuration, action.previous?.revision ?? 0, action.reference, ownerId))
        : await (recover ? client.recoverDisable(configuration, action.previous!) : client.disable(configuration, action.previous!));
      if (value.actorId !== ownerId) throw new Error('可用性回执的操作者不匹配；原请求继续待核实。');
      settle(action);
      announce();
      if (current()) { setSaved(value); setExternalId(''); setNotice((recover ? '已读到匹配的当前状态：' : '已保存：') + (value.enabled ? '测试入口启用' : '测试入口停用') + ' · 修订 ' + value.revision); }
    } catch (reason) {
      if (action && !recover && !agentWriteUncertain(reason)) { try { settle(action); } catch { /* A different or unreadable journal remains locked. */ } }
      if (!action) { try { retain(journal.read(ownerId, configuration)); } catch (storage) { setStorageError(errorText(storage)); } }
      if (current()) { setConfirmed(false); setError(errorText(reason)); }
    } finally { inFlight.current = false; if (current()) setBusy(false); }
  }
  return <Card title="测试入口可用性"><p>请提供当前配置的通过结果。</p>
    {loading ? <Skeleton /> : readError ? <Alert tone="red">{displayAgentError(readError)}</Alert> : availability ? <><p>保存的状态：{availability.enabled ? '已启用测试入口' : '已停用测试入口'} · 可用性修订 {availability.revision}</p><p>配置修订 {availability.configurationRevision} · 结果 {availability.resultId}</p>{!availability.matches && <Alert tone="amber">启用记录对应旧配置，当前入口尚未确认可用。仍可停用。</Alert>}</> : <p>尚无测试入口启用记录</p>}

    {knowledgeOnly && <Alert tone="green">这个智能体只装配了知识库，无需能力测试即可启用。</Alert>}
    {!knowledgeOnly && !result && !retained && externalReferenceAllowed && <><Field label="已有通过结果 ID"><Input value={externalId} maxLength={36} disabled={busy || !!storageError} onChange={event => { setExternalId(event.target.value); setConfirmed(false); }} /></Field>
      <p>可填写测试者提供的结果 ID。</p>
      <Checkbox checked={confirmed} disabled={!ready || busy || !validExternal} label="已核对版本、配置与测试结果，确认启用测试入口" onChange={event => setConfirmed(event.target.checked)} /></>}
    {!knowledgeOnly && !result && !externalReferenceAllowed && <Alert tone="amber">已有测试申请，请先读取原申请结果。</Alert>}
    {!knowledgeOnly && result && !localPassed && <Alert tone="amber">尚无匹配的通过结果，不能启用测试入口。</Alert>}
    <div className="actions spaced"><Button busy={busy} disabled={!canDeploy} onClick={() => void change('deploy')}>确认启用测试入口</Button><Button variant="danger" disabled={!ready || !availability?.enabled || !!retained || busy} onClick={() => void change('disable')}>确认停用测试入口</Button></div>
    {notice && !storageError && <Alert>{notice}</Alert>}{error && <Alert tone="red">{displayAgentError(error)}</Alert>}{storageError && <Alert tone="red">{storageError}</Alert>}
    {retained && <><Alert tone="amber">操作结果待核实；保留结果 ID {retained.reference.resultId}。只读取原请求对应状态，不重复发送启停。</Alert><Button busy={busy} disabled={!!storageError} onClick={() => void change(retained.operation, true)}>读取本次可用性结果</Button></>}
    <Button variant="secondary" disabled={busy} onClick={() => { setSaved(undefined); setNotice(''); state.reload(); }}>重新读取可用性</Button>
  </Card>;
}
