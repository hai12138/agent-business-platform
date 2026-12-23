import {useCallback,useEffect,useRef,useState,useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import {HttpResponseError} from '../data/contracts';
import {commandSettled,followRuntime} from '../data/poll';
import {runtimeClient} from '../data/runtime-client';
import type {RuntimeCommand,RuntimeStart,RuntimeValue} from '../data/workflow-runtime-contract';
import type {RuntimeSubmission} from '../data/workflow-runtime';
import {Alert,Badge,Button,Card,Checkbox,Empty,ErrorState,PageHeader,Skeleton,Table} from '../ui/components';
import {Link} from '../ui/router';
import {CommandReceipt,RuntimeFields,runtimeError,useRuntimeRead} from './RuntimeInteraction';
import './resources.css';
import {NotificationRuntimePanel} from './LocalNotifications';
import {SlaRuntimePanel} from './SlaRuntime';
import {TriggerRuntimePanel} from './TriggerRuntime';
import {RuntimeConnectionScope} from './RuntimeConnectionScope';

function StartForm({view}:{view:RuntimeStart}){
 const [values,setValues]=useState<Record<string,RuntimeValue>>({}),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[receipt,setReceipt]=useState<RuntimeCommand>(),[error,setError]=useState('');
 const submission=useRef<RuntimeSubmission|undefined>(undefined);
 const generation=useSyncExternalStore(accessToken.subscribe,accessToken.snapshot,accessToken.snapshot),initialGeneration=useRef(generation),expired=generation!==initialGeneration.current;
 const [waiting,setWaiting]=useState(false),mounted=useRef(true);
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
 const alive=()=>mounted.current&&accessToken.snapshot()===initialGeneration.current;
 async function follow(sent:RuntimeSubmission){
  setWaiting(true);
  const outcome=await followRuntime(()=>sent.refresh(),commandSettled,alive);
  if(!alive())return;
  setWaiting(false);
  if(outcome.kind==='done')setReceipt(outcome.value);else if(outcome.kind==='error')setError(runtimeError(outcome.reason));
 }
 async function submit(){if(busy||submission.current||expired)return;setBusy(true);setError('');try{const sent=submission.current=runtimeClient.prepareStart(view,values,confirmed),result=await sent.submit();setReceipt(result);if(!commandSettled(result))await follow(sent);}catch(reason){
  if(reason instanceof HttpResponseError&&[400,422].includes(reason.status)){submission.current=undefined;setConfirmed(false);setError(runtimeError(reason)+'；输入已保留，请修正后重新确认。');}
  else setError(runtimeError(reason)+'；输入已保留。未取得回执时先核对服务端命令，不要重复发起。');
 }finally{setBusy(false);}}
 async function refresh(){if(!submission.current)return;setBusy(true);try{setReceipt(await submission.current.refresh());setError('');}catch(reason){setError(runtimeError(reason));}finally{setBusy(false);}}
 return <div className="stack"><Badge tone="blue">真实平台与工作流</Badge><h3>{view.deployment.business_name}</h3><p className="muted">固定版本 {view.deployment.version_id}</p><RuntimeFields fields={view.fields} values={values} disabled={busy||!!submission.current||expired} onChange={(id,value)=>setValues({...values,[id]:value})}/><Checkbox label="确认以当前身份启动该固定版本" checked={confirmed} disabled={busy||!!submission.current||expired} onChange={event=>setConfirmed(event.target.checked)}/><Button busy={busy} disabled={!confirmed||!!submission.current||expired} onClick={()=>void submit()}>{waiting?'正在处理…':'确认提交'}</Button>{expired&&<Alert tone="amber">会话已变化，请重新选择部署并核对身份；本次输入未提交。</Alert>}<CommandReceipt receipt={receipt} error={error} waiting={waiting} onRefresh={receipt&&!busy?()=>void refresh():undefined}/>{receipt?.state==='succeeded'&&<Link className="button button-secondary" href={'/runtime/'+receipt.target_id}>查看业务实例</Link>}</div>;
}
function StartSelection({id}:{id:string}){const read=useCallback(()=>runtimeClient.startInteraction(id),[id]),state=useRuntimeRead(read);return state.loading?<Skeleton/>:state.error?<ErrorState message={state.error} onRetry={state.reload}/>:state.data?<StartForm key={state.data.deployment.id} view={state.data}/>:null;}
/** Existing TEST Playground; not a new test execution engine or Production Ready gate. */
export function RealRuntimeTest(){
 const read=useCallback(()=>runtimeClient.deployments(),[]),state=useRuntimeRead(read),[selected,setSelected]=useState('');
 const deployment=state.data?.find(d=>d.id===selected)??state.data?.[0];
 return <><PageHeader title="调试与测试" description="工作流调试" actions={<Button variant="secondary" onClick={state.reload}>刷新部署</Button>}/><div className="test-workspace"><Card title="部署列表">{state.loading?<Skeleton/>:state.error?<ErrorState message={state.error} onRetry={state.reload}/>:state.data?.length?<Table rows={state.data} rowKey={d=>d.id} columns={[{key:'name',title:'固定版本',render:d=><button className="link-button" onClick={()=>setSelected(d.id)}>{d.business_name}<small className="muted"> · {d.version_id.slice(0,8)}</small></button>},{key:'ready',title:'执行准备',render:d=>d.ready?'已部署':'等待部署'}]}/>:<Empty title="暂无可见部署" description="需要显式部署权限或该业务的执行权限。"/>}</Card><Card title="调试区">{deployment?<StartSelection key={deployment.id} id={deployment.id}/>:<Empty title="请选择部署"/>}</Card><Card title="执行证据">{deployment&&<><RuntimeConnectionScope businessId={deployment.business_id} deploymentId={deployment.id}/><NotificationRuntimePanel deploymentId={deployment.id}/><SlaRuntimePanel deploymentId={deployment.id}/><TriggerRuntimePanel deploymentId={deployment.id}/></>}<p className="spaced">将启动一张测试实例。</p><Link href="/runtime">查看运行事实</Link></Card></div><Card title="生产就绪检查" className="spaced"><Badge tone="amber">未评估</Badge></Card></>;
}
