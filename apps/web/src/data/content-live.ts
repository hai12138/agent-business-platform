import {accessToken, platformId, type MemoryAccessToken} from './access';
import {DataError} from './contracts';
import { randomId } from './webcrypto';

export type LiveOperation = 'retrieve' | 'publish';
export interface LivePending {actor:string;key:string;asset:string;generation:string;operation:LiveOperation}
export interface LivePublication {id:string;asset_id:string;source_revision:number;generation_id:string;source_digest:string}
export interface LivePassage {reference:string;source_id:string;file_id:string;sha256:string;text:string;provenance:'engine_extracted_unverified'}
export interface LiveRetrieval {generation_id:string;passages:LivePassage[];published:false;runtime_eligible:false}
export interface LiveCapabilities {
  schema_version:'content-live/1';asset_id:string;environment:'TEST';generation_id:string|null;
  source_revision:number;processing_state:string|null;retrieve_allowed:boolean;publish_allowed:boolean;
  blockers:LiveBlocker[];current_publication:LivePublication|null;
}
export interface LiveReceipt {
  schema_version:'content-live/1';id:string;asset_id:string;generation_id:string;operation:LiveOperation;
  idempotency_key:string;status:'accepted'|'pending_verification'|'completed'|'blocked';
  diagnostic_code:LiveDiagnostic|null;result:{retrieval:LiveRetrieval}|{publication:LivePublication}|null;
}
const blockers = ['live_unconfigured','live_permission_denied','live_qualification_unavailable','live_completion_unavailable','live_source_unavailable','live_generation_selection_required','live_generation_stale','live_publication_unavailable','live_legacy_revision_conflict'] as const;
const diagnostics = ['live_execution_unavailable','live_authority_changed','live_evidence_changed','live_response_unverified','live_publication_conflict','live_dispatch_unknown'] as const;
export type LiveBlocker = typeof blockers[number];
export type LiveDiagnostic = typeof diagnostics[number];
interface Transport {request(path:string,method?:string,body?:unknown):Promise<unknown>}
interface Storage {getItem(key:string):string|null;setItem(key:string,value:string):void}
const KEY = 'abp.content.live.receipts.v1';
const invalid = () => new DataError('validation','知识检索与发布响应无法核实');
function closed(value:unknown, keys:string[]):Record<string,unknown> {
  if(!value || typeof value!=='object' || Array.isArray(value))throw invalid();
  const row=value as Record<string,unknown>;
  if(Object.keys(row).length!==keys.length || keys.some(key=>!Object.hasOwn(row,key)))throw invalid();
  return row;
}
function positive(value:unknown):number {if(typeof value!=='number'||!Number.isSafeInteger(value)||value<1)throw invalid();return value;}
function hash(value:unknown):string {if(typeof value!=='string'||!(/^[a-f0-9]{64}$/).test(value))throw invalid();return value;}
function publication(value:unknown,asset:string,generation?:string):LivePublication {
  const row=closed(value,['id','asset_id','source_revision','generation_id','source_digest']);
  platformId(row.id);platformId(row.asset_id);platformId(row.generation_id);positive(row.source_revision);hash(row.source_digest);
  if(row.asset_id!==asset || generation!==undefined&&row.generation_id!==generation)throw invalid();
  return row as unknown as LivePublication;
}
export function readLiveCapabilities(value:unknown,asset:string):LiveCapabilities {
  const row=closed(value,['schema_version','asset_id','environment','generation_id','source_revision','processing_state','retrieve_allowed','publish_allowed','blockers','current_publication']);
  if(row.schema_version!=='content-live/1'||row.asset_id!==asset||row.environment!=='TEST')throw invalid();
  positive(row.source_revision);if(row.generation_id!==null)platformId(row.generation_id);
  if(row.processing_state!==null&&(typeof row.processing_state!=='string'||!['blocked','queued','dispatching','pending_verification','failed','complete','cancelled'].includes(row.processing_state)))throw invalid();
  if(typeof row.retrieve_allowed!=='boolean'||typeof row.publish_allowed!=='boolean'||(row.retrieve_allowed||row.publish_allowed)&&row.generation_id===null)throw invalid();
  if(!Array.isArray(row.blockers)||row.blockers.length>blockers.length||new Set(row.blockers).size!==row.blockers.length||row.blockers.some(code=>!blockers.includes(code)))throw invalid();
  if(row.current_publication!==null)publication(row.current_publication,asset);
  return row as unknown as LiveCapabilities;
}
function retrieval(value:unknown,generation:string):LiveRetrieval {
  const row=closed(value,['generation_id','passages','published','runtime_eligible']);
  if(row.generation_id!==generation||row.published!==false||row.runtime_eligible!==false||!Array.isArray(row.passages)||row.passages.length>20)throw invalid();
  const references=new Set<string>();
  for(const value of row.passages){
    const passage=closed(value,['reference','source_id','file_id','sha256','text','provenance']);
    hash(passage.reference);platformId(passage.source_id);platformId(passage.file_id);hash(passage.sha256);
    if(typeof passage.text!=='string'||!passage.text.length||Array.from(passage.text).length>16000||passage.provenance!=='engine_extracted_unverified'||references.has(String(passage.reference)))throw invalid();
    references.add(String(passage.reference));
  }
  return row as unknown as LiveRetrieval;
}
export function readLiveReceipt(value:unknown,pending:LivePending):LiveReceipt {
  const row=closed(value,['schema_version','id','asset_id','generation_id','operation','idempotency_key','status','diagnostic_code','result']);
  platformId(row.id);
  if(row.schema_version!=='content-live/1'||row.asset_id!==pending.asset||row.generation_id!==pending.generation||row.operation!==pending.operation||row.idempotency_key!==pending.key)throw invalid();
  if(typeof row.status!=='string'||!['accepted','pending_verification','completed','blocked'].includes(row.status)||row.diagnostic_code!==null&&!diagnostics.includes(row.diagnostic_code as LiveDiagnostic))throw invalid();
  if(row.status==='completed'){
    if(row.diagnostic_code!==null)throw invalid();
    if(pending.operation==='retrieve')retrieval(closed(row.result,['retrieval']).retrieval,pending.generation);
    else publication(closed(row.result,['publication']).publication,pending.asset,pending.generation);
  }else if(row.result!==null||row.status==='accepted'&&row.diagnostic_code!==null||row.status==='blocked'&&row.diagnostic_code===null)throw invalid();
  return row as unknown as LiveReceipt;
}
function stored(value:unknown):LivePending {
  const row=closed(value,['actor','key','asset','generation','operation']);
  for(const key of ['actor','key','asset','generation'])platformId(row[key]);
  if(row.operation!=='retrieve'&&row.operation!=='publish')throw invalid();
  return row as unknown as LivePending;
}

/** One write per Human until its exact durable receipt is terminal. Unknown is never replayed. */
export class ContentLiveClient {
  private actor:{id:string;stamp:string}|null=null;
  private flight:symbol|null=null;
  private flightStamp='';
  constructor(private transport:Transport,readonly token:MemoryAccessToken=accessToken,private storage?:Storage){}
  private stamp(){return this.token.snapshot()+':'+this.token.availabilitySnapshot();}
  private check(stamp:string){if(!this.token.checkAvailability()||stamp!==this.stamp())throw new DataError('permission','会话已变化，请重新读取');}
  private async read(path:string,method='GET',body?:unknown){const stamp=this.stamp();this.check(stamp);const value=await this.transport.request(path,method,body);this.check(stamp);return value;}
  private entries():LivePending[]{
    if(!this.storage)throw new DataError('validation','浏览器无法保存待核实命令，暂不能提交操作');
    try{
      const raw=this.storage.getItem(KEY);if(!raw)return [];
      const rows:unknown=JSON.parse(raw);if(!Array.isArray(rows)||rows.length>20)throw invalid();
      const parsed=rows.map(stored);if(new Set(parsed.map(row=>row.actor)).size!==parsed.length)throw invalid();return parsed;
    }catch{throw new DataError('validation','待核实命令记录无法读取，请保留记录并联系管理员');}
  }
  private save(rows:LivePending[]){
    if(!this.storage||rows.length>20)throw new DataError('validation','无法保存待核实命令，未提交操作');
    try{const text=JSON.stringify(rows);this.storage.setItem(KEY,text);if(this.storage.getItem(KEY)!==text)throw invalid();}
    catch{throw new DataError('validation','无法保存待核实命令，未解除写入保护');}
  }
  private async identify(){
    const stamp=this.stamp(),value=await this.read('/access/session');
    if(!value||typeof value!=='object'||Array.isArray(value)||(value as {subject_type?:unknown}).subject_type!=='human')throw new DataError('permission','知识操作需要当前人员');
    const id=platformId((value as {subject_id?:unknown}).subject_id);this.check(stamp);this.actor={id,stamp};return id;
  }
  pending():LivePending|null {
    if(!this.actor||this.actor.stamp!==this.stamp()||!this.token.isAvailable())return null;
    return this.entries().find(row=>row.actor===this.actor!.id)??null;
  }
  async capabilities(asset:string):Promise<LiveCapabilities>{platformId(asset);await this.identify();return readLiveCapabilities(await this.read('/knowledge-assets/'+asset+'/live-capabilities'),asset);}
  private settle(value:unknown,pending:LivePending):LiveReceipt {
    const receipt=readLiveReceipt(value,pending);
    if(receipt.status==='completed'||receipt.status==='blocked')this.save(this.entries().filter(row=>row.actor!==pending.actor||row.key!==pending.key));
    return receipt;
  }
  async recover():Promise<LiveReceipt|null>{
    const actor=await this.identify(),pending=this.entries().find(row=>row.actor===actor);if(!pending)return null;
    return this.settle(await this.read('/knowledge-assets/'+pending.asset+'/live-command-receipts/'+pending.key),pending);
  }
  async submit(asset:string,generation:string,input:{operation:'retrieve';query:string;limit:number}|{operation:'publish';expected_revision:number;confirmed:true},key:string=randomId()):Promise<LiveReceipt>{
    platformId(asset);platformId(generation);platformId(key);
    if(input.operation==='retrieve'){
      closed(input,['operation','query','limit']);if(typeof input.query!=='string'||!input.query.trim()||Array.from(input.query).length>500||positive(input.limit)>20)throw invalid();
    }else{closed(input,['operation','expected_revision','confirmed']);positive(input.expected_revision);if(input.operation!=='publish'||input.confirmed!==true)throw invalid();}
    const stamp=this.stamp();this.check(stamp);
    if(this.flight&&this.flightStamp===stamp)throw new DataError('conflict','上一条命令仍在提交，请先核实');
    const flight=Symbol();this.flight=flight;this.flightStamp=stamp;
    try{
      const actor=await this.identify(),rows=this.entries();this.check(stamp);
      const otherRaw=this.storage?.getItem('abp.content.live.receipts.v2');
      if(otherRaw){
        const other:unknown=JSON.parse(otherRaw);
        if(!Array.isArray(other)||other.length>20)throw invalid();
        for(const item of other){const row=closed(item,['actor','key','asset','generation','operation']);for(const field of ['actor','key','asset','generation'])platformId(row[field]);if(typeof row.operation!=='string'||!['retrieve','prepare_publication','publish','process','verify_process'].includes(row.operation))throw invalid();}
        if(other.some(row=>(row as {actor:string}).actor===actor))throw new DataError('conflict','上一条命令待核实，不能再次提交');
      }
      if(rows.some(row=>row.actor===actor))throw new DataError('conflict','上一条命令待核实，不能再次提交');
      const pending:LivePending={actor,key,asset,generation,operation:input.operation};
      this.save([...rows,pending]);
      return this.settle(await this.read('/knowledge-assets/'+asset+'/live-commands','POST',{...input,generation_id:generation,idempotency_key:key}),pending);
    }finally{if(this.flight===flight)this.flight=null;}
  }
}
