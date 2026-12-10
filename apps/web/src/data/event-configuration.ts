import {accessToken,platformId,type MemoryAccessToken} from './access';
import {canonicalCapabilityValue} from './business-capability-authoring';
import {DataError,HttpResponseError,type RecordModel} from './contracts';
import type {IntegrationRepository} from './integration-api';
import { randomId } from './webcrypto';

interface Store{getItem(key:string):string|null;setItem(key:string,value:string):void}
export interface EventInput{source:string;sourceName:string;name:string;service:string;credential:string}
export interface EventConfiguration{
 actor:string;input:EventInput;sourceRequest:string;candidateRequest:string;bindingId:string;
 phase:'source'|'binding'|'candidate'|'done';uncertain:boolean;
 source:RecordModel|null;capability:RecordModel|null;
}
const KEY='abp.event-configuration.v1';
const bad=(message='事件配置回执无法核实')=>new DataError('validation',message);
const same=(a:unknown,b:unknown)=>canonicalCapabilityValue(a)===canonicalCapabilityValue(b);
const text=(v:string)=>{if(typeof v!=='string'||!v.trim()||v.trim().length>160||v.includes('\0'))throw bad('请填写名称');return v.trim();};
export class EventConfigurationClient{
 private flight=false;
 constructor(private api:IntegrationRepository,private session:()=>Promise<{subject_id:string;subject_type:string}>,private store:Store,private token:MemoryAccessToken=accessToken){}
 pending():EventConfiguration|null{
  const raw=this.store.getItem(KEY);if(!raw)return null;const p=JSON.parse(raw) as EventConfiguration;
  [p.actor,p.sourceRequest,p.candidateRequest,p.bindingId,p.input.service,p.input.credential].forEach(platformId);
  if(p.input.source)platformId(p.input.source);else text(p.input.sourceName);
  text(p.input.name);
  if(!['source','binding','candidate','done'].includes(p.phase)||typeof p.uncertain!=='boolean')throw bad();
  if(p.phase!=='source'&&(!p.source||p.source.fields.kind!=='event'))throw bad();
  return p;
 }
 private save(p:EventConfiguration|null){const raw=p?JSON.stringify(p):'';this.store.setItem(KEY,raw);if(this.store.getItem(KEY)!==raw)throw bad('无法保留原事件配置');}
 private stamp(){if(!this.token.checkAvailability())throw bad('请重新登录');return this.token.sessionSnapshot()+':'+this.token.availabilitySnapshot();}
 private async guarded<T>(fn:(actor:string,guard:()=>void)=>Promise<T>):Promise<T>{
  if(this.flight)throw bad('正在处理原配置');const stamp=this.stamp();this.flight=true;
  const guard=()=>{if(stamp!==this.stamp())throw bad('会话已变化，请由原人员核实');};
  try{const actor=await this.session();guard();if(actor.subject_type!=='human')throw bad('需要当前人员身份');return await fn(platformId(actor.subject_id),guard);}finally{this.flight=false;}
 }
 async start(input:EventInput){return this.guarded(async(actor,guard)=>{
  if(this.pending())throw bad('请先核实原事件配置');
  input={...input,name:text(input.name),source:input.source?platformId(input.source):'',sourceName:input.source?'':text(input.sourceName),service:platformId(input.service),credential:platformId(input.credential)};
  const p:EventConfiguration={actor,input,sourceRequest:randomId(),candidateRequest:randomId(),bindingId:randomId(),phase:'source',uncertain:false,source:null,capability:null};
  this.save(p);return this.advance(p,guard);
 });}
 async continue(){return this.guarded(async(actor,guard)=>{const p=this.pending();if(!p||p.actor!==actor||p.uncertain||p.phase==='done')throw bad('请核实原事件配置');return this.advance(p,guard);});}
 private binding(p:EventConfiguration){return {id:p.bindingId,revision:1,kind:'event',source_id:p.source!.id,environment:'TEST',service_identity_id:p.input.service,signing_credential_ref:p.input.credential,enabled:true};}
 private source(p:EventConfiguration,row:RecordModel){
  if(row.source!=='api'||row.module!=='data-sources'||row.fields.kind!=='event'||row.status!=='enabled'||(p.input.source?row.id!==p.input.source:row.name!==p.input.sourceName))throw bad();
  p.source=row;p.phase='binding';p.uncertain=false;
 }
 private capability(p:EventConfiguration,row:RecordModel){if(row.source!=='api'||row.module!=='capabilities'||row.fields.provider!==p.source!.id||row.fields.kind!=='Event'||row.name!==p.input.name)throw bad();p.capability=row;p.phase='done';p.uncertain=false;}
 private async advance(p:EventConfiguration,guard:()=>void){
  while(p.phase!=='done'){
   guard();if(!same(this.pending(),p))throw bad();p.uncertain=true;this.save(p);
   try{
    if(p.phase==='source'){const row=p.input.source?await this.api.get('data-sources',p.input.source):await this.api.createSource(p.input.sourceName,'event',p.sourceRequest);guard();this.source(p,row);}
    else if(p.phase==='binding'){const response=await this.api.bind(p.source!.id,this.binding(p));guard();if(!same(response,this.binding(p)))throw bad();p.phase='candidate';p.uncertain=false;}
    else{const row=await this.api.detect(p.source!.id,p.input.name,'Event',p.candidateRequest);guard();this.capability(p,row);}
    this.save(p);
   }catch(e){guard();if(e instanceof HttpResponseError&&[400,401,403,404,409,422].includes(e.status)){p.uncertain=false;this.save(p);}throw e;}
  }
  return p;
 }
 /** Recovery reads only the exact unfinished step; a later command needs explicit continuation. */
 async recover(){return this.guarded(async(actor,guard)=>{
  const p=this.pending();if(!p||p.actor!==actor)throw bad('请由原人员核实');
  if(!p.uncertain)return p;
  if(p.phase==='source'){const row=p.input.source?await this.api.get('data-sources',p.input.source):await this.api.sourceCreationRequest(p.sourceRequest);guard();this.source(p,row);}
  else if(p.phase==='binding'){const rows=await this.api.bindings(p.source!.id);guard();const matches=rows.filter(row=>row.id===p.bindingId&&row.revision===1);if(matches.length!==1||!same(matches[0],this.binding(p)))throw bad('尚未读到原绑定，请保留原请求');p.phase='candidate';p.uncertain=false;}
  else if(p.phase==='candidate'){const row=await this.api.creationRequest(p.candidateRequest);guard();this.capability(p,row);}
  else throw bad();
  this.save(p);return p;
 });}
 finish(){const p=this.pending();if(!p||p.phase!=='done'||p.uncertain)throw bad();this.save(null);}
}
