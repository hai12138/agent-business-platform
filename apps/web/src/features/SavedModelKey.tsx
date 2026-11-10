import {useEffect,useRef,useState,useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import {DataError} from '../data/contracts';
import type {CredentialTarget} from '../data/model-credentials';
import {credentialTargetAllows} from '../data/model-credentials';
import {ModelKeyRevealClient,type KeyRevealStatus} from '../data/model-key-reveal';
import {platform} from '../data/service';
import {Button} from '../ui/components';

const client=new ModelKeyRevealClient(platform.http);
function readError(error:unknown){
  const item='已保存密钥状态';
  if(error instanceof DataError){
    if(error.code==='permission')return `当前账号无权读取${item}，请核对会话和权限。`;
    if(error.code==='not_found')return `${item}不可用；请核对当前模型修订或服务路由。`;
    if(error.code==='network'||error.code==='unsupported')return `${item}读取失败；请核对服务连接。`;
  }
  return `${item}响应无效；请重新打开配置核对。`;
}
/** Editor-open read only. Plaintext is never copied into the replacement password field. */
export function SavedModelKey({row,generation,active=true,dirty=false,saving=false,onReplace}:{row:CredentialTarget;generation:number;active?:boolean;dirty?:boolean;saving?:boolean;onReplace:()=>void}){
  const availability=useSyncExternalStore(accessToken.subscribe,accessToken.availabilitySnapshot,accessToken.availabilitySnapshot);
  const target=row.id+':'+row.revision+':'+generation+':'+availability;
  const eligible=credentialTargetAllows(row,'read');
  const current=useRef(target);current.current=target;
  const [status,setStatus]=useState<{target:string;value:KeyRevealStatus}>(),[error,setError]=useState('');
  const sequence=useRef(0),mounted=useRef(false),pending=useRef<AbortController|undefined>(undefined);
  const value=status?.target===target?status.value:undefined;
  useEffect(()=>{
    mounted.current=true;let epoch=availability;
    const clear=()=>{const next=accessToken.availabilitySnapshot();if(next===epoch&&accessToken.isAvailable())return;epoch=next;sequence.current++;
      const request=pending.current;pending.current=undefined;setStatus(undefined);setError('');request?.abort();
    };
    const unsubscribe=accessToken.subscribe(clear);clear();
    return()=>{unsubscribe();mounted.current=false;sequence.current++;};
  },[]);
  useEffect(()=>{
    const run=++sequence.current,request=new AbortController();pending.current=request;
    const currentRequest=()=>{
      const same=()=>!request.signal.aborted&&mounted.current&&current.current===target&&sequence.current===run&&generation===accessToken.snapshot()&&availability===accessToken.availabilitySnapshot();
      return same()&&accessToken.checkAvailability()&&!!accessToken.read()&&same();
    };
    setStatus(undefined);setError('');
    if(active&&eligible&&!dirty&&!saving&&currentRequest()){
      void (async()=>{
        try{
          const state=await client.status(row,request.signal);
          if(currentRequest())setStatus({target,value:state});
        }catch(error){
          if(currentRequest())setError(readError(error));
        }
      })();
    }
    return()=>{if(pending.current===request){pending.current=undefined;sequence.current++;}request.abort();};
  },[target,active,eligible,dirty,saving]);
  return <section className="saved-model-key stack" aria-label="已保存的 API 密钥">
    <h3>已保存的 API 密钥</h3>
    {active&&!eligible?<p className="muted" role="status">当前配置不是可读取的测试环境当前修订，无法查看已保存密钥。</p>:active&&dirty?<p className="muted">配置已修改，旧密钥已隐藏；重新打开可读取当前保存的密钥。</p>:active&&saving?<p className="muted">正在保存配置；完成后将重新读取已保存密钥。</p>:active&&!value&&!error?<p className="muted" role="status">正在核对已保存密钥状态…</p>:null}
    {eligible&&!dirty&&!saving&&value?.status==='stored'?<>
      <p>留空保留已保存的密钥。</p>
      <p className="muted" role="status">已保存，不支持查看明文</p>
      <div className="actions"><Button variant="secondary" disabled={saving} onClick={onReplace}>更换密钥</Button></div>
    </>:eligible&&!dirty&&!saving&&value&&<p className="muted">{value.status==='revoked'?'已保存的密钥已撤销。':value.status==='expired'?'原临时密钥已过期。':value.status==='missing'?'尚未保存 API 密钥。':'当前凭据记录不可用于查看；请核对配置。'}</p>}
    {eligible&&!dirty&&!saving&&error&&<p role="status">{error}</p>}
  </section>;
}
