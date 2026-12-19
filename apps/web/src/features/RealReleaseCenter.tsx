import { copyText } from '../data/clipboard';
import { formatDateTime } from '../ui/datetime';
import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { access, accessToken, platformId } from '../data/access';
import { AgentAssemblyClient, type FrozenAgentVersion } from '../data/agent-assembly';
import { agentWriteUncertain } from '../data/agent-runtime-test';
import { DataError, HttpResponseError } from '../data/contracts';
import { platform } from '../data/service';
import { WechatQr } from './WechatQr';
import { ROUTING_GATE_PERCENT, checkLabels, releaseErrorMessage, ReleaseCenterClient, ReleaseJournal, requestHash, type Candidate, type Channel, type ChannelConfig, type ChannelKind, type Check, type Deployment, type Environment, type Operation, type Page, type Pending, type Preflight, type Receipt, type Source, type TestPage } from '../data/release-center';
import { AgentTabs } from './BusinessAgentShared';
import { Alert, Badge, Button, Card, Checkbox, Empty, ErrorState, Field, Input, Modal, PageHeader, Radio, Select, Skeleton, Table, Textarea } from '../ui/components';
import { PeoplePicker } from './EntryPickers';
import { accountName } from '../data/account-labels';
import { useAccountLabels } from '../ui/use-account-labels';
import { BusinessTestPublicationClient } from '../data/business-test-publication';
import { publicationReader, resolveCapabilityNames } from '../data/release-capability-names';
import { Link, useLocation } from '../ui/router';
import { AgentReleaseOverview } from './AgentReleaseOverview';
import { ReleaseWizard } from './ReleaseWizard';
import { randomId } from '../data/webcrypto';
import './release-overview.css';
import './release-center.css';

const labels: Record<Operation, string> = { capture: '准备发布候选', preflight: '运行发布预检', promote: '发布版本', pause: '暂停版本', resume: '恢复版本', disable: '停用版本', rollback: '回滚渠道入口', channel_create: '新增渠道', channel_update: '保存渠道', channel_verify: '验证渠道', channel_bind: '绑定发布版本' };
export const OFFERED_KINDS: readonly ChannelKind[] = ['web', 'h5', 'wechat'];
const channelNames: Record<ChannelKind, string> = { web: '网页端', h5: '移动网页端', wechat: '微信', wecom: '企业微信', feishu: '飞书', api: 'API' };
const stateNames = { enabled: '测试入口已启用', disabled: '已停用', stale: '配置待重验', unavailable: '待启用', active: '可用', paused: '已暂停' };
const short = (s: string) => s.slice(0, 8);
const time = (s: string) => formatDateTime(s);
const errorText = releaseErrorMessage;
interface Draft { operation: Operation; target: string | null; name: string; fields: Record<string, unknown> }
export const NO_ENABLED_ENTRY = '这个智能体还没有启用的测试入口，请先在『测试』里配置测试入口';
/** The agent's current enabled test entry: the enabled one on the highest version revision. */
export const currentTestEntry = <T extends { state: string; version: { agent_id: string; revision: number } }>(items: readonly T[], agentId: string): T | undefined =>
  items.filter(x => x.version.agent_id === agentId && x.state === 'enabled').sort((a, b) => b.version.revision - a.version.revision)[0];

export function RealReleaseCenter({ view = 'overview', agentId }: { view?: string; agentId?: string }) {
  const generation = useSyncExternalStore(accessToken.subscribe, accessToken.sessionSnapshot, accessToken.sessionSnapshot);
  const filter = new URLSearchParams(useLocation().split('?')[1]).get('agent');
  const agentFilter = !agentId && view !== 'overview' && filter ? filter : undefined;
  return <ReleaseSession key={generation + ':' + (agentId ?? '') + ':' + (agentFilter ?? '')} view={view} agentId={agentId} agentFilter={agentFilter} />;
}
const SCOPED_PAGE_CAP = 20;

function ReleaseSession({ view, agentId, agentFilter }: { view: string; agentId?: string; agentFilter?: string }) {
  const scope = agentId ?? agentFilter;
  const [scopeTruncated, setScopeTruncated] = useState(false);
  const [frozen, setFrozen] = useState<FrozenAgentVersion[]>(), [frozenError, setFrozenError] = useState('');
  useEffect(() => {
    if (!agentFilter || view !== 'versions') return;
    let live = true;
    void new AgentAssemblyClient(platform.http).versions(agentFilter).then(value => { if (live) setFrozen(value); }, reason => { if (live) setFrozenError(reason instanceof Error ? reason.message : '智能体版本读取失败'); });
    return () => { live = false; };
  }, [agentFilter, view]);
  const everyPage = async <T,>(fetchPage: (offset: number) => Promise<Page<T>>, agentOf: (item: T) => string, join: (page: Page<T>, items: T[]) => Page<T>): Promise<Page<T>> => {
    const items: T[] = [];
    let next: number | null = 0, last: Page<T> | undefined, pages = 0;
    while (next !== null && pages < SCOPED_PAGE_CAP) { last = await fetchPage(next); items.push(...last.items.filter(item => agentOf(item) === scope)); next = last.next_offset; pages += 1; }
    if (next !== null) setScopeTruncated(true);
    return join(last as Page<T>, items);
  };
  const [client] = useState(() => new ReleaseCenterClient(platform.http));
  const [journal] = useState(() => new ReleaseJournal(localStorage));
  const [actor, setActor] = useState(''), [tests, setTests] = useState<TestPage>(), [testError, setTestError] = useState('');
  const environment: Environment = 'TEST';
  const [offset, setOffset] = useState(0), [pageOffsets, setPageOffsets] = useState({ candidate: 0, deployment: 0, channel: 0 });
  const [candidates, setCandidates] = useState<Page<Candidate>>(), [deployments, setDeployments] = useState<Page<Deployment>>(), [channels, setChannels] = useState<Page<Channel>>();
  const [managementErrors, setManagementErrors] = useState<Record<string, string>>({}), [load, setLoad] = useState(0), [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState(''), [selectedChannel, setSelectedChannel] = useState(''), [compare, setCompare] = useState(['', '']);
  const [pending, setPending] = useState<Pending>(), [locked, setLocked] = useState(''), [receipt, setReceipt] = useState<Receipt>(), [preflight, setPreflight] = useState<Preflight>();
  const [draft, setDraft] = useState<Draft>(), [reason, setReason] = useState(''), [confirmed, setConfirmed] = useState(false), [busy, setBusy] = useState(false), [notice, setNotice] = useState('');
  const [channelEditor, setChannelEditor] = useState<Channel | 'new'>(), [history, setHistory] = useState<Channel[]>(), [historyError, setHistoryError] = useState('');
  const [capabilityNames, setCapabilityNames] = useState<ReadonlyMap<string, string>>(new Map());
  const live = useRef(true), serial = useRef(0), submitting = useRef(false);
  const tokenEpoch = useRef(accessToken.sessionSnapshot());
  const current = () => live.current && tokenEpoch.current === accessToken.sessionSnapshot() && accessToken.checkAvailability();
  const refresh = () => setLoad(n => n + 1);
  useEffect(() => { live.current = true; return () => { live.current = false; }; }, []);
  useEffect(() => {
    if (!preflight) return;
    const capabilities = candidates?.items.find(x => x.id === preflight.candidate_id)?.source.version.capabilities ?? [];
    let active = true;
    void resolveCapabilityNames(capabilities, publicationReader(id => platform.http.businesses.versions(id), new BusinessTestPublicationClient(platform.http)))
      .then(names => { if (active && live.current) setCapabilityNames(names); });
    return () => { active = false; };
  }, [preflight]);
  useEffect(() => { let active = true; void access.session().then(s => { if (!active || !current()) return; if (s.subject_type !== 'human') throw new DataError('permission', '需要人员账号'); setActor(s.subject_id); try { setPending(journal.read(s.subject_id)); } catch { setLocked('原请求记录无法核实，请保留记录并联系管理员。'); } }).catch(e => { if (active && current()) setLocked(errorText(e)); }); return () => { active = false; }; }, [journal]);
  useEffect(() => {
    const generation = ++serial.current; setLoading(true); setTests(undefined); setTestError(''); setCandidates(undefined); setDeployments(undefined); setChannels(undefined); setManagementErrors({});
    const valid = () => current() && serial.current === generation;
    const read = async <T,>(key: string, request: Promise<T>, save: (value: T) => void) => { try { const value = await request; if (valid()) save(value); } catch (e) { if (valid()) { if (key === 'test') setTestError(errorText(e)); else setManagementErrors(old => ({ ...old, [key]: errorText(e) })); } } };
    setScopeTruncated(false);
    const plain = (page: Page<unknown>, items: unknown[]) => ({ ...page, items, next_offset: null });
    void Promise.all([
      read('test', scope ? (everyPage(next => client.tests(next), item => item.version.agent_id, (page, items) => ({ ...page, items, next_offset: null, version_count: items.length, enabled_count: items.filter(item => item.state === 'enabled').length })) as Promise<TestPage>) : client.tests(offset), setTests),
      read('candidate', scope ? everyPage(next => client.candidates(environment, next), item => item.source.version.agent_id, plain as never) : client.candidates(environment, pageOffsets.candidate), setCandidates),
      read('deployment', scope ? everyPage(next => client.deployments(environment, next), item => item.agent_id, plain as never) : client.deployments(environment, pageOffsets.deployment), setDeployments),
      read('channel', scope ? everyPage(next => client.channels(environment, next), item => item.agent_id, plain as never) : client.channels(environment, pageOffsets.channel), setChannels)]).finally(() => { if (valid()) setLoading(false); });
  }, [client, environment, offset, pageOffsets, load]);
  useEffect(() => { let active = true; setHistory(undefined); setHistoryError(''); if (selectedChannel) void client.history(selectedChannel).then(value => { if (active && current()) setHistory(value); }).catch(e => { if (active && current()) setHistoryError(errorText(e)); }); return () => { active = false; }; }, [client, selectedChannel, load]);
  const disabled = !actor || !!pending || !!locked || busy;
  const deployment = deployments?.items.find(x => x.id === selected) ?? deployments?.items[0];
  const channel = channels?.items.find(x => x.id === selectedChannel);
  const prepare = (operation: Operation, target: string | null, name: string, fields: Record<string, unknown>) => { setDraft({ operation, target, name, fields }); setReason(''); setConfirmed(false); setNotice(''); };
  async function complete(result: Receipt, original: Pending) {
    if (!current()) return;
    journal.clear(original); setPending(undefined); setReceipt(result); setDraft(undefined); setChannelEditor(undefined); setNotice(''); refresh();
    if (result.operation === 'preflight') { try { const report = await client.preflight(result.result_id); if (current()) setPreflight(report); } catch (e) { if (current()) setNotice('预检已记录；' + errorText(e)); } }
  }
  async function submit() {
    if (!draft || disabled || !confirmed || !reason.trim() || submitting.current) return;
    submitting.current = true; setBusy(true); setNotice(''); let original: Pending | undefined;
    try {
      const key = randomId(), body = { ...draft.fields, idempotency_key: key, reason: reason.trim(), confirmed: true };
      original = { actor, key, operation: draft.operation, target: draft.target, hash: await requestHash(draft.operation, draft.target, body) };
      if (!current()) return; journal.begin(original); setPending(original);
      await complete(await client.submit(original, body), original);
    } catch (e) { if (current()) { if (original && !agentWriteUncertain(e)) { try { journal.clear(original); setPending(undefined); } catch { setLocked('原请求记录无法核实'); } } setNotice(errorText(e)); } }
    finally { submitting.current = false; if (current()) setBusy(false); }
  }
  async function recover() { if (!pending || busy) return; setBusy(true); setNotice(''); try { await complete(await client.recover(pending), pending); } catch (e) { if (current()) setNotice(e instanceof HttpResponseError && e.status === 404 ? '暂未找到原回执，保留待核实状态。' : errorText(e)); } finally { if (current()) setBusy(false); } }
  const move = (kind: keyof typeof pageOffsets, n: number) => setPageOffsets(old => ({ ...old, [kind]: n }));
  const paginator = (kind: keyof typeof pageOffsets, page: Page<unknown> | undefined) => scope ? null : <Pagination offset={pageOffsets[kind]} next={page?.next_offset} onChange={n => move(kind, n)} />;
  const explicitId = typeof window === 'undefined' ? null : new URLSearchParams(window.location.search).get('configuration');
  // An agent's release tab opens the wizard for its current enabled test entry (highest version revision).
  const currentEntry = agentId && !explicitId ? currentTestEntry(tests?.items ?? [], agentId) : undefined;
  const preselectedId = explicitId ?? currentEntry?.configuration.id ?? null;
  const preselected = explicitId ? tests?.items.find(x => x.configuration.id === explicitId) : undefined;
  const sources = [...(tests?.items ?? []).map(x => ({ id: x.version.id, source: x })), ...(candidates?.items ?? []).map(x => ({ id: x.source.version.id, source: x.source }))].filter((row, i, all) => all.findIndex(x => x.id === row.id) === i);
  const versionName = (id: string) => { const version = sources.find(x => x.id === id)?.source.version; return version ? version.configuration.name + ' · r' + version.revision : short(id); };
  const deploymentName = (id: string) => { const value = deployments?.items.find(x => x.id === id); return value ? versionName(value.agent_version_id) : short(id); };
  const left = sources.find(x => x.id === compare[0])?.source, right = sources.find(x => x.id === compare[1])?.source;
  return <div className="formal-workspace release-center">
    <PageHeader title="发布与运行" actions={<><Button variant="secondary" busy={loading} onClick={refresh}>刷新</Button></>} />
    {agentId && <AgentTabs id={agentId} view="releases" />}
    {agentId && <p className="muted"><Link href={'/releases/channels?agent=' + agentId}>渠道配置</Link> · <Link href={'/releases/versions?agent=' + agentId}>版本对比</Link></p>}
    {agentFilter && <Alert tone="blue">仅显示这个智能体{view === 'versions' ? '的全部冻结版本' : '的渠道'}。<Link href={'/agents/' + agentFilter + (view === 'versions' ? '/versions' : '/releases')}>返回智能体{view === 'versions' ? '版本' : '发布'}</Link> · <Link href={'/releases/' + view}>查看全部智能体</Link></Alert>}
    {locked && <Alert tone="red">{locked}</Alert>}
    {pending && <Alert tone="amber" title={labels[pending.operation] + (busy ? ' · 处理中' : ' · 待核实')}><p>请求 {short(pending.key)}</p>{!busy && <Button variant="secondary" onClick={() => void recover()}>核实原请求</Button>}</Alert>}
    {notice && <Alert tone="amber">{notice}</Alert>}
    {receipt && <Alert tone="green" title={labels[receipt.operation] + '已记录'}>回执 {short(receipt.id)} · {time(receipt.recorded_at)}<span className="muted"> 当前状态见下方列表</span>{receipt.operation === 'preflight' && <Button variant="ghost" onClick={() => void client.preflight(receipt.result_id).then(report => { if (current()) setPreflight(report); }).catch(e => { if (current()) setNotice(errorText(e)); })}>查看原预检</Button>}</Alert>}
    {view === 'overview' && <>
      {preselectedId && <ReleaseWizard key={preselectedId} configurationId={preselectedId} onChanged={refresh} />}
      {agentId && !explicitId && tests && !currentEntry && <Alert tone="amber">{NO_ENABLED_ENTRY}</Alert>}
      <AgentReleaseOverview client={client} journal={journal} actor={actor} deployments={deployments?.items ?? []} channels={channels?.items ?? []} candidates={candidates?.items ?? []} tests={tests?.items ?? []} truncated={scopeTruncated} disabled={disabled} onChanged={refresh} />
      <details className="advanced-section spaced"><summary>高级（发布记录）</summary>
      <div className="release-overview-metrics spaced">{[['测试版本 · 本页', tests?.version_count], ['测试已启用 · 本页', tests?.enabled_count], ['部署 · 本页', deployments?.items.length], ['可用部署 · 本页', deployments?.items.filter(x => x.state === 'active').length], ['已启用渠道 · 本页', channels?.items.filter(x => x.enabled).length]].map(([label, value]) => <Card key={String(label)}><small>{label}</small><p className="metric-value">{value ?? '—'}</p></Card>)}</div>
      <div className="release-overview-layout"><div className="stack"><Card title="发布部署">{managementErrors.deployment ? <ErrorState message={managementErrors.deployment} onRetry={refresh} /> : !deployments ? <Skeleton /> : <><Table rows={deployments.items} rowKey={x => x.id} columns={[{ key: 'name', title: '版本', render: x => <button className="link-button" onClick={() => setSelected(x.id)}>{versionName(x.agent_version_id)}</button> }, { key: 'state', title: '状态', render: x => <Badge>{stateNames[x.state]}</Badge> }, { key: 'time', title: '更新时间', render: x => time(x.changed_at) }]} />{paginator('deployment', deployments)}</>}</Card>
      <Card title="测试入口启用记录">{testError ? <ErrorState message={testError} onRetry={refresh} /> : !tests ? <Skeleton /> : <>{preselected && <Alert tone="blue" title="来自发布前检查">已选择 {preselected.version.configuration.name} · r{preselected.version.revision}；{preselected.state === 'enabled' ? '请在下方该行点击“准备候选”。' : '该配置的测试入口尚未启用，不能准备候选。'}</Alert>}<Table rows={tests.items} rowKey={x => x.configuration.id} columns={[{ key: 'name', title: '智能体 / 版本', render: x => <Link href={'/agents/' + x.version.agent_id}>{x.version.configuration.name} · r{x.version.revision}</Link> }, { key: 'state', title: '状态', render: x => <Badge>{stateNames[x.state]}</Badge> }, { key: 'action', title: '操作', render: x => <div className="actions"><Button variant="ghost" disabled={disabled || !candidates || x.state !== 'enabled'} onClick={() => prepare('capture', null, x.version.configuration.name + ' r' + x.version.revision, { configuration_id: x.configuration.id, expected_configuration_revision: x.configuration.revision, expected_availability_revision: x.availability!.revision, environment })}>准备候选</Button><Link href={'/agents/' + x.version.agent_id + '/testing'}>配置与测试</Link></div> }]} /><Pagination offset={offset} next={tests.next_offset} onChange={setOffset} /><small className="muted">更新于 {time(tests.observed_at)}</small></>}</Card></div>
      <Card title="部署详情">{deployment ? <div className="stack"><dl className="release-overview-details"><dt>版本</dt><dd>{versionName(deployment.agent_version_id)}</dd><dt>内容摘要</dt><dd>{deployment.content_hash}</dd><dt>状态</dt><dd>{stateNames[deployment.state]}</dd><dt>当前绑定渠道</dt><dd>{channels ? channels.items.filter(x => x.deployment_id === deployment.id).map(x => x.configuration.name).join('、') || '本页无绑定渠道' : '—'}</dd></dl><div className="actions release-overview-actions"><Button disabled={disabled || deployment.state === 'disabled'} onClick={() => prepare(deployment.state === 'active' ? 'pause' : 'resume', deployment.id, versionName(deployment.agent_version_id), { expected_revision: deployment.revision })}>{deployment.state === 'paused' ? '恢复' : '暂停'}</Button><Button variant="danger" disabled={disabled || deployment.state === 'disabled'} onClick={() => prepare('disable', deployment.id, versionName(deployment.agent_version_id), { expected_revision: deployment.revision })}>停用</Button></div><Link href="/releases/channels">渠道绑定与回滚</Link></div> : <Empty title="选择发布部署" />}</Card>
      <aside><Card title="发布候选">{managementErrors.candidate ? <ErrorState message={managementErrors.candidate} onRetry={refresh} /> : !candidates ? <Skeleton /> : <><div className="stack">{candidates.items.map(x => <article key={x.id}><strong>{x.source.version.configuration.name} · r{x.source.version.revision}</strong><p className="muted">{short(x.id)}</p><Button variant="secondary" disabled={disabled} onClick={() => prepare('preflight', x.id, x.source.version.configuration.name, {})}>预检</Button></article>)}</div>{!candidates.items.length && <Empty title="暂无发布候选" />}{paginator('candidate', candidates)}</>}</Card></aside></div>
      </details>
    </>}
    {view === 'versions' && <Card title="比较固定版本" className="spaced"><div className="grid-2">{['原版本', '目标版本'].map((label, i) => <Field label={label} key={label}><Select value={compare[i]} onChange={e => setCompare(old => old.map((v, j) => j === i ? e.target.value : v))}><option value="">选择版本</option>{agentFilter ? [...(frozen ?? [])].sort((a, b) => b.revision - a.revision).map(v => { const usable = sources.some(x => x.id === v.id); return <option key={v.id} value={v.id} disabled={!usable}>{v.configuration.name} r{v.revision} · {short(v.id)}{usable ? '' : '（无测试入口或候选，不能对比）'}</option>; }) : sources.map(x => <option key={x.id} value={x.id}>{x.source.version.configuration.name} r{x.source.version.revision} · {short(x.id)}</option>)}</Select></Field>)}</div>{frozenError && <Alert tone="amber">{frozenError}</Alert>}{testError && <ErrorState message={testError} onRetry={refresh} />}{managementErrors.candidate && <Alert tone="amber">{managementErrors.candidate}</Alert>}{left && right ? <VersionComparison left={left} right={right} /> : <Empty title="选择两个版本查看差异" />}<Pagination offset={offset} next={tests?.next_offset} onChange={setOffset} /></Card>}
    {view === 'channels' && <div className="release-channel-layout spaced"><Card title="渠道" actions={<Button disabled={disabled || !channels} onClick={() => setChannelEditor('new')}>新增渠道</Button>}>{managementErrors.channel ? <ErrorState message={managementErrors.channel} onRetry={refresh} /> : !channels ? <Skeleton /> : <><Table rows={channels.items} rowKey={x => x.id} columns={[{ key: 'name', title: '渠道', render: x => <button className="link-button" onClick={() => setSelectedChannel(x.id)}>{x.configuration.name}</button> }, { key: 'type', title: '类型', render: x => channelNames[x.configuration.settings.kind] }, { key: 'target', title: '当前版本', render: x => x.deployment_id ? deploymentName(x.deployment_id) : '未绑定' }, { key: 'state', title: '状态', render: x => x.enabled ? '已启用' : '未启用' }]} />{paginator('channel', channels)}</>}<div className="actions spaced"><Link href="/portal">Web 入口</Link><Link href="/h5">H5 入口</Link></div></Card>
      <Card title={channel ? channel.configuration.name + ' · r' + channel.revision : '渠道详情'}>{channel ? <div className="stack"><dl className="release-overview-details"><dt>受众</dt><dd>{channel.configuration.settings.audience === 'visitor' ? '访客（公开链接，无需登录）' : <AudienceNames ids={channel.configuration.audience_user_ids} />}</dd><dt>回调地址</dt><dd>{channel.configuration.callback_url ?? '—'}</dd></dl><Checks checks={channel.verification_checks} />{channel.configuration.settings.audience === 'visitor' && <VisitorLink id={channel.id} enabled={channel.enabled} />}<div className="actions"><Button variant="secondary" disabled={disabled} onClick={() => setChannelEditor(channel)}>编辑配置</Button><Button disabled={disabled} onClick={() => prepare('channel_verify', channel.id, channel.configuration.name, { expected_revision: channel.revision })}>验证渠道</Button><Button variant="secondary" disabled={disabled || !channel.deployment_id} onClick={() => prepare('channel_update', channel.id, channel.configuration.name + (channel.enabled ? ' · 停用入口' : ' · 启用入口'), { expected_revision: channel.revision, configuration: channel.configuration, enabled: !channel.enabled })}>{channel.enabled ? '停用入口' : '启用入口'}</Button></div>
      <h3>切换发布版本</h3>{managementErrors.deployment ? <Alert tone="amber">{managementErrors.deployment}</Alert> : <div className="stack">{deployments?.items.filter(d => d.agent_id === channel.agent_id && d.state === 'active').map(d => <div className="release-route-choice" key={d.id}><span>{versionName(d.agent_version_id)} · {short(d.id)}</span><Button variant="secondary" disabled={disabled || d.id === channel.deployment_id} onClick={() => prepare('channel_bind', channel.id, channel.configuration.name + ' → ' + versionName(d.agent_version_id), { expected_revision: channel.revision, deployment_id: d.id, expected_deployment_revision: d.revision })}>绑定</Button>{history?.some(h => h.deployment_id === d.id) && <Button variant="secondary" disabled={disabled || d.id === channel.deployment_id} onClick={() => prepare('rollback', channel.id, channel.configuration.name + ' → ' + versionName(d.agent_version_id), { expected_revision: channel.revision, deployment_id: d.id, expected_deployment_revision: d.revision })}>回滚</Button>}</div>)}{paginator('deployment', deployments)}</div>}<h3>绑定历史</h3>{historyError ? <ErrorState message={historyError} onRetry={refresh} /> : <div className="release-history">{history?.slice().reverse().map(h => <p key={h.revision}>r{h.revision} · {h.deployment_id ? deploymentName(h.deployment_id) : '未绑定'} · {time(h.changed_at)}</p>)}</div>}</div> : <Empty title="选择渠道查看配置" />}</Card></div>}
    <Modal open={!!preflight} title="发布预检" onClose={() => setPreflight(undefined)} scrollBody footer={preflight && <Button disabled={disabled || !preflight.checks.length || preflight.checks.some(x => !x.passed)} onClick={() => { prepare('promote', preflight.candidate_id, short(preflight.candidate_id), { preflight_id: preflight.id }); setPreflight(undefined); }}>发布该版本</Button>}>{preflight && <><p>候选 {short(preflight.candidate_id)} · {time(preflight.checked_at)}</p><Checks checks={preflight.checks} names={capabilityNames} businessIds={[...new Set((candidates?.items.find(x => x.id === preflight.candidate_id)?.source.version.capabilities ?? []).map(item => item.business_id))]} /></>}</Modal>
    <Modal open={!!draft} title={draft ? labels[draft.operation] : ''} dismissible={!busy} onClose={() => setDraft(undefined)} scrollBody footer={<><Button variant="secondary" disabled={busy} onClick={() => setDraft(undefined)}>关闭</Button>{pending ? <Button busy={busy} onClick={() => void recover()}>{busy ? '处理中' : '核实原请求'}</Button> : <Button disabled={disabled || !confirmed || !reason.trim()} busy={busy} onClick={() => void submit()}>确认{draft ? labels[draft.operation] : ''}</Button>}</>}>{draft && <div className="stack"><strong>{draft.name}</strong><p>{draft.target ? short(draft.target) : '新建'}</p>{['pause', 'disable', 'rollback', 'channel_bind'].includes(draft.operation) && <p>仅影响新会话入口，已有会话和工单保留原版本。</p>}<Field label="操作理由" required><Textarea maxLength={2000} value={reason} disabled={busy || !!pending} onChange={e => setReason(e.target.value)} /></Field><Checkbox label="已核对目标与变更" checked={confirmed} disabled={busy || !!pending} onChange={e => setConfirmed(e.target.checked)} />{notice && <Alert tone="amber">{notice}{draft.operation === 'channel_bind' && channel && <p><Link href={'/agents/' + channel.agent_id + '/testing'}>配置与测试</Link></p>}</Alert>}{pending && !busy && !notice && <Alert tone="amber">结果待核实，请读取原请求回执。</Alert>}</div>}</Modal>
    {channelEditor && <ChannelEditor key={typeof channelEditor === 'string' ? channelEditor : channelEditor.id} channel={channelEditor === 'new' ? undefined : channelEditor} sources={sources.map(x => x.source)} onClose={() => setChannelEditor(undefined)} onSave={(agent, config) => { if (channelEditor === 'new') prepare('channel_create', null, config.name, { agent_id: agent, environment, configuration: config }); else prepare('channel_update', channelEditor.id, config.name, { expected_revision: channelEditor.revision, configuration: config, enabled: false }); setChannelEditor(undefined); }} />}
  </div>;
}
export function RoutingGateDetail({ check, businessIds, names = new Map() }: { check: Check; businessIds: readonly string[]; names?: ReadonlyMap<string, string> }) {
  const uncovered = check.uncovered_publication_ids ?? [];
  return <small className="muted">
    {check.rate_percent === null || check.rate_percent === undefined ? ' · 该智能体版本还没有已完成的自动测试' : ' · 通过率 ' + check.rate_percent + '%（需达到 ' + ROUTING_GATE_PERCENT + '%）· 测试时间 ' + (check.observed_at ? time(check.observed_at) : '—')}
    {uncovered.length > 0 && ' · 未覆盖能力：' + uncovered.map(id => names.get(id) ?? short(id)).join('、')}
    {check.has_negative === false && ' · 缺少反例'}
    {!!check.manual_passed && ' · 人工通过 ' + check.manual_passed + ' 条'}
    {businessIds.map(id => <span key={id}> · <Link href={'/testing/businesses/' + id}>去业务测试页</Link></span>)}
  </small>;
}
function Checks({ checks, businessIds = [], names }: { checks: Check[]; businessIds?: readonly string[]; names?: ReadonlyMap<string, string> }) { return checks.length ? <div className="stack">{checks.map((c, i) => <div className="release-check" key={i}><span>{checkLabels[c.code] ?? c.code}{c.source_id && <small className="muted"> · {short(c.source_id)}</small>}{c.code === 'routing_evaluation_passed' && <RoutingGateDetail check={c} businessIds={businessIds} names={names} />}</span><Badge tone={c.passed ? 'green' : 'amber'}>{c.passed ? '通过' : '待完善'}</Badge></div>)}</div> : <Empty title="尚未验证" />; }
function Pagination({ offset, next, onChange }: { offset: number; next?: number | null; onChange: (n: number) => void }) { return <div className="actions spaced"><Button variant="ghost" disabled={!offset} onClick={() => onChange(Math.max(0, offset - 20))}>上一页</Button><small>第 {Math.floor(offset / 20) + 1} 页</small><Button variant="ghost" disabled={next === null || next === undefined} onClick={() => next !== null && next !== undefined && onChange(next)}>下一页</Button></div>; }
function VersionComparison({ left, right }: { left: Source; right: Source }) {
  const projection = (s: Source) => ({ '版本': 'r' + s.version.revision, '摘要': s.version.integrity_hash, '说明': s.version.configuration.description, '指令': s.version.configuration.instruction, '模型策略': s.version.configuration.model_policy ? s.version.configuration.model_policy.resource_id + '@' + s.version.configuration.model_policy.version : '继承', '业务能力': s.version.capabilities.map(x => x.business_id + '/' + x.capability_id + '@' + x.capability_version + ' · ' + x.digest).join('\n'), '附加知识': s.version.configuration.extra_knowledge.map(x => x.resource_id + '@' + x.version).join('\n') || '无', '渠道': s.version.configuration.channel_intent.join('、') });
  const a = projection(left), b = projection(right); return <Table rows={Object.keys(a) as (keyof typeof a)[]} rowKey={key => key} columns={[{ key: 'field', title: '项目', render: key => key }, { key: 'before', title: '原版本', render: key => <span className="release-snapshot">{a[key]}</span> }, { key: 'after', title: '目标版本', render: key => <span className={'release-snapshot ' + (a[key] === b[key] ? '' : 'release-changed')}>{b[key]}</span> }]} />;
}
/** Empty means the channel follows the agent entry's audience; a narrowed audience needs people. */
export function channelAudience(narrow: boolean, people: readonly string[]): string[] {
  if (!narrow) return [];
  if (!people.length) throw new Error('请至少选择一位人员');
  const ids = people.map(value => platformId(value).toLowerCase());
  if (new Set(ids).size !== ids.length) throw new Error('人员不能重复');
  return ids;
}
export function AudienceNames({ ids }: { ids: readonly string[] }) {
  const labels = useAccountLabels(ids.slice(0, 10), ids.length > 0);
  if (!ids.length) return <>与智能体入口一致</>;
  return <>{ids.map(id => accountName(id, labels)).join('、')}</>;
}
export function ChannelEditor({ channel, sources, onClose, onSave }: { channel?: Channel; sources: Source[]; onClose: () => void; onSave: (agent: string, config: ChannelConfig) => void }) {
  const [agent, setAgent] = useState(channel?.agent_id ?? sources[0]?.version.agent_id ?? '');
  const [config, setConfig] = useState<ChannelConfig>(channel?.configuration ?? { name: '', settings: { kind: 'web' }, audience_user_ids: [], callback_url: null });
  const [narrow, setNarrow] = useState(config.audience_user_ids.length > 0), [people, setPeople] = useState<string[]>([...config.audience_user_ids]), [error, setError] = useState('');
  const kind = config.settings.kind, agents = sources.filter((s, i, all) => all.findIndex(x => x.version.agent_id === s.version.agent_id) === i);
  const field = (key: keyof ChannelConfig['settings'], label: string) => <Field key={key} label={label} required><Input value={String(config.settings[key] ?? '')} onChange={e => setConfig(c => ({ ...c, settings: { ...c.settings, [key]: key === 'requests_per_minute' ? Number(e.target.value) : e.target.value } }))} /></Field>;
  function save() { try { platformId(agent); if (!config.name.trim()) throw new Error('请填写渠道名称'); const ids = channelAudience(narrow, people); if (kind !== 'web' && kind !== 'h5' && kind !== 'wechat') platformId(config.settings.credential_reference); if (kind === 'wecom' || kind === 'feishu') { platformId(config.settings.verification_reference); platformId(config.settings.encryption_reference); if (!config.settings.application_id?.trim() || kind === 'wecom' && !config.settings.corporation_id?.trim()) throw new Error('填写应用配置'); } if (kind === 'api') { platformId(config.settings.service_identity_id); if (!Number.isInteger(config.settings.requests_per_minute) || config.settings.requests_per_minute! < 1 || config.settings.requests_per_minute! > 10000) throw new Error('请求上限为每分钟 1–10000 次'); } const settings = Object.fromEntries(Object.entries(config.settings).map(([k,v]) => [k, typeof v === 'string' ? (k.endsWith('_reference') || k === 'service_identity_id' ? v.trim().toLowerCase() : v.trim()) : v])) as ChannelConfig['settings']; onSave(agent, { ...config, name: config.name.trim(), settings, audience_user_ids: ids, callback_url: config.callback_url?.trim() || null }); } catch (e) { setError(errorText(e)); } }
  return <Modal open title={channel ? '编辑渠道' : '新增渠道'} onClose={onClose} scrollBody footer={<><Button variant="secondary" onClick={onClose}>取消</Button><Button onClick={save}>下一步</Button></>}><div className="stack"><Field label="智能体" required><Select disabled={!!channel} value={agent} onChange={e => setAgent(e.target.value)}><option value="">选择智能体</option>{agents.map(s => <option key={s.version.agent_id} value={s.version.agent_id}>{s.version.configuration.name}</option>)}</Select></Field><Field label="渠道类型"><Select disabled={!!channel} value={kind} onChange={e => setConfig(c => ({ ...c, settings: { kind: e.target.value as ChannelKind }, callback_url: null }))}>{(channel ? [kind] : OFFERED_KINDS).map(id => <option key={id} value={id}>{channelNames[id]}</option>)}</Select></Field><Field label="渠道名称" required><Input maxLength={160} value={config.name} onChange={e => setConfig(c => ({ ...c, name: e.target.value }))} /></Field>{kind === 'wecom' && field('corporation_id', '企业 ID')}{(kind === 'wecom' || kind === 'feishu') && <>{field('application_id', '应用 ID')}{field('verification_reference', '验签凭据引用')}{field('encryption_reference', '加密凭据引用')}<Field label="回调地址"><Input value={config.callback_url ?? ''} onChange={e => setConfig(c => ({ ...c, callback_url: e.target.value || null }))} /></Field></>}{(kind === 'web' || kind === 'h5') && <><Checkbox label="公开链接（访客无需登录）" checked={config.settings.audience === 'visitor'} disabled={!!channel} onChange={e => { const on = e.target.checked; setConfig(c => ({ ...c, settings: { kind: c.settings.kind, ...(on ? { audience: 'visitor' as const } : {}) }, audience_user_ids: [] })); if (on) { setNarrow(false); setPeople([]); } }} />{config.settings.audience === 'visitor' && <Alert tone="amber">任何拿到链接的人都能咨询这个智能体，只回答公开知识库的内容。智能体必须已开启“对外开放”；不满足条件时不能启用。随时可以停用链接。</Alert>}</>}{kind === 'wechat' && <Alert tone="amber">启用后，智能体回复与提醒会发送到微信（腾讯）服务器。</Alert>}{kind !== 'web' && kind !== 'h5' && kind !== 'wechat' && field('credential_reference', '应用凭据引用')}{kind === 'api' && <>{field('service_identity_id', '服务身份 ID')}{field('requests_per_minute', '每分钟请求上限')}</>}<Field label="受众"><div className="stack"><Radio name="channel-audience" label="与智能体入口的使用人员一致" checked={!narrow} onChange={() => setNarrow(false)} /><Radio name="channel-audience" label="仅限部分人员" checked={narrow} onChange={() => setNarrow(true)} />{narrow && <PeoplePicker ids={people} onChange={setPeople} label="渠道受众" />}</div></Field>{channel && <p className="muted">修改配置后入口暂停，验证通过后可重新启用。</p>}{error && <Alert tone="red">{error}</Alert>}</div></Modal>;
}

/** The shareable address of a public (visitor) channel and its QR code. */
export function VisitorLink({ id, enabled }: { id: string; enabled: boolean }) {
  const link = window.location.origin + '/visit/' + id;
  const [copied, setCopied] = useState(false);
  return <div className="stack"><p><strong>公开链接</strong>{enabled ? '' : '（当前未启用，访客打开会提示“当前不可用”）'}</p>
    <Input readOnly aria-label="公开链接" value={link} />
    <div className="actions"><Button variant="secondary" onClick={() => { void copyText(link).then(setCopied); }}>{copied ? '已复制' : '复制链接'}</Button></div>
    {enabled && <WechatQr content={link} label="公开链接二维码" size={180} />}</div>;
}
