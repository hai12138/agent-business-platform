import { formatDateTime } from '../ui/datetime';
import { useTenantColumn } from '../ui/use-tenant-column';
import { useCallback, useEffect, useState, useSyncExternalStore, type ReactNode } from 'react';
import { accessToken } from '../data/access';
import { pluginManifests, pluginReadMessage, type ManifestConfiguration, type ManifestPage, type PluginManifest, type PublishedPluginManifest } from '../data/real-plugin-manifests';
import { Alert, Button, Card, Empty, Field, Input, PageHeader, Skeleton, Status, Table, Tabs } from '../ui/components';
import { Link } from '../ui/router';
import { pluginDisplay } from './resource-display';
import './resources.css';
import {NotificationResources} from './LocalNotifications';
import {CalendarWorkspace,CalendarConfiguration} from './CalendarWorkspace';

export type PluginRead<T> = { state: 'idle' } | { state: 'loading' } | { state: 'error'; message: string } | { state: 'ready'; value: T };
interface Client { page(offset: number): Promise<ManifestPage>; get(id: string, revision?: number): Promise<PluginManifest>; history(id: string, offset: number): Promise<ManifestPage>; version(id: string, version: number): Promise<PublishedPluginManifest> }
function useRead<T>(key: string | null, generation: number, run: () => Promise<T>): PluginRead<T> {
  const requestKey = key === null ? null : generation + ':' + key;
  const [result, setResult] = useState<{ key: string; value?: T; error?: string }>();
  useEffect(() => {
    if (requestKey === null) return;
    let active = true;
    void Promise.resolve().then(run).then(value => { if (active && accessToken.snapshot() === generation) setResult({ key: requestKey, value }); })
      .catch(error => { if (active && accessToken.snapshot() === generation) setResult({ key: requestKey, error: pluginReadMessage(error) }); });
    return () => { active = false; };
  }, [requestKey, generation, run]);
  if (requestKey === null) return { state: 'idle' };
  if (result?.key !== requestKey) return { state: 'loading' };
  return result.error ? { state: 'error', message: result.error } : { state: 'ready', value: result.value as T };
}
function Read<T>({ result, children }: { result: PluginRead<T>; children: (value: T) => ReactNode }) {
  return result.state === 'idle' ? <Empty title="请选择插件或精确版本"/> : result.state === 'loading' ? <Skeleton/> : result.state === 'error' ? <Alert tone="red">{result.message}</Alert> : children(result.value);
}
const timers = { elapsed: '实际经过时长', working_time: '工作时长（需要日历资格）', none: '不安排计时' };
function Configuration({ value }: { value: ManifestConfiguration }) {
  return <div className="stack"><h3>清单 / 配置结构定义</h3><dl className="record-details"><dt>名称</dt><dd>{value.name}</dd><dt>机制</dt><dd>{pluginDisplay(value.mechanism)}</dd><dt>环境</dt><dd>{pluginDisplay(value.environment)}</dd><dt>计时语义</dt><dd>{timers[value.timer_semantics]}</dd><dt>暂停策略</dt><dd>保留绝对到期时间</dd><dt>中断行为</dt><dd>非中断</dd></dl>
    {value.calendar&&<CalendarConfiguration value={value.calendar}/>}<h3>参数规格</h3>{value.parameters.length ? <Table rows={value.parameters} rowKey={row => row.name} columns={[{ key: 'name', title: '参数', render: row => row.name }, { key: 'kind', title: '类型', render: row => pluginDisplay(row.kind) }, { key: 'required', title: '必需', render: row => row.required ? '是' : '否' }, { key: 'bounds', title: '范围', render: row => row.kind === 'integer' ? row.minimum + '–' + row.maximum : row.kind === 'text' ? '最多 ' + row.max_length + ' 字符' : row.kind === 'resource_reference' ? '固定资源 / 版本引用' : 'true / false' }]}/> : <p className="muted">此修订没有声明参数。</p>}
    <h3>固定依赖</h3>{value.dependencies.length ? value.dependencies.map(row => <div className="resource-note" key={row.kind + row.reference.resource_id + row.reference.version}><strong>{pluginDisplay(row.kind)}</strong><p>{row.reference.resource_id}</p><small>版本 {row.reference.version}</small></div>) : <p className="muted">未声明依赖。</p>}
  </div>;
}
function Pages({ offset, page, change }: { offset: number; page: ManifestPage; change: (offset: number) => void }) {
  return <nav className="pagination" aria-label="插件分页"><Button variant="secondary" disabled={offset === 0} onClick={() => change(Math.max(0, offset - 50))}>上一页</Button><span>第 {offset / 50 + 1} 页 · 本页 {page.items.length} 条</span><Button variant="secondary" disabled={page.next_offset === null || page.next_offset > 10000} onClick={() => page.next_offset !== null && page.next_offset <= 10000 && change(page.next_offset)}>下一页</Button>{page.next_offset !== null && page.next_offset > 10000 && <small>已达到当前目录读取上限。</small>}</nav>;
}
export interface PluginRegistryViewProps {
  configurationAction?: ReactNode; calendarAction?: ReactNode; selectedId?: string; tab: string; page: PluginRead<ManifestPage>; detail: PluginRead<PluginManifest>; history: PluginRead<ManifestPage>; published: PluginRead<PublishedPluginManifest>;
  offset: number; historyOffset: number; version: string; inputError: string;
  onTab(value: string): void; onPage(offset: number): void; onHistoryPage(offset: number): void; onRevision(value?: number): void; onVersion(value: string): void; onReadVersion(): void; onRefresh(): void;
}
export function RealPluginRegistryView(props: PluginRegistryViewProps) {
  const listed = props.page.state === 'ready' ? props.page.value.items : [];
  const tenantColumns = useTenantColumn('plugin_manifest', listed, row => row.id);
  return <><PageHeader title="通用插件注册表" description="查看插件配置与版本。" actions={props.configurationAction?<>{props.configurationAction}<Button variant="secondary" onClick={props.onRefresh}>刷新</Button></>:<Button variant="secondary" onClick={props.onRefresh}>刷新</Button>}/>
    <Tabs value={props.tab} onChange={props.onTab} tabs={[{ id: 'list', label: '插件' }, { id: 'version', label: '版本' },...(props.calendarAction?[{id:'calendar',label:'日历'}]:[])]}/>
    {props.tab==='calendar'?props.calendarAction:<div className="resource-layout"><div className="stack"><Card title="插件目录"><Read result={props.page}>{page => <>{page.items.length ? <Table rows={page.items} rowKey={row => row.id} columns={[{ key: 'name', title: '插件', render: row => <Link href={'/resources/plugins/' + row.id}>{row.configuration.name}</Link> }, { key: 'mechanism', title: '机制', render: row => pluginDisplay(row.configuration.mechanism) }, { key: 'revision', title: '当前修订', render: row => row.revision }, { key: 'availability', title: '当前可用性', render: row => row.disabled ? '已停用' : '未停用' }, ...tenantColumns]}/> : <Empty title="当前目录页没有插件"/>}<Pages offset={props.offset} page={page} change={props.onPage}/></>}</Read></Card>
      {props.tab === 'version' && <><Card title="不可变修订历史"><Read result={props.history}>{page => <>{page.items.length ? <Table rows={page.items} rowKey={row => row.id + ':' + row.selected_revision} columns={[{ key: 'revision', title: '修订', render: row => <button className="link-button" onClick={() => props.onRevision(row.selected_revision)}>{row.selected_revision}</button> }, { key: 'name', title: '名称', render: row => row.configuration.name }, { key: 'reason', title: '修订说明', render: row => row.reason }, { key: 'date', title: '记录时间', render: row => formatDateTime(row.created_at) }]}/> : <Empty title="当前历史页没有修订"/>}<Pages offset={props.historyOffset} page={page} change={props.onHistoryPage}/><Alert>发布状态请查看精确版本。</Alert></>}</Read></Card>
        <Card title="精确发布版本"><form className="filter-bar" onSubmit={event => { event.preventDefault(); props.onReadVersion(); }}><Field label="发布版本号"><Input aria-label="发布版本号" inputMode="numeric" pattern="[1-9][0-9]*" value={props.version} onChange={event => props.onVersion(event.target.value)} placeholder="输入精确版本号"/></Field><Button type="submit" disabled={!props.selectedId || !props.version}>读取版本</Button></form>{props.inputError && <Alert tone="red">{props.inputError}</Alert>}<Read result={props.published}>{version => <><h3>已发布清单 · 版本 {version.version}</h3><p>当前可用性：{version.disabled ? '已停用（适用于历史版本）' : '未停用'}</p><p>结构定义：已验证</p>{version.configuration.mechanism==='trigger'?<p>在业务版本的测试部署中确认申请人与表单后启用。</p>:version.configuration.mechanism==='notification'?<p>在业务版本的测试部署中启用通知。</p>:version.configuration.mechanism==='sla'&&!version.disabled&&version.configuration.parameters.length===2&&version.configuration.parameters.some(p=>p.name==='deadline_minutes'&&p.kind==='integer')&&version.configuration.parameters.some(p=>p.name==='recipient'&&p.kind==='text')?<p>在业务版本的测试部署中启用 SLA。</p>:version.configuration.calendar?<p>可按工作日历计算时长。</p>:<Alert tone="amber" title="执行仍被阻断">运行前需验证日历与执行资格。</Alert>}<Configuration value={version.configuration}/><p className="muted">配置摘要：{version.configuration_digest}</p></>}</Read></Card></>}
      <Link href="/resources/data-sources">返回数据与集成</Link></div>
      <aside><Card title="清单详情" actions={props.selectedId && <Button variant="secondary" onClick={() => props.onRevision()}>当前修订</Button>}><Read result={props.detail}>{record => <><p>稳定 ID：{record.id}</p><div className="actions"><Status value={'修订 ' + record.selected_revision}/><Status value={record.disabled ? '当前已停用' : '当前未停用'}/></div><p className="muted">当前修订 {record.revision} · 所查看修订 {record.selected_revision}</p><Configuration value={record.configuration}/><p className="muted">配置摘要：{record.configuration_digest}</p><p>修订说明：{record.reason}</p></>}</Read></Card></aside></div>}
  </>;
}
export function RealPluginRegistry({ id, client = pluginManifests }: { id?: string; client?: Client }) {
  const generation = useSyncExternalStore(accessToken.subscribe, accessToken.snapshot, accessToken.snapshot);
  const [tab, setTab] = useState('list'), [offset, setOffset] = useState(0), [sequence, setSequence] = useState(0);
  const [historyPage, setHistoryPage] = useState<{ id: string; offset: number }>();
  const [revision, setRevision] = useState<{ id: string; value: number }>();
  const [version, setVersion] = useState(''), [inputError, setInputError] = useState('');
  const [target, setTarget] = useState<{ id: string; version: number; sequence: number }>();
  const readPage = useCallback(() => client.page(offset), [client, offset]);
  const page = useRead('page:' + offset + ':' + sequence, generation, readPage);
  const selectedId = id ?? (page.state === 'ready' ? page.value.items[0]?.id : undefined);
  const selectedRevision = revision?.id === selectedId ? revision?.value : undefined;
  const historyOffset = historyPage?.id === selectedId ? historyPage?.offset ?? 0 : 0;
  const readDetail = useCallback(() => client.get(selectedId!, selectedRevision), [client, selectedId, selectedRevision]);
  const detail = useRead(selectedId ? 'detail:' + selectedId + ':' + selectedRevision + ':' + sequence : null, generation, readDetail);
  const readHistory = useCallback(() => client.history(selectedId!, historyOffset), [client, selectedId, historyOffset]);
  const history = useRead(tab === 'version' && selectedId ? 'history:' + selectedId + ':' + historyOffset + ':' + sequence : null, generation, readHistory);
  const readPublished = useCallback(() => client.version(target!.id, target!.version), [client, target]);
  const published = useRead(tab === 'version' && target && target.id === selectedId ? 'version:' + target?.id + ':' + target?.version + ':' + target?.sequence + ':' + sequence : null, generation, readPublished);
  function readVersion() {
    if (!selectedId) return;
    if (!/^[1-9][0-9]{0,9}$/.test(version) || Number(version) > 1000000000) { setInputError('请输入 1–1000000000 的精确整数版本号，不接受 latest 或通配符。'); return; }
    setInputError(''); setTarget({ id: selectedId, version: Number(version), sequence: (target?.sequence ?? 0) + 1 });
  }
  return <RealPluginRegistryView calendarAction={client===pluginManifests?<CalendarWorkspace/>:undefined} configurationAction={client===pluginManifests?<NotificationResources onSaved={()=>setSequence(value=>value+1)}/>:undefined} selectedId={selectedId} tab={tab} page={page} detail={detail} history={history} published={published} offset={offset} historyOffset={historyOffset} version={version} inputError={inputError}
    onTab={setTab} onPage={setOffset} onHistoryPage={offset => selectedId && setHistoryPage({ id: selectedId, offset })} onRevision={value => setRevision(selectedId && value !== undefined ? { id: selectedId, value } : undefined)} onVersion={value => { setVersion(value); setInputError(''); }} onReadVersion={readVersion} onRefresh={() => setSequence(value => value + 1)}/>;
}
