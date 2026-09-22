import { useEffect,useMemo,useSyncExternalStore } from 'react';
import type { Module } from './contracts';
import { platform } from './service';
import { RecordListQuery } from './record-query';
export function useRecords(module:Module){
 const query=useMemo(()=>new RecordListQuery(platform,module),[module]);
 const state=useSyncExternalStore(query.subscribe,query.snapshot,query.snapshot);
 useEffect(()=>{void query.refresh();return query.cancel;},[query]);
 return {...state,reload:query.refresh};
}
