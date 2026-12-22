import {TimeLimitLine} from './TimeLimitLine';
import { formatDateTime } from '../ui/datetime';
import {globalWorkHref,userInstanceHref} from '../ui/runtime-navigation';
import {useCallback,useState} from 'react';
import {runtimeClient} from '../data/runtime-client';
import {accountName} from '../data/account-labels';
import {useAccountLabels} from '../ui/use-account-labels';
import type {RuntimeSummary,RuntimeTask,RuntimeTimeline as Timeline} from '../data/workflow-runtime-contract';
import {Alert,Button,Card,Empty,ErrorState,Input,PageHeader,Pagination,Select,Skeleton,Status,Table,Tabs} from '../ui/components';
import {Link} from '../ui/router';
import {RuntimeFields,RuntimeInteraction,useRuntimeRead} from './RuntimeInteraction';
import './runtime-security.css';
import {runtimeEventLabel,runtimeLabel,runtimeNodeLabel,runtimeRecoveryLabel,runtimeScopeLabel} from './runtime-labels';
import {userError} from '../data/user-display';
import {InstanceAttachments} from './InstanceAttachments';
import {TerminateTestInstance} from './TerminateTestInstances';
import {CapabilityExecutions} from './CapabilityExecutions';

export function RuntimeTimeline({value,actorNames}:{value:Timeline;actorNames?:ReadonlyMap<string,string>}){
 return <><div className="timeline">{value.events.length?value.events.map(event=><div key={event.id}><small className="muted">{formatDateTime(event.occurred_at)}</small><h3>{runtimeEventLabel(event.event_type)}</h3><p>{event.node_id?'节点 '+event.node_id+' · ':''}{event.outcome?'结果 '+event.outcome+' · ':''}{event.source==='human'?'人员操作':event.source==='engine'?'引擎事实':'平台事实'}</p>{event.actor_id&&actorNames?.has(event.actor_id)&&<p>处理人 {actorNames.get(event.actor_id)}</p>}{event.comment&&<p>处理意见：{event.comment}</p>}{event.to_status_id&&<p>业务状态标识 {event.to_status_id}</p>}{event.error_code&&<p>{userError(event.error_code)}</p>}<small className="muted">事件 {event.id}</small></div>):<Empty title="暂无已记录事件"/>}</div>
  {value.diagnostics.some(d=>d.failure)&&<div className="stack spaced"><h3>运行诊断</h3>{value.diagnostics.filter(d=>d.failure).map(d=><Alert key={d.id} tone="amber" title={runtimeScopeLabel(d.scope)}>{d.failure&&userError(d.failure.code)} · {runtimeRecoveryLabel(d.failure?.recovery)}。此诊断不是业务结论。</Alert>)}</div>}
 </>;
}
/** The timeline with the handlers' account names; rendered only when an event has a human actor. */
function NamedTimeline({value,actors}:{value:Timeline;actors:string[]}){
 const labels=useAccountLabels(actors);
 return <RuntimeTimeline value={value} actorNames={new Map(actors.filter(actor=>labels.has(actor)).map(actor=>[actor,accountName(actor,labels)]))}/>;
}
export function InstanceTimeline({id}:{id:string}){const read=useCallback(()=>runtimeClient.timeline(id),[id]),state=useRuntimeRead(read);
 const actors=[...new Set((state.data?.events??[]).flatMap(event=>event.actor_id?[event.actor_id]:[]))];
 return state.loading?<Skeleton/>:state.error?<ErrorState message={userError(state.error)} onRetry={state.reload}/>:state.data?actors.length?<NamedTimeline value={state.data} actors={actors}/>:<RuntimeTimeline value={state.data}/>:null;}
export const instanceTitle=(summary:RuntimeSummary)=>summary.business_name+' · '+summary.id.slice(0,8);
export function RuntimeStateCards({summary,tasks}:{summary:RuntimeSummary;tasks:RuntimeTask[]}){
 const open=tasks.filter(t=>t.state!=='completed'&&t.state!=='cancelled');
 return <><p className="muted instance-header"><strong>{instanceTitle(summary)}</strong> · 当前节点：{summary.current_node_name??'—'} · 发起人：{summary.applicant_name??'—'}</p><TimeLimitLine status={summary.time_limit} process/><div className="metrics four-metrics"><Card><small className="muted">业务状态</small><p><Status value={summary.business_status_label}/></p></Card><Card><small className="muted">流程状态</small><p>{runtimeLabel(summary.workflow_state)}</p></Card><Card><small className="muted">任务状态</small><p>{open.length?open.map(t=>runtimeLabel(t.state)).filter((s,i,a)=>a.indexOf(s)===i).join(' / '):'无可见活动任务'}</p></Card><Card><small className="muted">集成状态</small><p>{runtimeLabel(summary.integration_status)}</p></Card></div></>;
}
export function RealRuntimeDetail({id,endUser=false,mobile=false}:{id:string;endUser?:boolean;mobile?:boolean}){
 const read=useCallback(()=>runtimeClient.detail(id),[id]),state=useRuntimeRead(read),[tab,setTab]=useState('overview');
 const applicant=!state.loading&&!state.error?state.data?.summary.applicant_id:undefined;const labels=useAccountLabels(applicant?[applicant]:[],!!applicant);
 if(state.loading)return <Skeleton/>;if(state.error)return <ErrorState message={userError(state.error)} onRetry={state.reload}/>;
 const detail=state.data;if(!detail)return null;const {summary,tasks}=detail;
 return <><PageHeader title={summary.business_name+' · '+summary.id.slice(0,8)} description={'固定版本 '+summary.version_id} actions={<><Button variant="secondary" onClick={state.reload}>刷新事实</Button><TerminateTestInstance instance={summary} onDone={state.reload}/><Button variant="secondary" onClick={()=>setTab('records')}>查看相关记录</Button><Link className="button button-primary" href={endUser?globalWorkHref(mobile,{view:'tasks'}):'/runtime/approvals'}>处理待办</Link></>}/>
  <Tabs value={tab} onChange={setTab} tabs={[{id:'overview',label:'概览'},{id:'workflow',label:'运行流程'},{id:'tasks',label:'任务'},{id:'events',label:'事件'},{id:'records',label:'关联记录'},{id:'capabilities',label:'外部能力'}]}/>
  <RuntimeStateCards summary={summary} tasks={tasks}/><div className="detail-layout spaced"><Card title={tab==='workflow'?'只读运行流程':tab==='tasks'?'任务记录':tab==='records'?'关联记录':tab==='capabilities'?'外部能力':'业务时间线'}>
   {tab==='capabilities'?<CapabilityExecutions instance={id} nodes={detail.workflow_nodes} onChanged={state.reload}/>:tab==='workflow'?<><ol className="runtime-flow">{detail.workflow_nodes.map((node,index)=>{const occurrences=tasks.filter(t=>t.node_id===node.id);return <li className="runtime-step" key={node.id}><span className="runtime-step-dot">{index+1}</span><div><strong>{node.name}</strong><p className="muted">{runtimeNodeLabel(node.kind)} · {occurrences.length?occurrences.map(t=>runtimeLabel(t.state)).join(' / '):'无可见任务执行事实'}</p></div></li>;})}</ol></>:
    tab==='tasks'?<Table rows={tasks} rowKey={t=>t.id} columns={[{key:'id',title:'任务标识',render:t=>t.id},{key:'node',title:'节点',render:t=>detail.workflow_nodes.find(n=>n.id===t.node_id)?.name??t.node_id},{key:'status',title:'任务状态',render:t=><Status value={runtimeLabel(t.state)}/>},{key:'limit',title:'办理时限',render:t=>t.time_limit?<TimeLimitLine status={t.time_limit}/>:'—'},{key:'revision',title:'修订',render:t=>t.revision}]}/>:
    tab==='records'?<><dl className="record-details"><div><dt>平台实例</dt><dd>{summary.id}</dd></div><div><dt>业务定义</dt><dd>{summary.business_id}</dd></div><div><dt>固定版本</dt><dd>{summary.version_id}</dd></div><div><dt>部署</dt><dd>{summary.deployment_id}</dd></div></dl></>:
    <><InstanceTimeline key={summary.id+':'+summary.revision} id={id}/><Button variant="secondary" onClick={()=>setTab('workflow')}>查看运行流程</Button></>}
  </Card><aside className="stack"><Card title="实例附件"><InstanceAttachments instance={summary.id}/></Card><Card title="业务信息"><dl className="record-details"><div><dt>申请人</dt><dd><strong>{accountName(summary.applicant_id,labels)}</strong><small className="muted"> · {summary.applicant_id}</small></dd></div><div><dt>固定版本</dt><dd>{summary.version_id}</dd></div><div><dt>更新时间</dt><dd>{formatDateTime(summary.updated_at)}</dd></div></dl><RuntimeFields fields={detail.fields} values={{}}/></Card>{tasks.filter(t=>t.state!=='completed'&&t.state!=='cancelled').map(task=><RuntimeInteraction key={task.id} taskId={task.id} onChanged={state.reload}/>)}</aside></div>
 </>;
}
export function RealRuntimeList({readInstances,endUser=false,mobile=false}:{readInstances?:()=>Promise<RuntimeSummary[]>;endUser?:boolean;mobile?:boolean}={}){
 const read=useCallback(()=>readInstances?readInstances():runtimeClient.instances(),[readInstances]),state=useRuntimeRead(read),[query,setQuery]=useState(''),[page,setPage]=useState(1);
 const rows=(state.data??[]).filter(r=>(r.business_name+r.id).includes(query));
 return <><PageHeader title="业务实例" description="业务实例" actions={<Button variant="secondary" onClick={state.reload}>刷新</Button>}/><Card><Input aria-label="搜索业务实例" placeholder="搜索业务名称或平台实例…" value={query} onChange={e=>{setQuery(e.target.value);setPage(1);}}/>{state.loading?<Skeleton/>:state.error?<ErrorState message={userError(state.error)} onRetry={state.reload}/>:<><Table rows={rows.slice((page-1)*8,page*8)} rowKey={r=>r.id} columns={[{key:'name',title:'业务实例',render:r=><Link href={endUser?userInstanceHref(r.id,mobile):'/runtime/'+r.id}>{r.business_name}</Link>},{key:'id',title:'平台标识',render:r=>r.id},{key:'business',title:'业务状态',render:r=><Status value={r.business_status_label}/>},{key:'workflow',title:'流程状态',render:r=>runtimeLabel(r.workflow_state)},{key:'integration',title:'集成状态',render:r=>runtimeLabel(r.integration_status)}]}/><Pagination page={page} count={rows.length} onChange={setPage}/></>}</Card></>;
}
export function RealWorkItems({businessId,readTasks,endUser=false,initialQuery="",activeOnly=false,mobile=false}:{businessId?:string;readTasks?:()=>Promise<RuntimeTask[]>;endUser?:boolean;initialQuery?:string;activeOnly?:boolean;mobile?:boolean}){
 const read=useCallback(()=>readTasks?readTasks():runtimeClient.tasks({businessId}),[businessId,readTasks]),state=useRuntimeRead(read),[selected,setSelected]=useState(''),[filter,setFilter]=useState(''),[query,setQuery]=useState(initialQuery),[page,setPage]=useState(1);
 const rows=(state.data??[]).filter(t=>(!activeOnly||!['completed','cancelled'].includes(t.state))&&(!filter||t.state===filter)&&(t.id+t.node_id+t.instance_id).includes(query)),task=rows.find(t=>t.id===selected)??rows[0];
 return <>{endUser&&<div className="metrics four-metrics spaced">{[{label:"可见工作事项",count:state.data?.length},{label:"活动任务",count:state.data?.filter(t=>!["completed","cancelled"].includes(t.state)).length},{label:"需要介入",count:state.data?.filter(t=>t.state==="intervention_required").length},{label:"已完成任务",count:state.data?.filter(t=>t.state==="completed").length}].map(metric=><Card key={metric.label}><small className="muted">{metric.label}</small><h2>{state.error||state.loading?"—":metric.count??"—"}</h2></Card>)}</div>}<div className={endUser?'user-content-grid':'detail-layout'}><div className="stack"><Card title="工作事项" actions={<Button variant="secondary" onClick={state.reload}>刷新</Button>}><div className="filter-bar"><Input aria-label="搜索工作事项" placeholder="搜索任务、节点或实例标识…" value={query} onChange={e=>{setQuery(e.target.value);setPage(1);}}/><Select aria-label="任务状态" value={filter} onChange={e=>{setFilter(e.target.value);setPage(1);}}><option value="">全部状态</option>{['unclaimed','assigned','in_progress','completed','cancelled','intervention_required'].map(s=><option key={s} value={s}>{runtimeLabel(s)}</option>)}</Select></div>{state.loading?<Skeleton/>:state.error?<ErrorState message={userError(state.error)} onRetry={state.reload}/>:<><Table rows={rows.slice((page-1)*8,page*8)} rowKey={r=>r.id} columns={[{key:'node',title:'事项 / 编号',render:r=><button className="link-button" onClick={()=>setSelected(r.id)}>{r.node_id}<small className="muted"> · {r.id.slice(0,8)}</small></button>},{key:'instance',title:'平台实例',render:r=><Link href={endUser?userInstanceHref(r.instance_id,mobile):'/runtime/'+r.instance_id}>{r.instance_id.slice(0,8)}</Link>},{key:'time',title:'更新时间',render:r=>formatDateTime(r.updated_at)},{key:'status',title:'任务状态',render:r=><Status value={runtimeLabel(r.state)}/>}]} /><Pagination page={page} count={rows.length} onChange={setPage}/></>}</Card>{task&&!state.error&&<Card title="业务时间线"><InstanceTimeline key={task.instance_id+':'+task.revision} id={task.instance_id}/></Card>}</div><aside className="stack">{task&&!state.error&&<RuntimeInteraction key={task.id} taskId={task.id} onChanged={state.reload}/>}</aside></div></>;
}
