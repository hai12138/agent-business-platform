import { platformId } from './access';
import { decodeAnalystConfirmation,decodeAnalystConversation,decodeAnalystMessage,decodeAnalystPreviewVersion,decodeAnalystProposal,decodeAnalystTurn } from './analyst-api';
import type { AnalystExecutionStatus,AnalystArchiveRequest,AnalystBindingRequest,AnalystCancellationRequest,AnalystConfirmation,AnalystConfirmationRequest,AnalystConversation,AnalystGenerationContext,AnalystGenerationJob,AnalystMessage,AnalystMessageRequest,AnalystProposal,AnalystRejectionRequest,AnalystRepository,AnalystResolution,AnalystResource,AnalystRevisionRequest,AnalystStart,AnalystTurn,LegacyAnalystTurn } from './analyst-contract';
import { adaptBusiness,decodeBlueprint } from './business-api';
import type { BusinessBlueprint,BusinessDto,BusinessVersion,Dependency,Readiness,ResourceKind,ResourceReference,Workflow } from './business-modeling-contract';
import { DataError,type Module,type RecordInput,type RecordModel,type Repository } from './contracts';
import { analystPreviewGenerator } from './analyst-preview';

function previewTurn(value:unknown,owner:AnalystConversation):LegacyAnalystTurn {
 const result=decodeAnalystTurn(value,owner);
 if(result.execution_kind!==undefined)throw new DataError('validation','分析预览不能读取 Provider 执行证据');
 return result;
}

type Kind='conversation'|'turn'|'message'|'proposal'|'confirmation'|'version';
type PreviewReply={kind:'questions';questions:string[]}|{kind:'proposal';interview:AnalystProposal['interview']};
export interface AnalystPreviewGenerator {generate(job:AnalystGenerationJob):Promise<PreviewReply>}
function input(kind:Kind,value:AnalystConversation|AnalystTurn|AnalystMessage|AnalystProposal|AnalystConfirmation|BusinessVersion):RecordInput{return {name:'Analyst '+kind,description:'Synthetic Analyst preview fact',status:'Draft',fields:{analyst_kind:kind,analyst_payload:JSON.stringify(value),synthetic:true},links:[]};}
function payload(record:RecordModel,kind:Kind):unknown{if(record.fields.analyst_kind!==kind)throw new DataError('not_found','分析记录不存在');try{return JSON.parse(String(record.fields.analyst_payload));}catch{throw new DataError('validation','分析预览记录无效，请保留输入并重新读取');}}
async function digest(value:unknown):Promise<string>{const bytes=new TextEncoder().encode(JSON.stringify(value));return [...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(value=>value.toString(16).padStart(2,'0')).join('');}
/** UUIDv8 request identity; the full request hash remains the independent replay check. */
async function requestId(kind:'conversation'|'turn',...scope:string[]):Promise<string>{
 const hash=await digest(['abp.preview.analyst.request.v1',kind,...scope]),variant=((parseInt(hash[16],16)&3)|8).toString(16);
 return `${hash.slice(0,8)}-${hash.slice(8,12)}-8${hash.slice(13,16)}-${variant}${hash.slice(17,20)}-${hash.slice(20,32)}`;
}
function text(value:string,max:number):string{const trimmed=value.trim();if(!trimmed||trimmed.length>max)throw new DataError('validation','请填写有效的分析输入');return trimmed;}
function key(value:string):string{const result=text(value,160);if([...result].some(character=>character.charCodeAt(0)<32))throw new DataError('validation','分析请求标识无效');return result;}
function conflict():never{throw new DataError('conflict','分析记录或业务修订已变化，请重新读取后确认');}
function dependencies(blueprint:BusinessBlueprint):Dependency[]{
 const result:Dependency[]=[],add=(kind:ResourceKind,reference:ResourceReference,path:string)=>result.push({kind,resource_id:reference.resource_id,version:reference.version,path});
 for(const binding of blueprint.bindings){const need=blueprint.requirements.find(need=>need.id===binding.requirement_id);if(!need)throw new DataError('validation','绑定缺少需求事实');add(need.kind,binding.reference,'requirements/'+need.id);}
 if(blueprint.workflow){result.push({kind:'workflow',resource_id:blueprint.workflow.id,version:String(blueprint.workflow.revision),path:'workflow'});for(const node of blueprint.workflow.nodes)if(node.permission_policy)add('business_permission_policy',node.permission_policy,'workflow/'+node.id+'/permission');}
 for(const field of blueprint.fields){if(field.source.source)add('data_source',field.source.source,'fields/'+field.id+'/source');if(field.egress_policy)add('data_egress_policy',field.egress_policy,'fields/'+field.id+'/egress');}
 for(const reference of blueprint.permission_policies)add('business_permission_policy',reference,'permission_policies');
 for(const plugin of blueprint.configuration.plugins){add('plugin',plugin.plugin,'configuration/plugins');if(plugin.credential)add('credential',plugin.credential,'configuration/credentials');}
 for(const sla of blueprint.configuration.sla)if(sla.calendar)add('plugin',sla.calendar,'configuration/sla/'+sla.node_id);
 for(const notification of blueprint.configuration.notifications)add('channel',notification.channel,'configuration/notifications');
 for(const capability of blueprint.capabilities){if(capability.authorization_requirement)for(const role of capability.authorization_requirement.any_of_roles)add('business_role',role,'capabilities/'+capability.id+'/roles/'+role.resource_id);else add('business_permission_policy',capability.authorization,'capabilities/'+capability.id+'/permission');}
 return result;
}
function resourceKind(value:string):ResourceKind{const known:readonly ResourceKind[]=['business_role','data_source','enterprise_capability','model','credential','service_identity','knowledge_asset','plugin','channel','business_permission_policy','data_egress_policy'];for(const kind of known)if(kind===value)return kind;throw new DataError('validation','资源类型无效');}
function canonical(value:unknown):unknown{if(Array.isArray(value))return value.map(canonical);if(value&&typeof value==='object')return Object.fromEntries(Object.entries(value).sort(([a],[b])=>a<b?-1:a>b?1:0).map(([key,value])=>[key,canonical(value)]));return value;}
function checkedDraft(record:RecordModel,owner:string):BusinessBlueprint{
 try{
  if(record.module!=='businesses'||record.source!=='mock'||record.status!=='Draft'||record.fields.owner!==owner)conflict();
  const blueprint=decodeBlueprint(JSON.parse(String(record.fields.s2_blueprint))),projection=adaptBusiness({id:record.id,draft_id:record.fields.draft_id,owner_id:owner,revision:record.revision,blueprint,created_at:record.fields.analyst_created_at,updated_at:record.updatedAt});
  if(record.name!==projection.name||record.description!==projection.description||record.fields.bpmn_xml!==projection.fields.bpmn_xml||JSON.stringify(canonical(JSON.parse(String(record.fields.blueprint))))!==JSON.stringify(canonical(JSON.parse(String(projection.fields.blueprint)))))conflict();
  return blueprint;
 }catch{throw new DataError('conflict','设计器草稿与结构化定义已变化，请保留输入；当前分析不能覆盖手工改动');}
}
function connected(workflow:Workflow|null):boolean{
 if(!workflow||/<!DOCTYPE|<!ENTITY/i.test(workflow.bpmn_xml))return false;
 const xml=workflow.bpmn_xml,attribute=(tag:string,name:string)=>tag.match(new RegExp('\\b'+name+'=["\x27]([^"\x27]+)["\x27]'))?.[1];
 const types:Record<string,string>={startEvent:'start',endEvent:'end',userTask:'human_task',manualTask:'human_task',serviceTask:'capability',sendTask:'capability',receiveTask:'capability',exclusiveGateway:'gateway',parallelGateway:'gateway',inclusiveGateway:'gateway',intermediateCatchEvent:'timer'};
 if([...xml.matchAll(/<(?:[\w.-]+:)?process\b/g)].length!==1)return false;
 const nodes=[...xml.matchAll(/<(?:[\w.-]+:)?(startEvent|endEvent|userTask|manualTask|serviceTask|sendTask|receiveTask|exclusiveGateway|parallelGateway|inclusiveGateway|intermediateCatchEvent)\b[^>]*>/g)].map(match=>({id:attribute(match[0],'id'),kind:types[match[1]]}));
 if(nodes.length!==workflow.nodes.length||nodes.some(node=>!node.id||!workflow.nodes.some(item=>item.id===node.id&&item.kind===node.kind)))return false;
 const edges=[...xml.matchAll(/<(?:[\w.-]+:)?sequenceFlow\b[^>]*>/g)].map(match=>[attribute(match[0],'sourceRef'),attribute(match[0],'targetRef')]);
 if(edges.some(edge=>edge.some(id=>!nodes.some(node=>node.id===id))))return false;
 const reach=(kind:string,reverse:boolean)=>{const seen=new Set(nodes.filter(node=>node.kind===kind).map(node=>node.id));if(!seen.size)return seen;let added=true;while(added){added=false;for(const edge of edges){const [from,to]=reverse?[edge[1],edge[0]]:edge;if(seen.has(from)&&!seen.has(to)){seen.add(to);added=true;}}}return seen;};
 const starts=reach('start',false),ends=reach('end',true);return nodes.every(node=>starts.has(node.id)&&ends.has(node.id));
}

/** Synthetic preview only. Facts share the existing atomic Business repository, never an API fallback. */
export class AnalystMockRepository implements AnalystRepository {
 private readonly owner:string;
 constructor(private readonly records:Repository,ownerId:string,private readonly generator:AnalystPreviewGenerator=analystPreviewGenerator){this.owner=platformId(ownerId);}
 private async owned(id:string){const row=await this.records.get('messages',platformId(id)),conversation=decodeAnalystConversation(payload(row,'conversation'));if(conversation.owner_id!==this.owner)throw new DataError('permission','当前用户不能访问此分析会话');return {row,conversation};}
 private async current(reference:AnalystConversation,expected?:number){const retained=await this.owned(reference.id);if(reference.owner_id!==retained.conversation.owner_id||reference.business_id!==retained.conversation.business_id)throw new DataError('permission','当前用户不能访问此分析会话');if(expected!==undefined&&(retained.conversation.status!=='active'||retained.conversation.revision!==expected))conflict();return retained;}
 async start(request:AnalystStart):Promise<AnalystConversation>{
  const normalized:AnalystStart={name:text(request.name,160),goal:text(request.goal,4000),channel:request.channel,idempotency_key:key(request.idempotency_key)};
  if(!['web','h5'].includes(normalized.channel))throw new DataError('validation','分析渠道无效');
  const hash=await digest(normalized),existing=(await this.records.list('messages')).filter(row=>row.fields.analyst_kind==='conversation').map(row=>decodeAnalystConversation(payload(row,'conversation'))).find(row=>row.owner_id===this.owner&&row.request.idempotency_key===normalized.idempotency_key);
  if(existing){if(existing.request_hash!==hash)conflict();return existing;}
  const now=new Date().toISOString(),businessId=crypto.randomUUID();
  const blueprint:BusinessBlueprint={schema_version:'4',metadata:{name:normalized.name,purpose:normalized.goal},workflow:null,fields:[],ui_fields:[],rules:[],statuses:[],transitions:[],requirements:[],bindings:[],configuration:{plugins:[],triggers:[],sla:[],notifications:[],metrics:[],views:[]},permission_policies:[],capabilities:[],runtime_definition:{human_tasks:[],status_mappings:[]}};
  const business:BusinessDto={id:businessId,draft_id:crypto.randomUUID(),owner_id:this.owner,revision:1,blueprint,created_at:now,updated_at:now};
  const draft=adaptBusiness(business);
  const conversation:AnalystConversation={id:await requestId('conversation',this.owner,normalized.idempotency_key),owner_id:this.owner,business_id:businessId,request:normalized,request_hash:hash,revision:1,status:'active',trace_id:crypto.randomUUID(),created_at:now,updated_at:now};
  try{await this.records.commit({updates:[],creates:[{module:'businesses',id:businessId,input:{name:draft.name,description:draft.description,status:'Draft',fields:{...draft.fields,synthetic:true,analyst_created_at:now},links:draft.links}},{module:'messages',id:conversation.id,input:input('conversation',conversation)}]});}
  catch(error){
   if(!(error instanceof DataError)||error.code!=='conflict')throw error;
   const saved=(await this.records.list('messages')).find(record=>record.id===conversation.id&&record.fields.analyst_kind==='conversation');if(!saved)throw error;
   const retained=decodeAnalystConversation(payload(saved,'conversation'));
   if(retained.owner_id!==this.owner||retained.request.idempotency_key!==normalized.idempotency_key||retained.request_hash!==hash)conflict();return retained;
  }
  return structuredClone(conversation);
 }
 async list(businessId:string):Promise<AnalystConversation[]>{
  const scope=platformId(businessId);checkedDraft(await this.records.get('businesses',scope),this.owner);
  return (await this.records.list('messages')).filter(row=>row.fields.analyst_kind==='conversation').map(row=>decodeAnalystConversation(payload(row,'conversation')))
   .filter(row=>row.business_id===scope&&row.owner_id===this.owner).sort((a,b)=>b.created_at.localeCompare(a.created_at)||b.id.localeCompare(a.id)).slice(0,50);
 }
 async get(id:string):Promise<AnalystConversation>{return (await this.owned(id)).conversation;}
 async send(reference:AnalystConversation,request:AnalystMessageRequest):Promise<AnalystTurn>{
  const {row,conversation}=await this.current(reference,request.expected_conversation_revision);
  const normalized:AnalystMessageRequest={expected_conversation_revision:request.expected_conversation_revision,expected_business_revision:request.expected_business_revision,idempotency_key:key(request.idempotency_key),text:text(request.text,8000)},hash=await digest(normalized);
  const existing=(await this.records.list('messages')).filter(row=>row.fields.analyst_kind==='turn').map(row=>payload(row,'turn')).map(value=>{if(!value||typeof value!=='object'||!('conversation_id' in value)||value.conversation_id!==conversation.id)return null;return previewTurn(value,conversation);}).find(turn=>turn?.request.idempotency_key===normalized.idempotency_key);
  if(existing){if(existing.input_hash!==hash)conflict();return existing;}
  const business=await this.records.get('businesses',conversation.business_id);if(business.revision!==normalized.expected_business_revision)conflict();checkedDraft(business,this.owner);
  const now=new Date().toISOString();
  const turn:AnalystTurn={id:await requestId('turn',this.owner,conversation.id,normalized.idempotency_key),conversation_id:conversation.id,owner_id:this.owner,business_id:business.id,request:normalized,input_hash:hash,message_id:crypto.randomUUID(),revision:1,status:'accepted',evidence_kind:'test_adapter',job:null,questions:[],proposal_id:null,result_hash:null,trace_id:crypto.randomUUID(),created_at:now,updated_at:now};
  const message:AnalystMessage={id:turn.message_id,conversation_id:conversation.id,turn_id:turn.id,owner_id:this.owner,role:'user',text:normalized.text,created_at:now};
  try{await this.records.commit({updates:[],checks:[row,business],creates:[{module:'messages',id:turn.id,input:input('turn',turn)},{module:'messages',id:message.id,input:input('message',message)}]});}
  catch(error){
   if(!(error instanceof DataError)||error.code!=='conflict')throw error;
   await this.current(reference,request.expected_conversation_revision);
   const saved=(await this.records.list('messages')).find(record=>record.id===turn.id&&record.fields.analyst_kind==='turn');if(!saved)throw error;
   const retained=previewTurn(payload(saved,'turn'),conversation);
   if(retained.request.idempotency_key!==normalized.idempotency_key||retained.input_hash!==hash)conflict();return retained;
  }
  return structuredClone(turn);
 }
 async executionStatus(reference:AnalystConversation,observed:AnalystTurn):Promise<AnalystExecutionStatus>{
  const retained=await this.turn(reference,observed.id);if(retained.revision!==observed.revision)conflict();
  return {conversation_id:reference.id,turn_id:retained.id,turn_revision:retained.revision,execution_state:retained.status==='accepted'?'not_started':retained.status==='generating'?'pending':'completed',diagnostic_code:null,completed_at:null};
 }
 async turn(reference:AnalystConversation,turnId:string):Promise<AnalystTurn>{const {conversation}=await this.current(reference);return previewTurn(payload(await this.records.get('messages',platformId(turnId)),'turn'),conversation);}
 async messages(reference:AnalystConversation):Promise<AnalystMessage[]>{const {conversation}=await this.current(reference);return (await this.records.list('messages')).filter(row=>row.fields.analyst_kind==='message').map(row=>decodeAnalystMessage(payload(row,'message'))).filter(row=>row.conversation_id===conversation.id&&row.owner_id===this.owner);}
 /** Local preview worker seam, not part of the HTTP repository or a model-result upload. */
 async runPending(reference:AnalystConversation,turnId:string):Promise<AnalystTurn>{
  const {row,conversation}=await this.current(reference,reference.revision),turnRow=await this.records.get('messages',turnId),turn=previewTurn(payload(turnRow,'turn'),conversation);
  const business=await this.records.get('businesses',conversation.business_id);
  if(turn.status!=='accepted'||business.revision!==turn.request.expected_business_revision)conflict();
  const history=await this.messages(conversation),index=history.findIndex(message=>message.id===turn.message_id);if(index<0)conflict();
  const context:AnalystGenerationContext={pool_kind:'platform_ai',task:'business_modeling',model_policy_ref:'s5-platform-modeling-test@1',evidence_kind:'test_adapter',business_id:business.id,business_revision:business.revision,authoritative_draft:checkedDraft(business,this.owner),message:history[index],conversation_history:history.slice(Math.max(0,index-99),index+1)};
  const job:AnalystGenerationJob={id:crypto.randomUUID(),turn_id:turn.id,context,context_hash:await digest(context)};
  const claimed:AnalystTurn={...turn,status:'generating',job,revision:turn.revision+1,updated_at:new Date().toISOString()};
  await this.records.commit({updates:[{...turnRow,...input('turn',claimed)}],creates:[],checks:[row,business]});
  let reply:PreviewReply;
  try{reply=await this.generator.generate(structuredClone(job));}
  catch{
   try{
    const failureRow=await this.records.get('messages',turnId),retained=previewTurn(payload(failureRow,'turn'),conversation);
    if(retained.status==='generating'&&retained.job?.id===job.id){const failed:AnalystTurn={...retained,status:'failed',revision:retained.revision+1,trace_id:crypto.randomUUID(),updated_at:new Date().toISOString()};await this.records.update({...failureRow,...input('turn',failed)});}
   }catch{/* A failed failure-write retains the original claim; neither diagnostic is public. */}
   throw new DataError('network','analyst_generation_failed');
  }
  const latest=await this.current(reference,reference.revision),latestTurnRow=await this.records.get('messages',turnId),latestTurn=previewTurn(payload(latestTurnRow,'turn'),latest.conversation),latestBusiness=await this.records.get('businesses',business.id);
  if(latestTurn.status!=='generating'||latestTurn.job?.id!==job.id||latestBusiness.revision!==business.revision)conflict();checkedDraft(latestBusiness,this.owner);
  const now=new Date().toISOString();let questions:string[]=[],proposal:AnalystProposal|null=null;
  if(reply.kind==='questions'){
   if(!reply.questions.length||reply.questions.length>12)throw new DataError('validation','分析预览结果无效');questions=reply.questions.map(question=>text(question,1000));
  }else{
   const proposed=structuredClone(context.authoritative_draft),interview=structuredClone(reply.interview);text(interview.statement,8000);
   if(!interview.operations.length||interview.operations.length>50)throw new DataError('validation','分析预览提案无效');
   for(const operation of interview.operations){
    if(operation.kind==='set_metadata')proposed.metadata={name:text(operation.value.name,160),purpose:text(operation.value.purpose,4000)};
    else if(operation.kind==='set_workflow'){
     proposed.workflow=operation.value;
     const retained=proposed.requirements;proposed.requirements=retained.filter(need=>need.origin==='business_interview');
     for(const node of operation.value.nodes){
      const needs=[...node.knowledge_needs.map(description=>({kind:'knowledge_asset' as const,description})),...(node.role_need?[{kind:'business_role' as const,description:node.role_need}]:[]),...(node.capability_need?[{kind:'enterprise_capability' as const,description:node.capability_need}]:[])];
      for(const need of needs)proposed.requirements.push(retained.find(item=>item.source_node_id===node.id&&item.kind===need.kind&&item.description===need.description)??{id:crypto.randomUUID(),...need,source_node_id:node.id,origin:'blueprint_analysis',mandatory:true,confirmed:false});
     }
     proposed.bindings=proposed.bindings.filter(binding=>proposed.requirements.some(need=>need.id===binding.requirement_id));
    }else if(operation.kind==='set_data_schema'){proposed.fields=operation.fields;proposed.ui_fields=operation.ui_fields;}
    else if(operation.kind==='set_status_model'){proposed.statuses=operation.statuses;proposed.transitions=operation.transitions;}
    else throw new DataError('validation','分析预览操作无效');
   }
   const before=JSON.parse(JSON.stringify(context.authoritative_draft)) as Record<string,unknown>;
   const diff=Object.entries(proposed).filter(([section,value])=>JSON.stringify(before[section])!==JSON.stringify(value)).map(([section,value])=>({section,before:JSON.stringify(before[section]),after:JSON.stringify(value)}));
   proposal={id:crypto.randomUUID(),business_id:business.id,base_revision:business.revision,interview,proposed:decodeBlueprint(proposed),diff,actor_id:this.owner,created_at:now,trace_id:crypto.randomUUID(),status:'pending',provider:'deterministic'};
  }
  const completed:AnalystTurn={...latestTurn,status:proposal?'proposal':'questions',questions,proposal_id:proposal?.id??null,result_hash:await digest({job_id:job.id,turn_id:turn.id,context_hash:job.context_hash,response:reply}),revision:latestTurn.revision+1,updated_at:now};
  const message:AnalystMessage={id:crypto.randomUUID(),conversation_id:conversation.id,turn_id:turn.id,owner_id:this.owner,role:'assistant',text:proposal?.interview.statement??questions.join('\n'),created_at:now};
  await this.records.commit({updates:[{...latestTurnRow,...input('turn',completed)}],creates:[{module:'messages',id:message.id,input:input('message',message)},...(proposal?[{module:'proposals' as const,id:proposal.id,input:{...input('proposal',proposal),status:'Needs Confirmation',fields:{...input('proposal',proposal).fields,target:business.id,base_revision:business.revision}}}]:[])],checks:[latest.row,latestBusiness]});
  return structuredClone(completed);
 }
 async cancel(reference:AnalystConversation,turnId:string,request:AnalystCancellationRequest):Promise<AnalystTurn>{
  const {row,conversation}=await this.current(reference,request.expected_conversation_revision),turnRow=await this.records.get('messages',turnId),turn=previewTurn(payload(turnRow,'turn'),conversation);
  if(turn.revision!==request.expected_turn_revision)conflict();if(turn.status==='cancelled')return turn;
  if(turn.status!=='accepted'&&turn.status!=='generating')conflict();
  const cancelled:AnalystTurn={...turn,status:'cancelled',revision:turn.revision+1,trace_id:crypto.randomUUID(),updated_at:new Date().toISOString()};
  await this.records.commit({updates:[{...turnRow,...input('turn',cancelled)}],creates:[],checks:[row]});return structuredClone(cancelled);
 }
 async archive(reference:AnalystConversation,request:AnalystArchiveRequest):Promise<AnalystConversation>{
  const {row,conversation}=await this.current(reference);if(conversation.revision!==request.expected_conversation_revision)conflict();if(conversation.status==='archived')return conversation;
  const archived:AnalystConversation={...conversation,status:'archived',revision:conversation.revision+1,trace_id:crypto.randomUUID(),updated_at:new Date().toISOString()};
  await this.records.update({...row,...input('conversation',archived),status:'Archived'});return structuredClone(archived);
 }
 async proposal(reference:AnalystConversation,turnId:string):Promise<AnalystProposal>{const turn=await this.turn(reference,turnId);if(!turn.proposal_id)throw new DataError('not_found','此轮分析尚无提案');return decodeAnalystProposal(payload(await this.records.get('proposals',turn.proposal_id),'proposal'),reference);}
 async confirm(reference:AnalystConversation,turnId:string,request:AnalystConfirmationRequest):Promise<AnalystConfirmation>{
  const {row,conversation}=await this.current(reference,request.expected_conversation_revision),normalized={...request,idempotency_key:key(request.idempotency_key)},hash=await digest({turn_id:turnId,request:normalized});
  const existing=(await this.records.list('messages')).filter(row=>row.fields.analyst_kind==='confirmation').map(row=>decodeAnalystConfirmation(payload(row,'confirmation'))).find(item=>item.conversation_id===conversation.id&&item.request.idempotency_key===normalized.idempotency_key);
  if(existing){if(existing.request_hash!==hash)conflict();return existing;}
  const proposal=await this.proposal(conversation,turnId),proposalRow=await this.records.get('proposals',proposal.id),business=await this.records.get('businesses',conversation.business_id);
  if(proposal.id!==request.proposal_id||proposal.status!=='pending'||proposal.base_revision!==business.revision||business.revision!==request.expected_business_revision)conflict();checkedDraft(business,this.owner);
  const confirmedBlueprint={...proposal.proposed,requirements:proposal.proposed.requirements.map(need=>({...need,confirmed:true}))};
  const now=new Date().toISOString(),dto:BusinessDto={id:business.id,draft_id:String(business.fields.draft_id),owner_id:this.owner,revision:business.revision+1,blueprint:confirmedBlueprint,created_at:String(business.fields.analyst_created_at),updated_at:now},projected=adaptBusiness(dto);
  const confirmation:AnalystConfirmation={id:crypto.randomUUID(),conversation_id:conversation.id,turn_id:turnId,business_id:business.id,proposal_id:proposal.id,actor_id:this.owner,request:normalized,request_hash:hash,business_revision:dto.revision,trace_id:crypto.randomUUID(),created_at:now};
  await this.records.commit({updates:[{...business,...projected,source:'mock',revision:business.revision,fields:{...business.fields,...projected.fields}},{...proposalRow,...input('proposal',{...proposal,status:'confirmed'}),status:'Confirmed'}],creates:[{module:'messages',id:confirmation.id,input:input('confirmation',confirmation)}],checks:[row]});
  return structuredClone(confirmation);
 }
 async reject(reference:AnalystConversation,turnId:string,request:AnalystRejectionRequest):Promise<AnalystProposal>{
  const {row,conversation}=await this.current(reference,request.expected_conversation_revision),proposal=await this.proposal(conversation,turnId),proposalRow=await this.records.get('proposals',proposal.id),business=await this.records.get('businesses',conversation.business_id);
  if(proposal.id!==request.proposal_id||proposal.status!=='pending'||business.revision!==request.expected_business_revision)conflict();
  const rejected:AnalystProposal={...proposal,status:'rejected'};
  await this.records.commit({updates:[{...proposalRow,...input('proposal',rejected),status:'Rejected'}],creates:[],checks:[row,business]});return structuredClone(rejected);
 }
 private async catalog(kind:ResourceKind):Promise<{row:RecordModel;resource:AnalystResource}[]>{
  const modules:Partial<Record<ResourceKind,Module>>={business_role:'business-roles',data_source:'data-sources',enterprise_capability:'capabilities',model:'models',knowledge_asset:'knowledge',plugin:'plugins',channel:'channels',business_permission_policy:'policies',data_egress_policy:'policies'},module=modules[kind];if(!module)return [];
  return (await this.records.list(module)).filter(row=>kind!=='enterprise_capability'||row.fields.scope==='enterprise').filter(row=>!['business_permission_policy','data_egress_policy'].includes(kind)||row.fields.scope===kind).map(row=>({row,resource:{id:row.id,kind,name:row.name,version:String(row.fields.version??row.revision),usable:['enabled','Published'].includes(row.status),published:row.status==='Published',coverage:typeof row.fields.coverage==='string'?row.fields.coverage.split('\n').filter(Boolean):[],validity_verified:row.fields.validity_verified===true,access_verified:row.fields.access_verified===true,evidence_origin:'synthetic'}}));
 }
 async resources(reference:AnalystConversation,kind:ResourceKind,query=''):Promise<AnalystResolution>{
  await this.current(reference);if(query.length>160)throw new DataError('validation','资源查询过长');const candidates=(await this.catalog(kind)).map(item=>item.resource).filter(resource=>resource.usable&&resource.name.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()));
  return {state:candidates.length===0?'missing_dependency':candidates.length===1?'candidate':'ambiguous_candidate',candidates,resource:null};
 }
 async readiness(reference:AnalystConversation):Promise<Readiness>{
  const {conversation}=await this.current(reference),business=await this.records.get('businesses',conversation.business_id),blueprint=checkedDraft(business,this.owner),facts:Readiness['facts']=[];
  const fact=(key:string,ready:boolean,detail:string)=>facts.push({key,state:ready?'Confirmed':'NeedsConfirmation',detail,mandatory:true,requirement_state:null});
  fact('workflow',connected(blueprint.workflow),'Connected, typed BPMN definition');fact('data_schema',blueprint.fields.length>0,'Stable dynamic fields');fact('status_model',blueprint.statuses.length>0,'Independent Business Status');
  for(const node of blueprint.workflow?.nodes??[]){const needs=blueprint.requirements.filter(need=>need.source_node_id===node.id);if(node.kind==='human_task')fact('node/'+node.id+'/role',needs.some(need=>need.kind==='business_role'&&need.confirmed),'Existing Business Role requirement');if(node.kind==='capability'||node.execution_mode==='external'||node.execution_mode==='hybrid')fact('node/'+node.id+'/capability',needs.some(need=>need.kind==='enterprise_capability'&&need.confirmed),'Confirmed Enterprise Capability requirement');for(const description of node.knowledge_needs)fact('node/'+node.id+'/knowledge/'+description,needs.some(need=>need.kind==='knowledge_asset'&&need.description===description&&need.confirmed),'Confirmed knowledge requirement');}
  for(const field of blueprint.fields)if(['Sensitive','Restricted'].includes(field.classification))fact('field/'+field.id+'/egress',field.egress_policy!==null,'Explicit egress reference');
  for(const need of blueprint.requirements)if(!need.confirmed)facts.push({key:'requirement/'+need.id,state:'NeedsConfirmation',detail:need.description,mandatory:need.mandatory,requirement_state:'needs_confirmation'});
  const design=facts.filter(fact=>fact.mandatory).every(fact=>fact.state==='Confirmed');
  for(const need of blueprint.requirements.filter(need=>need.confirmed)){
   const binding=blueprint.bindings.find(item=>item.requirement_id===need.id),existing=(await this.catalog(need.kind)).find(item=>item.resource.id===binding?.reference.resource_id&&item.resource.usable)?.resource,resolved=existing?.version===binding?.reference.version?existing:undefined;
   const verified=resolved&&(!['knowledge_asset','enterprise_capability'].includes(need.kind)||resolved.published&&resolved.validity_verified&&resolved.access_verified)&&(need.kind!=='knowledge_asset'||resolved.coverage.includes(need.description));
   facts.push({key:'requirement/'+need.id,state:verified?'Ready':existing&&existing.version!==binding?.reference.version?'Conflict':!resolved?'MissingDependency':'NeedsConfirmation',detail:need.description,mandatory:need.mandatory,requirement_state:verified?'validated':!resolved?'missing_dependency':'bound'});
  }
  if(!blueprint.requirements.length)facts.push({key:'requirements',state:'NotApplicable',detail:'No modeled resource requirement',mandatory:false,requirement_state:null});
  // These references require current exact resources, never a permission inferred from visibility.
  for(const ref of dependencies(blueprint).filter(ref=>ref.kind!=='workflow'&&!ref.path.startsWith('requirements/'))){const resource=(await this.catalog(resourceKind(ref.kind))).find(item=>item.resource.id===ref.resource_id&&item.resource.version===ref.version&&item.resource.usable);facts.push({key:ref.path,state:resource?'Ready':'MissingDependency',detail:'Exact resource reference',mandatory:true,requirement_state:null});}
  if(blueprint.schema_version!=='1'&&(blueprint.runtime_definition.capability_nodes??[]).length)facts.push({key:'runtime_capability_evidence',state:'MissingDependency',detail:'A synthetic preview does not establish current real Service Identity evidence',mandatory:true,requirement_state:null});
  facts.push({key:'production_evidence',state:'NeedsConfirmation',detail:'Synthetic preview is not production approval',mandatory:false,requirement_state:null});
  return {facts,design_ready:design,test_ready:design&&facts.filter(fact=>fact.mandatory).every(fact=>['Confirmed','Ready','NotApplicable'].includes(fact.state)),production_ready:false,evidence_origin:'synthetic'};
 }
 async bind(reference:AnalystConversation,request:AnalystBindingRequest):Promise<BusinessDto>{
  const {row,conversation}=await this.current(reference,request.expected_conversation_revision),business=await this.records.get('businesses',conversation.business_id),blueprint=checkedDraft(business,this.owner),need=blueprint.requirements.find(need=>need.id===request.requirement_id);
  if(business.revision!==request.expected_business_revision)conflict();if(!need?.confirmed)throw new DataError('validation','需求尚未由 Human 确认');
  const selected=(await this.catalog(need.kind)).find(item=>item.resource.id===request.resource_id&&item.resource.version===request.resource_version&&item.resource.usable);if(!selected)throw new DataError('conflict','资源版本不存在或已不可用');
  const now=new Date().toISOString();blueprint.bindings=[...blueprint.bindings.filter(binding=>binding.requirement_id!==need.id),{requirement_id:need.id,reference:{resource_id:selected.resource.id,version:selected.resource.version},confirmed_by:this.owner,confirmed_at:now}];
  const dto:BusinessDto={id:business.id,draft_id:String(business.fields.draft_id),owner_id:this.owner,revision:business.revision+1,blueprint,created_at:String(business.fields.analyst_created_at),updated_at:now},projected=adaptBusiness(dto);
  await this.records.commit({updates:[{...business,...projected,revision:business.revision,source:'mock',fields:{...business.fields,...projected.fields}}],creates:[],checks:[row,selected.row]});return structuredClone(dto);
 }
 async freeze(reference:AnalystConversation,request:AnalystRevisionRequest):Promise<BusinessVersion>{
  const {row,conversation}=await this.current(reference,request.expected_conversation_revision),business=await this.records.get('businesses',conversation.business_id);if(business.revision!==request.expected_business_revision)conflict();
  const blueprint=checkedDraft(business,this.owner),refs=dependencies(blueprint),resources=(await Promise.all([...new Set(refs.filter(ref=>ref.kind!=='workflow').map(ref=>resourceKind(ref.kind)))].map(kind=>this.catalog(kind)))).flat().map(item=>item.row),readiness=await this.readiness(conversation);
  if(!readiness.test_ready)conflict();
  const previous=(await this.records.list('revisions')).find(record=>record.fields.analyst_kind==='version'&&record.fields.target===business.id&&record.fields.revision===business.revision);
  if(previous){const version=decodeAnalystPreviewVersion(payload(previous,'version')),fact=Object.fromEntries(Object.entries(version).filter(([key])=>!['status','integrity_hash'].includes(key)));if(version.id!==previous.id||version.business_id!==business.id||version.revision!==business.revision||version.actor_id!==this.owner||version.integrity_hash!==await digest(canonical(fact)))conflict();return version;}
  const fact={id:crypto.randomUUID(),business_id:business.id,revision:business.revision,blueprint,dependencies:refs,readiness,actor_id:this.owner,trace_id:crypto.randomUUID(),frozen_at:new Date().toISOString()},version:BusinessVersion={...fact,integrity_hash:await digest(canonical(fact)),status:'Frozen'};
  await this.records.commit({updates:[],creates:[{module:'revisions',id:version.id,input:{...input('version',version),status:'Frozen',fields:{...input('version',version).fields,target:business.id,revision:business.revision,production_ready:false,s2_blueprint:JSON.stringify(blueprint),snapshot:JSON.stringify(version)},links:[business.id]}}],checks:[row,business,...resources]});return structuredClone(version);
 }
}
