import {accessToken} from './access';
import { useCallback,useEffect,useMemo,useState,useSyncExternalStore } from 'react';
import { businessWorkspace } from './business-workspace';
import type { BusinessVersion } from './business-modeling-contract';
import type { Module } from './contracts';
import { platform } from './service';
import { RecordListQuery } from './record-query';
export function useRecords(module:Module){
 const query=useMemo(()=>new RecordListQuery(platform,module),[module]);
 const state=useSyncExternalStore(query.subscribe,query.snapshot,query.snapshot);
 useEffect(()=>{void query.refresh();return query.cancel;},[query]);
 return {...state,reload:query.refresh};
}

export function useBusinessRecords(module:Module,businessId?:string,revision?:number){
 const query=useMemo(()=>new RecordListQuery({list:()=>businessWorkspace.related(module,businessId)},module),[module,businessId,revision]);
 const state=useSyncExternalStore(query.subscribe,query.snapshot,query.snapshot);
 useEffect(()=>{void query.refresh();return query.cancel;},[query]);
 return {...state,reload:query.refresh};
}
export function useBusinessVersions(businessId:string,revision?:number){
 const generation=useSyncExternalStore(accessToken.subscribe,accessToken.snapshot,accessToken.snapshot);
 const [sequence,setSequence]=useState(0);
 const reload=useCallback(()=>setSequence(value=>value+1),[]);
 const context=useMemo(()=>({businessId,revision,sequence,generation}),[businessId,revision,sequence,generation]);
 const [result,setResult]=useState<{context:typeof context;rows:BusinessVersion[];error:string}>();
 useEffect(()=>{let active=true;void (platform.modeFor('businesses')==='api'?platform.http.businesses.versions(businessId):Promise.resolve([])).then(rows=>{if(active)setResult({context,rows,error:''});}).catch(reason=>{if(active)setResult({context,rows:[],error:reason instanceof Error?reason.message:'版本读取失败'});});return()=>{active=false;};},[businessId,context]);
 return result?.context===context?{...result,loading:false,reload}:{rows:[],error:'',loading:true,reload};
}
