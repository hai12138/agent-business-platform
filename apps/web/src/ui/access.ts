import { useEffect,useState,useSyncExternalStore } from 'react';
import { access,accessToken,type AccessRequest } from '../data/access';

/** UX hint only. Every command and the Backend recheck current authority independently. */
export function useAccessGrant(request:AccessRequest|undefined,previewAllowed=false){
  const generation=useSyncExternalStore(accessToken.subscribe,accessToken.snapshot,accessToken.snapshot);
  const key=request?JSON.stringify(request):'';
  const [result,setResult]=useState({key:'',generation:-1,allowed:false});
  useEffect(()=>{
    if(!key)return;let active=true;let sequence=0;
    const refresh=()=>{const current=++sequence;void access.decide(JSON.parse(key) as AccessRequest).then(decision=>{if(active&&current===sequence)setResult({key,generation,allowed:decision.decision==='allow'});}).catch(()=>{if(active&&current===sequence)setResult({key,generation,allowed:false});});};
    refresh();window.addEventListener('focus',refresh);const timer=window.setInterval(refresh,10000);
    return()=>{active=false;window.removeEventListener('focus',refresh);window.clearInterval(timer);};
  },[key,generation]);
  return !request?previewAllowed:result.key===key&&result.generation===generation&&result.allowed;
}
