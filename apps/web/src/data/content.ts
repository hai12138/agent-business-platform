import {accessToken,platformId,type MemoryAccessToken} from './access';
import {DataError,HttpResponseError} from './contracts';
import type {StoragePort} from './mock';
import { randomId, subtleDigest } from './webcrypto';

export function bytesToBase64(data:Uint8Array){let binary='';for(let i=0;i<data.length;i+=0x8000)binary+=String.fromCharCode(...data.subarray(i,i+0x8000));return btoa(binary);}
export interface ContentCapabilities {media_types:string[];attachment_media_types?:'any';file_max_bytes:number;request_max_bytes:number;stored_bytes_limit:number;max_sources:number;processing_available:boolean;retrieval_available:false;publication_available:false;blockers:string[]}
export interface ContentSource {id:string;file_id:string;sha256:string;label:string;position:number}
export interface KnowledgeModelPin {id:string;revision:number}
export interface ContentAsset {id:string;owner_id:string;environment:'TEST';revision:number;selected_revision:number;name:string;description:string;sources:ContentSource[];disabled:boolean;created_at:string;actor_id:string;trace_id:string;reason:string;embedding_model?:KnowledgeModelPin|null;reranker_model?:KnowledgeModelPin|null;published:false;runtime_eligible:false;public?:boolean}
export interface WebSourceOrigin {file_id:string;url:string;captured_at:string;response_status:200;media_type:'text/html';encoding:'utf-8'}
export interface ContentFile {id:string;owner_id:string;environment:'TEST';name:string;media_type:string;byte_length:number;sha256:string;disabled:boolean;created_at:string;trace_id:string}
export interface ContentIntent {id:string;state:'blocked';state_revision:1;attempt:0;blockers:string[];current:boolean;current_revision:number;created_at:string;published:false;runtime_eligible:false;generation:{id:string;asset_id:string;revision:number;sources:ContentSource[];input_digest:string;adapter_profile:'ragflow0272.pending_admission.v1';engine_source_commit:string;engine_image_digest:string;processing_configuration:'unconfigured';model_configuration:'unconfigured';created_at:string}}
export type ContentOperation='file.create'|'file.disable'|'knowledge_asset.create'|'knowledge_asset.update'|'knowledge_asset.ingest'|'knowledge_asset.disable';
export interface ContentReceipt {idempotency_key:string;operation:ContentOperation;resource_id:string;target_id:string;accepted_revision:number|null;event_id:string;created_at:string}
interface Transport {request(path:string,method?:string,body?:unknown,responseType?:'json'|'blob'):Promise<unknown>}
interface Pending {actor:string;key:string;operation:ContentOperation;scope:string}
interface SourceUpload {actor:string;asset_id:string;file_id:string|null;revision:number;association_key:string|null}
interface ReceiptStorage extends StoragePort {removeItem?(key:string):void}
const INSTALLATION='00000000-0000-0000-0000-000000000000';
const KEY='abp.content.receipt.v1';
const UPLOAD_KEY='abp.content.upload.v1';
const operations:ContentOperation[]=['file.create','file.disable','knowledge_asset.create','knowledge_asset.update','knowledge_asset.ingest','knowledge_asset.disable'];
const invalid=()=>new DataError('validation','内容响应无效；未使用预览数据');
function object(v:unknown):Record<string,unknown>{if(!v||typeof v!=='object'||Array.isArray(v))throw invalid();return v as Record<string,unknown>;}
function positive(v:unknown):number{if(typeof v!=='number'||!Number.isSafeInteger(v)||v<1)throw invalid();return v;}
function facts(v:unknown){const row=object(v);if(row.published!==false||row.runtime_eligible!==false)throw invalid();return row;}
function sources(v:unknown):ContentSource[]{if(!Array.isArray(v)||v.length>20)throw invalid();const ids=new Set<string>();return v.map((item,index)=>{const s=object(item);platformId(s.id);platformId(s.file_id);if(ids.has(String(s.file_id))||s.position!==index||typeof s.label!=='string'||typeof s.sha256!=='string'||!(/^[a-f0-9]{64}$/).test(s.sha256))throw invalid();ids.add(String(s.file_id));return s as unknown as ContentSource;});}
function pin(v:unknown){if(v==null)return null;const row=object(v);platformId(row.id);if(!Number.isSafeInteger(row.revision)||Number(row.revision)<1||Object.keys(row).some(key=>key!=='id'&&key!=='revision'))throw invalid();return {id:String(row.id),revision:Number(row.revision)};}
function asset(v:unknown):ContentAsset{const row=facts(v);for(const k of ['id','owner_id','actor_id','trace_id'])platformId(row[k]);if(positive(row.selected_revision)>positive(row.revision)||typeof row.disabled!=='boolean'||!['TEST'].includes(String(row.environment)))throw invalid();for(const k of ['name','description','created_at','reason'])if(typeof row[k]!=='string')throw invalid();sources(row.sources);if('embedding_model' in row)row.embedding_model=pin(row.embedding_model);if('reranker_model' in row)row.reranker_model=pin(row.reranker_model);return row as unknown as ContentAsset;}
function receipt(v:unknown):ContentReceipt{const row=object(v);for(const k of ['idempotency_key','resource_id','target_id','event_id'])platformId(row[k]);if(!operations.includes(row.operation as ContentOperation)||typeof row.created_at!=='string')throw invalid();if(row.accepted_revision!==null)positive(row.accepted_revision);return row as unknown as ContentReceipt;}

/** Platform-owned content commands; no parser, engine, provider or mock fallback. */
export const KNOWLEDGE_MEDIA_TYPES=['text/plain','text/markdown','application/pdf','application/vnd.openxmlformats-officedocument.wordprocessingml.document','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','text/csv'] as const;
export const KNOWLEDGE_EXTENSIONS:Record<string,string>={txt:'text/plain',md:'text/markdown',pdf:'application/pdf',docx:'application/vnd.openxmlformats-officedocument.wordprocessingml.document',xlsx:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',csv:'text/csv'};
/** Text projection profile the platform reports for a file type. */
export const textProfile=(mediaType:string):string=>mediaType==='text/html'?'platform-html-text/1':mediaType==='text/csv'||mediaType==='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'?'platform-table-text/1':'platform-document-text/1;pypdf=6.21.4';
export const TEXT_PROFILES=['platform-document-text/1;pypdf=6.21.4','platform-html-text/1','platform-table-text/1'] as const;
export class ContentClient {
  private pendingWrite:Pending|null=null;
  private sourceUpload:SourceUpload|null=null;
  constructor(private transport:Transport,private token:MemoryAccessToken=accessToken,private storage?:ReceiptStorage){
    try{const value=storage?.getItem(KEY);if(value){const p=object(JSON.parse(value));for(const k of ['actor','key','scope'])platformId(p[k]);if(Object.keys(p).length!==4||!operations.includes(p.operation as ContentOperation))throw invalid();this.pendingWrite=p as unknown as Pending;}}catch{storage?.setItem(KEY,'');}
    try{const value=storage?.getItem(UPLOAD_KEY);if(value){const p=object(JSON.parse(value));platformId(p.actor);platformId(p.asset_id);if(p.file_id!==null)platformId(p.file_id);if(p.association_key!==null)platformId(p.association_key);positive(p.revision);if(Object.keys(p).length!==5||p.association_key!==null&&p.file_id===null)throw invalid();this.sourceUpload=p as unknown as SourceUpload;}}catch{storage?.setItem(UPLOAD_KEY,'');}
  }
  private async read(path:string,method='GET',body?:unknown){const generation=this.token.snapshot();const value=await this.transport.request(path,method,body);if(this.token.snapshot()!==generation)throw new DataError('permission','会话已变化，请重新读取');return value;}
  async capabilities():Promise<ContentCapabilities>{const row=object(await this.read('/content-capabilities'));if(typeof row.processing_available!=='boolean'||row.retrieval_available!==false||row.publication_available!==false||!Array.isArray(row.media_types)||!row.media_types.every(t=>(KNOWLEDGE_MEDIA_TYPES as readonly string[]).includes(String(t)))||!Array.isArray(row.blockers)||!row.blockers.every(t=>typeof t==='string'))throw invalid();for(const k of ['file_max_bytes','request_max_bytes','stored_bytes_limit','max_sources'])positive(row[k]);return row as unknown as ContentCapabilities;}
  async page(offset=0):Promise<{items:ContentAsset[];next_offset:number|null}>{const row=object(await this.read('/knowledge-assets?limit=50&offset='+offset));if(!Array.isArray(row.items)||row.items.length>50||row.next_offset!==null&&positive(row.next_offset)<=offset)throw invalid();return {items:row.items.map(asset),next_offset:row.next_offset as number|null};}
  async asset(id:string,revision?:number){const row=asset(await this.read('/knowledge-assets/'+platformId(id)+(revision?'/revisions/'+positive(revision):'')));if(row.id!==id||revision&&row.selected_revision!==revision)throw invalid();return row;}
  async file(id:string):Promise<ContentFile>{const row=object(await this.read('/files/'+platformId(id)));if(row.id!==id||typeof row.disabled!=='boolean'||typeof row.name!=='string'||typeof row.media_type!=='string'||typeof row.sha256!=='string'||!(/^[a-f0-9]{64}$/).test(row.sha256))throw invalid();positive(row.byte_length);platformId(row.owner_id);return row as unknown as ContentFile;}
  async sourceText(source:ContentSource):Promise<{file:ContentFile;text:string;locations?:{kind:string;number:number;start:number;end:number}[];derived?:boolean;origin?:WebSourceOrigin}>{
    const session=this.token.snapshot(),file=await this.file(source.file_id);
    if(file.disabled||file.sha256!==source.sha256||file.byte_length>2097152)throw invalid();
    if(!['text/plain','text/markdown'].includes(file.media_type)){
      const row=object(await this.read('/files/'+platformId(file.id)+'/text'));
      if(row.file_id!==file.id||row.source_sha256!==source.sha256||row.profile!==textProfile(file.media_type)||row.original_bytes!==false||typeof row.text!=='string'||!Array.isArray(row.locations)||row.locations.length>10000)throw invalid();
      const raw=new TextEncoder().encode(row.text),digest=Array.from(new Uint8Array(await subtleDigest('SHA-256',raw)),b=>b.toString(16).padStart(2,'0')).join('');
      if(raw.length!==row.byte_length||raw.length>2097152||digest!==row.text_sha256)throw invalid();
      let end=0;const locations=row.locations.map(value=>{const item=object(value);if(!['page','paragraph'].includes(String(item.kind))||!Number.isSafeInteger(item.number)||Number(item.number)<1||!Number.isSafeInteger(item.start)||!Number.isSafeInteger(item.end)||Number(item.start)<end||Number(item.end)<Number(item.start)||Number(item.end)>raw.length)throw invalid();end=Number(item.end);return item as unknown as {kind:string;number:number;start:number;end:number};});
      if(!this.token.checkAvailability()||this.token.snapshot()!==session)throw new DataError('permission','会话已变化，请重新读取');
      let origin:WebSourceOrigin|undefined;if(file.media_type==='text/html'){const value=object(await this.read('/files/'+file.id+'/web-origin'));if(value.file_id!==file.id||typeof value.url!=='string'||!/^https?:\/\//.test(value.url)||typeof value.captured_at!=='string'||value.response_status!==200||value.media_type!=='text/html'||value.encoding!=='utf-8')throw invalid();origin=value as unknown as WebSourceOrigin;}
      if(!this.token.checkAvailability()||this.token.snapshot()!==session)throw new DataError('permission','会话已变化，请重新读取');
      return {file,text:row.text,locations,derived:true,...(origin?{origin}:{})};
    }
    const body=await this.transport.request('/files/'+platformId(file.id)+'/content','GET',undefined,'blob');
    if(!(body instanceof Blob)||body.size!==file.byte_length)throw invalid();
    const bytes=await body.arrayBuffer(),hash=Array.from(new Uint8Array(await subtleDigest('SHA-256',bytes)),byte=>byte.toString(16).padStart(2,'0')).join('');
    if(hash!==source.sha256)throw invalid();
    let text:string;try{text=new TextDecoder('utf-8',{fatal:true}).decode(bytes);}catch{throw invalid();}
    if(!this.token.checkAvailability()||this.token.snapshot()!==session)throw new DataError('permission','会话已变化，请重新读取');
    return {file,text};
  }
  async intents(id:string):Promise<ContentIntent[]>{const row=object(await this.read('/knowledge-assets/'+platformId(id)+'/ingestions'));if(!Array.isArray(row.items)||row.items.length>100)throw invalid();return row.items.map(v=>{const i=facts(v),g=object(i.generation);platformId(i.id);platformId(g.id);if(g.asset_id!==id||i.state!=='blocked'||i.attempt!==0||i.state_revision!==1||g.adapter_profile!=='ragflow0272.pending_admission.v1'||g.processing_configuration!=='unconfigured'||g.model_configuration!=='unconfigured'||typeof i.current!=='boolean'||!Array.isArray(i.blockers)||!i.blockers.every(b=>typeof b==='string'))throw invalid();positive(g.revision);sources(g.sources);return i as unknown as ContentIntent;});}
  pending(){return this.pendingWrite!==null;}
  hasUpload(){return this.sourceUpload!==null;}
  private rememberUpload(value:SourceUpload|null){
    try{if(value)this.storage?.setItem(UPLOAD_KEY,JSON.stringify(value));else if(this.storage?.removeItem)this.storage.removeItem(UPLOAD_KEY);else this.storage?.setItem(UPLOAD_KEY,'');}
    catch{throw new DataError('validation','无法保存文件关联恢复标识；未继续写入');}
    this.sourceUpload=value;
  }
  private accepted(result:ContentReceipt){
    const saved=this.sourceUpload;if(!saved)return;
    if(result.operation==='file.create'&&saved.file_id===null)this.rememberUpload({...saved,file_id:result.resource_id});
    else if(result.operation==='knowledge_asset.update'&&result.resource_id===saved.asset_id&&result.idempotency_key===saved.association_key)this.rememberUpload(null);
  }
  private clear(){this.pendingWrite=null;if(this.storage?.removeItem)this.storage.removeItem(KEY);else this.storage?.setItem(KEY,'');}
  private async actor(){const session=object(await this.read('/access/session'));if(session.subject_type!=='human')throw new DataError('permission','内容操作需要当前人员');return platformId(session.subject_id);}
  /** Marks the knowledge base usable by public (visitor) agents; needs update permission. */
  async setPublic(id:string,value:boolean):Promise<ContentAsset>{return asset(await this.read('/knowledge-assets/'+platformId(id)+'/public','PUT',{public:value}));}
  async command(operation:ContentOperation,id:string|null,body:object,key:string=randomId()):Promise<ContentReceipt>{return this.write(operation,id,body,key);}
  private async write(operation:ContentOperation,id:string|null,body:object,key:string,web=false):Promise<ContentReceipt>{
    if(this.pendingWrite)throw new DataError('conflict','先核实上一条未知写入，不能直接重试');
    const saved=this.sourceUpload;
    if(saved&&!(operation==='file.create'&&saved.file_id===null)&&!(operation==='knowledge_asset.update'&&id===saved.asset_id&&key===saved.association_key))throw new DataError('conflict','先完成已保存文件的关联核实，不能重复上传或覆盖恢复状态');
    const actor=await this.actor();const scope=operation.endsWith('.create')?INSTALLATION:platformId(id);
    if(this.pendingWrite||this.sourceUpload!==saved)throw new DataError('conflict','恢复状态已变化，未发送命令');
    if(saved&&actor!==saved.actor){this.rememberUpload(null);throw new DataError('permission','当前会话不是文件上传的发起者');}
    const pending={actor,key:platformId(key),operation,scope};this.pendingWrite=pending;
    try{this.storage?.setItem(KEY,JSON.stringify(pending));}catch{this.pendingWrite=null;throw new DataError('validation','无法保留命令核实标识，未发送写入');}
    const path=operation==='file.create'?(web?'/web-source-captures':'/files'):operation==='knowledge_asset.create'?'/knowledge-assets':operation==='file.disable'?'/files/'+scope+'/disable':'/knowledge-assets/'+scope+(operation.endsWith('.update')?'':operation.endsWith('.ingest')?'/ingestions':'/disable');
    try{const result=receipt(await this.read(path,operation.endsWith('.update')?'PUT':'POST',{...body,idempotency_key:key}));if(result.operation!==operation||result.idempotency_key!==key||scope!==INSTALLATION&&result.resource_id!==scope)throw invalid();this.accepted(result);this.clear();return result;}
    catch(error){if(this.pendingWrite===pending&&error instanceof HttpResponseError&&error.status<500)this.clear();throw error;}
  }
  async recover():Promise<ContentReceipt|null>{
    const p=this.pendingWrite;if(!p)return null;const generation=this.token.snapshot(),actor=await this.actor();
    if(this.pendingWrite!==p||this.token.snapshot()!==generation)throw new DataError('permission','会话或待核实命令已变化');
    if(actor!==p.actor){this.rememberUpload(null);this.clear();throw new DataError('permission','当前会话不是该命令的发起者');}
    try{const result=receipt(await this.read('/content-command-receipts/'+p.key+'?operation='+p.operation+'&scope_id='+p.scope));if(this.pendingWrite!==p||this.token.snapshot()!==generation)throw new DataError('permission','会话或待核实命令已变化');if(result.idempotency_key!==p.key||result.operation!==p.operation||p.scope!==INSTALLATION&&result.resource_id!==p.scope)throw invalid();this.accepted(result);this.clear();return result;}
    catch(error){if(this.pendingWrite===p&&this.token.snapshot()===generation&&error instanceof HttpResponseError&&error.status===404){if(this.sourceUpload){if(p.operation==='file.create')this.rememberUpload(null);else if(p.key===this.sourceUpload.association_key)this.rememberUpload({...this.sourceUpload,association_key:null});}this.clear();}throw error;}
  }
  async uploadSource(file:File,caps:ContentCapabilities,assetId:string){return this.saveSource(assetId,environment=>this.upload(file,caps,environment));}
  async captureWebSource(url:string,name:string,assetId:string){
    const target=new URL(url);if(!['http:','https:'].includes(target.protocol)||target.username||target.password||target.hash||url.length>2000)throw new DataError('validation','请输入完整的 HTTP 或 HTTPS 网页地址');
    return this.saveSource(assetId,environment=>this.write('file.create',null,{url,name,environment},randomId(),true));
  }
  private async saveSource(assetId:string,save:(environment:'TEST')=>Promise<ContentReceipt>){
    if(this.pendingWrite||this.sourceUpload)throw new DataError('conflict','先核实已有上传或关联，不能重复上传');
    const generation=this.token.snapshot(),actor=await this.actor(),current=await this.asset(assetId);
    if(this.token.snapshot()!==generation)throw new DataError('permission','会话已变化，文件未上传');
    if(this.pendingWrite||this.sourceUpload)throw new DataError('conflict','已有上传正在恢复，未发送新文件');
    if(current.disabled)throw new DataError('permission','知识库已禁用，文件未上传');
    const saved:SourceUpload={actor,asset_id:current.id,file_id:null,revision:current.revision,association_key:null};
    this.rememberUpload(saved);
    let uploaded=false;
    try{await save(current.environment);uploaded=true;return await this.associateUploaded();}
    catch(error){if(!this.pendingWrite&&!uploaded&&this.sourceUpload===saved)this.rememberUpload(null);throw error;}
  }
  async associateUploaded():Promise<ContentReceipt|null>{
    const saved=this.sourceUpload;if(this.pendingWrite)throw new DataError('conflict','先查回执，不能重复关联');
    if(!saved?.file_id)throw new DataError('conflict','没有已核实文件可关联');
    const generation=this.token.snapshot();
    if(await this.actor()!==saved.actor){this.rememberUpload(null);throw new DataError('permission','当前会话不是文件上传的发起者');}
    const current=await this.asset(saved.asset_id),original=await this.file(saved.file_id);
    if(this.token.snapshot()!==generation)throw new DataError('permission','会话已变化，未关联文件');
    if(this.sourceUpload!==saved||this.pendingWrite)throw new DataError('conflict','文件关联恢复状态已变化');
    if(current.disabled||original.disabled)throw new DataError('permission','知识库或来源已禁用，未关联文件');
    if(current.sources.some(source=>source.file_id===saved.file_id)){this.rememberUpload(null);return null;}
    if(current.revision!==saved.revision)throw new DataError('conflict','草稿修订已变化；文件仍保留，未自动重放或覆盖来源');
    const key=randomId();this.rememberUpload({...saved,association_key:key});
    return this.command('knowledge_asset.update',current.id,{expected_revision:saved.revision,name:current.name,description:current.description,sources:[...current.sources.map(source=>({file_id:source.file_id,label:source.label})),{file_id:original.id,label:original.name}],reason:'显式关联已核实保存文件'},key);
  }
  async upload(file:File,caps:ContentCapabilities,environment:'TEST',key:string=randomId(),purpose:'knowledge'|'attachment'='knowledge'){
    const extension=file.name.toLowerCase().split('.').pop()??'',known=KNOWLEDGE_EXTENSIONS[extension];
    const type=purpose==='attachment'?(known??(file.type||'application/octet-stream')):known;
    if(!type||purpose==='knowledge'&&!caps.media_types.includes(type)||file.size<1||file.size>caps.file_max_bytes)throw new DataError('validation',purpose==='attachment'?'文件为空或超过单个文件大小上限':'请选择容量范围内的 TXT、Markdown、PDF 或 DOCX 文件');
    const generation=this.token.snapshot();const data=new Uint8Array(await file.arrayBuffer());if(this.token.snapshot()!==generation)throw new DataError('permission','会话已变化，文件未上传');
    return this.command('file.create',null,{name:file.name,media_type:type,environment,content_base64:bytesToBase64(data),...(purpose==='attachment'?{purpose}:{})},key);
  }
}
