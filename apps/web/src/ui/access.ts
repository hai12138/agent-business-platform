import { useEffect,useRef,useState,useSyncExternalStore } from 'react';
import { access,accessToken,type AccessRequest } from '../data/access';

/** UX hint only. Every command and the Backend recheck current authority independently. */
export function useAccessGrant(request:AccessRequest|undefined,previewAllowed=false){
  const generation=useSyncExternalStore(accessToken.subscribe,accessToken.snapshot,accessToken.snapshot);
  const epoch=useSyncExternalStore(accessToken.subscribe,accessToken.availabilitySnapshot,accessToken.availabilitySnapshot);
  const key=request?JSON.stringify(request):'';
  const scopeRef=useRef({key});if(scopeRef.current.key!==key)scopeRef.current={key};const scope=scopeRef.current;
  const [result,setResult]=useState({scope,generation:-1,epoch:-1,allowed:false});
  useEffect(()=>{
    if(!key)return;let active=true,sequence=0,timer:number|undefined;
    const owns=()=>active&&scopeRef.current===scope&&generation===accessToken.snapshot()&&epoch===accessToken.availabilitySnapshot();
    const available=()=>{if(!owns())return false;const usable=accessToken.checkAvailability();return owns()&&usable&&!!accessToken.read();};
    const refresh=()=>{
      if(!available())return;
      const current=++sequence,credential=accessToken.credentialSnapshot();
      void access.decide(JSON.parse(key) as AccessRequest).then(decision=>{
        if(current===sequence&&available()&&current===sequence)setResult({scope,generation,epoch,allowed:decision.decision==='allow'});
      }).catch(()=>{
        // A failed older credential cannot erase a newer session's existing hint.
        if(current===sequence&&available()&&current===sequence&&credential===accessToken.credentialSnapshot())setResult({scope,generation,epoch,allowed:false});
      });
    };
    const stop=()=>{active=false;sequence++;window.removeEventListener('focus',refresh);if(timer!==undefined)window.clearInterval(timer);};
    const unsubscribe=accessToken.subscribe(()=>{if(!owns()||!accessToken.isAvailable()||!accessToken.read())stop();});
    refresh();if(available()){window.addEventListener('focus',refresh);timer=window.setInterval(refresh,10000);}
    return()=>{stop();unsubscribe();};
  },[key,scope,generation,epoch]);
  return !request?previewAllowed:accessToken.isAvailable()&&!!accessToken.read()&&result.scope===scope&&result.generation===generation&&result.epoch===epoch&&result.allowed;
}
