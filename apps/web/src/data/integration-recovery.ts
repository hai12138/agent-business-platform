import {access,accessToken,platformId,type AccessSession,type MemoryAccessToken} from './access';
import {DataError} from './contracts';
import type {DiscoveryBinding,IntegrationRepository} from './integration-api';

type Pending={actor:string;requestId:string;target:string;kind:'test';binding?:never}|{actor:string;requestId:string;target:string;kind:'discovery';binding:DiscoveryBinding};
const PREFIX='abp.integration-request.v1:';
const fail=()=>new DataError('validation','原集成请求无法核实，请保留请求记录');
type StoragePort=Pick<Storage,'getItem'|'setItem'>;
function browserStorage(){try{return typeof window==='undefined'?undefined:window.sessionStorage;}catch{return undefined;}}

/** Stores references only, never credentials, test inputs or provider output. */
export class IntegrationRecovery {
 constructor(private storage:StoragePort|undefined=browserStorage(),private session:()=>Promise<AccessSession>=()=>access.session(),private token:MemoryAccessToken=accessToken){}
 private stamp(){if(!this.token.checkAvailability())throw new DataError('permission','请重新登录');return this.token.sessionSnapshot()+':'+this.token.availabilitySnapshot();}
 private key(kind:Pending['kind'],target:string){return PREFIX+kind+':'+target;}
 pending(kind:Pending['kind'],target:string):Pending|null{
  const raw=this.storage?.getItem(this.key(kind,target));if(!raw)return null;
  const p=JSON.parse(raw) as Pending;
  if(!p||p.kind!==kind||p.target!==target)throw fail();platformId(p.actor);platformId(p.requestId);
  if(p.kind==='test'){const parts=target.split('@');platformId(parts[0]);if(parts.length!==2||!/^[1-9]\d*$/.test(parts[1]))throw fail();}
  else{platformId(target);if(!p.binding||p.binding.sourceId!==target||!Number.isSafeInteger(p.binding.revision)||p.binding.revision<1)throw fail();platformId(p.binding.id);}
  return p;
 }
 private save(p:Pending,value:string){if(!this.storage)throw new DataError('validation','无法保存原请求，尚未提交');const key=this.key(p.kind,p.target);this.storage.setItem(key,value);if(this.storage.getItem(key)!==value)throw fail();}
 async remember(kind:'test',target:string,requestId:string):Promise<Pending>;
 async remember(kind:'discovery',target:string,requestId:string,binding:DiscoveryBinding):Promise<Pending>;
 async remember(kind:Pending['kind'],target:string,requestId:string,binding?:DiscoveryBinding):Promise<Pending>{
  if(this.pending(kind,target))throw new DataError('conflict','请先读取原集成请求');
  const stamp=this.stamp(),actor=await this.session();if(stamp!==this.stamp()||actor.subject_type!=='human')throw fail();
  if(this.pending(kind,target))throw new DataError('conflict','请先读取原集成请求');
  const p:Pending=kind==='test'?{kind,target,requestId,actor:actor.subject_id}:{kind,target,requestId,actor:actor.subject_id,binding:structuredClone(binding!)};
  this.save(p,JSON.stringify(p));this.pending(kind,target);return p;
 }
 clear(p:Pending){if(JSON.stringify(this.pending(p.kind,p.target))!==JSON.stringify(p))throw fail();this.save(p,'');}
 async recover(p:Pending,api:IntegrationRepository){
  if(JSON.stringify(this.pending(p.kind,p.target))!==JSON.stringify(p))throw fail();
  const stamp=this.stamp(),actor=await this.session();
  if(stamp!==this.stamp()||actor.subject_type!=='human'||actor.subject_id!==p.actor)throw new DataError('permission','请由原操作者读取请求回执');
  const result=p.kind==='test'?await api.testRequest(p.target,p.requestId):await api.discoveryRequest(p.binding,p.requestId);
  if(stamp!==this.stamp())throw fail();return result;
 }
}
export type PendingIntegrationRequest=Pending;
