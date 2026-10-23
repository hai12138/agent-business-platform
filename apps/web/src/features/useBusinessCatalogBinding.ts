import {useEffect, useRef, useState, useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import {realBlueprint, type BusinessModelingRepository} from '../data/business-api';
import {isCatalogKind} from '../data/business-catalog';
import type {Requirement} from '../data/business-modeling-contract';
import {DataError, HttpResponseError, type RecordModel} from '../data/contracts';
import {platform} from '../data/service';

type Phase='idle'|'loading'|'ready'|'saving'|'unknown'|'error'|'stale'|'done';
interface State {scope:object;query:string;rows:RecordModel[];choice:string;phase:Phase;message:string}
interface Pending {owner:string;base:number;candidate:RecordModel}
const message=(reason:unknown)=>reason instanceof DataError&&reason.code==='permission'?'当前账号无权读取或绑定此资源，请核对权限。':reason instanceof DataError&&reason.code==='conflict'?'业务或资源版本已变化，请读取当前业务后重新选择。':'目录读取失败，请重试读取。';
/** One confirmed need, no optimistic write and no automatic replay after an uncertain receipt. */
export function useBusinessCatalogBinding(record:RecordModel,need:Requirement,onSaved:()=>void,api:BusinessModelingRepository=platform.http.businesses){
 const session=useSyncExternalStore(accessToken.subscribe,accessToken.sessionSnapshot,accessToken.sessionSnapshot);
 useSyncExternalStore(accessToken.subscribe,accessToken.availabilitySnapshot,accessToken.availabilitySnapshot);
 const owner=[session,record.id,need.id].join(':'),key=owner+':'+record.revision+':'+JSON.stringify(need);
 const scopeRef=useRef({key});if(scopeRef.current.key!==key)scopeRef.current={key};const scope=scopeRef.current;
 const pending=useRef<Pending|undefined>(undefined);if(pending.current?.owner!==owner)pending.current=undefined;
 const alive=useRef(true),serial=useRef(0),writing=useRef(false);
 useEffect(()=>{alive.current=true;return()=>{alive.current=false;};},[]);
 const empty:State={scope,query:'',rows:[],choice:'',phase:pending.current?'unknown':'idle',message:''};
 const [saved,setSaved]=useState<State>(empty),state=saved.scope===scope?saved:empty;
 if(saved.scope!==scope)setSaved(empty);
 const live=useRef(state);live.current=state;
 const owns=()=>alive.current&&scopeRef.current===scope&&accessToken.sessionSnapshot()===session;
 const available=()=>owns()&&accessToken.checkAvailability();
 const valid=()=>available()&&record.source==='api'&&record.status==='Draft'&&need.confirmed&&isCatalogKind(need.kind);
 const update=(patch:Partial<State>)=>{if(owns()){live.current={...live.current,...patch,scope};setSaved(live.current);}};
 function setQuery(value:string){if(!owns()||pending.current||writing.current)return;serial.current++;update({query:value,rows:[],choice:'',phase:'idle',message:''});}
 function choose(id:string){if(valid()&&!pending.current&&!writing.current&&live.current.rows.some(row=>row.id===id))update({choice:id});}
 function cancel(){if(!owns()||pending.current||writing.current)return;serial.current++;update({query:'',rows:[],choice:'',phase:'idle',message:''});}
 async function search(){
  if(!valid()||pending.current||writing.current)return;
  const request=++serial.current;update({phase:'loading',rows:[],choice:'',message:''});
  try{const rows=await api.resources(record.id,need.kind,live.current.query);if(owns()&&serial.current===request)update({rows,phase:'ready'});}
  catch(reason){if(owns()&&serial.current===request)update({phase:'error',message:message(reason)});}
 }
 async function readCurrent(){
  if(!available()||writing.current)return;
  const request=++serial.current,attempt=pending.current;update({phase:'loading',message:''});
  try{
   const current=await api.get(record.id);
   if(!owns()||serial.current!==request)return;
   if(current.id!==record.id)throw new DataError('conflict','业务身份不一致');
   if(attempt){
    const binding=realBlueprint(current).bindings.find(binding=>binding.requirement_id===need.id);
    if(current.revision<=attempt.base||binding?.reference.resource_id!==attempt.candidate.id||binding.reference.version!==attempt.candidate.fields.version){update({phase:'unknown',message:'尚未读到本次绑定结果。请继续核查，不要重复提交。'});return;}
   }
   await api.inspection(current);
   if(!owns()||serial.current!==request)return;
   pending.current=undefined;update({phase:attempt?'done':'stale',rows:[],choice:'',message:attempt?'已读回绑定和当前准备状态。':'已读取当前业务，请重新选择资源。'});onSaved();
  }catch(reason){if(owns()&&serial.current===request)update({phase:attempt?'unknown':'error',message:attempt?'绑定结果仍待核查；不会重复提交。':message(reason)});}
 }
 async function confirm(){
  const candidate=live.current.rows.find(row=>row.id===live.current.choice);
  if(!valid()||!candidate||pending.current||writing.current||live.current.phase!=='ready')return;
  const attempt:Pending={owner,base:record.revision,candidate};pending.current=attempt;writing.current=true;serial.current++;
  update({phase:'saving',message:''});
  try{
   await api.bindCatalog(record,need.id,candidate);
   if(!owns())return;
   writing.current=false;await readCurrent();
  }catch(reason){
   if(!owns())return;
   const rejected=reason instanceof HttpResponseError&&reason.status>=400&&reason.status<500&&reason.status!==408;
   if(rejected)pending.current=undefined;
   update({phase:rejected?'stale':'unknown',rows:[],choice:'',message:rejected?message(reason):'绑定结果未知，请读取当前业务核查；不会自动重发。'});
  }finally{writing.current=false;}
 }
 return {...state,search,setQuery,choose,cancel,confirm,readCurrent,available:accessToken.isAvailable(),pending:!!pending.current,busy:state.phase==='loading'||state.phase==='saving'};
}
