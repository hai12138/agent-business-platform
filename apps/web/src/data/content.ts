import {accessToken,platformId,type MemoryAccessToken} from './access';
import {DataError,HttpResponseError} from './contracts';
import type {StoragePort} from './mock';

export interface ContentCapabilities {media_types:string[];file_max_bytes:number;request_max_bytes:number;stored_bytes_limit:number;max_sources:number;processing_available:false;retrieval_available:false;publication_available:false;blockers:string[]}
export interface ContentSource {id:string;file_id:string;sha256:string;label:string;position:number}
export interface ContentAsset {id:string;owner_id:string;environment:'TEST'|'PROD';revision:number;selected_revision:number;name:string;description:string;sources:ContentSource[];disabled:boolean;created_at:string;actor_id:string;trace_id:string;reason:string;published:false;runtime_eligible:false}
export interface ContentFile {id:string;owner_id:string;environment:'TEST'|'PROD';name:string;media_type:string;byte_length:number;sha256:string;disabled:boolean;created_at:string;trace_id:string}
export interface ContentIntent {id:string;state:'blocked';state_revision:1;attempt:0;blockers:string[];current:boolean;current_revision:number;created_at:string;published:false;runtime_eligible:false;generation:{id:string;asset_id:string;revision:number;sources:ContentSource[];input_digest:string;adapter_profile:'ragflow0272.pending_admission.v1';engine_source_commit:string;engine_image_digest:string;processing_configuration:'unconfigured';model_configuration:'unconfigured';created_at:string}}
export type ContentOperation='file.create'|'file.disable'|'knowledge_asset.create'|'knowledge_asset.update'|'knowledge_asset.ingest'|'knowledge_asset.disable';
export interface ContentReceipt {idempotency_key:string;operation:ContentOperation;resource_id:string;target_id:string;accepted_revision:number|null;event_id:string;created_at:string}
interface Transport {request(path:string,method?:string,body?:unknown):Promise<unknown>}
interface Pending {actor:string;key:string;operation:ContentOperation;scope:string}
interface ReceiptStorage extends StoragePort {removeItem?(key:string):void}
const INSTALLATION='00000000-0000-0000-0000-000000000000';
const KEY='abp.content.receipt.v1';
const operations:ContentOperation[]=['file.create','file.disable','knowledge_asset.create','knowledge_asset.update','knowledge_asset.ingest','knowledge_asset.disable'];
const invalid=()=>new DataError('validation','内容响应无效；未使用预览数据');
function object(v:unknown):Record<string,unknown>{if(!v||typeof v!=='object'||Array.isArray(v))throw invalid();return v as Record<string,unknown>;}
function positive(v:unknown):number{if(typeof v!=='number'||!Number.isSafeInteger(v)||v<1)throw invalid();return v;}
function facts(v:unknown){const row=object(v);if(row.published!==false||row.runtime_eligible!==false)throw invalid();return row;}
function sources(v:unknown):ContentSource[]{if(!Array.isArray(v)||v.length>20)throw invalid();const ids=new Set<string>();return v.map((item,index)=>{const s=object(item);platformId(s.id);platformId(s.file_id);if(ids.has(String(s.file_id))||s.position!==index||typeof s.label!=='string'||typeof s.sha256!=='string'||!(/^[a-f0-9]{64}$/).test(s.sha256))throw invalid();ids.add(String(s.file_id));return s as unknown as ContentSource;});}
function asset(v:unknown):ContentAsset{const row=facts(v);for(const k of ['id','owner_id','actor_id','trace_id'])platformId(row[k]);if(positive(row.selected_revision)>positive(row.revision)||typeof row.disabled!=='boolean'||!['TEST','PROD'].includes(String(row.environment)))throw invalid();for(const k of ['name','description','created_at','reason'])if(typeof row[k]!=='string')throw invalid();sources(row.sources);return row as unknown as ContentAsset;}
function receipt(v:unknown):ContentReceipt{const row=object(v);for(const k of ['idempotency_key','resource_id','target_id','event_id'])platformId(row[k]);if(!operations.includes(row.operation as ContentOperation)||typeof row.created_at!=='string')throw invalid();if(row.accepted_revision!==null)positive(row.accepted_revision);return row as unknown as ContentReceipt;}

/** Platform-owned content commands; no parser, engine, provider or mock fallback. */
export class ContentClient {
  private pendingWrite:Pending|null=null;
  constructor(private transport:Transport,private token:MemoryAccessToken=accessToken,private storage?:ReceiptStorage){
    try{const value=storage?.getItem(KEY);if(value){const p=object(JSON.parse(value));for(const k of ['actor','key','scope'])platformId(p[k]);if(Object.keys(p).length!==4||!operations.includes(p.operation as ContentOperation))throw invalid();this.pendingWrite=p as unknown as Pending;}}catch{storage?.setItem(KEY,'');}
  }
  private async read(path:string,method='GET',body?:unknown){const generation=this.token.snapshot();const value=await this.transport.request(path,method,body);if(this.token.snapshot()!==generation)throw new DataError('permission','会话已变化，请重新读取');return value;}
  async capabilities():Promise<ContentCapabilities>{const row=object(await this.read('/content-capabilities'));if(row.processing_available!==false||row.retrieval_available!==false||row.publication_available!==false||!Array.isArray(row.media_types)||!row.media_types.every(t=>t==='text/plain'||t==='text/markdown')||!Array.isArray(row.blockers)||!row.blockers.every(t=>typeof t==='string'))throw invalid();for(const k of ['file_max_bytes','request_max_bytes','stored_bytes_limit','max_sources'])positive(row[k]);return row as unknown as ContentCapabilities;}
  async page(offset=0):Promise<{items:ContentAsset[];next_offset:number|null}>{const row=object(await this.read('/knowledge-assets?limit=50&offset='+offset));if(!Array.isArray(row.items)||row.items.length>50||row.next_offset!==null&&positive(row.next_offset)<=offset)throw invalid();return {items:row.items.map(asset),next_offset:row.next_offset as number|null};}
  async asset(id:string,revision?:number){const row=asset(await this.read('/knowledge-assets/'+platformId(id)+(revision?'/revisions/'+positive(revision):'')));if(row.id!==id||revision&&row.selected_revision!==revision)throw invalid();return row;}
  async file(id:string):Promise<ContentFile>{const row=object(await this.read('/files/'+platformId(id)));if(row.id!==id||typeof row.disabled!=='boolean'||typeof row.name!=='string'||typeof row.media_type!=='string'||typeof row.sha256!=='string'||!(/^[a-f0-9]{64}$/).test(row.sha256))throw invalid();positive(row.byte_length);platformId(row.owner_id);return row as unknown as ContentFile;}
  async intents(id:string):Promise<ContentIntent[]>{const row=object(await this.read('/knowledge-assets/'+platformId(id)+'/ingestions'));if(!Array.isArray(row.items)||row.items.length>100)throw invalid();return row.items.map(v=>{const i=facts(v),g=object(i.generation);platformId(i.id);platformId(g.id);if(g.asset_id!==id||i.state!=='blocked'||i.attempt!==0||i.state_revision!==1||g.adapter_profile!=='ragflow0272.pending_admission.v1'||g.processing_configuration!=='unconfigured'||g.model_configuration!=='unconfigured'||typeof i.current!=='boolean'||!Array.isArray(i.blockers)||!i.blockers.every(b=>typeof b==='string'))throw invalid();positive(g.revision);sources(g.sources);return i as unknown as ContentIntent;});}
  pending(){return this.pendingWrite!==null;}
  private clear(){this.pendingWrite=null;if(this.storage?.removeItem)this.storage.removeItem(KEY);else this.storage?.setItem(KEY,'');}
  private async actor(){const session=object(await this.read('/access/session'));if(session.subject_type!=='human')throw new DataError('permission','内容操作需要当前 Human');return platformId(session.subject_id);}
  async command(operation:ContentOperation,id:string|null,body:object,key=crypto.randomUUID()):Promise<ContentReceipt>{
    if(this.pendingWrite)throw new DataError('conflict','先核实上一条未知写入，不能直接重试');
    const actor=await this.actor();const scope=operation.endsWith('.create')?INSTALLATION:platformId(id);
    const pending={actor,key:platformId(key),operation,scope};this.pendingWrite=pending;
    try{this.storage?.setItem(KEY,JSON.stringify(pending));}catch{this.pendingWrite=null;throw new DataError('validation','无法保留命令核实标识，未发送写入');}
    const path=operation==='file.create'?'/files':operation==='knowledge_asset.create'?'/knowledge-assets':operation==='file.disable'?'/files/'+scope+'/disable':'/knowledge-assets/'+scope+(operation.endsWith('.update')?'':operation.endsWith('.ingest')?'/ingestions':'/disable');
    try{const result=receipt(await this.read(path,operation.endsWith('.update')?'PUT':'POST',{...body,idempotency_key:key}));if(result.operation!==operation||result.idempotency_key!==key||scope!==INSTALLATION&&result.resource_id!==scope)throw invalid();this.clear();return result;}
    catch(error){if(error instanceof HttpResponseError&&error.status<500)this.clear();throw error;}
  }
  async recover():Promise<ContentReceipt|null>{
    const p=this.pendingWrite;if(!p)return null;
    if(await this.actor()!==p.actor){this.clear();throw new DataError('permission','当前会话不是该命令的发起者');}
    try{const result=receipt(await this.read('/content-command-receipts/'+p.key+'?operation='+p.operation+'&scope_id='+p.scope));if(result.idempotency_key!==p.key||result.operation!==p.operation||p.scope!==INSTALLATION&&result.resource_id!==p.scope)throw invalid();this.clear();return result;}
    catch(error){if(error instanceof HttpResponseError&&error.status===404)this.clear();throw error;}
  }
  async upload(file:File,caps:ContentCapabilities,environment:'TEST'|'PROD'){
    const type=file.name.toLowerCase().endsWith('.md')?'text/markdown':'text/plain';
    if(!(/\.(txt|md)$/i).test(file.name)||!caps.media_types.includes(type)||file.size<1||file.size>caps.file_max_bytes)throw new DataError('validation','当前有限验证范围只接受符合容量边界的 TXT / Markdown；PDF/DOCX 等待引擎准入');
    const generation=this.token.snapshot();const data=new Uint8Array(await file.arrayBuffer());if(this.token.snapshot()!==generation)throw new DataError('permission','会话已变化，文件未上传');let binary='';for(const value of data)binary+=String.fromCharCode(value);
    return this.command('file.create',null,{name:file.name,media_type:type,environment,content_base64:btoa(binary)});
  }
}
