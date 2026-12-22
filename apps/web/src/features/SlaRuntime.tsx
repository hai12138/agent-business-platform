import { formatDateTime } from '../ui/datetime';
import {useEffect,useRef,useState,useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import {platform} from '../data/service';
import {SlaClient,type SlaDeployment,type SlaItem} from '../data/local-sla';
import {Alert,Button,Empty,Modal} from '../ui/components';
import {Link} from '../ui/router';
import {WorkItemLink} from './WorkItemLink';
import {resourceError} from './resource-display';
const storage=()=>{try{return window.sessionStorage;}catch{return undefined;}};
export const slas=new SlaClient(platform.http,accessToken,typeof window==='undefined'?undefined:storage());
const snapshot=()=>accessToken.snapshot()+':'+accessToken.availabilitySnapshot();
export function useAutomationOperation(client:Pick<SlaClient,'subscribe'|'pendingSnapshot'|'pending'>){
 useSyncExternalStore(client.subscribe,client.pendingSnapshot,client.pendingSnapshot);
 const session=useSyncExternalStore(accessToken.subscribe,snapshot,snapshot),current=useRef(session),mounted=useRef(true),flight=useRef(false);current.current=session;
 const [busy,setBusy]=useState(false),[error,setError]=useState('');
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
 let pending=true;try{pending=client.pending()!==null;}catch{/* Preserve unavailable storage lock. */}
 const valid=()=>mounted.current&&current.current===session;
 async function run(action:()=>Promise<void>){if(flight.current)return;flight.current=true;setBusy(true);setError('');try{await action();}catch(e){if(valid())setError(resourceError(e instanceof Error?e.message:'操作失败'));}finally{flight.current=false;if(valid())setBusy(false);}}
 return {busy,error,pending,run,valid};
}
const phase={queued:'等待派发',deploying:'部署结果待核实',deployed:'定时器已部署',starting:'启动结果待核实',waiting:'等待到期',fired:'已到期',suppressed:'任务已结束，停止提醒',failed:'定时器失败'};
const when=(date:string)=>formatDateTime(date);
function Feedback({error}:{error:string}){return error?<Alert tone="red">{error}</Alert>:null;}
export function SlaRuntimePanel({deploymentId}:{deploymentId:string}){const session=useSyncExternalStore(accessToken.subscribe,snapshot,snapshot);return <Runtime key={deploymentId+session} deploymentId={deploymentId}/>;}
function Runtime({deploymentId}:{deploymentId:string}){
 const [open,setOpen]=useState(false),[view,setView]=useState<SlaDeployment>(),op=useAutomationOperation(slas);
 const read=async()=>{const d=await slas.deployment(deploymentId);if(op.valid())setView(d);};
 const bindings=view?.configuration?.bindings.filter(b=>b.mechanism==='sla')??[];
 return <><Button variant="secondary" onClick={()=>{setOpen(true);void op.run(read);}}>SLA 与到期记录</Button><Modal open={open} title="版本 SLA" scrollBody width={820} onClose={()=>setOpen(false)} footer={<>{op.pending&&<Button variant="secondary" disabled={op.busy} onClick={()=>void op.run(async()=>{await slas.recover();await read();})}>读取原 SLA 操作</Button>}{op.pending&&slas.pending()?.kind==='activate'&&<Button variant="secondary" disabled={op.busy} onClick={()=>void op.run(async()=>{await slas.resumeActivation();await read();})}>恢复原 SLA 启用请求</Button>}<Button variant="secondary" disabled={op.busy} onClick={()=>void op.run(read)}>刷新 SLA</Button><Button onClick={()=>setOpen(false)}>关闭</Button></>}><div className="stack automation-records"><Feedback error={op.error}/>{op.pending&&<Alert tone="amber">操作结果待核实，请读取原操作。</Alert>}{view&&<><p>版本 {view.version_id}</p>{bindings.length?<><h3>{view.runtime?(view.runtime.control.enabled?'SLA 已启用':'SLA 已暂停'):'尚未启用 SLA'}</h3>{bindings.map(b=><div key={b.id}><p>{b.node_id} · {String(b.parameters.find(p=>p.name==='deadline_minutes')?.value)} 分钟{b.calendar?'工作时长':'实际经过时长'} · 提醒申请人</p>{b.calendar&&<small>日历 {b.calendar.resource_id} · 修订 {b.calendar.version}</small>}</div>)}<div><Button disabled={op.busy||op.pending} onClick={()=>void op.run(async()=>{if(view.runtime)await slas.control(view);else await slas.activate(view);await read();})}>{view.runtime?(view.runtime.control.enabled?'暂停 SLA':'恢复 SLA'):'启用此版本 SLA'}</Button></div><h3>最近到期记录</h3>{!view.recent.length&&<Empty title="暂无 SLA 执行"/>}{view.recent.map(r=><article className="resource-note" key={r.occurrence.id}><h3>{r.occurrence.node_id} · {phase[r.timer.phase]}</h3><p>任务创建 {when(r.occurrence.started_at)}</p><p>截止 {when(r.occurrence.due)}{r.occurrence.calendar_result?' · 工作日历计算':''}</p>{r.timer.fired_at&&<p>实际到期 {when(r.timer.fired_at)}</p>}{r.notice_state&&<p>{r.notice_state==='queued'?'站内提醒已生成':'任务已结束或接收人不可用，未发送提醒'}</p>}<Link href={'/runtime/'+r.occurrence.instance_id}>查看工单</Link><details><summary>执行来源</summary><p>发生次 {r.occurrence.id}</p><p>任务 {r.occurrence.task_id}</p><p>来源事件 {r.occurrence.source_event_id}</p></details></article>)}</>:<Empty title="此版本未配置 SLA"/>}</>}</div></Modal></>;
}
export function SlaInbox({onNavigate,client=slas,mobile=false}:{onNavigate:()=>void;client?:SlaClient;mobile?:boolean}){
 const [workError,setWorkError]=useState('');
 const [items,setItems]=useState<SlaItem[]>([]),[next,setNext]=useState<string|null>(null),op=useAutomationOperation(client);
 const read=async(after?:string)=>{const p=await client.inbox(after);if(op.valid()){setItems(after?previous=>[...previous,...p.items]:p.items);setNext(p.next_id);}};
 useEffect(()=>{void op.run(()=>read());},[]);
 return <section className="stack"><h3>SLA 到期提醒</h3><Feedback error={op.error}/>{workError&&<Alert tone="amber">{workError}</Alert>}{op.pending&&<Alert tone="amber">操作结果待核实<Button variant="secondary" disabled={op.busy} onClick={()=>void op.run(async()=>{await client.recover();await read();})}>读取原 SLA 操作</Button></Alert>}<Button variant="secondary" disabled={op.busy} onClick={()=>void op.run(()=>read())}>刷新到期提醒</Button>{!op.busy&&!op.error&&!items.length&&<Empty title="暂无到期提醒"/>}{items.map(i=><article className="resource-note" key={i.notice.id}><h3>{i.business_name} · {i.node_name}已到期</h3><p>截止 {when(i.occurrence.due)} · {i.read?'已读':'未读'}</p><div className="actions"><WorkItemLink instanceId={i.occurrence.instance_id} taskId={i.occurrence.task_id} mobile={mobile} onNavigate={onNavigate} onFailure={setWorkError}/>{!i.read&&<Button variant="secondary" disabled={op.busy||op.pending} onClick={()=>void op.run(async()=>{await client.markRead(i);await read();})}>标为已读</Button>}</div></article>)}{next&&<Button variant="secondary" disabled={op.busy} onClick={()=>void op.run(()=>read(next))}>加载更多到期提醒</Button>}</section>;
}
