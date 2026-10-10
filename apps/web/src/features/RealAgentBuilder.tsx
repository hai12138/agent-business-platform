import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { accessToken } from '../data/access';
import { AgentAssemblyClient, agentFreezePrerequisites, type AgentBusinessGroup, type AgentDraft } from '../data/agent-assembly';
import { DataError } from '../data/contracts';
import { platform } from '../data/service';
import { Alert, Button, Card, Checkbox, Empty, ErrorState, Input, Modal, PageHeader, Skeleton } from '../ui/components';
import { navigate } from '../ui/router';
import { AgentConfigurationEditor } from './AgentConfigurationEditor';
import { AgentTabs } from './BusinessAgentShared';
import './business-agent.css';

const messageOf = (reason: unknown) => reason instanceof Error ? reason.message : '操作失败，输入已保留';

/** Formal A03/A05 authoring; publication IDs and draft revisions come only from public S5 APIs. */
export function RealAgentBuilder({ id }: { id: string }) {
  const generation = useSyncExternalStore(accessToken.subscribe, accessToken.snapshot, accessToken.snapshot);
  return <BuilderSession key={id + ':' + generation} id={id} generation={generation} />;
}

function BuilderSession({ id, generation }: { id: string; generation: number }) {
  const [client] = useState(() => new AgentAssemblyClient(platform.http));
  const [draft, setDraft] = useState<AgentDraft>();
  const [groups, setGroups] = useState<AgentBusinessGroup[]>([]);
  const [error, setError] = useState(''), [notice, setNotice] = useState('');
  const [loading, setLoading] = useState(true), [busy, setBusy] = useState(false);
  const [openOnRead] = useState(() => new URLSearchParams(location.search).get('choose_business') === '1');
  const [dialog, setDialog] = useState(openOnRead ? 'business' : ''), [query, setQuery] = useState(''), [selection, setSelection] = useState<string[]>([]);
  const [sequence, setSequence] = useState(0), [offset, setOffset] = useState(0);
  const active = useRef(true), inFlight = useRef(false);
  const current = () => active.current && accessToken.snapshot() === generation;
  useEffect(() => {
    active.current = true;
    let valid = true;
    void Promise.all([client.get(id), client.businesses()]).then(([saved, catalogue]) => {
      if (valid && active.current && accessToken.snapshot() === generation) {
        setDraft(saved); setGroups(catalogue); setOffset(0); setError(''); setLoading(false);
        if (openOnRead) setSelection(catalogue.filter(group => group.capabilities.some(capability => saved.configuration.publication_ids.includes(capability.publicationId))).map(group => group.key));
      }
    }).catch(reason => { if (valid && active.current && accessToken.snapshot() === generation) { setError(messageOf(reason)); setLoading(false); } });
    return () => { valid = false; active.current = false; };
  }, [client, id, generation, sequence, openOnRead]);

  const run = async (operation: () => Promise<void>) => {
    if (inFlight.current || !current()) return;
    inFlight.current = true; setBusy(true); setError(''); setNotice('');
    try { await operation(); }
    catch (reason) { if (current()) setError(messageOf(reason)); }
    finally { inFlight.current = false; if (current()) setBusy(false); }
  };
  if (loading) return <Skeleton />;
  if (!draft) return <ErrorState message={error} onRetry={() => { setLoading(true); setSequence(value => value + 1); }} />;
  const prerequisites = agentFreezePrerequisites(draft.configuration);
  const owned = new Set(draft.configuration.publication_ids);
  const selected = groups.filter(group => group.capabilities.some(capability => owned.has(capability.publicationId)));
  const unknown = draft.configuration.publication_ids.filter(identifier => !groups.some(group => group.capabilities.some(capability => capability.publicationId === identifier)));
  const searched = groups.filter(group => (group.name + ' ' + group.businessId + ' ' + group.versionId).toLowerCase().includes(query.toLowerCase()));
  const openBusiness = () => { setSelection(selected.map(group => group.key)); setQuery(''); setNotice(''); setDialog('business'); };
  const save = (keys?: readonly string[]) => run(async () => {
    if (keys && unknown.length) throw new DataError('validation', '当前目录尚未读取全部已装配引用，请继续读取目录；不会静默移除未知引用');
    const configuration = keys ? client.selectBusinesses(draft.configuration, groups, keys) : draft.configuration;
    const saved = await client.save(draft.id, draft.revision, configuration);
    if (current()) { setDraft(saved); setDialog(''); setNotice('已保存当前修订'); }
  });
  const more = () => run(async () => {
    const nextOffset = offset + 100, next = await client.businesses(100, nextOffset);
    if (current()) {
      setGroups(previous => [...new Map([...previous, ...next].map(group => [group.key, group])).values()]);
      setOffset(nextOffset);
    }
  });
  return <div className="formal-workspace agent-assembly">
    <PageHeader title={draft.configuration.name} description="以 Business 为入口，装配 Published Business Capability，形成可测试、可发布的 Agent。"
      actions={<><Button variant="secondary" disabled={busy} onClick={() => navigate('/testing?agent=' + id + '&revision=' + draft.revision)}>测试草稿</Button><Button variant="secondary" busy={busy} disabled={prerequisites.length > 0} onClick={() => void run(async () => { const version = await client.freeze(id, draft.revision); if (current()) navigate('/testing?agent=' + id + '&version=' + version.id); })}>冻结用于 TEST</Button><Button busy={busy} onClick={() => void save()}>保存草稿</Button></>} />
    <AgentTabs id={id} view="builder" />
    {error && <Alert tone="red">{error}</Alert>}{notice && <Alert>{notice}</Alert>}
    <Alert title={draft.configuration.name + ' · 草稿修订 ' + draft.revision}>{selected.length} 个 Business / {owned.size} 个 Published Business Capability · 歧义与无匹配必须澄清</Alert>
    <div className="formal-three">
      <Card title="Business / Capability 选择"><Input aria-label="搜索已发布业务" placeholder="搜索已发布业务…" value={query} onChange={event => setQuery(event.target.value)} />
        <div className="stack spaced">{searched.map(group => <div className={'formal-choice ' + (selected.includes(group) ? '' : 'formal-business-unselected')} key={group.key}>
          <Checkbox label={group.name} checked={selected.includes(group)} disabled /><small>固定版本 {group.versionId} · 修订 {group.revision} · {group.capabilities.length} 个能力</small>
          {group.capabilities.map(capability => <p key={capability.publicationId}><Checkbox label={capability.name} checked={owned.has(capability.publicationId)} disabled /></p>)}
        </div>)}</div><Button variant="secondary" className="spaced" disabled={busy} onClick={openBusiness}>添加已有业务</Button>
        <Button variant="secondary" className="spaced" busy={busy} onClick={() => void more()}>继续读取目录</Button>
      </Card>
      <Card title="能力地图"><p className="muted">实际装配 Published Business Capability；不会自动给最终用户授予任何权限。</p>
        <div className="projection-root spaced">{draft.configuration.name}</div><div className="formal-map">{selected.map(group => <article key={group.key}><h3>{group.name}</h3>
          {group.capabilities.filter(capability => owned.has(capability.publicationId)).map(capability => <p key={capability.publicationId}>{capability.name} · {capability.kind}</p>)}
          <small>Business Version {group.versionId}</small></article>)}</div>
        {!owned.size && <Empty title="尚未装配业务" description="选择已发布 Business 与明确版本。" action={<Button disabled={busy} onClick={openBusiness}>添加已有业务</Button>} />}
        <Card title="意图路由"><p>过滤 Agent / Channel / Permission / State 后，歧义与无匹配进行最小必要澄清。</p><p className="muted spaced">写操作必须经过独立 Human 确认，模型文本不是业务事实。</p></Card>
        <h3 className="spaced">知识与模型</h3><p>交互 Instructions：{draft.configuration.instruction || '尚未填写'}</p><Button variant="secondary" disabled={busy} onClick={() => setDialog('configuration')}>交互与固定引用</Button><p>Extra Knowledge 固定引用 {draft.configuration.extra_knowledge.length} 项</p>
        <p>{draft.configuration.model_policy ? '固定模型策略 ' + draft.configuration.model_policy.resource_id + ' / ' + draft.configuration.model_policy.version : '模型策略尚未配置'}</p>
        <div className="actions spaced"><Button variant="secondary" onClick={() => navigate('/agents/' + id + '/model-policy')}>配置模型策略</Button><Button variant="secondary" onClick={() => navigate('/agents/' + id + '/capabilities')}>预览权限矩阵</Button></div>
      </Card>
      <Card title="装配检查"><div className="stack">{prerequisites.map(issue => <Alert key={issue} tone="amber">{issue}</Alert>)}{!!draft.configuration.extra_knowledge.length && <Alert tone="amber">Extra Knowledge 引用可保存与冻结；当前 TEST 尚不能解析知识引用，测试与启用会被阻塞。</Alert>}
        <Alert title="业务版本" tone={unknown.length ? 'amber' : 'green'}>{unknown.length ? unknown.length + ' 个引用待继续读取目录，禁止静默移除' : selected.length + ' 个精确 Business Version；不使用 latest'}</Alert>
        <Alert title="能力依赖" tone={selected.some(group => !group.selectable) ? 'amber' : 'blue'}>当前目录只代表读取时的可用性，冻结、TEST 与执行仍独立复核。</Alert>
        <Alert title="知识依赖">Business Required Knowledge 由源 Business 管理，不在 Agent 覆盖。</Alert>
        <Alert title="角色与权限">装配、冻结与测试均不自动授予业务执行权。</Alert>
        <Alert title="意图冲突" tone="amber">多个候选必须明确选择，不猜第一个；无匹配需澄清。</Alert>
        <p className="muted">草稿不是已启用入口；冻结与 TEST 证据也不是 PROD 发布。</p>
      </div></Card>
    </div>
    <Alert title="装配产物">Capability、Instruction、Extra Knowledge、Model Policy 与依赖版本形成不可变 Agent Version；修改草稿不会重写历史。</Alert>
    {dialog === 'configuration' && <AgentConfigurationEditor initial={draft} client={client} onClose={() => setDialog('')} onSaved={value => { if (current()) { setDraft(value); setDialog(''); setNotice('已保存当前修订 ' + value.revision + '；请重新冻结后测试。'); } }} />}
    <Modal open={dialog === 'business'} title="选择业务与版本" onClose={() => { if (!busy) setDialog(''); }} dismissible={!busy}
      footer={<><Button variant="secondary" disabled={busy} onClick={() => setDialog('')}>取消</Button><Button disabled={unknown.length > 0} busy={busy} onClick={() => void save([...selection])}>应用业务选择</Button></>}>
      <p className="muted">以已发布 Business 为入口选择，并锁定其 Published Business Capability Version；应用后更新当前 Agent Draft。</p>
      <Alert title={'已选择 ' + selection.length + ' 个 Business'}>{groups.filter(group => selection.includes(group.key)).map(group => group.name + ' / ' + group.versionId).join('、')}</Alert>
      <Input className="spaced" aria-label="搜索业务名称、业务ID、发布版本" placeholder="搜索业务名称、业务ID、发布版本…" value={query} disabled={busy} onChange={event => setQuery(event.target.value)} />
      <div className="stack spaced">{searched.map(group => <div className="formal-choice" key={group.key}><Checkbox label={group.name + ' / ' + group.versionId + ' · ' + group.capabilities.length + ' 项能力'}
        checked={selection.includes(group.key)} disabled={busy || !group.selectable} onChange={event => setSelection(previous => event.target.checked ? [...previous, group.key] : previous.filter(key => key !== group.key))} />
        {!group.selectable && <small>当前发布或依赖不可用，不能新增装配。</small>}</div>)}</div>
      <Alert title="装配变更预览">整组选择固定版本能力；取消不保存；任何选择不会自动加角色或扩大权限。</Alert>
      {error && <Alert tone="red">{error}</Alert>}
    </Modal>
  </div>;
}
