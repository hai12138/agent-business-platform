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
 const [rows,setRows]=useState<BusinessVersion[]>([]),[error,setError]=useState(''),[sequence,setSequence]=useState(0);
 const reload=useCallback(()=>setSequence(value=>value+1),[]);
 useEffect(()=>{let active=true;if(platform.modeFor('businesses')==='api')void platform.http.businesses.versions(businessId).then(values=>{if(active){setRows(values);setError('');}}).catch(reason=>{if(active)setError(reason instanceof Error?reason.message:'版本读取失败');});return()=>{active=false;};},[businessId,revision,sequence]);
 return {rows,error,reload};
}
