import {accessToken, platformId, type MemoryAccessToken} from './access';
import {DataError, HttpResponseError} from './contracts';
import { randomId } from './webcrypto';

export type KnowledgeKind='process'|'retrieve';
export interface KnowledgeLimits {max_requests:number;max_input_bytes:number;max_tokens:number;max_cost_minor:number;request_max_tokens:number}
export interface KnowledgeOffer {digest:string;offer:{asset_id:string;generation_id:string;source_revision:number;source_digest:string;configuration_digest:string;execution_binding_digest:string;kind:KnowledgeKind;model_name:string;currency:'CNY'|'USD';ceiling:KnowledgeLimits;max_lifetime_seconds:number}}
export interface KnowledgeBudget {id:string;asset_id:string;generation_id:string;kind:KnowledgeKind;audience:'owner'|'authorized_knowledge_readers';owned:boolean;idempotency_key:string|null;limit:KnowledgeLimits;usage:{requests:number;input_bytes:number;tokens:number;cost_minor:number};currency:'CNY'|'USD';expires_at:string;expired:boolean}
export interface KnowledgeCitation {file_id:string;source_sha256:string;text_sha256:string;quote:string;start:number;end:number;original_bytes:boolean;extraction_profile:string;mapping_profile:'whitespace-only/1';engine_text_sha256:string;locations:{kind:'page'|'paragraph'|'original';number:number;start:number;end:number}[]}
export interface ProcessingReport {command_id:string;generation_id:string;source_digest:string;configuration_digest:string;dataset_id:string;dataset_readback_sha256:string;sources:{file_id:string;source_sha256:string;text_sha256:string;document_id:string;chunk_ids:string[];citations:KnowledgeCitation[];readback_sha256:string[]}[]}
export interface RetrievalResult {command_id:string;publication_id:string;generation_id:string;query:string;response_sha256:string;hits:{chunk_id:string;citation:KnowledgeCitation}[]}
export interface KnowledgeReceipt {command:{id:string;actor_id:string;asset_id:string;source_revision:number;generation_id:string;source_digest:string;configuration_digest:string;budget_id:string;kind:KnowledgeKind;publication_id:string|null;query:string|null;limit:number;idempotency_key:string;created_at:string};state:{command_id:string;revision:number;status:'queued'|'running'|'waiting_engine'|'unknown'|'completed'|'failed';diagnostic_code:string|null;result:ProcessingReport|RetrievalResult|null;created_at:string}}
export interface KnowledgePublication {id:string;asset_id:string;source_revision:number;generation_id:string;command_id:string;report_digest:string;actor_id:string;idempotency_key:string;created_at:string}
interface Transport {request(path:string,method?:string,body?:unknown):Promise<unknown>}
interface Storage {getItem(key:string):string|null;setItem(key:string,value:string):void}
type Operation='budget'|'command'|'publication';
interface Pending {operation:Operation;actor:string;asset:string;generation:string;key:string;body:Record<string,unknown>}
export type KnowledgeRecovered={operation:'budget';value:KnowledgeBudget}|{operation:'command';value:KnowledgeReceipt}|{operation:'publication';value:KnowledgePublication};
const PENDING='abp.knowledge.execution.pending.v1',ACTIVE='abp.knowledge.execution.active.v1:';
const invalid=()=>new DataError('validation','知识处理响应无法核实，请读取原回执');
const obj=(value:unknown):Record<string,unknown>=>{if(!value||typeof value!=='object'||Array.isArray(value))throw invalid();return value as Record<string,unknown>;};
const num=(value:unknown,min=1)=>{if(typeof value!=='number'||!Number.isSafeInteger(value)||value<min)throw invalid();return value;};
const hash=(value:unknown)=>{if(typeof value!=='string'||!/^[0-9a-f]{64}$/.test(value))throw invalid();return value;};
const date=(value:unknown)=>{if(typeof value!=='string'||!Number.isFinite(Date.parse(value)))throw invalid();return value;};
const kind=(value:unknown):KnowledgeKind=>{if(value!=='process'&&value!=='retrieve')throw invalid();return value;};
const list=(value:unknown,max:number)=>{if(!Array.isArray(value)||value.length>max)throw invalid();return value;};
function limits(value:unknown):KnowledgeLimits {const r=obj(value);if(Object.keys(r).sort().join(',')!=='max_cost_minor,max_input_bytes,max_requests,max_tokens,request_max_tokens')throw invalid();for(const k of Object.keys(r))num(r[k]);if(Number(r.request_max_tokens)>Number(r.max_tokens))throw invalid();return r as unknown as KnowledgeLimits;}
function budget(value:unknown,asset:string,generation?:string):KnowledgeBudget {
 const r=obj(value);platformId(r.id);platformId(r.generation_id);kind(r.kind);limits(r.limit);date(r.expires_at);
 if(r.asset_id!==asset||generation!==undefined&&r.generation_id!==generation||!['owner','authorized_knowledge_readers'].includes(String(r.audience))||!['CNY','USD'].includes(String(r.currency))||typeof r.owned!=='boolean'||typeof r.expired!=='boolean')throw invalid();
 if(r.owned)platformId(r.idempotency_key);else if(r.idempotency_key!==null)throw invalid();
 const usage=obj(r.usage);for(const k of ['requests','input_bytes','tokens','cost_minor'])num(usage[k],0);
 return r as unknown as KnowledgeBudget;
}
function citation(value:unknown):KnowledgeCitation {
 const r=obj(value);platformId(r.file_id);for(const k of ['source_sha256','text_sha256','engine_text_sha256'])hash(r[k]);num(r.start,0);num(r.end);
 if(typeof r.quote!=='string'||!r.quote||new TextEncoder().encode(r.quote).length!==Number(r.end)-Number(r.start)||typeof r.original_bytes!=='boolean'||r.mapping_profile!=='whitespace-only/1'||typeof r.extraction_profile!=='string')throw invalid();
 for(const item of list(r.locations,10000)){const p=obj(item);if(!['page','paragraph','original'].includes(String(p.kind)))throw invalid();num(p.number);num(p.start,0);num(p.end,0);if(Number(p.end)<Number(p.start))throw invalid();}
 return r as unknown as KnowledgeCitation;
}
function report(value:unknown,command:string,generation:string):ProcessingReport {
 const r=obj(value);if(r.command_id!==command||r.generation_id!==generation||typeof r.dataset_id!=='string'||!r.dataset_id)throw invalid();for(const k of ['source_digest','configuration_digest','dataset_readback_sha256'])hash(r[k]);
 const sources=list(r.sources,20);if(!sources.length)throw invalid();const ids=new Set<string>();
 for(const entry of sources){const s=obj(entry),id=platformId(s.file_id);if(ids.has(id))throw invalid();ids.add(id);hash(s.source_sha256);hash(s.text_sha256);if(typeof s.document_id!=='string'||!s.document_id)throw invalid();
  const chunks=list(s.chunk_ids,1000),quotes=list(s.citations,1000);if(!chunks.length||chunks.length!==quotes.length||new Set(chunks).size!==chunks.length)throw invalid();
  for(const q of quotes){const c=citation(q);if(c.file_id!==id||c.source_sha256!==s.source_sha256||c.text_sha256!==s.text_sha256)throw invalid();}for(const h of list(s.readback_sha256,50))hash(h);
 }return r as unknown as ProcessingReport;
}
function receipt(value:unknown,asset:string,generation?:string):KnowledgeReceipt {
 const r=obj(value),c=obj(r.command),s=obj(r.state);for(const k of ['id','actor_id','asset_id','generation_id','budget_id','idempotency_key'])platformId(c[k]);for(const k of ['source_digest','configuration_digest'])hash(c[k]);num(c.source_revision);num(c.limit);date(c.created_at);date(s.created_at);num(s.revision);
 const operation=kind(c.kind);if(c.asset_id!==asset||generation!==undefined&&c.generation_id!==generation||s.command_id!==c.id||!['queued','running','waiting_engine','unknown','completed','failed'].includes(String(s.status)))throw invalid();
 if(operation==='process'&&(c.query!==null||c.publication_id!==null)||operation==='retrieve'&&(typeof c.query!=='string'||!c.query.trim()))throw invalid();
 if(operation==='retrieve')platformId(c.publication_id);
 if(s.status==='completed'){
  if(operation==='process'){const p=report(s.result,String(c.id),String(c.generation_id));if(p.source_digest!==c.source_digest||p.configuration_digest!==c.configuration_digest)throw invalid();}
  else {const result=obj(s.result);if(result.command_id!==c.id||result.generation_id!==c.generation_id||result.publication_id!==c.publication_id||result.query!==c.query)throw invalid();hash(result.response_sha256);for(const item of list(result.hits,Number(c.limit))){const hit=obj(item);if(typeof hit.chunk_id!=='string')throw invalid();citation(hit.citation);}}
 }else if(s.result!==null)throw invalid();
 return r as unknown as KnowledgeReceipt;
}
function publication(value:unknown,asset:string,revision?:number):KnowledgePublication {
 const r=obj(value);for(const k of ['id','asset_id','generation_id','command_id','actor_id','idempotency_key'])platformId(r[k]);num(r.source_revision);hash(r.report_digest);date(r.created_at);if(r.asset_id!==asset||revision!==undefined&&r.source_revision!==revision)throw invalid();return r as unknown as KnowledgePublication;
}

/** Normal commands retain original receipts across reloads; GET never starts processing. */
export class KnowledgeExecutionClient {
 private flight=false;
 constructor(private transport:Transport,private token:MemoryAccessToken=accessToken,private storage?:Storage){}
 private base(asset:string){return '/knowledge-assets/'+platformId(asset)+'/execution';}
 private stamp(){if(!this.token.checkAvailability())throw new DataError('permission','会话已过期，请重新登录');return this.token.snapshot()+':'+this.token.availabilitySnapshot();}
 private async read(path:string,method='GET',body?:unknown){const stamp=this.stamp(),value=await this.transport.request(path,method,body);if(this.stamp()!==stamp)throw new DataError('permission','会话已变化，请重新读取');return value;}
 private async actor(){const r=obj(await this.read('/access/session'));if(r.subject_type!=='human')throw new DataError('permission','此操作需要当前人员');return platformId(r.subject_id);}
 pending():Pending|null {
  const raw=this.storage?.getItem(PENDING);if(!raw)return null;
  try{const p=obj(JSON.parse(raw));if(Object.keys(p).sort().join(',')!=='actor,asset,body,generation,key,operation'||!['budget','command','publication'].includes(String(p.operation)))throw invalid();for(const k of ['actor','asset','generation','key'])platformId(p[k]);if(obj(p.body).idempotency_key!==p.key)throw invalid();return p as unknown as Pending;}
  catch{throw new DataError('validation','原知识请求记录无法读取，请保留记录');}
 }
 private save(value:Pending|null){if(!this.storage)throw new DataError('validation','无法保存原请求，尚未提交');this.storage.setItem(PENDING,value?JSON.stringify(value):'');}
 private accept(value:unknown,p:Pending):KnowledgeRecovered {
  if(p.operation==='budget'){
   const b=budget(value,p.asset,p.generation);if(!b.owned||b.idempotency_key!==p.key||b.kind!==p.body.kind||b.audience!==p.body.audience||Date.parse(b.expires_at)!==Date.parse(String(p.body.expires_at)))throw invalid();
   const expected=limits(p.body.limit);if(Object.keys(expected).some(k=>b.limit[k as keyof KnowledgeLimits]!==expected[k as keyof KnowledgeLimits]))throw invalid();return {operation:'budget',value:b};
  }
  if(p.operation==='command'){
   const r=receipt(value,p.asset,p.generation),c=r.command;if(c.actor_id!==p.actor||c.idempotency_key!==p.key||(p.body.budget_id!==undefined&&c.budget_id!==p.body.budget_id)||c.kind!==p.body.kind||c.query!==(p.body.query??null)||c.publication_id!==(p.body.publication_id??null)||c.limit!==(p.body.limit??5))throw invalid();
   this.storage?.setItem(ACTIVE+p.actor+':'+p.asset+':'+p.generation+':'+c.kind,c.id);return {operation:'command',value:r};
  }
  const v=publication(value,p.asset,Number(p.body.expected_revision));if(v.actor_id!==p.actor||v.idempotency_key!==p.key||v.generation_id!==p.generation||v.command_id!==p.body.command_id||v.report_digest!==p.body.report_digest)throw invalid();return {operation:'publication',value:v};
 }
 private async post(operation:Operation,asset:string,generation:string,body:Record<string,unknown>):Promise<KnowledgeRecovered> {
  if(this.flight||this.pending())throw new DataError('conflict','请先核实原知识请求');const stamp=this.stamp();this.flight=true;
  try{const p:Pending={operation,actor:await this.actor(),asset:platformId(asset),generation:platformId(generation),key:randomId(),body:{}};if(this.stamp()!==stamp)throw new DataError('permission','会话已变化，请重新读取');p.body={...body,idempotency_key:p.key};this.save(p);
   try{const endpoint={budget:'budgets',command:'commands',publication:'publications'}[operation],result=this.accept(await this.read(this.base(asset)+'/'+endpoint,'POST',p.body),p);this.save(null);return result;}
   catch(error){if(error instanceof HttpResponseError&&error.status<500&&stamp===this.token.snapshot()+':'+this.token.availabilitySnapshot())this.save(null);throw error;}
  }finally{this.flight=false;}
 }
 async recover():Promise<KnowledgeRecovered|null>{
  if(this.flight)throw new DataError('conflict','正在核实原知识请求');const p=this.pending();if(!p)return null;this.flight=true;
  try{if(await this.actor()!==p.actor)throw new DataError('permission','请由原发起人员核实');const path={budget:'budget-receipts',command:'receipts',publication:'publication-receipts'}[p.operation];const value=this.accept(await this.read(this.base(p.asset)+'/'+path+'/'+p.key),p);this.save(null);return value;}finally{this.flight=false;}
 }
 async offer(asset:string,generation:string,operation:KnowledgeKind):Promise<KnowledgeOffer>{
  const r=obj(await this.read(this.base(asset)+'/offer?generation_id='+platformId(generation)+'&kind='+kind(operation))),o=obj(r.offer);hash(r.digest);limits(o.ceiling);for(const k of ['source_digest','configuration_digest','execution_binding_digest'])hash(o[k]);num(o.source_revision);num(o.max_lifetime_seconds);
  if(o.asset_id!==asset||o.generation_id!==generation||o.kind!==operation||typeof o.model_name!=='string'||!['CNY','USD'].includes(String(o.currency)))throw invalid();return r as unknown as KnowledgeOffer;
 }
 async budgets(asset:string,generation:string,operation:KnowledgeKind,offset=0):Promise<{items:KnowledgeBudget[];next_offset:number|null}>{
  const r=obj(await this.read(this.base(asset)+'/budgets?generation_id='+platformId(generation)+'&kind='+kind(operation)+'&limit=20&offset='+num(offset,0)));if(r.next_offset!==null&&num(r.next_offset)<=offset)throw invalid();return {items:list(r.items,20).map(v=>{const b=budget(v,asset,generation);if(b.kind!==operation)throw invalid();return b;}),next_offset:r.next_offset as number|null};
 }
 async confirm(offer:KnowledgeOffer,bounds:KnowledgeLimits,shared=false):Promise<KnowledgeBudget>{
  limits(bounds);for(const k of Object.keys(bounds) as (keyof KnowledgeLimits)[])if(bounds[k]>offer.offer.ceiling[k])throw new DataError('validation','预算不能超过所示上限');
  if(shared&&offer.offer.kind!=='retrieve')throw invalid();
  const result=await this.post('budget',offer.offer.asset_id,offer.offer.generation_id,{generation_id:offer.offer.generation_id,kind:offer.offer.kind,offer_digest:offer.digest,limit:bounds,audience:shared?'authorized_knowledge_readers':'owner',expires_at:new Date(Date.now()+Math.min(86400,offer.offer.max_lifetime_seconds)*1000).toISOString()});if(result.operation!=='budget')throw invalid();return result.value;
 }
 async start(asset:string,generation:string,budgetId:string|undefined,operation:KnowledgeKind,query?:string,published?:string):Promise<KnowledgeReceipt>{
  if(operation==='retrieve'&&(!query?.trim()||query.length>500||!published))throw new DataError('validation','请输入检索问题并选择已发布版本');
  const result=await this.post('command',asset,generation,{generation_id:platformId(generation),...(budgetId?{budget_id:platformId(budgetId)}:{}),kind:kind(operation),...(operation==='retrieve'?{query,publication_id:platformId(published),limit:5}:{})});if(result.operation!=='command')throw invalid();return result.value;
 }
 async command(asset:string,identity:string){const r=receipt(await this.read(this.base(asset)+'/commands/'+platformId(identity)),asset);if(r.command.id!==identity)throw invalid();return r;}
 async restore(asset:string,generation:string,operation:KnowledgeKind){const actor=await this.actor(),id=this.storage?.getItem(ACTIVE+actor+':'+platformId(asset)+':'+platformId(generation)+':'+kind(operation));if(!id)return null;const value=await this.command(asset,platformId(id));if(value.command.actor_id!==actor||value.command.generation_id!==generation||value.command.kind!==operation)throw invalid();return value;}
 async resume(asset:string,identity:string){if(this.flight||this.pending())throw new DataError('conflict','请先核实原知识请求');this.flight=true;try{const r=receipt(await this.read(this.base(asset)+'/commands/'+platformId(identity)+'/resume','POST',{}),asset);if(r.command.id!==identity)throw invalid();return r;}finally{this.flight=false;}}
 async report(asset:string,command:string,generation:string){const r=obj(await this.read(this.base(asset)+'/reports/'+platformId(command)));hash(r.digest);return {report:report(r.report,command,generation),digest:r.digest as string};}
 async publication(asset:string,revision:number){const r=await this.read(this.base(asset)+'/publications?revision='+num(revision));return r===null?null:publication(r,asset,revision);}
 async publish(asset:string,revision:number,report:ProcessingReport,digest:string){const result=await this.post('publication',asset,report.generation_id,{command_id:report.command_id,report_digest:hash(digest),expected_revision:num(revision),decisions:[]});if(result.operation!=='publication')throw invalid();return result.value;}
}
