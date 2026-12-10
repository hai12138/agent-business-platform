import {accessToken,platformId,type MemoryAccessToken} from './access';
import {canonicalCapabilityValue} from './business-capability-authoring';
import type {Configuration} from './business-modeling-contract';
import {DataError,HttpResponseError} from './contracts';
import {decodePluginRuntime,type PluginRuntimeConfiguration} from './plugin-runtime-contract';
import {decodeRuntimeCommand} from './workflow-runtime';
import type {RuntimeValue,RuntimeCommand} from './workflow-runtime-contract';
import type {NotificationRuntime} from './local-notifications';
import { randomId } from './webcrypto';
interface Transport {request(path:string,method?:string,body?:unknown):Promise<unknown>}
export interface TriggerExecution {
 occurrence:{id:string;activation_id:string;binding_id:string;kind:'event'|'schedule';source_event_id:string|null;source_instance_id:string|null;source_task_id:string|null;due:string|null;service_id:string;trace_id:string};
 timer:{occurrence_id:string;phase:string;fired_at:string|null}|null;
 start:{id:string;occurrence_id:string;command_id:string;instance_id:string;applicant_id:string;service_id:string}|null;
 command:RuntimeCommand|null;
}
export interface TriggerDeployment {deployment_id:string;business_id:string;version_id:string;snapshot_hash:string;configuration:PluginRuntimeConfiguration|null;configuration_digest:string|null;definitions:Configuration['triggers'];runtime:(NotificationRuntime&{activation:NotificationRuntime['activation']&{applicant_id:string;fields:Record<string,RuntimeValue>}})|null;recent:TriggerExecution[]}
interface Pending {actor:string;key:string;kind:'activate'|'control';target:string;body:Record<string,unknown>;expected:Record<string,unknown>}
const KEY='abp.local-triggers.pending.v1';
const fail=()=>new DataError('validation','触发器回执无法核实，请保留原请求');
const equal=(a:unknown,b:unknown)=>canonicalCapabilityValue(a)===canonicalCapabilityValue(b);
function obj(v:unknown):Record<string,unknown>{if(!v||typeof v!=='object'||Array.isArray(v))throw fail();return v as Record<string,unknown>;}
function date(v:unknown){if(typeof v!=='string'||!/(Z|[+-]\d\d:\d\d)$/.test(v)||!Number.isFinite(Date.parse(v)))throw fail();}
export class TriggerClient {
 private flight=false;private listeners=new Set<()=>void>();
 constructor(private transport:Transport,private token:MemoryAccessToken=accessToken,private storage?:Pick<Storage,'getItem'|'setItem'>){}
 subscribe=(fn:()=>void)=>{this.listeners.add(fn);return()=>{this.listeners.delete(fn);};};
 pendingSnapshot=()=>{try{return this.storage?.getItem(KEY)??'';}catch{return 'unreadable';}};
 private stamp(){if(!this.token.checkAvailability())throw new DataError('permission','请重新登录');return this.token.snapshot()+':'+this.token.availabilitySnapshot();}
 private async request(path:string,method='GET',body?:unknown){const stamp=this.stamp(),r=await this.transport.request(path,method,body);if(stamp!==this.stamp())throw new DataError('permission','会话已变化');return r;}
 async actor(){const a=obj(await this.request('/access/session'));if(a.subject_type!=='human')throw fail();return platformId(a.subject_id);}
 pending():Pending|null {const raw=this.storage?.getItem(KEY);if(!raw)return null;const p=obj(JSON.parse(raw));for(const k of ['actor','key','target'])platformId(p[k]);if(!['activate','control'].includes(String(p.kind)))throw fail();obj(p.body);obj(p.expected);return p as unknown as Pending;}
 private save(p:Pending|null){if(!this.storage)throw new DataError('validation','无法保存原请求，尚未提交');const value=p?JSON.stringify(p):'';this.storage.setItem(KEY,value);if(this.storage.getItem(KEY)!==value)throw fail();for(const fn of this.listeners)fn();}
 private settle(p:Pending){if(!equal(this.pending(),p))throw fail();this.save(null);}
 private accept(v:unknown,p:Pending){const r=obj(v),row=obj(p.kind==='activate'?r.activation??r:r.control??r);platformId(row.id);if(row.actor_id!==p.actor||row.idempotency_key!==p.key||Object.entries(p.expected).some(([k,v])=>!equal(row[k],v)))throw fail();return row;}
 private async command(p:Omit<Pending,'key'>,path:string){if(this.flight||this.pending())throw new DataError('conflict','请先读取原触发器操作');const stamp=this.stamp();this.flight=true;let saved:Pending|undefined;try{if(await this.actor()!==p.actor)throw new DataError('permission','请核对当前申请人');saved={...p,key:randomId()};this.save(saved);const r=this.accept(await this.request(path,'POST',{...p.body,idempotency_key:saved.key}),saved);if(stamp!==this.stamp())throw fail();this.settle(saved);return r;}catch(e){if(saved&&stamp===this.stamp()&&e instanceof HttpResponseError&&[400,401,403,409,422].includes(e.status))this.settle(saved);throw e;}finally{this.flight=false;}}
 async deployment(id:string):Promise<TriggerDeployment>{
  const r=obj(await this.request('/workflow-deployments/'+platformId(id)+'/triggers'));if(r.deployment_id!==id)throw fail();platformId(r.business_id);platformId(r.version_id);if(!/^[a-f0-9]{64}$/.test(String(r.snapshot_hash)))throw fail();
  if(r.configuration!==null){decodePluginRuntime(r.configuration);if(!/^[a-f0-9]{64}$/.test(String(r.configuration_digest)))throw fail();}
  if(!Array.isArray(r.definitions))throw fail();for(const d of r.definitions){const t=obj(d);if(!['manual','event','schedule'].includes(String(t.kind))||typeof t.name!=='string')throw fail();if(t.kind==='schedule')date(t.schedule);if(t.kind==='event'&&t.event_name!=='task.completed')throw fail();}
  let activation:Record<string,unknown>|undefined;
  if(r.runtime!==null){const x=obj(r.runtime),a=obj(x.activation),c=obj(x.control);activation=a;for(const k of ['id','actor_id','applicant_id','idempotency_key'])platformId(a[k]);obj(a.fields);if(a.actor_id!==a.applicant_id||a.deployment_id!==id||a.business_id!==r.business_id||a.version_id!==r.version_id||a.snapshot_hash!==r.snapshot_hash||a.configuration_digest!==r.configuration_digest||c.activation_id!==a.id||!Number.isSafeInteger(c.revision)||Number(c.revision)<1||typeof c.enabled!=='boolean')throw fail();}
  if(!Array.isArray(r.recent)||r.recent.length>50||!activation&&r.recent.length)throw fail();
  for(const v of r.recent){const x=obj(v),o=obj(x.occurrence);for(const k of ['id','activation_id','binding_id','service_id','trace_id'])platformId(o[k]);if(o.activation_id!==activation?.id)throw fail();
   if(o.kind==='schedule'){date(o.due);if(o.source_event_id!==null||o.source_instance_id!==null||o.source_task_id!==null)throw fail();const t=obj(x.timer);if(t.occurrence_id!==o.id||!['queued','deploying','deployed','starting','waiting','fired','suppressed','failed'].includes(String(t.phase)))throw fail();if(t.fired_at!==null)date(t.fired_at);}
   else if(o.kind==='event'){for(const k of ['source_event_id','source_instance_id','source_task_id'])platformId(o[k]);if(o.due!==null||x.timer!==null)throw fail();}else throw fail();
   if(x.start!==null){const l=obj(x.start);for(const k of ['id','command_id','instance_id','applicant_id','service_id'])platformId(l[k]);const c=decodeRuntimeCommand(x.command);if(l.occurrence_id!==o.id||l.applicant_id!==activation?.applicant_id||l.service_id!==o.service_id||c.id!==l.command_id||c.target_id!==l.instance_id||c.kind!=='start'||c.key!=='trigger:'+o.id||c.actor_id!==l.applicant_id||c.business_id!==r.business_id||c.version_id!==r.version_id)throw fail();}else if(x.command!==null)throw fail();
  }
  return r as unknown as TriggerDeployment;
 }
 activate(d:TriggerDeployment,applicant:string,fields:Record<string,RuntimeValue>){if(d.runtime||!d.configuration_digest)throw fail();const body={version_id:d.version_id,deployment_id:d.deployment_id,snapshot_hash:d.snapshot_hash,configuration_digest:d.configuration_digest,applicant_id:platformId(applicant),fields:structuredClone(fields)};return this.command({actor:applicant,kind:'activate',target:d.business_id,expected:{...body,business_id:d.business_id},body:{...body,reason:'确认以本人为申请人启用触发启动'}},'/businesses/'+platformId(d.business_id)+'/trigger-activations');}
 control(d:TriggerDeployment){if(!d.runtime)throw fail();const a=d.runtime.activation,c=d.runtime.control;return this.command({actor:a.applicant_id,kind:'control',target:a.id,expected:{activation_id:a.id,revision:c.revision+1,enabled:!c.enabled},body:{expected_revision:c.revision,enabled:!c.enabled,reason:c.enabled?'暂停触发启动':'恢复触发启动'}},'/trigger-activations/'+platformId(a.id)+'/control');}
 async recover(){const p=this.pending();if(!p)return null;if(this.flight)throw fail();this.flight=true;try{if(await this.actor()!==p.actor)throw new DataError('permission','请由原申请人读取');const r=this.accept(await this.request('/trigger-'+(p.kind==='activate'?'activation':'control')+'-receipts/'+p.key),p);this.settle(p);return r;}finally{this.flight=false;}}
}
