import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { AgentDataSpaces } from './AgentDataSpaces';
import { AgentDataQa } from './AgentDataQa';
import { accessToken } from '../data/access';
import { AgentAssemblyClient, agentFreezePrerequisites, type AgentBusinessGroup, type AgentDraft, type BaseCapability } from '../data/agent-assembly';
import { agentWriteUncertain } from '../data/agent-runtime-test';
import { DataError } from '../data/contracts';
import { platform } from '../data/service';
import { Alert, Badge, Button, Card, Checkbox, Empty, ErrorState, Input, Modal, PageHeader, Skeleton } from '../ui/components';
import { navigate } from '../ui/router';
import { ContentClient } from '../data/content';
import { ModelGovernanceClient } from '../data/model-governance';
import { displayAgentChannel } from './agent-display';
import { AgentBaseCapabilities } from './AgentBaseCapabilities';
import { AgentConfigurationEditor } from './AgentConfigurationEditor';
import { AgentKnowledgePicker, type KnowledgeReference } from './AgentKnowledgePicker';
import { AgentTabs } from './BusinessAgentShared';
import { displayBusinessCapabilityKind } from './business-display';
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
  const [baseCatalogue, setBaseCatalogue] = useState<BaseCapability[]>([]);
  const [models, setModels] = useState<{ id: string; revision: number; name: string }[]>([]);
  const [error, setError] = useState(''), [notice, setNotice] = useState('');
  const [loading, setLoading] = useState(true), [busy, setBusy] = useState(false);
  const [openOnRead] = useState(() => new URLSearchParams(location.search).get('choose_business') === '1');
  const [dialog, setDialog] = useState(openOnRead ? 'business' : ''), [query, setQuery] = useState(''), [selection, setSelection] = useState<string[]>([]);
  const [sequence, setSequence] = useState(0), [offset, setOffset] = useState(0);
  const [catalogueReady, setCatalogueReady] = useState(false), [uncertain, setUncertain] = useState(false), [knowledgeNames, setKnowledgeNames] = useState<Record<string, string>>({});
  const active = useRef(true), inFlight = useRef(false), seeded = useRef(false);
  const current = () => active.current && accessToken.snapshot() === generation;
  useEffect(() => {
    active.current = true;
    let valid = true;
    void client.get(id).then(saved => {
      if (valid && active.current && accessToken.snapshot() === generation) { setDraft(saved); setOffset(0); setError(''); setLoading(false); setUncertain(false); }
    }).catch(reason => { if (valid && active.current && accessToken.snapshot() === generation) { setError(messageOf(reason)); setLoading(false); } });
    return () => { valid = false; active.current = false; };
  }, [client, id, generation, sequence]);
  useEffect(() => {
    let valid = true;
    setCatalogueReady(false); seeded.current = false;
    void client.businesses().then(catalogue => {
      if (valid && accessToken.snapshot() === generation) { setGroups(catalogue); setCatalogueReady(true); }
    }).catch(reason => { if (valid && accessToken.snapshot() === generation) setError(messageOf(reason)); });
    return () => { valid = false; };
  }, [client, generation, sequence]);
  useEffect(() => {
    if (!openOnRead || !draft || !catalogueReady || seeded.current) return;
    seeded.current = true;
    setSelection(groups.filter(group => group.capabilities.some(capability => draft.configuration.publication_ids.includes(capability.publicationId))).map(group => group.key));
  }, [openOnRead, draft, catalogueReady, groups]);
  useEffect(() => {
    let valid = true;
    void client.baseCapabilities().then(items => { if (valid && accessToken.snapshot() === generation) setBaseCatalogue(items); }).catch(() => undefined);
    return () => { valid = false; };
  }, [client, generation]);
  useEffect(() => {
    let valid = true;
    void new ModelGovernanceClient(platform.http).models().then(rows => { if (valid && accessToken.snapshot() === generation) setModels(rows.filter(row => !row.disabled && row.configuration.type === 'Chat').map(row => ({ id: row.id, revision: row.selected_revision, name: row.configuration.name }))); }).catch(() => undefined);
    return () => { valid = false; };
  }, [generation]);
  const knowledgeCount = draft?.configuration.extra_knowledge.length ?? 0;
  useEffect(() => {
    if (!knowledgeCount) return;
    let valid = true;
    void (async () => {
      const content = new ContentClient(platform.http), names: Record<string, string> = {};
      let next: number | null = 0;
      for (let page = 0; next !== null && page < 10; page += 1) { const result: Awaited<ReturnType<ContentClient['page']>> = await content.page(next); for (const asset of result.items) names[asset.id] = asset.name; next = result.next_offset; }
      if (valid) setKnowledgeNames(names);
    })().catch(() => undefined);
    return () => { valid = false; };
  }, [knowledgeCount, generation]);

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
    if (keys && !catalogueReady) throw new DataError('validation', '业务目录仍在读取，请稍后再试；不会静默移除未知引用');
    if (keys && unknown.length) throw new DataError('validation', '当前目录尚未读取全部已装配引用，请继续读取目录；不会静默移除未知引用');
    let exactGroups = groups;
    if (keys) {
      const exact = await client.exactBusinesses(groups.filter(group => keys.includes(group.key)));
      exactGroups = groups.map(group => exact.find(item => item.key === group.key) ?? group);
    }
    const configuration = keys ? client.selectBusinesses(draft.configuration, exactGroups, keys) : draft.configuration;
    const saved = await client.save(draft.id, draft.revision, configuration);
    if (current()) { setDraft(saved); setDialog(''); setNotice('已保存当前修订'); }
  });
  const saveConfiguration = (change: Partial<AgentDraft['configuration']>, done: string) => run(async () => {
    try {
      const saved = await client.save(draft.id, draft.revision, { ...draft.configuration, ...change });
      if (current()) { setDraft(saved); setDialog(''); setNotice(done + '已保存当前修订 ' + saved.revision + '；请重新冻结后测试。'); }
    } catch (reason) { if (current() && agentWriteUncertain(reason)) setUncertain(true); throw reason; }
  });
  const knowledge = draft.configuration.extra_knowledge;
  const channels = draft.configuration.channel_intent;
  const toggleChannel = (channel: 'web' | 'h5' | 'wechat', checked: boolean) => void saveConfiguration({ channel_intent: checked ? [...channels, channel] : channels.filter(item => item !== channel) }, '');
  const more = () => run(async () => {
    const nextOffset = offset + 100, next = await client.businesses(100, nextOffset);
    if (current()) {
      setGroups(previous => [...new Map([...previous, ...next].map(group => [group.key, group])).values()]);
      setOffset(nextOffset);
    }
  });
  return <div className="formal-workspace agent-assembly">
    <PageHeader title={draft.configuration.name} description="装配已发布业务与知识。"
      actions={<><Button variant="secondary" disabled={busy} onClick={() => navigate('/agents/' + id + '/testing?revision=' + draft.revision)}>测试草稿</Button><Button variant="secondary" busy={busy} disabled={prerequisites.length > 0} onClick={() => void run(async () => { const version = await client.freeze(id, draft.revision); if (current()) navigate('/agents/' + id + '/testing?version=' + version.id); })}>冻结用于测试</Button><Button busy={busy} onClick={() => void save()}>保存草稿</Button></>} />
    <AgentTabs id={id} view="builder" />
    {error && <Alert tone="red">{error}</Alert>}{notice && <Alert>{notice}</Alert>}
    <Alert title={draft.configuration.name + ' · 草稿修订 ' + draft.revision}>{selected.length} 个业务 / {owned.size} 个已发布业务能力</Alert>
    <div className="formal-three">
      <Card title="业务 / 能力选择"><Input aria-label="搜索已发布业务" placeholder="搜索已发布业务…" value={query} onChange={event => setQuery(event.target.value)} />
        {!catalogueReady ? <div className="spaced"><Skeleton rows={4} /></div> : <div className="stack spaced agent-bounded-list" tabIndex={0} role="region" aria-label="业务与能力列表">{searched.map(group => <div className={'formal-choice ' + (selected.includes(group) ? '' : 'formal-business-unselected')} key={group.key}>
          <Checkbox label={group.name} checked={selected.includes(group)} disabled /><small>固定版本 {group.versionId} · 修订 {group.revision} · {group.capabilities.length} 个能力</small>
          {group.capabilities.map(capability => <p key={capability.publicationId}><Checkbox label={capability.name} checked={owned.has(capability.publicationId)} disabled /></p>)}
        </div>)}</div>}<Button variant="secondary" className="spaced" disabled={busy || !catalogueReady} onClick={openBusiness}>添加已有业务</Button>
        <Button variant="secondary" className="spaced" busy={busy} disabled={!catalogueReady} onClick={() => void more()}>继续读取目录</Button>
      </Card>
      <Card title="能力地图" actions={<Button variant="secondary" disabled={!catalogueReady || !selected.length} onClick={() => setDialog('map')}>全屏预览</Button>}>
        <div className="projection-root spaced">{draft.configuration.name}</div>{!catalogueReady ? <Skeleton rows={3} /> : <div className="formal-map agent-map-row">{selected.map(group => <article key={group.key} tabIndex={0} role="region" aria-label={'业务能力 ' + group.name}><h3>{group.name}</h3>
          {group.capabilities.filter(capability => owned.has(capability.publicationId)).map(capability => <p key={capability.publicationId}>{capability.name} · {displayBusinessCapabilityKind(capability.kind)}</p>)}
          <small>业务版本 {group.versionId}</small></article>)}</div>}
        {!owned.size && catalogueReady && <Empty title="尚未装配业务" description="选择已发布业务与明确版本。" action={<Button disabled={busy} onClick={openBusiness}>添加已有业务</Button>} />}
        <div className="actions spaced"><Button variant="secondary" onClick={() => navigate('/agents/' + id + '/capabilities')}>预览权限矩阵</Button></div>
      </Card>
      <div className="agent-side">
      <Card title="资料库"><AgentDataSpaces selected={draft.configuration.data_spaces ?? []} disabled={busy || uncertain} onChange={next => void saveConfiguration({ data_spaces: next }, '')} /></Card>
      <Card title="问数能力"><AgentDataQa selected={draft.configuration.data_qa_models ?? []} disabled={busy || uncertain} onChange={next => void saveConfiguration({ data_qa_models: next }, '')} /></Card>
      {baseCatalogue.length > 0 && <Card title="基础能力"><AgentBaseCapabilities configuration={draft.configuration} catalogue={baseCatalogue} disabled={busy || uncertain} onChange={next => void saveConfiguration({ base_capabilities: next }, '')} /></Card>}
      <Card title="知识与模型">
        <div className="agent-config-row"><strong>交互指令</strong><p className={draft.configuration.instruction ? 'agent-config-text' : 'muted'}>{draft.configuration.instruction || '尚未填写'}</p><Button variant="secondary" disabled={busy || uncertain} onClick={() => setDialog('configuration')}>编辑</Button></div>
        <div className="agent-config-row"><strong>知识库</strong>
          {knowledge.length ? <div className="agent-chips">{knowledge.map(item => <span className="agent-chip" key={item.resource_id + ':' + item.version}><Badge>{knowledgeNames[item.resource_id] ?? item.resource_id.slice(0, 8)}</Badge>
            <Button variant="secondary" disabled={busy || uncertain} aria-label={'移除知识库 ' + (knowledgeNames[item.resource_id] ?? item.resource_id)} onClick={() => void saveConfiguration({ extra_knowledge: knowledge.filter(row => row !== item) }, '')}>移除</Button></span>)}</div>
            : <p className="muted">未选择知识库（业务流程自带的资料由业务管理）</p>}
          <Button variant="secondary" disabled={busy || uncertain} onClick={() => setDialog('knowledge')}>选择知识库</Button></div>
        <div className="agent-config-row"><strong>模型</strong>
          <select aria-label="选择模型" value={draft.configuration.model ? draft.configuration.model.resource_id + '@' + draft.configuration.model.version : ''} disabled={busy || uncertain} onChange={event => { const [resource_id, version] = event.target.value.split('@'); if (resource_id) void saveConfiguration({ model: { resource_id, version } }, ''); }}>
            <option value="">{draft.configuration.model_policy && !draft.configuration.model ? '模型（旧版策略）· 请选择模型' : '请选择模型'}</option>
            {models.map(row => <option key={row.id} value={row.id + '@' + row.revision}>{row.name}</option>)}
          </select>
          {draft.configuration.model_policy && !draft.configuration.model && <p className="muted">模型（旧版策略）：{draft.configuration.model_policy.resource_id.slice(0, 8)} · 版本 {draft.configuration.model_policy.version}（只读，选择模型后改为直接选用）</p>}</div>
        <div className="agent-config-row"><strong>渠道</strong><div>{(['web', 'h5', 'wechat'] as const).map(channel => <Checkbox key={channel} label={displayAgentChannel(channel)} checked={channels.includes(channel)} disabled={busy || uncertain || (channels.includes(channel) && channels.length === 1)} onChange={event => toggleChannel(channel, event.target.checked)} />)}</div></div>
        {uncertain && <Alert tone="amber" title="保存结果待核查">不能重复提交。请读取最新草稿后再明确操作。<Button variant="secondary" className="spaced" onClick={() => { setLoading(true); setSequence(value => value + 1); }}>读取最新草稿</Button></Alert>}
      </Card>
      <Card title="装配检查"><div className="stack">{prerequisites.map(issue => <Alert key={issue} tone="amber">{issue}</Alert>)}{!!draft.configuration.extra_knowledge.length && <Alert tone="amber">补充知识需通过版本与访问验证。</Alert>}
        <Alert title="业务版本" tone={!catalogueReady || unknown.length ? 'amber' : 'green'}>{!catalogueReady ? '业务目录读取中' : unknown.length ? unknown.length + ' 个引用未读取，请继续读取目录' : selected.length + ' 个业务版本'}</Alert>

        <Alert title="知识依赖">业务必需知识由源业务管理。</Alert>
      </div></Card>
      </div>
    </div>

    {dialog === 'configuration' && <AgentConfigurationEditor initial={draft} client={client} onClose={() => setDialog('')} onSaved={value => { if (current()) { setDraft(value); setDialog(''); setNotice('已保存当前修订 ' + value.revision + '；请重新冻结后测试。'); } }} />}
    <Modal open={dialog === 'map'} title="能力地图" scrollBody onClose={() => setDialog('')} footer={<Button variant="secondary" onClick={() => setDialog('')}>关闭</Button>}>
      <div className="agent-map-full">{selected.map(group => <article key={group.key}><h3>{group.name}</h3>
        {group.capabilities.filter(capability => owned.has(capability.publicationId)).map(capability => <p key={capability.publicationId}>{capability.name} · {displayBusinessCapabilityKind(capability.kind)}</p>)}
        <small>业务版本 {group.versionId}</small></article>)}</div>
    </Modal>
    {dialog === 'knowledge' && <AgentKnowledgePicker selected={knowledge} busy={busy} onClose={() => { if (!busy) setDialog(''); }} onConfirm={(next: KnowledgeReference[]) => void saveConfiguration({ extra_knowledge: next }, '')} />}
    <Modal open={dialog === 'business'} title="选择业务与版本" onClose={() => { if (!busy) setDialog(''); }} dismissible={!busy}
      footer={<><Button variant="secondary" disabled={busy} onClick={() => setDialog('')}>取消</Button><Button disabled={unknown.length > 0} busy={busy} onClick={() => void save([...selection])}>应用业务选择</Button></>}>
      <p className="muted">选择已发布业务与版本。</p>
      <Alert title={'已选择 ' + selection.length + ' 个业务'}>{groups.filter(group => selection.includes(group.key)).map(group => group.name + ' / ' + group.versionId).join('、')}</Alert>
      <Input className="spaced" aria-label="搜索业务名称、业务ID、发布版本" placeholder="搜索业务名称、业务ID、发布版本…" value={query} disabled={busy} onChange={event => setQuery(event.target.value)} />
      <div className="stack spaced">{searched.map(group => <div className="formal-choice" key={group.key}><Checkbox label={group.name + ' / ' + group.versionId + ' · ' + group.capabilities.length + ' 项能力'}
        checked={selection.includes(group.key)} disabled={busy || !group.selectable} onChange={event => setSelection(previous => event.target.checked ? [...previous, group.key] : previous.filter(key => key !== group.key))} />
        {!group.selectable && <small>当前发布或依赖不可用，不能新增装配。</small>}</div>)}</div>

      {error && <Alert tone="red">{error}</Alert>}
    </Modal>
  </div>;
}
