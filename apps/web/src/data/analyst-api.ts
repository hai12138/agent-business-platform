import { platformId } from './access';
import { decodeBlueprint } from './business-api';
import { decodePluginRuntime } from './plugin-runtime-contract';
import { DataError } from './contracts';
import { decodeAnalystQuestionSet } from './analyst-question-set';
import type { AnalystExecutionStatus,AnalystArchiveRequest,AnalystBindingRequest,AnalystCancellationRequest,AnalystConfirmation,AnalystConfirmationRequest,AnalystConversation,AnalystGenerationJob,AnalystMessage,AnalystMessageRequest,AnalystOperation,AnalystPendingProposal,AnalystProposal,AnalystRejectionRequest,AnalystRepository,AnalystResolution,AnalystResource,AnalystRevisionRequest,AnalystStart,AnalystTurn,ProviderAnalystJob,ProviderAnalystResult,ProviderAnalystTurn } from './analyst-contract';
import type { BusinessDto,BusinessVersion,Readiness,ResourceKind } from './business-modeling-contract';

export interface AnalystTransport {request(path:string,method?:string,body?:unknown):Promise<unknown>}
// Preview persistence reuses the wire decoders; it does not impersonate an HTTP transport.
export {conversation as decodeAnalystConversation,message as decodeAnalystMessage,turn as decodeAnalystTurn,proposal as decodeAnalystProposal,confirmation as decodeAnalystConfirmation};
function invalid():never{throw new DataError('validation','业务分析响应或请求无效，请保留输入并重新读取');}
function object(value:unknown):Record<string,unknown>{if(!value||typeof value!=='object'||Array.isArray(value))return invalid();return value as Record<string,unknown>;}
function text(value:unknown,max:number):string{if(typeof value!=='string'||!value.trim()||value.length>max)return invalid();return value;}
// Match the Analyst models' Unicode White_Space and code-point bounds without rewriting reads.
function analystText(value:unknown,max:number):string{
 if(typeof value!=='string'||[...value].length>max||!/[^\p{White_Space}]/u.test(value))return invalid();
 return value;
}
function positive(value:unknown):number{if(typeof value!=='number'||!Number.isSafeInteger(value)||value<1)return invalid();return value;}
function choice<T extends string>(value:unknown,allowed:readonly T[]):T{for(const item of allowed)if(value===item)return item;return invalid();}
function array<T>(value:unknown,decode:(item:unknown)=>T,max=Infinity):T[]{if(!Array.isArray(value)||value.length>max)return invalid();return value.map(decode);}
function string(value:unknown):string{if(typeof value!=='string')return invalid();return value;}
function boolean(value:unknown):boolean{if(typeof value!=='boolean')return invalid();return value;}
function hash(value:unknown):string{const result=text(value,64);if(!/^[a-f0-9]{64}$/.test(result))return invalid();return result;}
function timestamp(value:unknown):string{const result=text(value,80);if(!Number.isFinite(Date.parse(result)))return invalid();return result;}
function key(value:unknown):string{const result=text(value,160);if([...result].some(character=>character.charCodeAt(0)<32))return invalid();return result;}
function startRequest(value:unknown):AnalystStart{const row=object(value);return {name:text(row.name,160),goal:text(row.goal,4000),channel:choice(row.channel,['web','h5']),idempotency_key:key(row.idempotency_key)};}
function messageRequest(value:unknown):AnalystMessageRequest{const row=object(value);return {expected_conversation_revision:positive(row.expected_conversation_revision),expected_business_revision:positive(row.expected_business_revision),idempotency_key:key(row.idempotency_key),text:analystText(row.text,8000)};}
function conversation(value:unknown):AnalystConversation{
 const row=object(value);
 return {id:platformId(row.id),owner_id:platformId(row.owner_id),business_id:platformId(row.business_id),request:startRequest(row.request),request_hash:hash(row.request_hash),revision:positive(row.revision),status:choice(row.status,['active','archived']),trace_id:platformId(row.trace_id),created_at:timestamp(row.created_at),updated_at:timestamp(row.updated_at)};
}
function message(value:unknown):AnalystMessage{
 const row=object(value);
 return {id:platformId(row.id),conversation_id:platformId(row.conversation_id),turn_id:platformId(row.turn_id),owner_id:platformId(row.owner_id),role:choice(row.role,['user','assistant']),text:analystText(row.text,16000),created_at:timestamp(row.created_at)};
}
function job(value:unknown):AnalystGenerationJob|null{
 if(value===null)return null;
 const row=object(value),context=object(row.context);
 return {id:platformId(row.id),turn_id:platformId(row.turn_id),context_hash:hash(row.context_hash),context:{pool_kind:choice(context.pool_kind,['platform_ai']),task:choice(context.task,['business_modeling']),model_policy_ref:choice(context.model_policy_ref,['s5-platform-modeling-test@1']),evidence_kind:choice(context.evidence_kind,['test_adapter']),business_id:platformId(context.business_id),business_revision:positive(context.business_revision),authoritative_draft:decodeBlueprint(context.authoritative_draft),message:message(context.message),conversation_history:array(context.conversation_history,message,100)}};
}
function canonicalEqual(encoded:unknown,value:unknown,max:number):string {
 const encodedText=text(encoded,max);
 const sorted=(item:unknown):unknown=>Array.isArray(item)?item.map(sorted):item!==null&&typeof item==='object'?Object.fromEntries(Object.entries(item).sort(([a],[b])=>a<b?-1:a>b?1:0).map(([k,v])=>[k,sorted(v)])):item;
 try{if(JSON.stringify(sorted(JSON.parse(encodedText)))!==JSON.stringify(sorted(value)))return invalid();}catch{return invalid();}
 return encodedText;
}
function providerJob(value:unknown):ProviderAnalystJob {
 const row=object(value),context=object(row.context);
 if('model_policy_ref' in context||'evidence_kind' in context)return invalid();
 return {id:platformId(row.id),turn_id:platformId(row.turn_id),context_hash:hash(row.context_hash),provider_admission_id:platformId(row.provider_admission_id),context_canonical:canonicalEqual(row.context_canonical,row.context,1048576),context:{schema_version:choice(context.schema_version,['provider-analyst-context/1']),pool_kind:choice(context.pool_kind,['platform_ai']),task:choice(context.task,['business_modeling']),business_id:platformId(context.business_id),business_revision:positive(context.business_revision),authoritative_draft:decodeBlueprint(context.authoritative_draft),message:message(context.message),conversation_history:array(context.conversation_history,message,100),...(Object.hasOwn(context,'pending_proposal')?{pending_proposal:pendingProposal(context.pending_proposal,context.business_id,context.business_revision)}:{})}};
}
function pendingProposal(value:unknown,businessId:unknown,revision:unknown):AnalystPendingProposal|null{
 if(value===null)return null;
 const row=object(value),fields=['id','business_id','base_revision','status','interview'];
 if(Object.keys(row).length!==fields.length||fields.some(field=>!Object.hasOwn(row,field)))return invalid();
 const interview=object(row.interview),operations=array(interview.operations,operation,50);
 if(Object.keys(interview).length!==2||!Object.hasOwn(interview,'statement')||!operations.length)return invalid();
 const result:AnalystPendingProposal={id:platformId(row.id),business_id:platformId(row.business_id),base_revision:positive(row.base_revision),status:choice(row.status,['pending']),interview:{statement:text(interview.statement,8000),operations}};
 if(result.business_id!==businessId||result.base_revision!==revision)return invalid();return result;
}
function providerResult(value:unknown):ProviderAnalystResult|null {
 if(value===null)return null;
 const row=object(value),response=object(row.response),receipt=object(row.receipt),kind=choice(response.kind,['questions','interview']);
 let decoded:ProviderAnalystResult['response'];
 if(kind==='questions') {
  const questions=array(response.questions,v=>analystText(v,1000),12);
  if(!questions.length||Object.keys(response).some(key=>!['kind','questions','question_set'].includes(key)))return invalid();
  decoded={kind,questions,...(Object.hasOwn(response,'question_set')?{question_set:decodeAnalystQuestionSet(response.question_set,questions)}:{})};
 }
 else {if(Object.hasOwn(response,'question_set'))return invalid();const interview=object(response.interview),operations=array(interview.operations,operation,50);if(!operations.length)return invalid();decoded={kind,interview:{statement:text(interview.statement,8000),operations}};}
 return {job_id:platformId(row.job_id),turn_id:platformId(row.turn_id),context_hash:hash(row.context_hash),response:decoded,receipt:{claim_id:platformId(receipt.claim_id),evidence_kind:choice(receipt.evidence_kind,['real_provider','synthetic_transport'])},output_canonical:canonicalEqual(row.output_canonical,{output:row.response},327680),...(row.reply===true?{reply:true as const}:{})};
}
function failureCode(value:unknown):string{const code=object(value).code;if(typeof code!=='string'||!/^[a-z][a-z0-9_]{0,79}$/.test(code))return invalid();return code;}
function turn(value:unknown,owner:AnalystConversation):AnalystTurn{
 const row=object(value);
 const common={id:platformId(row.id),conversation_id:platformId(row.conversation_id),owner_id:platformId(row.owner_id),business_id:platformId(row.business_id),request:messageRequest(row.request),input_hash:hash(row.input_hash),message_id:platformId(row.message_id),revision:positive(row.revision),questions:array(row.questions,value=>analystText(value,1000),12),proposal_id:row.proposal_id===null?null:platformId(row.proposal_id),result_hash:row.result_hash===null?null:hash(row.result_hash),trace_id:platformId(row.trace_id),created_at:timestamp(row.created_at),updated_at:timestamp(row.updated_at)};
 let result:AnalystTurn;
 if(row.execution_kind===undefined){result={...common,status:choice(row.status,['accepted','generating','questions','proposal','cancelled','failed']),evidence_kind:choice(row.evidence_kind,['test_adapter']),job:job(row.job)};}
 else {
  const provider:ProviderAnalystTurn={...common,execution_kind:choice(row.execution_kind,['provider_execution']),status:choice(row.status,['generating','questions','proposal','cancelled','failed']),evidence_kind:row.evidence_kind===null?null:choice(row.evidence_kind,['real_provider','synthetic_transport'] as const),job:providerJob(row.job),provider_result:providerResult(row.provider_result),provider_result_canonical:row.provider_result_canonical===null?null:canonicalEqual(row.provider_result_canonical,row.provider_result,2097152),...(row.failure===undefined||row.failure===null?{}:{failure:{code:failureCode(row.failure)}})};
  const receipt=provider.provider_result;
  if(provider.revision<2)return invalid();
  if(provider.status==='questions'||provider.status==='proposal'){
   if(!receipt||provider.provider_result_canonical===null||provider.result_hash===null||receipt.job_id!==provider.job.id||receipt.receipt.claim_id!==provider.job.id||receipt.turn_id!==provider.id||receipt.context_hash!==provider.job.context_hash||receipt.receipt.evidence_kind!==provider.evidence_kind)return invalid();
   if(receipt.response.kind==='questions'?(provider.status!=='questions'||JSON.stringify(receipt.response.questions)!==JSON.stringify(provider.questions)||provider.proposal_id!==null):(provider.status!=='proposal'||provider.proposal_id===null||provider.questions.length>0))return invalid();
  }else if(receipt!==null||provider.provider_result_canonical!==null||provider.evidence_kind!==null||provider.result_hash!==null||provider.proposal_id!==null||provider.questions.length)return invalid();
  result=provider;
 }

 if(result.conversation_id!==owner.id||result.business_id!==owner.business_id||result.owner_id!==owner.owner_id)return invalid();
 if((result.status==='proposal')!==(result.proposal_id!==null))return invalid();
 if(result.job){
  const retained=result.job,context=retained.context,input=context.message,history=context.conversation_history;
  if(retained.turn_id!==result.id||context.business_id!==result.business_id||context.business_revision!==result.request.expected_business_revision||input.id!==result.message_id||input.turn_id!==result.id||input.conversation_id!==owner.id||input.owner_id!==owner.owner_id||input.role!=='user'||input.text!==result.request.text||history.some(item=>item.conversation_id!==owner.id||item.owner_id!==owner.owner_id)||JSON.stringify(history.at(-1))!==JSON.stringify(input))return invalid();
 }
 return result;
}
function path(conversationId:string):string{return '/analyst-conversations/'+platformId(conversationId);}
function operation(value:unknown):AnalystOperation{
 const row=object(value),kind=choice(row.kind,['set_metadata','set_workflow','set_runtime_definition','set_data_schema','set_status_model','set_rules','set_configuration','set_plugin_runtime','set_capabilities','detect_need']);
 const fields=kind==='set_data_schema'?['fields','ui_fields']:kind==='set_status_model'?['statuses','transitions']:kind==='set_rules'||kind==='set_capabilities'?['value']:[];
 if(Object.keys(row).some(key=>!['kind',...(fields.length?fields:['value'])].includes(key)))return invalid();
 if(kind==='set_metadata'){const metadata=object(row.value);if(Object.keys(metadata).some(key=>!['name','purpose'].includes(key)))return invalid();return {kind,value:{name:text(metadata.name,160),purpose:text(metadata.purpose,4000)}};}
 if(kind==='set_plugin_runtime')return {kind,value:decodePluginRuntime(row.value)};
 for(const field of fields)array(row[field],object);
 if(!fields.length)object(row.value);
 // This immutable interview is evidence only: it is never replayed as browser-side Domain logic.
 // The authoritative proposed Blueprint is decoded independently below.
 return {...row,kind} as AnalystOperation;
}
function proposal(value:unknown,owner:AnalystConversation):AnalystProposal{
 const row=object(value),interview=object(row.interview),operations=array(interview.operations,operation,50);
 if(!operations.length)return invalid();
 const result:AnalystProposal={id:platformId(row.id),business_id:platformId(row.business_id),base_revision:positive(row.base_revision),interview:{statement:text(interview.statement,8000),operations},proposed:decodeBlueprint(row.proposed),diff:array(row.diff,value=>{const item=object(value);if(typeof item.before!=='string'||typeof item.after!=='string')return invalid();return {section:text(item.section,160),before:item.before,after:item.after};}),actor_id:platformId(row.actor_id),created_at:timestamp(row.created_at),trace_id:platformId(row.trace_id),status:choice(row.status,['pending','confirmed','rejected']),provider:choice(row.provider,['deterministic'])};
 if(result.business_id!==owner.business_id||result.actor_id!==owner.owner_id)return invalid();return result;
}
function confirmationRequest(value:unknown):AnalystConfirmationRequest{
 const row=object(value);return {proposal_id:platformId(row.proposal_id),expected_conversation_revision:positive(row.expected_conversation_revision),expected_business_revision:positive(row.expected_business_revision),idempotency_key:key(row.idempotency_key)};
}
function confirmation(value:unknown):AnalystConfirmation{
 const row=object(value);return {id:platformId(row.id),conversation_id:platformId(row.conversation_id),turn_id:platformId(row.turn_id),business_id:platformId(row.business_id),proposal_id:platformId(row.proposal_id),actor_id:platformId(row.actor_id),request:confirmationRequest(row.request),request_hash:hash(row.request_hash),business_revision:positive(row.business_revision),trace_id:platformId(row.trace_id),created_at:timestamp(row.created_at)};
}
const resourceKinds:readonly ResourceKind[]=['business_role','data_source','enterprise_capability','model','credential','service_identity','knowledge_asset','plugin','channel','business_permission_policy','data_egress_policy'];
function resource(value:unknown,kind:ResourceKind):AnalystResource{
 const row=object(value);if(row.kind!==kind)return invalid();
 return {id:platformId(row.id),kind,name:string(row.name),version:text(row.version,Number.MAX_SAFE_INTEGER),usable:boolean(row.usable),published:boolean(row.published),coverage:array(row.coverage,string),validity_verified:boolean(row.validity_verified),access_verified:boolean(row.access_verified),evidence_origin:choice(row.evidence_origin,['authoritative','synthetic']),...(row.contract_digest===undefined?{}:{contract_digest:hash(row.contract_digest)})};
}
function readiness(value:unknown):Readiness{
 const row=object(value);if(row.production_ready!==false)return invalid();
 return {facts:array(row.facts,value=>{const fact=object(value);return {key:string(fact.key),state:choice(fact.state,['Confirmed','NeedsConfirmation','MissingDependency','Conflict','NotApplicable','Ready']),detail:string(fact.detail),mandatory:boolean(fact.mandatory),requirement_state:fact.requirement_state===null?null:choice(fact.requirement_state,['detected','needs_confirmation','confirmed','missing_dependency','bound','validated'])};}),design_ready:boolean(row.design_ready),test_ready:boolean(row.test_ready),production_ready:false,evidence_origin:choice(row.evidence_origin,['authoritative','synthetic'])};
}
function business(value:unknown):BusinessDto{
 const row=object(value);return {id:platformId(row.id),draft_id:platformId(row.draft_id),owner_id:platformId(row.owner_id),revision:positive(row.revision),blueprint:decodeBlueprint(row.blueprint),created_at:timestamp(row.created_at),updated_at:timestamp(row.updated_at)};
}
function frozen(value:unknown):BusinessVersion{
 const row=object(value);return {id:platformId(row.id),business_id:platformId(row.business_id),revision:positive(row.revision),blueprint:decodeBlueprint(row.blueprint),dependencies:array(row.dependencies,value=>{const edge=object(value);return {kind:string(edge.kind),resource_id:platformId(edge.resource_id),version:string(edge.version),path:string(edge.path)};}),readiness:readiness(row.readiness),actor_id:platformId(row.actor_id),trace_id:platformId(row.trace_id),frozen_at:timestamp(row.frozen_at),integrity_hash:hash(row.integrity_hash),status:choice(row.status,['Frozen'])};
}
/** Preview resource IDs belong to the existing synthetic catalog, never the HTTP wire decoder. */
export function decodeAnalystPreviewVersion(value:unknown):BusinessVersion{
 const row=object(value),result=frozen({...row,dependencies:[]});if(result.readiness.evidence_origin!=='synthetic')return invalid();
 return {...result,dependencies:array(row.dependencies,value=>{const edge=object(value);return {kind:string(edge.kind),resource_id:text(edge.resource_id,200),version:string(edge.version),path:string(edge.path)};})};
}
function revisionRequest(request:AnalystRevisionRequest):AnalystRevisionRequest{return {expected_conversation_revision:positive(request.expected_conversation_revision),expected_business_revision:positive(request.expected_business_revision)};}

/** Real API only. No model-result upload, automatic retry, preview fallback or implicit confirmation. */
export class AnalystHttpRepository implements AnalystRepository {
 constructor(private readonly transport:AnalystTransport){}
 async start(request:AnalystStart):Promise<AnalystConversation>{
  const body=startRequest({...request,name:string(request.name).trim(),goal:string(request.goal).trim(),idempotency_key:string(request.idempotency_key).trim()}),result=conversation(await this.transport.request('/analyst-conversations','POST',body));
  if(JSON.stringify(result.request)!==JSON.stringify(body))return invalid();return result;
 }
 async list(businessId:string):Promise<AnalystConversation[]>{
  const scope=platformId(businessId),rows=array(await this.transport.request('/analyst-conversations?business_id='+encodeURIComponent(scope)),conversation,50);
  if(rows.some((row,index)=>row.business_id!==scope||rows.findIndex(item=>item.id===row.id)!==index))return invalid();
  return rows;
 }
 async get(id:string):Promise<AnalystConversation>{const result=conversation(await this.transport.request(path(id)));if(result.id!==id)return invalid();return result;}
 async send(owner:AnalystConversation,request:AnalystMessageRequest):Promise<AnalystTurn>{
  const body=messageRequest({...request,text:string(request.text).replace(/^\p{White_Space}+|\p{White_Space}+$/gu,''),idempotency_key:string(request.idempotency_key).trim()}),result=turn(await this.transport.request(path(owner.id)+'/messages','POST',body),owner);
  if(JSON.stringify(result.request)!==JSON.stringify(body))return invalid();return result;
 }
 async turn(owner:AnalystConversation,turnId:string):Promise<AnalystTurn>{const result=turn(await this.transport.request(path(owner.id)+'/turns/'+platformId(turnId)),owner);if(result.id!==turnId)return invalid();return result;}
 async executionStatus(owner:AnalystConversation,observed:AnalystTurn):Promise<AnalystExecutionStatus>{
  if(observed.conversation_id!==owner.id||observed.owner_id!==owner.owner_id||observed.business_id!==owner.business_id)return invalid();
  const row=object(await this.transport.request(path(owner.id)+'/turns/'+platformId(observed.id)+'/execution-status'));
  const fields=['conversation_id','turn_id','turn_revision','execution_state','diagnostic_code','completed_at'];
  const optional=['failure_code','failure_detail','phase'].filter(field=>Object.hasOwn(row,field));
  if(Object.keys(row).length!==fields.length+optional.length||fields.some(field=>!Object.hasOwn(row,field)))return invalid();
  if(optional.includes('failure_code')&&(typeof row.failure_code!=='string'||!/^[a-z][a-z0-9_]{2,79}$/.test(row.failure_code)))return invalid();
  if(optional.includes('failure_detail')&&(!optional.includes('failure_code')||typeof row.failure_detail!=='string'||row.failure_detail.length>300))return invalid();
  if(optional.includes('phase')&&row.phase!=='routing')return invalid();
  const result:AnalystExecutionStatus={conversation_id:platformId(row.conversation_id),turn_id:platformId(row.turn_id),turn_revision:positive(row.turn_revision),execution_state:choice(row.execution_state,['not_started','pending','unknown','blocked','result_pending','completed']),diagnostic_code:row.diagnostic_code===null?null:choice(row.diagnostic_code,['invalid_key','timeout','provider_rejected','unknown'] as const),completed_at:row.completed_at===null?null:timestamp(row.completed_at),...(optional.includes('failure_code')?{failure_code:row.failure_code as string}:{}),...(optional.includes('failure_detail')?{failure_detail:row.failure_detail as string}:{}),...(optional.includes('phase')?{phase:'routing' as const}:{})};
  if(result.conversation_id!==owner.id||result.turn_id!==observed.id||result.turn_revision!==observed.revision)return invalid();
  if(result.completed_at!==null&&!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(result.completed_at))return invalid();
  if(['not_started','pending'].includes(result.execution_state)&&(result.diagnostic_code!==null||result.completed_at!==null))return invalid();
  if(['unknown','blocked','result_pending'].includes(result.execution_state)&&result.completed_at===null)return invalid();
  if(result.diagnostic_code!==null&&result.completed_at===null)return invalid();
  return result;
 }
 async messages(owner:AnalystConversation):Promise<AnalystMessage[]>{
  const result=array(await this.transport.request(path(owner.id)+'/messages'),message);
  if(result.some(row=>row.conversation_id!==owner.id||row.owner_id!==owner.owner_id))return invalid();return result;
 }
 async cancel(owner:AnalystConversation,turnId:string,request:AnalystCancellationRequest):Promise<AnalystTurn>{
  const body={expected_conversation_revision:positive(request.expected_conversation_revision),expected_turn_revision:positive(request.expected_turn_revision)};
  const result=turn(await this.transport.request(path(owner.id)+'/turns/'+platformId(turnId)+'/cancel','POST',body),owner);
  if(result.id!==turnId||result.status!=='cancelled')return invalid();return result;
 }
 async archive(owner:AnalystConversation,request:AnalystArchiveRequest):Promise<AnalystConversation>{
  const body={expected_conversation_revision:positive(request.expected_conversation_revision)};
  const result=conversation(await this.transport.request(path(owner.id)+'/archive','POST',body));
  if(result.id!==owner.id||result.owner_id!==owner.owner_id||result.business_id!==owner.business_id||result.status!=='archived'||JSON.stringify(result.request)!==JSON.stringify(owner.request))return invalid();return result;
 }
 async proposal(owner:AnalystConversation,turnId:string):Promise<AnalystProposal>{return proposal(await this.transport.request(path(owner.id)+'/turns/'+platformId(turnId)+'/proposal'),owner);}
 async confirm(owner:AnalystConversation,turnId:string,request:AnalystConfirmationRequest):Promise<AnalystConfirmation>{
  const body=confirmationRequest(request),result=confirmation(await this.transport.request(path(owner.id)+'/turns/'+platformId(turnId)+'/confirm','POST',body));
  if(result.conversation_id!==owner.id||result.turn_id!==turnId||result.business_id!==owner.business_id||result.actor_id!==owner.owner_id||result.proposal_id!==body.proposal_id||result.business_revision!==body.expected_business_revision+1||JSON.stringify(result.request)!==JSON.stringify(body))return invalid();return result;
 }
 async reject(owner:AnalystConversation,turnId:string,request:AnalystRejectionRequest):Promise<AnalystProposal>{
  const body={proposal_id:platformId(request.proposal_id),expected_conversation_revision:positive(request.expected_conversation_revision),expected_business_revision:positive(request.expected_business_revision)};
  const result=proposal(await this.transport.request(path(owner.id)+'/turns/'+platformId(turnId)+'/reject','POST',body),owner);
  if(result.id!==body.proposal_id||result.status!=='rejected')return invalid();return result;
 }
 async resources(owner:AnalystConversation,kind:ResourceKind,query=''):Promise<AnalystResolution>{
  choice(kind,resourceKinds);if(query.length>160)return invalid();
  const row=object(await this.transport.request(path(owner.id)+'/resources/'+kind+'?query='+encodeURIComponent(query)));
  return {state:choice(row.state,['existing_resource','candidate','binding_proposal','missing_dependency','ambiguous_candidate','confirmed_binding']),candidates:array(row.candidates,value=>resource(value,kind)),resource:row.resource===null?null:resource(row.resource,kind)};
 }
 async readiness(owner:AnalystConversation):Promise<Readiness>{return readiness(await this.transport.request(path(owner.id)+'/readiness'));}
 async bind(owner:AnalystConversation,request:AnalystBindingRequest):Promise<BusinessDto>{
  const body={...revisionRequest(request),requirement_id:platformId(request.requirement_id),resource_id:platformId(request.resource_id),resource_version:text(request.resource_version,200)};
  const result=business(await this.transport.request(path(owner.id)+'/bindings','POST',body));
  if(result.id!==owner.business_id||result.owner_id!==owner.owner_id||result.revision!==body.expected_business_revision+1||!result.blueprint.bindings.some(binding=>binding.requirement_id===body.requirement_id&&binding.reference.resource_id===body.resource_id&&binding.reference.version===body.resource_version&&binding.confirmed_by===owner.owner_id))return invalid();return result;
 }
 async freeze(owner:AnalystConversation,request:AnalystRevisionRequest):Promise<BusinessVersion>{
  const body=revisionRequest(request),result=frozen(await this.transport.request(path(owner.id)+'/versions','POST',body));
  if(result.business_id!==owner.business_id||result.actor_id!==owner.owner_id||result.revision!==body.expected_business_revision||!result.readiness.test_ready)return invalid();return result;
 }
}
