import { formatDateTime } from '../ui/datetime';
import {releaseEnvironment,releaseStatus,releaseError} from '../data/release-display';
import { useState } from 'react';
import type { RecordModel } from '../data/contracts';
import { projectReleaseOverview,type ReleaseOverviewRecords } from '../data/release-overview';
import { stringList } from '../data/runtime';
import { Button,Card,Empty,ErrorState,Input,Select,Skeleton,Status,Table } from '../ui/components';
import { Link } from '../ui/router';
import './release-overview.css';
interface Props extends ReleaseOverviewRecords {users:RecordModel[];selected?:RecordModel;loading:boolean;error:string;onReload:()=>void;onSelect:(id:string)=>void;onCreate:()=>void;onPreflight:()=>void;onState:()=>void;onRollback:()=>void;onPolicy:()=>void}
export function ReleaseOverview(props:Props){
 const {selected,users}=props,view=projectReleaseOverview(props);
 const [query,setQuery]=useState(''),[environment,setEnvironment]=useState('');
 if(props.error)return <section className="release-overview"><ErrorState message={releaseError(props.error)} onRetry={props.onReload}/></section>;
 if(props.loading)return <section className="release-overview"><Skeleton/></section>;
 const bound=props.channels.filter(row=>row.fields.deployment===selected?.id);
 const audience=selected?stringList(selected.fields.audience_ids):[];
 return <section className="release-overview">
  <div className="release-overview-metrics">{view.metrics.map(metric=><Card key={metric.label}><small>{metric.label}</small><p className="metric-value">{metric.value}</p></Card>)}</div>
  {props.loading?<Skeleton/>:props.error?<ErrorState message={releaseError(props.error)} onRetry={props.onReload}/>:<div className="release-overview-layout">
   <div className="stack"><Card title="部署列表"><div className="filter-bar"><Input aria-label="搜索部署" placeholder="搜索部署名称、环境或版本…" value={query} onChange={event=>setQuery(event.target.value)}/><Select aria-label="部署环境" value={environment} onChange={event=>setEnvironment(event.target.value)}><option value="">全部环境</option><option value="TEST">测试环境</option><option value="PROD">生产环境</option></Select></div><Table rows={view.deployments.filter(row=>(!query||[row.record.name,row.record.fields.environment,row.record.fields.version].join(' ').toLowerCase().includes(query.toLowerCase()))&&(!environment||row.record.fields.environment===environment))} rowKey={row=>row.record.id} columns={[
    {key:'name',title:'名称',render:row=><button className="link-button" onClick={()=>props.onSelect(row.record.id)}>{row.record.name}</button>},
    {key:'environment',title:'环境',render:row=>releaseEnvironment(row.record.fields.environment)},
    {key:'channel',title:'渠道',render:row=><span className="release-table-wrap">{row.channels.join(' / ')||'未绑定'}</span>},
    {key:'version',title:'版本',render:row=>String(row.record.fields.version)},
    {key:'status',title:'状态',render:row=><Status value={row.record.status}/>}
   ]}/></Card>
   <Card title="业务实例"><Table rows={view.instances.filter(row=>!selected||row.record.fields.agent===selected.fields.agent)} rowKey={row=>row.record.id} columns={[
    {key:'name',title:'业务实例',render:row=><Link href={'/runtime/'+row.record.id}>{row.record.name}</Link>},
    {key:'id',title:'实例 ID',render:row=><span className="release-table-wrap">{String(row.record.fields.reference??row.record.id)}</span>},
    {key:'node',title:'当前节点',render:row=>row.currentNode},
    {key:'status',title:'业务状态',render:row=><Status value={row.record.status}/>}
   ]}/><Link className="button button-secondary spaced" href="/runtime">查看业务实例</Link></Card></div>
   <Card title="部署详情">{selected?<div className="stack"><h3>{selected.name}</h3><Status value={selected.status}/><dl className="release-overview-details">
    <div><dt>当前版本</dt><dd>{String(selected.fields.version)}</dd></div><div><dt>运行环境</dt><dd>{releaseEnvironment(selected.fields.environment)}</dd></div>
    <div><dt>访问范围</dt><dd>{audience.length?audience.map(id=>users.find(user=>user.id===id)?.name??id).join('、'):'未指定发布受众'}</dd></div>
    <div><dt>访问入口</dt><dd>{bound.some(row=>row.fields.type==='Web'&&row.status==='enabled')?<Link href="/portal">/portal · 网页 / 移动端</Link>:'尚无启用的网页 / 移动端绑定'}</dd></div>
    <div><dt>渠道绑定</dt><dd>{bound.map(row=>row.name).join(' / ')||'未绑定'}</dd></div>
   </dl><div className="actions release-overview-actions"><Button onClick={props.onCreate}>升级</Button><Button variant="secondary" onClick={props.onState}>{selected.status==='运行中'?'暂停':'恢复'}</Button><Button variant="secondary" onClick={props.onRollback}>回滚</Button></div>
   <Button variant="secondary" disabled={selected.fields.environment!=='TEST'||selected.status!=='运行中'} onClick={props.onPreflight}>发布前检查</Button>
   <div className="actions release-extra-actions"><Link href={'/releases/versions?deployment='+selected.id}>版本对比与依赖快照</Link><button className="link-button" onClick={props.onPolicy}>部署模型策略</button></div>
   <h3>发布历史</h3><div className="timeline">{props.deployments.filter(row=>row.fields.agent===selected.fields.agent).map(row=><div key={row.id}><strong>{String(row.fields.version)} · {releaseEnvironment(row.fields.environment)}</strong><p>{releaseStatus(row.status)}</p><small className="muted">部署记录更新于 {formatDateTime(row.updatedAt)}</small></div>)}</div></div>:<Empty/>}</Card>
   <aside className="stack"><Card title="业务运营概况"><p className="metric-value">{view.operations.rate??'未记录'}</p><p className="muted">成功率统计窗口与分母未记录</p><div className="release-state-distribution"><strong>业务状态</strong>{view.operations.businessStates.map(row=><div key={row.status}><span>{row.status}</span><span>{row.count}</span></div>)}</div><details className="spaced"><summary>查看独立 工作流 / 任务状态</summary><div className="release-state-distribution"><strong>工作流状态</strong>{view.operations.workflowStates.map(row=><div key={row.status}><span>{releaseStatus(row.status)}</span><span>{row.count}</span></div>)}<strong>任务状态</strong>{view.operations.taskStates.map(row=><div key={row.status}><span>{releaseStatus(row.status)}</span><span>{row.count}</span></div>)}</div></details></Card>
   <Card title="渠道请求量"><p className="metric-value">未记录</p><div className="release-state-distribution">{view.channelRequests.map(row=><div key={row.record.id}><Link href="/releases/channels">{row.record.name}</Link><span>{row.count??'—'}</span></div>)}</div><p className="muted">未记录请求量统计窗口与计数</p></Card>
   <Card title="近期告警">{view.incidents.length?view.incidents.map(row=><div className="release-alert-item" key={row.id}><Link href={'/runtime/traces?trace='+row.id}>{row.name}</Link><p>{row.description}</p><Status value={row.status}/></div>):<p className="muted">暂无失败或隔离事件</p>}<Link href="/runtime/traces">查看执行链</Link></Card></aside>
  </div>}
 </section>;
}
