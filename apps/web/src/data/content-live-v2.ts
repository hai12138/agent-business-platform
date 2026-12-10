import {accessToken, platformId, type MemoryAccessToken} from './access';
import {DataError,HttpResponseError} from './contracts';
import {ContentLiveClient, readLiveCapabilities, readLiveReceipt, type LiveCapabilities, type LivePublication, type LiveRetrieval} from './content-live';
import { randomId } from './webcrypto';

export interface CoverageRequirement {id:string;description:string}
export interface CoverageBusiness {business_id:string;business_name:string;business_revision:number;requirements:CoverageRequirement[]}
export interface CoverageQuote {id:string;source_id:string;file_id:string;sha256:string;start_byte:number;end_byte:number;text:string}
export type SourceFidelity = {source_id:string;kind:'exact_bytes'} | {source_id:string;kind:'mapped_markdown';policy:'rc2-md-heading-paragraph-map/1';mapping_digest:string;original_bytes:number;extracted_bytes:number};
export interface CoverageReport {
  id:string;digest:string;asset_id:string;generation_id:string;source_revision:number;source_digest:string;
  business_id:string;business_name:string;business_revision:number;requirements:CoverageRequirement[];quotes:CoverageQuote[];fidelity:SourceFidelity[];created_at:string;
}
export interface CoverageConfirmation {requirement_id:string;quote_ids:string[];confirmed:true}
export interface PublicationV2 extends LivePublication {report_id:string|null;report_digest:string|null}
export type SecurityCheck = 'no_unresolved_security_gate'|'engine_only_broker'|'no_secret_or_input_logs'|'incarnation_isolated';
export interface SecurityAcceptance {environment:'TEST';disposition:'accepted_test_only';finding_status:'OPEN';open_findings:number;decision_digest:string;scan_digest:string;waived_checks:SecurityCheck[]}
export interface LiveCapabilitiesV2 extends Omit<LiveCapabilities,'schema_version'|'blockers'|'current_publication'> {
  schema_version:'content-live/2';process_allowed:boolean;verify_process_allowed:boolean;prepare_publication_allowed:boolean;blockers:string[];current_publication:PublicationV2|null;security_acceptance?:SecurityAcceptance;
}
export type OperationV2 = 'prepare_publication'|'publish'|'retrieve'|'process'|'verify_process';
export interface PendingV2 {actor:string;key:string;asset:string;generation:string;operation:OperationV2;expected_revision?:number}
export interface ReceiptV2 {
  schema_version:'content-live/2';id:string;asset_id:string;generation_id:string;operation:OperationV2;idempotency_key:string;
  status:'accepted'|'pending_verification'|'completed'|'blocked';diagnostic_code:string|null;
  result:{report:CoverageReport}|{publication:PublicationV2}|{retrieval:LiveRetrieval}|{processing:{generation_id:string;processing_state:'pending_verification'|'complete';completion_id:string|null}}|null;
}
export type PublicationCommand =
  {operation:'verify_process';expected_revision:number}|
  {operation:'prepare_publication';expected_revision:number;business_id:string;business_revision:number;requirement_ids:string[]}|
  {operation:'publish';expected_revision:number;report_id:string;report_digest:string;confirmations:CoverageConfirmation[]};
export interface SpendBounds {max_requests:number;max_input_bytes:number;max_tokens:number;max_cost_minor:number;request_max_tokens:number;expires_at:string}
export interface BudgetOfferV2 {
  schema_version:'content-budget-offer/2';actor_id:string;asset_id:string;generation_id:string;purpose:'query_embedding'|'document_embedding';command_key:string;
  request_digest:string;source_digest:string;configuration_digest:string;ceiling:{id:string;revision:number;sha256:string};binding:{id:string;revision:number;sha256:string};
  model:{registry_id:string;revision:number;name:string;provider:string;model_id:string;credential_generation:string;dimensions:number};
  classification:'Public'|'Internal'|'Sensitive'|'Restricted';destinations:{id:string;purpose:'engine'|'provider';endpoint:string}[];
  sources:{file_id:string;name:string;sha256:string;byte_length:number}[];query:string|null;bounds:SpendBounds;currency:string;rate_numerator:number;rate_denominator:number;
}
export interface BudgetOfferResult {offer:BudgetOfferV2;offer_digest:string}
interface Transport {request(path:string,method?:string,body?:unknown):Promise<unknown>}
interface Storage {getItem(key:string):string|null;setItem(key:string,value:string):void}
const REPORT_KEY='abp.content.live.report-receipts.v2';
export const LIVE_V2_PENDING_KEY='abp.content.live.receipts.v2';
const invalid=()=>new DataError('validation','知识报告或命令响应无法核实');
export function closedV2(value:unknown,keys:string[]):Record<string,unknown> {
  if(!value||typeof value!=='object'||Array.isArray(value))throw invalid();
  const row=value as Record<string,unknown>;
  if(Object.keys(row).length!==keys.length||keys.some(key=>!Object.hasOwn(row,key)))throw invalid();
  return row;
}
function integer(value:unknown,min=1):number {if(typeof value!=='number'||!Number.isSafeInteger(value)||value<min)throw invalid();return value;}
function hash(value:unknown):string {if(typeof value!=='string'||!(/^[a-f0-9]{64}$/).test(value))throw invalid();return value;}
function text(value:unknown,max:number):string {if(typeof value!=='string'||!value.trim()||Array.from(value).length>max)throw invalid();return value;}
function unique(values:unknown,max:number,read:(value:unknown)=>string):string[] {
  if(!Array.isArray(values)||!values.length||values.length>max)throw invalid();
  const result=values.map(read);if(new Set(result).size!==result.length)throw invalid();return result;
}
function requirements(value:unknown):CoverageRequirement[] {
  if(!Array.isArray(value)||!value.length||value.length>300)throw invalid();
  const rows=value.map(item=>{const row=closedV2(item,['id','description']);platformId(row.id);text(row.description,4000);return row as unknown as CoverageRequirement;});
  if(new Set(rows.map(row=>row.id)).size!==rows.length)throw invalid();return rows;
}
function publication(value:unknown,asset:string,generation?:string,requireReport=false):PublicationV2 {
  const row=closedV2(value,['id','asset_id','source_revision','generation_id','source_digest','report_id','report_digest']);
  platformId(row.id);platformId(row.asset_id);platformId(row.generation_id);integer(row.source_revision);hash(row.source_digest);
  if(row.asset_id!==asset||generation!==undefined&&row.generation_id!==generation)throw invalid();
  if(row.report_id===null){if(row.report_digest!==null||requireReport)throw invalid();}else{platformId(row.report_id);hash(row.report_digest);}
  return row as unknown as PublicationV2;
}
function bounds(value:unknown):SpendBounds {
  const row=closedV2(value,['max_requests','max_input_bytes','max_tokens','max_cost_minor','request_max_tokens','expires_at']);
  for(const name of ['max_requests','max_input_bytes','max_tokens','max_cost_minor','request_max_tokens'])if(integer(row[name])>1e12)throw invalid();
  if(Number(row.max_requests)>100||Number(row.request_max_tokens)>Number(row.max_tokens))throw invalid();
  if(typeof row.expires_at!=='string'||!/^\d{4}-\d{2}-\d{2}T.*(?:Z|\+00:00)$/.test(row.expires_at)||!Number.isFinite(Date.parse(row.expires_at)))throw invalid();
  return row as unknown as SpendBounds;
}
export function readBudgetOffer(value:unknown,context:{actor:string;asset:string;generation:string;key:string;query:string|null}):BudgetOfferResult {
  const envelope=closedV2(value,['offer','offer_digest']);hash(envelope.offer_digest);
  const row=closedV2(envelope.offer,['schema_version','actor_id','asset_id','generation_id','purpose','command_key','request_digest','source_digest','configuration_digest','ceiling','binding','model','classification','destinations','sources','query','bounds','currency','rate_numerator','rate_denominator']);
  if(row.schema_version!=='content-budget-offer/2'||row.purpose!==(context.query===null?'document_embedding':'query_embedding')||row.actor_id!==context.actor||row.asset_id!==context.asset||row.generation_id!==context.generation||row.command_key!==context.key||row.query!==context.query)throw invalid();
  for(const name of ['request_digest','source_digest','configuration_digest'])hash(row[name]);
  for(const name of ['ceiling','binding']){const ref=closedV2(row[name],['id','revision','sha256']);platformId(ref.id);integer(ref.revision);hash(ref.sha256);}
  const model=closedV2(row.model,['registry_id','revision','name','provider','model_id','credential_generation','dimensions']);
  platformId(model.registry_id);platformId(model.credential_generation);integer(model.revision);text(model.name,200);text(model.provider,100);text(model.model_id,200);if(integer(model.dimensions)>65536)throw invalid();
  if(typeof row.classification!=='string'||!['Public','Internal','Sensitive','Restricted'].includes(row.classification))throw invalid();
  if(!Array.isArray(row.destinations)||row.destinations.length!==2)throw invalid();
  const purposes=new Set();for(const item of row.destinations){const dest=closedV2(item,['id','purpose','endpoint']);platformId(dest.id);if(dest.purpose!=='engine'&&dest.purpose!=='provider'||purposes.has(dest.purpose))throw invalid();purposes.add(dest.purpose);const url=new URL(text(dest.endpoint,1000));if((url.protocol!=='https:'&&!(url.protocol==='http:'&&dest.purpose==='provider'))||url.username||url.password||url.hash)throw invalid();}
  if(!Array.isArray(row.sources)||!row.sources.length||row.sources.length>20)throw invalid();
  const files=new Set();for(const item of row.sources){const source=closedV2(item,['file_id','name','sha256','byte_length']);const id=platformId(source.file_id);text(source.name,255);hash(source.sha256);if(integer(source.byte_length)>1048576||files.has(id))throw invalid();files.add(id);}
  bounds(row.bounds);if(typeof row.currency!=='string'||!(/^[A-Z]{3}$/).test(row.currency)||integer(row.rate_numerator)>1e12||integer(row.rate_denominator)>1e12)throw invalid();
  return envelope as unknown as BudgetOfferResult;
}
export function validateTightening(value:SpendBounds,maximum:SpendBounds):void {
  bounds(value);for(const key of ['max_requests','max_input_bytes','max_tokens','max_cost_minor','request_max_tokens'] as const)if(value[key]>maximum[key])throw invalid();
  if(Date.parse(value.expires_at)>Date.parse(maximum.expires_at)||Date.parse(value.expires_at)<=Date.now())throw new DataError('validation','预算已过期或超出本次上限，请重新读取条件');
}
export function readCoverageReport(value:unknown,asset:string,generation:string):CoverageReport {
  const row=closedV2(value,['id','digest','asset_id','generation_id','source_revision','source_digest','business_id','business_name','business_revision','requirements','quotes','fidelity','created_at']);
  platformId(row.id);hash(row.digest);integer(row.source_revision);hash(row.source_digest);platformId(row.business_id);text(row.business_name,240);integer(row.business_revision);
  if(row.asset_id!==asset||row.generation_id!==generation)throw invalid();requirements(row.requirements);
  if(typeof row.created_at!=='string'||!/^\d{4}-\d{2}-\d{2}T.*(?:Z|\+00:00)$/.test(row.created_at)||!Number.isFinite(Date.parse(row.created_at)))throw invalid();
  if(!Array.isArray(row.quotes)||!row.quotes.length||row.quotes.length>400)throw invalid();
  const seen=new Set<string>(),identities=new Map<string,{file:string;sha:string;end:number}>();
  for(const item of row.quotes){
    const quote=closedV2(item,['id','source_id','file_id','sha256','start_byte','end_byte','text']);
    const id=hash(quote.id),source=platformId(quote.source_id),file=platformId(quote.file_id),sha=hash(quote.sha256);
    const identity=identities.get(source);if(identity&&(identity.file!==file||identity.sha!==sha))throw invalid();
    const start=integer(quote.start_byte,0),end=integer(quote.end_byte),literal=text(quote.text,16000);
    if(start!==(identity?.end??0)||end<=start||new TextEncoder().encode(literal).byteLength!==end-start||seen.has(id))throw invalid();seen.add(id);identities.set(source,{file,sha,end});
  }
  if(!Array.isArray(row.fidelity)||!row.fidelity.length||row.fidelity.length>20)throw invalid();
  const sources=new Set((row.quotes as CoverageQuote[]).map(quote=>quote.source_id)),measured=new Set<string>();
  for(const item of row.fidelity){
    if(!item||typeof item!=='object'||Array.isArray(item))throw invalid();
    const kind=(item as Record<string,unknown>).kind;
    const proof=closedV2(item,kind==='exact_bytes'?['source_id','kind']:['source_id','kind','policy','mapping_digest','original_bytes','extracted_bytes']);
    const source=platformId(proof.source_id);if(!sources.has(source)||measured.has(source))throw invalid();measured.add(source);
    if(kind==='exact_bytes')continue;
    if(kind!=='mapped_markdown'||proof.policy!=='rc2-md-heading-paragraph-map/1')throw invalid();hash(proof.mapping_digest);
    const original=integer(proof.original_bytes),extracted=integer(proof.extracted_bytes);
    if(original>512||![1,2].includes(original-extracted)||identities.get(source)?.end!==original)throw invalid();
  }
  if(measured.size!==sources.size)throw invalid();
  return row as unknown as CoverageReport;
}
export function readSecurityAcceptance(value:unknown):SecurityAcceptance {
  const row=closedV2(value,['environment','disposition','finding_status','open_findings','decision_digest','scan_digest','waived_checks']);
  if(row.environment!=='TEST'||row.disposition!=='accepted_test_only'||row.finding_status!=='OPEN'||integer(row.open_findings)>10000)throw invalid();
  hash(row.decision_digest);hash(row.scan_digest);if(row.decision_digest===row.scan_digest)throw invalid();
  const allowed=['no_unresolved_security_gate','engine_only_broker','no_secret_or_input_logs','incarnation_isolated'];
  const checks=unique(row.waived_checks,4,item=>{if(typeof item!=='string'||!allowed.includes(item))throw invalid();return item;});
  if(!checks.includes('no_unresolved_security_gate'))throw invalid();
  return row as unknown as SecurityAcceptance;
}
export function readCapabilitiesV2(value:unknown,asset:string):LiveCapabilitiesV2 {
  const optional=!!value&&typeof value==='object'&&Object.hasOwn(value,'security_acceptance');
  const row=closedV2(value,['schema_version','asset_id','environment','generation_id','source_revision','processing_state','retrieve_allowed','publish_allowed','process_allowed','verify_process_allowed','prepare_publication_allowed','blockers','current_publication',...(optional?['security_acceptance']:[])]);
  if(optional)readSecurityAcceptance(row.security_acceptance);
  if(row.schema_version!=='content-live/2'||typeof row.prepare_publication_allowed!=='boolean'||typeof row.process_allowed!=='boolean'||typeof row.verify_process_allowed!=='boolean')throw invalid();
  const additional=['live_business_requirements_unavailable','live_validation_unavailable','live_pending_command'];
  if(!Array.isArray(row.blockers)||row.blockers.some(code=>typeof code!=='string')||new Set(row.blockers).size!==row.blockers.length)throw invalid();
  const {prepare_publication_allowed:prepare,process_allowed:process,verify_process_allowed:verify,security_acceptance:security,...legacy}=row;
  void security;
  readLiveCapabilities({...legacy,schema_version:'content-live/1',blockers:row.blockers.filter(code=>!additional.includes(code)),current_publication:null},asset);
  if((prepare||process||verify)&&row.generation_id===null)throw invalid();
  if(row.current_publication!==null)publication(row.current_publication,asset);
  return row as unknown as LiveCapabilitiesV2;
}
export function readRequirementsPage(value:unknown):{schema_version:'content-live/2';items:CoverageBusiness[];next_offset:number|null} {
  const row=closedV2(value,['schema_version','items','next_offset']);
  if(row.schema_version!=='content-live/2'||!Array.isArray(row.items)||row.items.length>100)throw invalid();
  if(row.next_offset!==null)integer(row.next_offset,0);
  for(const item of row.items){const business=closedV2(item,['business_id','business_name','business_revision','requirements']);platformId(business.business_id);text(business.business_name,240);integer(business.business_revision);requirements(business.requirements);}
  if(new Set(row.items.map(item=>(item as CoverageBusiness).business_id)).size!==row.items.length)throw invalid();
  return row as unknown as {schema_version:'content-live/2';items:CoverageBusiness[];next_offset:number|null};
}
export function readReceiptV2(value:unknown,pending:PendingV2):ReceiptV2 {
  const row=closedV2(value,['schema_version','id','asset_id','generation_id','operation','idempotency_key','status','diagnostic_code','result']);
  platformId(row.id);
  if(row.schema_version!=='content-live/2'||row.asset_id!==pending.asset||row.generation_id!==pending.generation||row.operation!==pending.operation||row.idempotency_key!==pending.key)throw invalid();
  if(typeof row.status!=='string'||!['accepted','pending_verification','completed','blocked'].includes(row.status))throw invalid();
  if(row.diagnostic_code!==null&&(typeof row.diagnostic_code!=='string'||!['live_execution_unavailable','live_authority_changed','live_evidence_changed','live_response_unverified','live_publication_conflict','live_dispatch_unknown'].includes(row.diagnostic_code)))throw invalid();
  if(row.status==='completed'){
    if(row.diagnostic_code!==null)throw invalid();
    if(pending.operation==='prepare_publication')readCoverageReport(closedV2(row.result,['report']).report,pending.asset,pending.generation);
    else if(pending.operation==='publish')publication(closedV2(row.result,['publication']).publication,pending.asset,pending.generation,true);
    else if(pending.operation==='process'||pending.operation==='verify_process'){
      const processing=closedV2(closedV2(row.result,['processing']).processing,['generation_id','processing_state','completion_id']);
      if(processing.generation_id!==pending.generation)throw invalid();
      if(pending.operation==='process'){if(processing.processing_state!=='pending_verification'||processing.completion_id!==null)throw invalid();}
      else{if(processing.processing_state!=='complete')throw invalid();platformId(processing.completion_id);}
    }else readLiveReceipt({...row,schema_version:'content-live/1'},{...pending,operation:'retrieve'});
  }else if(row.result!==null||row.status==='accepted'&&row.diagnostic_code!==null||row.status==='blocked'&&row.diagnostic_code===null)throw invalid();
  return row as unknown as ReceiptV2;
}
export function storedV2(storage:Storage):PendingV2[] {
  try{
    const raw=storage.getItem(LIVE_V2_PENDING_KEY);if(!raw)return [];
    const value:unknown=JSON.parse(raw);if(!Array.isArray(value)||value.length>20)throw invalid();
    const rows=value.map(item=>{const hasRevision=!!item&&typeof item==='object'&&Object.hasOwn(item,'expected_revision');const row=closedV2(item,['actor','key','asset','generation','operation',...(hasRevision?['expected_revision']:[])]);for(const key of ['actor','key','asset','generation'])platformId(row[key]);if(!['retrieve','prepare_publication','publish','process','verify_process'].includes(String(row.operation))||typeof row.operation!=='string')throw invalid();if(hasRevision){if(row.operation!=='verify_process')throw invalid();integer(row.expected_revision);}return row as unknown as PendingV2;});
    if(new Set(rows.map(row=>row.actor)).size!==rows.length)throw invalid();return rows;
  }catch{throw new DataError('validation','待核实命令记录无法读取，请保留记录并联系管理员');}
}
export function validatePublicationCommand(input:PublicationCommand):void {
  integer(input.expected_revision);
  if(input.operation==='verify_process'){closedV2(input,['operation','expected_revision']);}
  else if(input.operation==='prepare_publication'){
    closedV2(input,['operation','expected_revision','business_id','business_revision','requirement_ids']);platformId(input.business_id);integer(input.business_revision);unique(input.requirement_ids,300,platformId);
  }else{
    closedV2(input,['operation','expected_revision','report_id','report_digest','confirmations']);if(input.operation!=='publish')throw invalid();platformId(input.report_id);hash(input.report_digest);
    if(!Array.isArray(input.confirmations)||!input.confirmations.length||input.confirmations.length>300)throw invalid();
    const seen=new Set<string>();
    for(const item of input.confirmations){const row=closedV2(item,['requirement_id','quote_ids','confirmed']);const id=platformId(row.requirement_id);unique(row.quote_ids,20,hash);if(row.confirmed!==true||seen.has(id))throw invalid();seen.add(id);}
  }
}

/** Unknown commands survive refresh; storage contains only receipt lookup metadata. */
export class ContentLiveV2Client {
  private actor:{id:string;stamp:string}|null=null;
  private flight:symbol|null=null;
  private flightStamp='';
  private offer:{stamp:string;asset:string;generation:string;key:string;query:string|null;limit:number;revision:number|null;value:BudgetOfferResult}|null=null;
  readonly legacy:ContentLiveClient;
  constructor(private transport:Transport,readonly token:MemoryAccessToken=accessToken,private storage?:Storage){this.legacy=new ContentLiveClient(transport,token,storage);}
  private stamp(){return this.token.snapshot()+':'+this.token.availabilitySnapshot();}
  private check(stamp:string){if(!this.token.checkAvailability()||stamp!==this.stamp())throw new DataError('permission','会话已变化，请重新读取');}
  private async read(path:string,method='GET',body?:unknown){const stamp=this.stamp();this.check(stamp);const value=await this.transport.request(path,method,body);this.check(stamp);return value;}
  private entries(){if(!this.storage)throw new DataError('validation','浏览器无法保存待核实命令，暂不能提交操作');return storedV2(this.storage);}
  private save(rows:PendingV2[]){
    if(!this.storage||rows.length>20)throw invalid();
    try{const raw=JSON.stringify(rows);this.storage.setItem(LIVE_V2_PENDING_KEY,raw);if(this.storage.getItem(LIVE_V2_PENDING_KEY)!==raw)throw invalid();}catch{throw new DataError('validation','无法保存待核实命令，未解除写入保护');}
  }
  private async identify(){const stamp=this.stamp(),value=await this.read('/access/session');if(!value||typeof value!=='object'||Array.isArray(value)||(value as {subject_type?:unknown}).subject_type!=='human')throw new DataError('permission','知识操作需要当前人员');const id=platformId((value as {subject_id?:unknown}).subject_id);this.check(stamp);this.actor={id,stamp};return id;}
  private base(asset:string){return '/knowledge-assets/'+platformId(asset)+'/live-v2';}
  pending():PendingV2|null {if(!this.actor||this.actor.stamp!==this.stamp()||!this.token.isAvailable())return null;return this.entries().find(row=>row.actor===this.actor!.id)??null;}
  legacyPending():boolean {
    if(!this.actor||this.actor.stamp!==this.stamp()||!this.token.isAvailable())return false;
    const raw=this.storage?.getItem('abp.content.live.receipts.v1');if(!raw)return false;
    try{const rows:unknown=JSON.parse(raw);if(!Array.isArray(rows)||rows.length>20)throw invalid();const parsed=rows.map(item=>{const row=closedV2(item,['actor','key','asset','generation','operation']);for(const key of ['actor','key','asset','generation'])platformId(row[key]);if(row.operation!=='retrieve'&&row.operation!=='publish')throw invalid();return row;});if(new Set(parsed.map(row=>row.actor)).size!==parsed.length)throw invalid();return parsed.some(row=>row.actor===this.actor!.id);}catch{throw invalid();}
  }
  async capabilities(asset:string,generation?:string){await this.identify();const result=readCapabilitiesV2(await this.read(this.base(asset)+'/capabilities'+(generation?'?generation_id='+platformId(generation):'')),asset);if(generation&&result.generation_id!==generation)throw invalid();return result;}
  async requirements(asset:string,offset=0){integer(offset,0);return readRequirementsPage(await this.read(this.base(asset)+'/publication-requirements?limit=50&offset='+offset));}
  private settle(value:unknown,pending:PendingV2){const result=readReceiptV2(value,pending);if(result.status==='completed'&&pending.operation==='prepare_publication'){if(!this.storage)throw invalid();const raw=JSON.stringify(pending);this.storage.setItem(REPORT_KEY,raw);if(this.storage.getItem(REPORT_KEY)!==raw)throw invalid();}if(result.status==='completed'||result.status==='blocked')this.save(this.entries().filter(row=>row.actor!==pending.actor||row.key!==pending.key));return result;}
  async recover(){const actor=await this.identify(),pending=this.entries().find(row=>row.actor===actor);if(!pending)return null;return this.settle(await this.read(this.base(pending.asset)+'/command-receipts/'+pending.key),pending);}
  canContinueVerification(asset:string,revision:number):boolean {
    const pending=this.pending();return !!pending&&pending.operation==='verify_process'&&pending.asset===asset&&pending.expected_revision===revision;
  }
  /** Explicit same-key continuation of the original read-only verification. */
  async continueVerification(asset:string,revision:number):Promise<ReceiptV2> {
    platformId(asset);integer(revision);const stamp=this.stamp();this.check(stamp);
    if(this.flight&&this.flightStamp===stamp)throw new DataError('conflict','上一条命令仍在提交，请先核实');
    const remembered=this.pending();
    if(!remembered||!this.canContinueVerification(asset,revision))throw new DataError('conflict','没有可恢复的完整原核验请求');
    const flight=Symbol();this.flight=flight;this.flightStamp=stamp;
    try {
      const actor=await this.identify();this.check(stamp);
      if(actor!==remembered.actor||JSON.stringify(this.pending())!==JSON.stringify(remembered)||this.legacyPending())throw new DataError('permission','原核验人员或请求已变化');
      try {return this.settle(await this.read(this.base(asset)+'/command-receipts/'+remembered.key),remembered);}
      catch(error){if(!(error instanceof HttpResponseError)||error.status!==404)throw error;}
      const caps=await this.capabilities(asset);this.check(stamp);
      if(caps.generation_id!==remembered.generation||caps.source_revision!==remembered.expected_revision||!caps.verify_process_allowed||JSON.stringify(this.pending())!==JSON.stringify(remembered))throw new DataError('conflict','原核验的来源或当前条件已变化');
      return this.settle(await this.read(this.base(asset)+'/commands','POST',{operation:'verify_process',expected_revision:remembered.expected_revision,generation_id:remembered.generation,idempotency_key:remembered.key}),remembered);
    } finally {if(this.flight===flight)this.flight=null;}
  }
  async restoreReport(asset:string):Promise<CoverageReport|null>{
    const actor=await this.identify(),raw=this.storage?.getItem(REPORT_KEY);if(!raw)return null;
    const remembered=storedV2({getItem:()=>JSON.stringify([JSON.parse(raw)]),setItem:()=>{}})[0];
    if(remembered.actor!==actor||remembered.asset!==asset||remembered.operation!=='prepare_publication')return null;
    const receipt=readReceiptV2(await this.read(this.base(asset)+'/command-receipts/'+remembered.key),remembered);
    return receipt.status==='completed'&&receipt.result&&'report' in receipt.result?receipt.result.report:null;
  }
  async budgetOffer(asset:string,generation:string,query:string,limit=5,key:string=randomId()):Promise<BudgetOfferResult>{
    platformId(generation);platformId(key);text(query,500);if(integer(limit)>20)throw invalid();
    const stamp=this.stamp(),actor=await this.identify();
    const value=readBudgetOffer(await this.read(this.base(asset)+'/budget-offer','POST',{generation_id:generation,query,limit,idempotency_key:key}),{actor,asset,generation,key,query});
    this.check(stamp);this.offer={stamp,asset,generation,key,query,limit,revision:null,value};return value;
  }
  async processBudgetOffer(asset:string,generation:string,revision:number,key:string=randomId()):Promise<BudgetOfferResult>{
    platformId(generation);platformId(key);integer(revision);const stamp=this.stamp(),actor=await this.identify();
    const value=readBudgetOffer(await this.read(this.base(asset)+'/process-budget-offer','POST',{generation_id:generation,expected_revision:revision,idempotency_key:key}),{actor,asset,generation,key,query:null});
    this.check(stamp);this.offer={stamp,asset,generation,key,query:null,limit:0,revision,value};return value;
  }
  async process(offerDigest:string,confirmed:SpendBounds):Promise<ReceiptV2>{
    const offered=this.offer;if(!offered||offered.value.offer_digest!==offerDigest||offered.query!==null||offered.revision===null)throw invalid();this.check(offered.stamp);validateTightening(confirmed,offered.value.offer.bounds);
    return this.dispatch(offered.asset,offered.generation,{operation:'process',expected_revision:offered.revision,budget:{...confirmed,offer_digest:offerDigest}},offered.key);
  }
  async retrieve(offerDigest:string,confirmed:SpendBounds):Promise<ReceiptV2>{
    const offered=this.offer;if(!offered||offered.value.offer_digest!==offerDigest||offered.query===null||offered.revision!==null)throw invalid();this.check(offered.stamp);validateTightening(confirmed,offered.value.offer.bounds);
    const {asset,generation,key,query,limit}=offered;
    return this.dispatch(asset,generation,{operation:'retrieve',query,limit,budget:{...confirmed,offer_digest:offerDigest}},key);
  }
  async submit(asset:string,generation:string,input:PublicationCommand,key:string=randomId()):Promise<ReceiptV2>{
    platformId(asset);platformId(generation);platformId(key);validatePublicationCommand(input);
    return this.dispatch(asset,generation,input,key);
  }
  private async dispatch(asset:string,generation:string,input:PublicationCommand|{operation:'process';expected_revision:number;budget:SpendBounds&{offer_digest:string}}|{operation:'retrieve';query:string;limit:number;budget:SpendBounds&{offer_digest:string}},key:string):Promise<ReceiptV2>{
    const stamp=this.stamp();this.check(stamp);if(this.flight&&this.flightStamp===stamp)throw new DataError('conflict','上一条命令仍在提交，请先核实');
    const flight=Symbol();this.flight=flight;this.flightStamp=stamp;
    try{const actor=await this.identify(),rows=this.entries();this.check(stamp);if(rows.some(row=>row.actor===actor)||this.legacyPending())throw new DataError('conflict','上一条命令待核实，不能再次提交');const pending:PendingV2={actor,key,asset,generation,operation:input.operation,...(input.operation==='verify_process'?{expected_revision:input.expected_revision}:{})};this.save([...rows,pending]);return this.settle(await this.read(this.base(asset)+'/commands','POST',{...input,generation_id:generation,idempotency_key:key}),pending);}
    finally{if(this.flight===flight)this.flight=null;}
  }
}
