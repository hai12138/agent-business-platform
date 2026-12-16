import { formatDateTime } from '../ui/datetime';
import { useTenantColumn } from '../ui/use-tenant-column';
import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { accessToken } from '../data/access';
import { accountName } from '../data/account-labels';
import { AgentAssemblyClient, type AgentBusinessGroup, type AgentDraft, type FrozenAgentVersion } from '../data/agent-assembly';
import { ConversationRuntimeClient } from '../data/conversation-runtime';
import { DataError, HttpResponseError } from '../data/contracts';
import { platform } from '../data/service';
import { DeleteAgentDialog } from './DeleteAgentDialog';
import { Alert, Button, Card, Empty, ErrorState, Field, Input, Modal, PageHeader, Skeleton, Status, Tabs } from '../ui/components';
import { navigate } from '../ui/router';
import { useAccountLabels } from '../ui/use-account-labels';
import './business-agent.css';

const messageOf = (reason: unknown) => reason instanceof Error ? reason.message : '操作失败，输入已保留';

/** Formal A01/A04. Unsupported field semantics are readonly under CR-S5-RMD-003 A. */
export function RealAgents() {
  const generation = useSyncExternalStore(accessToken.subscribe, accessToken.snapshot, accessToken.snapshot);
  return <AgentCentreSession key={generation} generation={generation} />;
}

function AgentCentreSession({ generation }: { generation: number }) {
  const [client] = useState(() => new AgentAssemblyClient(platform.http));
  const [identity] = useState(() => new ConversationRuntimeClient(platform.http));
  const [agents, setAgents] = useState<AgentDraft[]>([]), [creator, setCreator] = useState('');
  const [selected, setSelected] = useState(''), [query, setQuery] = useState(''), [tab, setTab] = useState('overview');
  const [loading, setLoading] = useState(true), [error, setError] = useState(''), [sequence, setSequence] = useState(0);
  const [create, setCreate] = useState(() => new URLSearchParams(location.search).get('create') === '1');
  const [name, setName] = useState(''), [purpose, setPurpose] = useState(''), [createError, setCreateError] = useState('');
  const [busy, setBusy] = useState(false), [unknownCreate, setUnknownCreate] = useState(false), [removing, setRemoving] = useState(false);
  const [versions, setVersions] = useState<FrozenAgentVersion[]>([]), [groups, setGroups] = useState<AgentBusinessGroup[]>([]);
  const [factsLoading, setFactsLoading] = useState(true), [factsError, setFactsError] = useState('');
  const [factsId, setFactsId] = useState('');
  const active = useRef(true), inFlight = useRef(false);
  const current = () => active.current && accessToken.snapshot() === generation;
  const creatorLabels = useAccountLabels(creator ? [creator] : [], create && !!creator && current());
  useEffect(() => {
    active.current = true; let valid = true;
    void Promise.all([client.list(), identity.subject()]).then(([rows, subject]) => {
      if (valid && active.current && accessToken.snapshot() === generation) {
        setAgents(rows); setCreator(subject); setError(''); setLoading(false);
      }
    }).catch(reason => { if (valid && active.current && accessToken.snapshot() === generation) { setError(messageOf(reason)); setLoading(false); } });
    return () => { valid = false; active.current = false; };
  }, [client, identity, generation, sequence]);
  const rows = agents.filter(agent => (agent.configuration.name + ' ' + agent.configuration.description).toLowerCase().includes(query.toLowerCase()));
  const agent = rows.find(row => row.id === selected) ?? rows[0];
  const selectedId = agent?.id;
  useEffect(() => {
    let valid = true;
    if (!selectedId) return;
    void Promise.all([client.versions(selectedId), client.businesses()]).then(([snapshots, catalogue]) => {
      if (valid && active.current && accessToken.snapshot() === generation) {
        setVersions(snapshots); setGroups(catalogue); setFactsId(selectedId); setFactsError(''); setFactsLoading(false);
      }
    }).catch(reason => {
      if (valid && active.current && accessToken.snapshot() === generation) { setFactsId(selectedId); setFactsError(messageOf(reason)); setFactsLoading(false); }
    });
    return () => { valid = false; };
  }, [client, selectedId, generation, sequence]);
  const submit = async () => {
    if (inFlight.current || unknownCreate || !current()) return;
    if (!name.trim() || !purpose.trim()) { setCreateError('智能体名称和用途说明必填'); return; }
    inFlight.current = true; setBusy(true); setCreateError('');
    try {
      const saved = await client.create({ name: name.trim(), description: purpose.trim(), instruction: '', model_policy: null,
        publication_ids: [], extra_knowledge: [], channel_intent: ['web', 'h5'], base_capabilities: ['current_time', 'attachments', 'knowledge_search'],
        router: { mode: 'authorized_intent', ambiguous: 'clarify', no_match: 'clarify' } });
      if (!current()) return;
      if (saved.created_by !== creator || saved.revision !== 1) throw new DataError('validation', '创建响应与当前人员或初始修订不匹配，请读取目录核查');
      navigate('/agents/' + saved.id + '/builder?choose_business=1');
    } catch (reason) {
      if (current()) {
        setCreateError(messageOf(reason));
        // Create has no idempotency contract. Never automatically repeat an uncertain POST.
        if (!(reason instanceof HttpResponseError && [400, 401, 403, 404, 409, 422].includes(reason.status))) setUnknownCreate(true);
      }
    } finally { inFlight.current = false; if (current()) setBusy(false); }
  };
  const tenantColumns = useTenantColumn('agent', rows, row => row.id);
  if (loading) return <Skeleton />;
  if (!creator) return <ErrorState message={error} onRetry={() => { setLoading(true); setSequence(value => value + 1); }} />;
  const actualGroups = agent ? groups.filter(group => group.capabilities.some(cap => agent.configuration.publication_ids.includes(cap.publicationId))) : [];
  const unreadReferences = agent?.configuration.publication_ids.filter(identifier => !groups.some(group => group.capabilities.some(capability => capability.publicationId === identifier))) ?? [];
  const factsReady = agent && factsId === agent.id && !factsLoading && !factsError;
  return <div className="formal-workspace">
    <PageHeader title="智能体中心" description="管理智能体与版本。" actions={<><Button variant="secondary" disabled={!agent} onClick={() => agent && navigate('/agents/' + agent.id + '/versions')}>更多操作</Button><Button onClick={() => setCreate(true)}>创建智能体</Button></>} />
    {error && <Alert tone="red">{error}；当前显示上次已读取的目录，不能据此假定当前权限仍有效。</Alert>}
    <div className="formal-agent-list"><Card><div className="filter-bar"><Input aria-label="搜索智能体" placeholder="搜索智能体名称、描述或标签…" value={query} onChange={event => setQuery(event.target.value)} /><Button variant="secondary" onClick={() => setSequence(value => value + 1)}>最近更新</Button></div>
      <p className="muted spaced">当前目录页 {rows.length} 个智能体；按平台权限读取</p><div className="stack spaced">{rows.map(row => <button key={row.id} className={'formal-agent-choice ' + (agent?.id === row.id ? 'formal-selected' : '')} onClick={() => setSelected(row.id)}><div>{row.configuration.name} <Status value="草稿" /></div><p>{row.configuration.description}</p><small className="muted">草稿修订 {row.revision} · 发布能力引用 {row.configuration.publication_ids.length} · 更新 {formatDateTime(row.updated_at)}{tenantColumns.map(column => <span key={column.key}> · {column.title} {column.render(row)}</span>)}</small></button>)}</div>
      {!rows.length && <Empty title="暂无匹配的智能体" />}
    </Card>{agent ? <Card title={agent.configuration.name} actions={<Status value="草稿" />}><p className="muted">{agent.configuration.description}</p><Tabs value={tab} onChange={setTab} tabs={[{ id: 'overview', label: '概览' }, { id: 'business', label: '关联业务' }, { id: 'capability', label: '能力' }, { id: 'knowledge', label: '知识' }, { id: 'testing', label: '测试' }, { id: 'releases', label: '发布' }]} />
      <div className="formal-metrics"><div>关联业务<strong>{factsReady && !unreadReferences.length ? actualGroups.length : '待读取'}</strong></div><div>业务能力<strong>{agent.configuration.publication_ids.length}</strong></div><div>补充知识引用<strong>{agent.configuration.extra_knowledge.length}</strong></div><div>部署<strong>独立核查</strong></div></div>
      {factsReady && unreadReferences.length > 0 && <Alert tone="amber">当前目录页尚未读取 {unreadReferences.length} 个装配引用；下方仅展示已读取的业务，不作为完整依赖清单。</Alert>}
      {factsError && factsId === agent.id ? <Alert tone="amber">{factsError}</Alert> : !factsReady ? <Skeleton /> : tab === 'overview' ? <><Card title="智能体依赖关系" className="spaced"><div className="formal-map">{actualGroups.map(group => <article key={group.key}><h3>{group.name}</h3><p>固定版本 {group.versionId}</p></article>)}</div><div className="projection-root">{agent.configuration.name}</div></Card><div className="grid-2 spaced"><Card title="版本快照">{versions.length ? versions.map(version => <p key={version.id}>固定版本 {version.id} · 修订 {version.revision}</p>) : <p>尚无已冻结智能体版本</p>}</Card><Card title="健康状态"><p>运行状态未读取</p></Card></div></> : <Card className="spaced" title={tab === 'business' ? '关联的已发布业务' : tab === 'capability' ? '已发布业务能力' : tab === 'knowledge' ? '固定知识版本' : tab === 'testing' ? '测试与评估' : '部署与渠道'}>
        {tab === 'business' ? actualGroups.map(group => <p key={group.key}>{group.name} / {group.versionId}</p>) : tab === 'capability' ? actualGroups.flatMap(group => group.capabilities.filter(cap => agent.configuration.publication_ids.includes(cap.publicationId)).map(cap => <p key={cap.publicationId}>{cap.name} / {cap.version}</p>)) : tab === 'knowledge' ? agent.configuration.extra_knowledge.map(ref => <p key={ref.resource_id + ':' + ref.version}>{ref.resource_id} / {ref.version}</p>) : <Button variant="secondary" onClick={() => navigate(tab === 'testing' ? '/testing?agent=' + agent.id : '/agents/' + agent.id + '/versions')}>读取该智能体的精确上下文</Button>}
      </Card>}
      <div className="actions spaced"><Button variant="secondary" onClick={() => navigate('/agents/' + agent.id + '/builder')}>编辑装配</Button><Button variant="danger" onClick={() => setRemoving(true)}>删除智能体</Button><Button variant="secondary" onClick={() => navigate('/agents/' + agent.id + '/model-policy')}>查看模型策略</Button><Button onClick={() => navigate('/agents/' + agent.id + '/testing')}>进入测试</Button></div>
    </Card> : <Empty title="暂无匹配的智能体" />}</div>
    {removing && agent && <DeleteAgentDialog client={client} agentId={agent.id} name={agent.configuration.name} onClose={() => setRemoving(false)} onDeleted={() => { setRemoving(false); setSelected(''); setSequence(value => value + 1); }} />}
    <Modal open={create} title="创建业务智能体" dismissible={!busy} onClose={() => setCreate(false)} footer={<><Button variant="secondary" disabled={busy} onClick={() => setCreate(false)}>取消</Button><Button busy={busy} disabled={unknownCreate} onClick={() => void submit()}>创建并进入装配</Button></>}>
      <p className="muted">填写基本信息后，继续装配业务能力。</p>
      <div className="form-layout agent-create-form">
        <Field label="智能体名称" required><Input maxLength={160} disabled={busy || unknownCreate} value={name} onChange={event => setName(event.target.value)} /></Field>
        <Field label="唯一标识"><Input readOnly value="创建成功后由平台分配稳定 ID" /></Field>
        <Field label="用途说明" required><Input maxLength={4000} disabled={busy || unknownCreate} value={purpose} onChange={event => setPurpose(event.target.value)} /></Field>
        <Field label="默认交互"><Input readOnly value="会话 + 动态业务表单" /></Field>
        <Field label="归属管理员"><Input readOnly value={'当前创建者 ' + accountName(creator, creatorLabels) + ' · ' + creator} /></Field>
        <Field label="模型策略来源"><Input readOnly value="尚未配置精确策略引用" /></Field>
        <Field label="初始版本"><Input readOnly value="初始草稿修订 1" /></Field>
      </div>

      {createError && <Alert tone="red"><p>{createError}</p></Alert>}
      {unknownCreate && <Alert tone="amber">创建结果待核实。请关闭后刷新目录核查，避免重复创建。输入已保留。</Alert>}
    </Modal>
  </div>;
}
