import {accessToken,platformId,type MemoryAccessToken} from './access';
import {DataError,HttpResponseError} from './contracts';
import { randomId, subtleDigest } from './webcrypto';
export interface NodeKnowledgeConfiguration {task_id:string;task_revision:number;instance_id:string;business_id:string;business_version_id:string;node_id:string;bindings:{requirement_id:string;description:string;reference:{resource_id:string;version:string}}[]}
export interface NodeKnowledgeOffer {configuration:NodeKnowledgeConfiguration;digest:string}
export interface NodeKnowledgeEvidence {id:string;actor_id:string;trace_id:string;idempotency_key:string;configuration:NodeKnowledgeConfiguration;configuration_digest:string;source_digest:string;created_at:string;sources:{reference:{resource_id:string;version:string};knowledge_name:string;label:string;file_name:string;document:{file_id:string;source_sha256:string;text_sha256:string;profile:string;text:string;byte_length:number;original_bytes:boolean;locations:{kind:'page'|'paragraph'|'original';number:number;start:number;end:number}[]}}[]}
interface Transport {request(path:string,method?:string,body?:unknown):Promise<unknown>}
interface Storage {getItem(key:string):string|null;setItem(key:string,value:string):void}
interface Pending {task:string;actor:string;key:string;digest:string;revision:number}
const KEY='abp.task.knowledge.pending.v1',LAST='abp.task.knowledge.last.v1:';
const invalid=()=>new DataError('validation','节点知识回执无法核实，请读取原请求');
const obj=(value:unknown):Record<string,unknown>=>{if(!value||typeof value!=='object'||Array.isArray(value))throw invalid();return value as Record<string,unknown>;};
const positive=(value:unknown,min=1)=>{if(typeof value!=='number'||!Number.isSafeInteger(value)||value<min)throw invalid();return value;};
const hash=(value:unknown)=>{if(typeof value!=='string'||!/^[a-f0-9]{64}$/.test(value))throw invalid();return value;};
const text=(value:unknown,max=4000)=>{if(typeof value!=='string'||value.length>max)throw invalid();return value;};
const canonical=(value:unknown):unknown=>Array.isArray(value)?value.map(canonical):value&&typeof value==='object'?Object.fromEntries(Object.entries(value).sort(([a],[b])=>a<b?-1:a>b?1:0).map(([key,v])=>[key,canonical(v)])):value;
async function sha(value:Uint8Array<ArrayBuffer>){return Array.from(new Uint8Array(await subtleDigest('SHA-256',value)),b=>b.toString(16).padStart(2,'0')).join('');}
export async function nodeKnowledgeHash(value:unknown){return sha(new TextEncoder().encode(JSON.stringify(canonical(value)).replace(/[\u007f-\uffff]/g,c=>'\\u'+c.charCodeAt(0).toString(16).padStart(4,'0'))));}
function configuration(value:unknown,task:string):NodeKnowledgeConfiguration{
 const c=obj(value);for(const key of ['task_id','instance_id','business_id','business_version_id'])platformId(c[key]);positive(c.task_revision);text(c.node_id,160);
 if(c.task_id!==task||!Array.isArray(c.bindings)||c.bindings.length>50)throw invalid();
 for(const item of c.bindings){const b=obj(item),r=obj(b.reference);platformId(b.requirement_id);text(b.description);platformId(r.resource_id);if(!/^[1-9][0-9]{0,8}$/.test(text(r.version,9)))throw invalid();}
 return c as unknown as NodeKnowledgeConfiguration;
}
async function evidence(value:unknown,p:Pending):Promise<NodeKnowledgeEvidence>{
 const r=obj(value);for(const key of ['id','actor_id','trace_id','idempotency_key'])platformId(r[key]);const c=configuration(r.configuration,p.task);
 if(r.actor_id!==p.actor||r.idempotency_key!==p.key||r.configuration_digest!==p.digest||c.task_revision!==p.revision||await nodeKnowledgeHash(c)!==p.digest||!Number.isFinite(Date.parse(text(r.created_at))))throw invalid();
 hash(r.source_digest);if(!Array.isArray(r.sources)||!r.sources.length||r.sources.length>100)throw invalid();let total=0;
 for(const entry of r.sources){const s=obj(entry),ref=obj(s.reference),d=obj(s.document);if(!c.bindings.some(b=>b.reference.resource_id===ref.resource_id&&b.reference.version===ref.version))throw invalid();
  for(const key of ['knowledge_name','label','file_name'])text(s[key]);platformId(d.file_id);hash(d.source_sha256);hash(d.text_sha256);
  if(!['platform-document-text/1;pypdf=6.21.4','platform-html-text/1','platform-table-text/1'].includes(text(d.profile))||typeof d.original_bytes!=='boolean')throw invalid();
  const raw=new TextEncoder().encode(text(d.text,262144));total+=raw.length;if(raw.length!==positive(d.byte_length)||total>262144||await sha(raw)!==d.text_sha256||d.original_bytes&&d.source_sha256!==d.text_sha256)throw invalid();
  if(!Array.isArray(d.locations)||d.locations.length>10000)throw invalid();let end=0;for(const item of d.locations){const l=obj(item);if(!['page','paragraph','original'].includes(String(l.kind)))throw invalid();positive(l.number);const a=positive(l.start,0),b=positive(l.end,0);if(a<end||b<a||b>raw.length)throw invalid();end=b;}
 }
 if(await nodeKnowledgeHash(r.sources)!==r.source_digest)throw invalid();return r as unknown as NodeKnowledgeEvidence;
}
export class TaskKnowledgeClient {
 private flight=false;
 constructor(private transport:Transport,private token:MemoryAccessToken=accessToken,private storage?:Storage){}
 private base(task:string){return '/human-tasks/'+platformId(task)+'/knowledge';}
 private stamp(){if(!this.token.checkAvailability())throw new DataError('permission','请重新登录');return this.token.snapshot()+':'+this.token.availabilitySnapshot();}
 private async request(path:string,method='GET',body?:unknown){const stamp=this.stamp(),r=await this.transport.request(path,method,body);if(this.stamp()!==stamp)throw new DataError('permission','会话已变化');return r;}
 private async actor(){const r=obj(await this.request('/access/session'));if(r.subject_type!=='human')throw new DataError('permission','需要当前人员');return platformId(r.subject_id);}
 pending():Pending|null {const raw=this.storage?.getItem(KEY);if(!raw)return null;try{const p=obj(JSON.parse(raw));if(Object.keys(p).sort().join(',')!=='actor,digest,key,revision,task')throw invalid();for(const k of ['task','actor','key'])platformId(p[k]);positive(p.revision);hash(p.digest);return p as unknown as Pending;}catch{throw invalid();}}
 private save(p:Pending|null){if(!this.storage)throw new DataError('validation','无法保存原读取请求，尚未提交');this.storage.setItem(KEY,p?JSON.stringify(p):'');}
 async configuration(task:string):Promise<NodeKnowledgeOffer>{const stamp=this.stamp(),r=obj(await this.request(this.base(task))),c=configuration(r.configuration,task);if(await nodeKnowledgeHash(c)!==hash(r.digest)||this.stamp()!==stamp)throw invalid();return {configuration:c,digest:String(r.digest)};}
 private async accepted(value:unknown,p:Pending,stamp:string){const r=await evidence(value,p);if(this.stamp()!==stamp)throw new DataError('permission','会话已变化');this.storage?.setItem(LAST+p.actor+':'+p.task,JSON.stringify(p));return r;}
 async read(offer:NodeKnowledgeOffer):Promise<NodeKnowledgeEvidence>{
  if(this.flight||this.pending())throw new DataError('conflict','请先核实原节点知识请求');const stamp=this.stamp();this.flight=true;
  try{if(await nodeKnowledgeHash(offer.configuration)!==offer.digest)throw invalid();const p:Pending={task:offer.configuration.task_id,revision:offer.configuration.task_revision,digest:offer.digest,actor:await this.actor(),key:randomId()};this.save(p);
   try{const r=await this.accepted(await this.request(this.base(p.task)+'/reads','POST',{expected_task_revision:p.revision,configuration_digest:p.digest,idempotency_key:p.key}),p,stamp);this.save(null);return r;}catch(error){if(this.stamp()===stamp&&error instanceof HttpResponseError&&[400,401,403,409,422].includes(error.status))this.save(null);throw error;}
  }finally{this.flight=false;}
 }
 async recover(){const p=this.pending();if(!p)return null;if(this.flight)throw new DataError('conflict','正在核实');const stamp=this.stamp();this.flight=true;
  try{if(await this.actor()!==p.actor)throw new DataError('permission','请由原读取人员核实');const r=await this.accepted(await this.request(this.base(p.task)+'/receipts/'+p.key),p,stamp);this.save(null);return r;}finally{this.flight=false;}
 }
 async restore(task:string){const stamp=this.stamp(),actor=await this.actor(),raw=this.storage?.getItem(LAST+actor+':'+platformId(task));if(!raw)return null;const p=obj(JSON.parse(raw)) as unknown as Pending;if(p.actor!==actor||p.task!==task)throw invalid();platformId(p.key);hash(p.digest);positive(p.revision);return this.accepted(await this.request(this.base(task)+'/receipts/'+p.key),p,stamp);}
}
