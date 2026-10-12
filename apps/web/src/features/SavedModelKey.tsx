import {useEffect,useRef,useState} from 'react';
import type {CredentialTarget} from '../data/model-credentials';
import {ModelKeyRevealClient,type KeyRevealStatus} from '../data/model-key-reveal';
import {platform} from '../data/service';
import {Button,Input} from '../ui/components';

const client=new ModelKeyRevealClient(platform.http);
/** Editor-open read only. Plaintext is never copied into the replacement password field. */
export function SavedModelKey({row,generation,active=true,dirty=false,saving=false,onReplace}:{row:CredentialTarget;generation:number;active?:boolean;dirty?:boolean;saving?:boolean;onReplace:()=>void}){
  const target=row.id+':'+row.revision+':'+generation;
  const current=useRef(target);current.current=target;
  const [status,setStatus]=useState<{target:string;value:KeyRevealStatus}>(),[shown,setShown]=useState<{target:string;secret:string}>(),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const sequence=useRef(0),mounted=useRef(false);
  const value=status?.target===target?status.value:undefined;
  const secret=active&&!dirty&&!saving&&shown?.target===target?shown.secret:'';
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;sequence.current++;};},[]);
  useEffect(()=>{
    const run=++sequence.current,request=new AbortController();
    setStatus(undefined);setShown(undefined);setError('');setBusy(false);
    if(active&&!dirty&&!saving){
      setBusy(true);
      void (async()=>{
        try{
          const state=await client.status(row,request.signal);
          if(request.signal.aborted||!mounted.current||current.current!==target||sequence.current!==run)return;
          setStatus({target,value:state});
          if(state.status==='stored'&&state.reveal_allowed){
            const text=await client.reveal(row,state,request.signal);
            if(!request.signal.aborted&&mounted.current&&current.current===target&&sequence.current===run)setShown({target,secret:text});
          }
        }catch{
          if(!request.signal.aborted&&mounted.current&&current.current===target&&sequence.current===run)setError('未能读取当前已保存 Key；请核对会话和权限。');
        }finally{
          if(!request.signal.aborted&&mounted.current&&current.current===target&&sequence.current===run)setBusy(false);
        }
      })();
    }
    return()=>{sequence.current++;request.abort();};
  },[target,active,dirty,saving]);
  return <div className="stack" aria-label="已保存的 API Key">
    {value?.status==='stored'?<>
      <p>API Key 已保存在服务端。重新打开配置会从服务端读取；关闭配置不会删除或撤销。下方更换输入框留空表示保留。</p>
      <Input aria-label="已保存 Key 的只读显示" readOnly autoComplete="off" value={secret||'••••••••'}/>
      <div className="actions"><Button variant="secondary" disabled={saving} onClick={onReplace}>更换 Key</Button></div>
      {!value.feature_enabled?<p className="muted">当前服务尚未启用自动查看已保存 Key。</p>:!value.reveal_allowed?<p className="muted">当前管理权限不足，无法查看已保存 Key。</p>:busy&&<p className="muted">正在读取当前已保存 Key。</p>}
    </>:value&&<p className="muted">{value.status==='revoked'?'已保存的 Key 已撤销。':value.status==='expired'?'原临时 Key 已过期。':value.status==='missing'?'尚未保存 API Key。':'当前凭据记录不可用于查看；请核对配置。'}</p>}
    {error&&<p role="status">{error}</p>}
  </div>;
}
