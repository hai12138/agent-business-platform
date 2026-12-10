import {accessToken,platformId,type MemoryAccessToken} from './access';
import {DataError,HttpResponseError} from './contracts';
import { randomId } from './webcrypto';

export interface ConfigurationReference {id:string;revision:number;sha256:string}
export interface ProcessingConfiguration {reference:ConfigurationReference;configuration:{id:string;revision:number;environment:'TEST';engine:ConfigurationReference;processing:ConfigurationReference;embedding:ConfigurationReference;egress:ConfigurationReference}}
export interface SourceGeneration {id:string;asset_id:string;source_revision:number;configuration:ProcessingConfiguration['configuration'];configuration_digest:string;actor_id:string;idempotency_key:string;created_at:string}
interface Transport {request(path:string,method?:string,body?:unknown):Promise<unknown>}
interface Storage {getItem(key:string):string|null;setItem(key:string,value:string):void}
interface Pending {actor:string;asset:string;key:string;revision:number;configuration:ConfigurationReference}
const KEY='abp.content.configuration.receipt.v1';
const invalid=()=>new DataError('validation','处理配置响应无效，请重新读取');
function object(value:unknown):Record<string,unknown>{if(!value||typeof value!=='object'||Array.isArray(value))throw invalid();return value as Record<string,unknown>;}
function positive(value:unknown):number{if(typeof value!=='number'||!Number.isSafeInteger(value)||value<1)throw invalid();return value;}
function hash(value:unknown):string{if(typeof value!=='string'||!(/^[a-f0-9]{64}$/).test(value))throw invalid();return value;}
function reference(value:unknown):ConfigurationReference{const r=object(value);if(Object.keys(r).sort().join(',')!=='id,revision,sha256')throw invalid();return {id:platformId(r.id),revision:positive(r.revision),sha256:hash(r.sha256)};}
function configuration(value:unknown):ProcessingConfiguration['configuration']{const r=object(value);platformId(r.id);positive(r.revision);if(!['TEST'].includes(String(r.environment)))throw invalid();for(const k of ['engine','processing','embedding','egress'])reference(r[k]);return r as unknown as ProcessingConfiguration['configuration'];}
function generation(value:unknown,asset:string,revision?:number):SourceGeneration{
 const r=object(value);platformId(r.id);platformId(r.actor_id);platformId(r.idempotency_key);positive(r.source_revision);hash(r.configuration_digest);configuration(r.configuration);
 if(r.asset_id!==asset||revision!==undefined&&r.source_revision!==revision||typeof r.created_at!=='string'||!Number.isFinite(Date.parse(String(r.created_at)))||r.published!==false||r.runtime_eligible!==false)throw invalid();return r as unknown as SourceGeneration;
}

/** Explicit immutable selection; capture never starts parsing or a model request. */
export class ContentConfigurationClient {
 private flight=false;
 constructor(private transport:Transport,private token:MemoryAccessToken=accessToken,private storage?:Storage){}
 private base(asset:string){return '/knowledge-assets/'+platformId(asset)+'/source-processing';}
 private stamp(){if(!this.token.checkAvailability())throw new DataError('permission','会话已过期，请重新登录');return this.token.snapshot()+':'+this.token.availabilitySnapshot();}
 private async read(path:string,method='GET',body?:unknown){const session=this.stamp(),result=await this.transport.request(path,method,body);if(this.stamp()!==session)throw new DataError('permission','会话已变化，请重新读取');return result;}
 private pendingRecord():Pending|null{
  if(!this.storage)return null;const raw=this.storage.getItem(KEY);if(!raw)return null;
  try{const r=object(JSON.parse(raw));if(Object.keys(r).sort().join(',')!=='actor,asset,configuration,key,revision')throw invalid();for(const key of ['actor','asset','key'])platformId(r[key]);positive(r.revision);reference(r.configuration);return r as unknown as Pending;}
  catch{throw new DataError('validation','处理版本回执记录无法读取，请保留记录');}
 }
 pending(){return this.pendingRecord()!==null;}
 private save(pending:Pending|null){if(!this.storage)throw new DataError('validation','无法保存处理版本回执，未提交');this.storage.setItem(KEY,pending?JSON.stringify(pending):'');}
 private async actor(){const r=object(await this.read('/access/session'));if(r.subject_type!=='human')throw new DataError('permission','处理配置需要当前人员');return platformId(r.subject_id);}
 async options(asset:string,revision:number):Promise<ProcessingConfiguration[]>{
  const r=object(await this.read(this.base(asset)+'/options'));if(r.asset_id!==asset||r.source_revision!==revision||!Array.isArray(r.configurations)||r.configurations.length>32)throw invalid();
  return r.configurations.map(value=>{const item=object(value),ref=reference(item.reference),config=configuration(item.configuration);if(ref.id!==config.id||ref.revision!==config.revision)throw invalid();return {reference:ref,configuration:config};});
 }
 async page(asset:string,revision:number,offset=0):Promise<{items:SourceGeneration[];next_offset:number|null}>{
  const r=object(await this.read(this.base(asset)+'/generations?revision='+positive(revision)+'&limit=20&offset='+offset));if(r.asset_id!==asset||r.source_revision!==revision||!Array.isArray(r.items)||r.items.length>20||r.next_offset!==null&&positive(r.next_offset)<=offset)throw invalid();
  return {items:r.items.map(item=>generation(item,asset,revision)),next_offset:r.next_offset as number|null};
 }
 private accepted(value:unknown,pending:Pending){const r=generation(value,pending.asset,pending.revision);if(r.actor_id!==pending.actor||r.idempotency_key!==pending.key||r.configuration.id!==pending.configuration.id||r.configuration.revision!==pending.configuration.revision||r.configuration_digest!==pending.configuration.sha256)throw invalid();return r;}
 async capture(asset:string,revision:number,choice:ConfigurationReference):Promise<SourceGeneration>{
  if(this.flight||this.pending())throw new DataError('conflict','请先核实原处理版本');const session=this.stamp();this.flight=true;
  try{const pending:Pending={actor:await this.actor(),asset:platformId(asset),key:randomId(),revision:positive(revision),configuration:reference(choice)};this.save(pending);
   try{const result=this.accepted(await this.read(this.base(asset)+'/generations','POST',{expected_revision:revision,configuration:pending.configuration,idempotency_key:pending.key}),pending);this.save(null);return result;}
   catch(error){if(session===this.token.snapshot()+':'+this.token.availabilitySnapshot()&&error instanceof HttpResponseError&&error.status<500)this.save(null);throw error;}
  }finally{this.flight=false;}
 }
 async recover():Promise<SourceGeneration|null>{
  if(this.flight)throw new DataError('conflict','正在核实处理版本');const pending=this.pendingRecord();if(!pending)return null;this.flight=true;
  try{if(await this.actor()!==pending.actor)throw new DataError('permission','请由原发起人员核实处理版本');const result=this.accepted(await this.read(this.base(pending.asset)+'/receipts/'+pending.key),pending);this.save(null);return result;}finally{this.flight=false;}
 }
}
