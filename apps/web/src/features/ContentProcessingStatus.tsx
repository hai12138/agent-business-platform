import {useEffect,useRef,useState} from 'react';
import {accessToken} from '../data/access';
import type {ContentIntent} from '../data/content';
import {ContentProcessingClient,type ProcessingTarget,type ProcessingView} from '../data/content-processing';
import {HttpResponseError} from '../data/contracts';
import {platform} from '../data/service';
import {Alert,Button,Modal} from '../ui/components';
import {Link} from '../ui/router';
import {resourceError} from './resource-display';

function recoveryStorage(){try{return typeof window==='undefined'?undefined:window.sessionStorage;}catch{return undefined;}}
const client=new ContentProcessingClient(platform.http,accessToken,recoveryStorage());
const labels:Record<ProcessingView['state'],string>={blocked:'处理受阻',queued:'等待处理',dispatching:'处理中',pending_verification:'结果待核实',failed:'处理未完成',complete:'已有处理记录',cancelled:'已取消处理'};
export function ContentProcessingStatus({intent,disabled,onDenied,service=client}:{intent:ContentIntent;disabled:boolean;onDenied:()=>void;service?:ContentProcessingClient}){
  const target:ProcessingTarget={asset:intent.generation.asset_id,intent:intent.id,generation:intent.generation.id,revision:intent.generation.revision};
  const [state,setState]=useState<ProcessingView|null>(null),[loading,setLoading]=useState(true),[busy,setBusy]=useState(false),[error,setError]=useState(''),[confirm,setConfirm]=useState(false);
  const epoch=useRef(0),alive=useRef(true),working=useRef(false),denied=useRef(onDenied);denied.current=onDenied;
  const active=(ticket:number,session:ReturnType<typeof accessToken.snapshot>)=>alive.current&&ticket===epoch.current&&session===accessToken.snapshot();
  const fail=(reason:unknown)=>{
    if(reason instanceof HttpResponseError&&[401,403].includes(reason.status)){setState(null);setConfirm(false);denied.current();}
    setError(reason instanceof Error?resourceError(reason.message):'无法读取处理状态');
  };
  useEffect(()=>{
    alive.current=true;working.current=false;const ticket=++epoch.current,session=accessToken.snapshot();setState(null);setLoading(true);setBusy(false);setConfirm(false);setError('');
    service.read({asset:intent.generation.asset_id,intent:intent.id,generation:intent.generation.id,revision:intent.generation.revision}).then(value=>{if(active(ticket,session))setState(value);}).catch(reason=>{if(active(ticket,session)&&!(reason instanceof HttpResponseError&&reason.status===404))fail(reason);}).finally(()=>{if(active(ticket,session))setLoading(false);});
    return()=>{alive.current=false;epoch.current++;};
  },[service,intent.id,intent.generation.asset_id,intent.generation.id,intent.generation.revision]);
  const run=async(action:()=>Promise<ProcessingView>)=>{
    if(working.current)return;working.current=true;
    const ticket=++epoch.current,session=accessToken.snapshot();setBusy(true);setError('');
    try{const value=await action();if(active(ticket,session)){setState(value);setConfirm(false);}}
    catch(reason){if(active(ticket,session)){fail(reason);if(service.pending())setConfirm(false);}}
    finally{if(ticket===epoch.current)working.current=false;if(active(ticket,session)){setBusy(false);setLoading(false);}}
  };
  const pending=service.pending(),ownsPending=pending?.asset===target.asset&&pending.intent===target.intent;
  return <div className="resource-note spaced">
    <strong>{state?labels[state.state]:loading?'读取处理状态…':'尚未登记处理日志'} · 来源修订 {intent.generation.revision}</strong>
    <p>{state?.source_matches_current===false||!intent.current?'历史来源快照（非当前）':'当前来源快照'}</p>
    <small>请求 {intent.id} / 快照 {intent.generation.id}</small>
    <p>{state?.state==='cancelled'?'取消已记录；来源文件与原始请求保留。':state?.cancel_requested?'已请求取消，结果待核实；这不表示引擎已经停止。':'引擎与模型尚未准入，处理日志不代表可执行或已发布。'}</p>
    {error&&<Alert tone="red">{error}</Alert>}
    {ownsPending?<Alert tone="amber" title="命令待核实">仅查询已接受结果，不重发命令。<Button busy={busy} onClick={()=>void run(()=>service.recover(target))}>核实处理命令</Button></Alert>:pending?<Alert tone="amber">另一个处理请求待核实。<Link href={'/resources/knowledge/'+pending.asset}>打开对应知识库</Link></Alert>:null}
    <div className="actions spaced"><Button variant="secondary" disabled={loading||busy} onClick={()=>void run(()=>service.read(target))}>刷新处理状态</Button>
      {!state?<Button disabled={loading||busy||disabled||!!pending} onClick={()=>void run(()=>service.register(target))}>登记处理日志</Button>:<Button variant="secondary" disabled={busy||disabled||!!pending||state.state==='cancelled'||state.state==='complete'} onClick={()=>setConfirm(true)}>取消处理请求</Button>}
    </div>
    <Modal open={confirm} title="取消此处理请求" dismissible={!busy} onClose={()=>{if(!busy)setConfirm(false);}}>
      <p>取消针对当前请求和处理修订 {state?.state_revision}。文件与历史记录保留；已派发的处理仍需核实最终结果。</p>
      {error&&<Alert tone="red">{error}</Alert>}
      <footer className="modal-footer"><Button variant="secondary" disabled={busy} onClick={()=>setConfirm(false)}>返回</Button><Button busy={busy} disabled={!state||!!pending} onClick={()=>{if(state)void run(()=>service.cancel(target,state.state_revision));}}>确认取消处理</Button></footer>
    </Modal>
  </div>;
}
