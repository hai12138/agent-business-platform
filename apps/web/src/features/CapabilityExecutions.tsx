import {useEffect,useRef,useState,useSyncExternalStore} from 'react';
import {access,accessToken} from '../data/access';
import {HttpResponseError} from '../data/contracts';
import {executionLabel,executionRows,operationReceipt,reconcileIntent,type CapabilityExecution,type CapabilityOperation,type ReconcileIntent} from '../data/capability-execution';
import {platform} from '../data/service';
import {Alert,Button,Checkbox,Empty,Modal,Skeleton} from '../ui/components';
import {userError} from '../data/user-display';
import { randomId } from '../data/webcrypto';

export function CapabilityExecutions({instance,nodes,onChanged}:{instance:string;nodes:readonly {id:string;name:string}[];onChanged?:()=>void}){
 const generation=useSyncExternalStore(accessToken.subscribe,accessToken.sessionSnapshot,accessToken.sessionSnapshot);
 return <Executions key={instance+':'+generation} instance={instance} nodes={nodes} onChanged={onChanged}/>;
}
function Executions({instance,nodes,onChanged}:{instance:string;nodes:readonly {id:string;name:string}[];onChanged?:()=>void}){
 const [rows,setRows]=useState<CapabilityExecution[]|null>(null),[intent,setIntent]=useState<ReconcileIntent|null>(null),[receipt,setReceipt]=useState<CapabilityOperation|null>(null),[selected,setSelected]=useState<CapabilityExecution|null>(null),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const active=useRef(true),flight=useRef(false),generation=useRef(accessToken.sessionSnapshot()),key='abp.capability-reconcile.v1:'+instance;
 const guard=()=>{if(!active.current||generation.current!==accessToken.sessionSnapshot()||!accessToken.checkAvailability())throw Error('会话已改变，请重新读取');};
 async function read(){guard();const values=executionRows(await platform.http.request('/capability-invocations/by-instance/'+instance));guard();setRows(values);}
 async function run(fn:()=>Promise<void>){if(flight.current)return;flight.current=true;setBusy(true);setError('');try{await fn();}catch(e){if(active.current)setError(userError(e instanceof Error?e.message:'能力记录读取失败'));}finally{flight.current=false;if(active.current)setBusy(false);}}
 useEffect(()=>{active.current=true;void run(async()=>{const saved=sessionStorage.getItem(key),retained=saved?reconcileIntent(JSON.parse(saved),instance):null;if(retained)setIntent(retained);await read();if(retained)await recover(retained,false);});return()=>{active.current=false;};},[]); // identity-scoped keyed component
 async function recover(retained:ReconcileIntent|null=intent,notify=true){if(!retained)return;guard();const actor=await access.session();guard();if(actor.subject_type!=='human'||actor.subject_id!==retained.actor)throw Error('请由原操作者核实');
  const value=operationReceipt(await platform.http.request('/capability-invocations/'+retained.invocation+'/operation-requests/'+retained.request),retained);guard();setReceipt(value);await read();if(notify&&['completed','rejected'].includes(value.state))onChanged?.();
 }
 async function submit(){if(!selected||!confirmed||intent)return;guard();const actor=await access.session();guard();if(actor.subject_type!=='human')throw Error('需要当前人员身份');
  const value:ReconcileIntent={actor:actor.subject_id,instance,invocation:selected.id,revision:selected.revision,request:randomId()},raw=JSON.stringify(value);sessionStorage.setItem(key,raw);if(sessionStorage.getItem(key)!==raw)throw Error('无法保留原核对请求');setIntent(value);setReceipt(null);setSelected(null);
  let result:unknown;try{result=await platform.http.request('/capability-invocations/'+value.invocation+'/reconcile','POST',{request_id:value.request,expected_revision:value.revision});}catch(e){if(e instanceof HttpResponseError&&[401,403,404,409,422].includes(e.status)){sessionStorage.removeItem(key);setIntent(null);}throw e;}
  guard();setReceipt(operationReceipt(result,value));await read();
 }
 const terminal=receipt&&['completed','rejected'].includes(receipt.state);
 return <div className="stack"><div className="card-toolbar"><h3>外部能力执行</h3><Button variant="secondary" disabled={busy} onClick={()=>void run(async()=>{await read();onChanged?.();})}>刷新执行记录</Button></div>
 {error&&<Alert tone="red">{intent?'原核对回执尚未核实，请读取原核对结果。':error}</Alert>}{intent&&<Alert tone={terminal?'blue':'amber'} title={receipt?executionLabel(receipt.state):'原核对请求待核实'}><p>请求 {intent.request}</p>{receipt?.result_state&&<p>执行结果：{executionLabel(receipt.result_state)}</p>}<Button disabled={busy} onClick={()=>void run(()=>recover())}>读取原核对结果</Button>{terminal&&<Button variant="secondary" disabled={busy} onClick={()=>{sessionStorage.removeItem(key);setIntent(null);setReceipt(null);}}>关闭核对回执</Button>}</Alert>}
 {rows===null?<Skeleton/>:!rows.length?<Empty title="暂无可读取的能力执行记录"/>:rows.map(row=><section className="stack" key={row.id}><h3>{nodes.find(n=>n.id===row.node_id)?.name??row.node_id}</h3><p>{executionLabel(row.state)} · {executionLabel(row.continuation)}</p><small className="muted">{row.id} · 修订 {row.revision}</small>{Object.keys(row.output).length>0&&<pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere',maxHeight:320,overflow:'auto'}}>{JSON.stringify(row.output,null,2)}</pre>}{row.can_reconcile&&<Button variant="secondary" disabled={busy||!!intent} onClick={()=>{setSelected(row);setConfirmed(false);}}>核对执行结果</Button>}</section>)}
 <Modal open={!!selected} title="核对执行结果" scrollBody onClose={()=>setSelected(null)} footer={<><Button variant="secondary" onClick={()=>setSelected(null)}>取消</Button><Button disabled={!confirmed||busy||!!intent} onClick={()=>void run(submit)}>确认核对</Button></>}><p>按已发布的查询契约核对这次调用的外部结果。</p><p>{selected?.id}</p><Checkbox label="已确认核对此次执行" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/></Modal></div>;
}
