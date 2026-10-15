import {useEffect,useRef,useState} from 'react';
import type {CredentialTarget} from '../data/model-credentials';
import {ModelKeyRevealClient,type KeyRevealStatus} from '../data/model-key-reveal';
import {platform} from '../data/service';
import {Button,Input} from '../ui/components';
const client=new ModelKeyRevealClient(platform.http);
/** The read-only transient display is never the replacement-Key input or form payload. */
export function SavedModelKey({row,generation,active=true,dirty=false,saving=false,onReplace}:{row:CredentialTarget;generation:number;active?:boolean;dirty?:boolean;saving?:boolean;onReplace:()=>void}){
 const target=row.id+':'+row.revision+':'+generation;
 const current=useRef(target);current.current=target;
 const [status,setStatus]=useState<{target:string;value:KeyRevealStatus}>(),[shown,setShown]=useState<{target:string;secret:string}>(),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 const pending=useRef<AbortController|undefined>(undefined),sequence=useRef(0),mounted=useRef(false);
 const value=status?.target===target?status.value:undefined;
 const secret=active&&!dirty&&!saving&&shown?.target===target?shown.secret:'';
 function clear(){sequence.current++;pending.current?.abort();pending.current=undefined;setShown(undefined);setBusy(false);}
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;sequence.current++;pending.current?.abort();};},[]);
 useEffect(()=>{
  clear();setStatus(undefined);setError('');if(!active)return;
  const request=new AbortController();pending.current=request;
  void client.status(row,request.signal).then(value=>{if(!request.signal.aborted&&mounted.current&&current.current===target)setStatus({target,value});}).catch(()=>{if(!request.signal.aborted&&mounted.current&&current.current===target)setError('未取得已保存 Key 的查看状态；不会读取或更换 Key。');});
  return()=>{sequence.current++;request.abort();pending.current?.abort();};
 },[target,active]);
 useEffect(()=>{if(dirty||saving)clear();},[dirty,saving]);
 async function reveal(){
  if(busy||!active||dirty||saving||!value?.reveal_allowed)return;
  clear();const run=sequence.current,request=new AbortController();pending.current=request;setBusy(true);setError('');
  try{const text=await client.reveal(row,value,request.signal);if(mounted.current&&!request.signal.aborted&&current.current===target&&sequence.current===run)setShown({target,secret:text});}
  catch{if(mounted.current&&!request.signal.aborted&&current.current===target&&sequence.current===run){setShown(undefined);setError('无法查看当前 Key，请重新核对配置和管理权限。');}}
  finally{if(mounted.current&&current.current===target&&sequence.current===run)setBusy(false);}
 }
 return <div className="stack" aria-label="已保存的 API Key">
  {value?.status==='stored'?<><p>API Key 已保存；编辑时留空保留，不会自动回填。</p><Input aria-label="已保存 Key 的只读显示" readOnly autoComplete="off" value={secret||'••••••••'}/>
   <div className="actions">{secret?<Button variant="secondary" onClick={clear}>隐藏 API Key</Button>:<Button variant="secondary" busy={busy} disabled={!active||dirty||saving||!value.reveal_allowed} onClick={()=>void reveal()}>显示已保存 API Key</Button>}<Button variant="secondary" disabled={saving} onClick={()=>{clear();onReplace();}}>更换 Key</Button></div>
   {!value.feature_enabled?<p className="muted">管理员尚未启用查看已保存 Key。</p>:!value.reveal_allowed&&<p className="muted">当前管理权限不足，无法查看已保存 Key。</p>}</>:value&&<p className="muted">{value.status==='revoked'?'已保存的 Key 已撤销。':value.status==='expired'?'原临时 Key 已过期。':value.status==='missing'?'尚未保存 API Key。':'当前凭据记录不可用于查看；请核对配置。'}</p>}
  {error&&<p role="status">{error}</p>}
 </div>;
}
