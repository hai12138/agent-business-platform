import { expect, it } from 'vitest';
import { AnalystHttpRepository } from './analyst-api';
import { HttpRepository } from './http';
import { AnalystWorkspaceService } from './analyst-workspace';

const conversationId='a5100000-0000-4000-8000-000000000001';
const businessId='a5100000-0000-4000-8000-000000000002';
const ownerId='a5100000-0000-4000-8000-000000000003';
const turnId='a5100000-0000-4000-8000-000000000004';
const messageId='a5100000-0000-4000-8000-000000000005';
const traceId='a5100000-0000-4000-8000-000000000006';
const timestamp='2026-09-28T00:00:00Z';
const startRequest={name:'Independent service',goal:'Clarify an independently described process',channel:'web' as const,idempotency_key:'start-one'};
const messageRequest={expected_conversation_revision:1,expected_business_revision:1,idempotency_key:'message-one',text:'First ask which information is required'};
const conversation={id:conversationId,owner_id:ownerId,business_id:businessId,request:startRequest,request_hash:'a'.repeat(64),revision:1,status:'active',trace_id:traceId,created_at:timestamp,updated_at:timestamp};
const accepted={id:turnId,conversation_id:conversationId,owner_id:ownerId,business_id:businessId,request:messageRequest,input_hash:'b'.repeat(64),message_id:messageId,revision:1,status:'accepted',evidence_kind:'test_adapter',job:null,questions:[],proposal_id:null,result_hash:null,trace_id:traceId,created_at:timestamp,updated_at:timestamp};
const message={id:messageId,conversation_id:conversationId,turn_id:turnId,owner_id:ownerId,role:'user',text:messageRequest.text,created_at:timestamp};
const proposalId='a5100000-0000-4000-8000-000000000007';
const draftBlueprint={schema_version:'4',metadata:{name:startRequest.name,purpose:startRequest.goal},workflow:null,fields:[],ui_fields:[],rules:[],statuses:[],transitions:[],requirements:[],bindings:[],configuration:{plugins:[],triggers:[],sla:[],notifications:[],metrics:[],views:[]},permission_policies:[],capabilities:[],runtime_definition:{human_tasks:[],status_mappings:[]}};
const generatedJob={id:'a5100000-0000-4000-8000-000000000008',turn_id:turnId,context_hash:'c'.repeat(64),context:{pool_kind:'platform_ai',task:'business_modeling',model_policy_ref:'s5-platform-modeling-test@1',evidence_kind:'test_adapter',business_id:businessId,business_revision:1,authoritative_draft:draftBlueprint,message,conversation_history:[message]}};
const proposalTurn={...accepted,status:'proposal',revision:3,job:generatedJob,proposal_id:proposalId,result_hash:'d'.repeat(64)};
const pendingProposal={id:proposalId,business_id:businessId,base_revision:1,interview:{statement:'A proposed clarification',operations:[{kind:'set_metadata',value:{name:startRequest.name,purpose:'Human-reviewed purpose'}}]},proposed:{...draftBlueprint,metadata:{name:startRequest.name,purpose:'Human-reviewed purpose'}},diff:[{section:'metadata',before:startRequest.goal,after:'Human-reviewed purpose'}],actor_id:ownerId,created_at:timestamp,trace_id:traceId,status:'pending',provider:'deterministic'};

it('starts an owned Analyst conversation and retains an accepted turn and message without claiming generation or Draft confirmation',async()=>{
 const requests:{path:string;method:string;body:unknown}[]=[];
 const http=new HttpRepository('/api',async(input,init)=>{
  const path=String(input),method=init?.method??'GET';
  requests.push({path,method,body:init?.body?JSON.parse(String(init.body)):undefined});
  if(path==='/api/v1/analyst-conversations')return Response.json(conversation,{status:201});
  if(path.endsWith('/messages'))return Response.json(method==='POST'?accepted:[message],{status:method==='POST'?202:200});
  if(path.endsWith('/turns/'+turnId))return Response.json(accepted);
  return Response.json(conversation);
 });
 const repository=new AnalystHttpRepository(http);
 const started=await repository.start(startRequest);
 expect(started).toEqual(conversation);
 expect(await repository.get(started.id)).toEqual(conversation);
 const turn=await repository.send(started,messageRequest);
 expect(turn).toEqual(accepted);
 expect(turn.status).toBe('accepted');
 expect(turn.proposal_id).toBeNull();
 expect(await repository.turn(started,turn.id)).toEqual(accepted);
 expect(await repository.messages(started)).toEqual([message]);
 expect(requests.filter(request=>request.method!=='GET')).toEqual([
  {path:'/api/v1/analyst-conversations',method:'POST',body:startRequest},
  {path:'/api/v1/analyst-conversations/'+conversationId+'/messages',method:'POST',body:messageRequest},
 ]);
});

it.each(['changed creation request','changed message request','accepted proposal claim'])('rejects the mismatched Analyst receipt: %s',async mismatch=>{
 const changedConversation=structuredClone(conversation),changedTurn=structuredClone(accepted);
 if(mismatch==='changed creation request')changedConversation.request.goal='A different intent with the same key';
 if(mismatch==='changed message request')changedTurn.request.text='A different input with the same key';
 if(mismatch==='accepted proposal claim')Object.assign(changedTurn,{proposal_id:'a5100000-0000-4000-8000-000000000007'});
 const repository=new AnalystHttpRepository(new HttpRepository('/api',async input=>Response.json(String(input).endsWith('/messages')?changedTurn:changedConversation)));
 if(mismatch==='changed creation request')await expect(repository.start(startRequest)).rejects.toMatchObject({code:'validation'});
 else await expect(repository.send(await repository.get(conversationId),messageRequest)).rejects.toMatchObject({code:'validation'});
});

it.each([401,403,503])('keeps real API status %s as a safe error without preview fallback',async status=>{
 const repository=new AnalystHttpRepository(new HttpRepository('/api',async()=>Response.json({detail:'synthetic private provider diagnostic'},{status})));
 await expect(repository.start(startRequest)).rejects.toMatchObject({status});
 await expect(repository.start(startRequest)).rejects.not.toThrow('synthetic private provider diagnostic');
});

it('prepares a message from retained conversation and business revisions through the public service',async()=>{
 let sent:unknown;
 const repository=new AnalystHttpRepository(new HttpRepository('/api',async(input,init)=>{
  if(String(input).endsWith('/messages')){sent=JSON.parse(String(init?.body));return Response.json(accepted,{status:202});}
  return Response.json(conversation,{status:201});
 }));
 const service=new AnalystWorkspaceService(repository);
 const owner=await service.start(startRequest);
 const turn=await service.send(owner,1,messageRequest.text,messageRequest.idempotency_key);
 expect(sent).toEqual(messageRequest);
 expect(turn.status).toBe('accepted');
 expect(owner.revision).toBe(1);
 expect(owner.business_id).toBe(businessId);
});

it('explicitly cancels a retained turn and archives its conversation while keeping readable input history',async()=>{
 const writes:{path:string;body:unknown}[]=[];
 const repository=new AnalystHttpRepository(new HttpRepository('/api',async(input,init)=>{
  const path=String(input);
  if(init?.method==='POST')writes.push({path,body:JSON.parse(String(init.body))});
  if(path.endsWith('/cancel'))return Response.json({...accepted,status:'cancelled',revision:2});
  if(path.endsWith('/archive'))return Response.json({...conversation,status:'archived',revision:2});
  if(path.endsWith('/messages'))return Response.json([message]);
  if(path.endsWith('/turns/'+turnId))return Response.json(accepted);
  return Response.json(conversation);
 }));
 const service=new AnalystWorkspaceService(repository),owner=await service.get(conversationId),turn=await service.turn(owner,turnId);
 const cancelled=await service.cancel(owner,turn);
 expect(cancelled).toMatchObject({id:turnId,status:'cancelled',revision:2,message_id:messageId,proposal_id:null});
 const archived=await service.archive(owner);
 expect(archived).toMatchObject({id:conversationId,business_id:businessId,status:'archived',revision:2});
 expect(await service.messages(archived)).toEqual([message]);
 expect(writes).toEqual([
  {path:'/api/v1/analyst-conversations/'+conversationId+'/turns/'+turnId+'/cancel',body:{expected_conversation_revision:1,expected_turn_revision:1}},
  {path:'/api/v1/analyst-conversations/'+conversationId+'/archive',body:{expected_conversation_revision:1}},
 ]);
});

it('reads a pending structured proposal and confirms only the explicitly selected proposal and base revisions',async()=>{
 let submitted:unknown;
 const confirmationRequest={proposal_id:proposalId,expected_conversation_revision:1,expected_business_revision:1,idempotency_key:'confirm-one'};
 const confirmation={id:'a5100000-0000-4000-8000-000000000009',conversation_id:conversationId,turn_id:turnId,business_id:businessId,proposal_id:proposalId,actor_id:ownerId,request:confirmationRequest,request_hash:'e'.repeat(64),business_revision:2,trace_id:traceId,created_at:timestamp};
 const repository=new AnalystHttpRepository(new HttpRepository('/api',async(input,init)=>{
  const path=String(input);
  if(path.endsWith('/proposal'))return Response.json(pendingProposal);
  if(path.endsWith('/confirm')){submitted=JSON.parse(String(init?.body));return Response.json(confirmation);}
  if(path.endsWith('/turns/'+turnId))return Response.json(proposalTurn);
  return Response.json(conversation);
 }));
 const service=new AnalystWorkspaceService(repository),owner=await service.get(conversationId),turn=await service.turn(owner,turnId);
 const proposal=await service.proposal(owner,turn);
 expect(proposal.status).toBe('pending');
 expect(proposal.proposed.metadata.purpose).toBe('Human-reviewed purpose');
 expect(turn.job?.context.authoritative_draft.metadata.purpose).toBe(startRequest.goal);
 expect(await service.confirm(owner,turn,proposal,1,'confirm-one')).toEqual(confirmation);
 expect(submitted).toEqual(confirmationRequest);
 expect(proposal.status).toBe('pending');
});

it('rejects a pending proposal without confirmation and sends a revised request as a separate retained turn',async()=>{
 const requests:{path:string;body:unknown}[]=[];
 const revisedRequest={...messageRequest,idempotency_key:'message-two',text:'Please revise the proposal before I decide'};
 const revisedTurn={...accepted,id:'a5100000-0000-4000-8000-000000000011',message_id:'a5100000-0000-4000-8000-000000000012',request:revisedRequest};
 const repository=new AnalystHttpRepository(new HttpRepository('/api',async(input,init)=>{
  const path=String(input);if(init?.method==='POST')requests.push({path,body:JSON.parse(String(init.body))});
  if(path.endsWith('/reject'))return Response.json({...pendingProposal,status:'rejected'});
  if(path.endsWith('/messages'))return Response.json(revisedTurn,{status:202});
  if(path.endsWith('/proposal'))return Response.json(pendingProposal);
  if(path.endsWith('/turns/'+turnId))return Response.json(proposalTurn);
  return Response.json(conversation);
 }));
 const service=new AnalystWorkspaceService(repository),owner=await service.get(conversationId),turn=await service.turn(owner,turnId),proposal=await service.proposal(owner,turn);
 expect(await service.reject(owner,turn,proposal,1)).toMatchObject({id:proposalId,status:'rejected',base_revision:1});
 expect(await service.send(owner,1,revisedRequest.text,revisedRequest.idempotency_key)).toMatchObject({id:revisedTurn.id,status:'accepted',proposal_id:null});
 expect(requests).toEqual([
  {path:'/api/v1/analyst-conversations/'+conversationId+'/turns/'+turnId+'/reject',body:{proposal_id:proposalId,expected_conversation_revision:1,expected_business_revision:1}},
  {path:'/api/v1/analyst-conversations/'+conversationId+'/messages',body:revisedRequest},
 ]);
});

it('binds an exact existing resource and reads server readiness before receiving a separate Frozen version',async()=>{
 const roleId='a5100000-0000-4000-8000-000000000013',requirementId='a5100000-0000-4000-8000-000000000014';
 const resource={id:roleId,kind:'business_role',name:'Existing reviewer',version:'7',usable:true,published:false,coverage:[],validity_verified:false,access_verified:false,evidence_origin:'authoritative'};
 const readiness={facts:[{key:'requirement/'+requirementId,state:'Confirmed',detail:'Exact existing role binding',mandatory:true,requirement_state:'bound'}],design_ready:true,test_ready:true,production_ready:false,evidence_origin:'authoritative'};
 const blueprint={...draftBlueprint,requirements:[{id:requirementId,kind:'business_role',description:'Reviewer',source_node_id:null,origin:'business_interview',mandatory:true,confirmed:true}],bindings:[{requirement_id:requirementId,reference:{resource_id:roleId,version:'7'},confirmed_by:ownerId,confirmed_at:timestamp}]};
 const business={id:businessId,draft_id:'a5100000-0000-4000-8000-000000000015',owner_id:ownerId,revision:3,blueprint,created_at:timestamp,updated_at:timestamp};
 const frozen={id:'a5100000-0000-4000-8000-000000000016',business_id:businessId,revision:3,blueprint,dependencies:[{kind:'business_role',resource_id:roleId,version:'7',path:'requirements/'+requirementId}],readiness,actor_id:ownerId,trace_id:traceId,frozen_at:timestamp,integrity_hash:'f'.repeat(64),status:'Frozen'};
 const requests:{path:string;body:unknown}[]=[];
 const repository=new AnalystHttpRepository(new HttpRepository('/api',async(input,init)=>{
  const path=String(input);if(init?.method==='POST')requests.push({path,body:JSON.parse(String(init.body))});
  if(path.includes('/resources/'))return Response.json({state:'candidate',candidates:[resource],resource:null});
  if(path.endsWith('/bindings'))return Response.json(business);
  if(path.endsWith('/readiness'))return Response.json(readiness);
  if(path.endsWith('/versions'))return Response.json(frozen,{status:201});
  return Response.json(conversation);
 }));
 const service=new AnalystWorkspaceService(repository),owner=await service.get(conversationId);
 const candidates=await service.resources(owner,'business_role','reviewer');
 expect(candidates.candidates).toEqual([resource]);
 const bound=await service.bind(owner,2,requirementId,candidates.candidates[0]);
 expect(bound).toEqual(business);
 expect(await service.readiness(owner)).toEqual(readiness);
 const version=await service.freeze(owner,bound.revision);
 expect(version).toEqual(frozen);
 expect(version.status).toBe('Frozen');
 expect(version.readiness.production_ready).toBe(false);
 expect(requests).toEqual([
  {path:'/api/v1/analyst-conversations/'+conversationId+'/bindings',body:{expected_conversation_revision:1,expected_business_revision:2,requirement_id:requirementId,resource_id:roleId,resource_version:'7'}},
  {path:'/api/v1/analyst-conversations/'+conversationId+'/versions',body:{expected_conversation_revision:1,expected_business_revision:3}},
 ]);
});

it.each(['job turn','job business','input message owner','history conversation'])('rejects a generating context with a mismatched %s',async mismatch=>{
 const job=structuredClone(generatedJob);
 if(mismatch==='job turn')job.turn_id=proposalId;
 if(mismatch==='job business')job.context.business_id=proposalId;
 if(mismatch==='input message owner')job.context.message.owner_id=proposalId;
 if(mismatch==='history conversation')job.context.conversation_history[0].conversation_id=proposalId;
 const response={...accepted,status:'generating',revision:2,job};
 const repository=new AnalystHttpRepository(new HttpRepository('/api',async input=>Response.json(String(input).includes('/turns/')?response:conversation)));
 await expect(repository.turn(await repository.get(conversationId),turnId)).rejects.toMatchObject({code:'validation'});
});

it.each(['operation grant','metadata grant'])('rejects unknown proposal evidence fields instead of silently dropping a %s',async mismatch=>{
 const response=structuredClone(pendingProposal),operation=response.interview.operations[0];
 if(mismatch==='operation grant')Object.assign(operation,{grant_user_role:ownerId});
 else Object.assign(operation.value,{grant_user_role:ownerId});
 const repository=new AnalystHttpRepository(new HttpRepository('/api',async input=>Response.json(String(input).endsWith('/proposal')?response:conversation)));
 await expect(repository.proposal(await repository.get(conversationId),turnId)).rejects.toMatchObject({code:'validation'});
});

it('uses the existing server whitespace normalization without changing the retained idempotent intent',async()=>{
 const writes:unknown[]=[];
 const repository=new AnalystHttpRepository(new HttpRepository('/api',async(input,init)=>{
  writes.push(JSON.parse(String(init?.body)));
  return Response.json(String(input).endsWith('/messages')?accepted:conversation);
 }));
 const owner=await repository.start({...startRequest,name:'  '+startRequest.name+'  ',goal:'  '+startRequest.goal+'  ',idempotency_key:'  '+startRequest.idempotency_key+'  '});
 expect(await repository.send(owner,{...messageRequest,text:'  '+messageRequest.text+'  ',idempotency_key:'  '+messageRequest.idempotency_key+'  '})).toEqual(accepted);
 expect(writes).toEqual([startRequest,messageRequest]);
});

function providerTurn(kind:'real_provider'|'synthetic_transport'|null='synthetic_transport') {
 const context={schema_version:'provider-analyst-context/1',pool_kind:'platform_ai',task:'business_modeling',business_id:businessId,business_revision:1,authoritative_draft:draftBlueprint,message,conversation_history:[message]};
 const job={id:generatedJob.id,turn_id:turnId,context_hash:'c'.repeat(64),context,context_canonical:JSON.stringify(context),provider_admission_id:'a5100000-0000-4000-8000-000000000009'};
 const response={kind:'questions',questions:['Synthetic question?']};
 const result=kind===null?null:{job_id:job.id,turn_id:turnId,context_hash:job.context_hash,response,receipt:{claim_id:job.id,evidence_kind:kind},output_canonical:JSON.stringify({output:response})};
 return {...accepted,status:kind===null?'generating':'questions',revision:kind===null?2:3,execution_kind:'provider_execution',job,evidence_kind:kind,questions:kind===null?[]:response.questions,result_hash:kind===null?null:'d'.repeat(64),provider_result:result,provider_result_canonical:result===null?null:JSON.stringify(result)};
}

function questionSetFixture(count=1,options=2) {
 return {schema_version:'analyst-question-set/1',items:Array.from({length:count},(_,index)=>({id:'q'+index,question:'Synthetic question '+index+'?',options:Array.from({length:options},(_,option)=>({id:'o'+option,label:'Answer '+option}))}))};
}
function questionTurn(set:unknown,questions=['Synthetic question 0?']) {
 const fixture=providerTurn(),result=fixture.provider_result!;
 fixture.questions=questions;Object.assign(result.response,{questions,question_set:set});
 result.output_canonical=JSON.stringify({output:result.response});fixture.provider_result_canonical=JSON.stringify(result);
 return fixture;
}
async function readQuestionTurn(fixture:unknown) {
 const owner=await new AnalystHttpRepository({request:async()=>conversation}).get(conversationId);
 return new AnalystHttpRepository({request:async()=>fixture}).turn(owner,turnId);
}
it.each([[1,0],[1,2],[12,5]])('retains %i provider questions with %i suggestions and exact evidence',async(count,options)=>{
 const set=questionSetFixture(count,options),fixture=questionTurn(set,set.items.map(item=>item.question));
 if(options)Object.assign(set.items[0].options[0],{description:''});
 fixture.provider_result!.output_canonical=JSON.stringify({output:fixture.provider_result!.response},null,2);fixture.provider_result_canonical=JSON.stringify(fixture.provider_result,null,2);
 const decoded=await readQuestionTurn(fixture);
 expect(decoded).toEqual(fixture);
});
it('keeps absent question metadata absent and preserves original canonical strings',async()=>{
 const fixture=providerTurn(),decoded=await readQuestionTurn(fixture);
 expect(decoded).toEqual(fixture);
 if(decoded.execution_kind!=='provider_execution')throw new Error('Wrong receipt variant');
 expect(decoded.provider_result?.response).not.toHaveProperty('question_set');
 expect(await readQuestionTurn(accepted)).toEqual(accepted);
});
it.each([
 ['null set',null],['array set',[]],['string set','questions'],['unknown version',{...questionSetFixture(),schema_version:'analyst-question-set/2'}],
 ['extra set field',{...questionSetFixture(),trusted:true}],['missing items',{schema_version:'analyst-question-set/1'}],
 ['missing version',{items:questionSetFixture().items}],['non-array items',{...questionSetFixture(),items:{}}],
 ['null item',{...questionSetFixture(),items:[null]}],
 ['empty set',questionSetFixture(0)],['too many questions',questionSetFixture(13)],
 ['one option',questionSetFixture(1,1)],['too many options',questionSetFixture(1,6)],
])('rejects a present invalid question set without legacy fallback: %s',async(_name,set)=>{
 await expect(readQuestionTurn(questionTurn(set))).rejects.toMatchObject({code:'validation'});
});
it.each([
 ['question id', 'id', '', 'item'],['long question id','id','😀'.repeat(65),'item'],['numeric id','id',1,'item'],
 ['blank question','question','\u0085','item'],['long question','question','😀'.repeat(1001),'item'],
 ['numeric question','question',1,'item'],['extra item','selected',true,'item'],['non-array options','options',{},'item'],
 ['null option','options',[null,{id:'other',label:'Other'}],'item'],
 ['blank option id','id','\u0085','option'],['long option id','id','😀'.repeat(65),'option'],
 ['null option id','id',null,'option'],['empty label','label','','option'],['blank label','label','\u0085','option'],['long label','label','😀'.repeat(161),'option'],['numeric label','label',2,'option'],
 ['null description','description',null,'option'],['long description','description','😀'.repeat(501),'option'],
 ['undefined description','description',undefined,'option'],['numeric description','description',2,'option'],['extra option','selected',true,'option'],
] as const)('rejects invalid question metadata: %s',async(_name,field,value,level)=>{
 const set=questionSetFixture();Object.assign(level==='item'?set.items[0]:set.items[0].options[0],{[field]:value});
 await expect(readQuestionTurn(questionTurn(set))).rejects.toMatchObject({code:'validation'});
});
it.each(['duplicate question id','duplicate option id','duplicate label','missing id','missing question','missing options','missing option id','missing label','projection count','projection order','projection text'])('rejects %s in question metadata',async fault=>{
 const set=questionSetFixture(2),questions=set.items.map(item=>item.question),item=set.items[0],option=item.options[0];
 if(fault==='duplicate question id')set.items[1].id=item.id;
 if(fault==='duplicate option id')item.options[1].id=option.id;
 if(fault==='duplicate label')item.options[1].label=option.label;
 if(fault.startsWith('missing '))Reflect.deleteProperty(fault.includes('option id')||fault==='missing label'?option:item,fault==='missing option id'?'id':fault.slice(8));
 if(fault==='projection count')questions.pop();if(fault==='projection order')questions.reverse();if(fault==='projection text')questions[0]+=' changed';
 await expect(readQuestionTurn(questionTurn(set,questions))).rejects.toMatchObject({code:'validation'});
});
it('preserves code-point bounded metadata verbatim, including distinct whitespace and normalization forms',async()=>{
 const set=questionSetFixture(2),item=set.items[0];item.id='😀'.repeat(64);item.question='😀'.repeat(1000);
 item.options[0]={id:'😀'.repeat(64),label:'😀'.repeat(160)};Object.assign(item.options[0],{description:'😀'.repeat(500)});
 set.items[1].options=[{id:'\u001c',label:'\ufeff'},{id:'é',label:'é'},{id:'e\u0301',label:'e\u0301'},{id:' é ',label:' é '}];Object.assign(set.items[1].options[3],{description:'  \u0085  '});
 const fixture=questionTurn(set,set.items.map(question=>question.question));expect(await readQuestionTurn(fixture)).toEqual(fixture);
});
it.each(['inner options','outer options','unknown response field','interview question set'])('rejects %s without discarding metadata or weakening canonical binding',async fault=>{
 const set=questionSetFixture(),fixture=questionTurn(set),result=fixture.provider_result!;
 if(fault==='inner options'){set.items[0].options[0].label='Tampered';fixture.provider_result_canonical=JSON.stringify(result);}
 if(fault==='outer options'){set.items[0].options[0].label='Tampered';result.output_canonical=JSON.stringify({output:result.response});}
 if(fault==='unknown response field')Object.assign(result.response,{trusted:true});
 if(fault==='interview question set'){Object.assign(result.response,{kind:'interview',interview:pendingProposal.interview});Reflect.deleteProperty(result.response,'questions');Object.assign(fixture,{status:'proposal',questions:[],proposal_id:proposalId});}
 if(fault.includes('field')||fault.includes('interview')){result.output_canonical=JSON.stringify({output:result.response});fixture.provider_result_canonical=JSON.stringify(result);}
 await expect(readQuestionTurn(fixture)).rejects.toMatchObject({code:'validation'});
});
it.each([1000,1001])('bounds both retained question projections at 1000 code points: %i',async length=>{
 const fixture=providerTurn(),questions=['😀'.repeat(length)];fixture.questions=questions;fixture.provider_result!.response.questions=questions;
 fixture.provider_result!.output_canonical=JSON.stringify({output:fixture.provider_result!.response});fixture.provider_result_canonical=JSON.stringify(fixture.provider_result);
 if(length===1000)expect(await readQuestionTurn(fixture)).toEqual(fixture);
 else await expect(readQuestionTurn(fixture)).rejects.toMatchObject({code:'validation'});
});
it.each([8000,8001])('bounds message writes at 8000 code points before transport: %i',async length=>{
 const text='😀'.repeat(length),request={...messageRequest,text},writes:unknown[]=[];
 const owner=await new AnalystHttpRepository({request:async()=>conversation}).get(conversationId);
 const repository=new AnalystHttpRepository({request:async(_path,_method,body)=>{writes.push(body);return {...accepted,request};}});
 if(length===8000){expect(await repository.send(owner,request)).toEqual({...accepted,request});expect(writes).toEqual([request]);}
 else {await expect(repository.send(owner,request)).rejects.toMatchObject({code:'validation'});expect(writes).toEqual([]);}
});
it.each([16000,16001])('bounds retained message reads at 16000 code points: %i',async length=>{
 const retained={...message,text:'😀'.repeat(length)},owner=await new AnalystHttpRepository({request:async()=>conversation}).get(conversationId);
 const repository=new AnalystHttpRepository({request:async()=>[retained]});
 if(length===16000)expect(await repository.messages(owner)).toEqual([retained]);
 else await expect(repository.messages(owner)).rejects.toMatchObject({code:'validation'});
});
it('rejects blank legacy messages and questions with Unicode White_Space',async()=>{
 const text='\u0085';
 const owner=await new AnalystHttpRepository({request:async()=>conversation}).get(conversationId),repository=new AnalystHttpRepository({request:async()=>[{...message,text}]});
 await expect(repository.messages(owner)).rejects.toMatchObject({code:'validation'});
 await expect(readQuestionTurn({...accepted,status:'questions',questions:[text]})).rejects.toMatchObject({code:'validation'});
});
it.each(['\u001c','\ufeff'])('preserves non-White_Space %j in retained messages, requests and questions',async text=>{
 const owner=await new AnalystHttpRepository({request:async()=>conversation}).get(conversationId),retained={...message,text};
 expect(await new AnalystHttpRepository({request:async()=>[retained]}).messages(owner)).toEqual([retained]);
 const fixture={...accepted,status:'questions',questions:[text],request:{...messageRequest,text}};
 expect(await readQuestionTurn(fixture)).toEqual(fixture);
});
it.each(['\u0085','\u001c','\ufeff'])('normalizes only server White_Space around a sent message: %j',async boundary=>{
 const text=boundary+messageRequest.text+boundary,expected=boundary==='\u0085'?messageRequest.text:text,request={...messageRequest,text:expected},writes:unknown[]=[];
 const owner=await new AnalystHttpRepository({request:async()=>conversation}).get(conversationId);
 const repository=new AnalystHttpRepository({request:async(_path,_method,body)=>{writes.push(body);return {...accepted,request};}});
 expect(await repository.send(owner,{...messageRequest,text})).toEqual({...accepted,request});expect(writes).toEqual([request]);
});

it('preserves a pending proposal as bounded non-authoritative context without replacing the Draft',async()=>{
 const fixture=providerTurn(null),pending={id:proposalId,business_id:businessId,base_revision:1,status:'pending',interview:pendingProposal.interview};
 Object.assign(fixture.job.context,{pending_proposal:pending});fixture.job.context_canonical=JSON.stringify(fixture.job.context);
 const owner=await new AnalystHttpRepository({request:async()=>conversation}).get(conversationId),decoded=await new AnalystHttpRepository({request:async()=>fixture}).turn(owner,turnId);
 if(decoded.execution_kind!=='provider_execution')throw new Error('Wrong receipt variant');
 expect(decoded.job.context.pending_proposal).toEqual(pending);expect(decoded.job.context.authoritative_draft.metadata.purpose).toBe(startRequest.goal);
});
it.each(['foreign business','stale revision','confirmed','unexpected field','empty operations'])('rejects invalid pending proposal context: %s',async fault=>{
 const fixture=providerTurn(null),pending={id:proposalId,business_id:businessId,base_revision:1,status:'pending',interview:structuredClone(pendingProposal.interview)};
 if(fault==='foreign business')pending.business_id=ownerId;if(fault==='stale revision')pending.base_revision=2;if(fault==='confirmed')pending.status='confirmed';if(fault==='unexpected field')Object.assign(pending,{trusted:true});if(fault==='empty operations')pending.interview.operations=[];
 Object.assign(fixture.job.context,{pending_proposal:pending});fixture.job.context_canonical=JSON.stringify(fixture.job.context);
 const owner=await new AnalystHttpRepository({request:async()=>conversation}).get(conversationId);
 await expect(new AnalystHttpRepository({request:async()=>fixture}).turn(owner,turnId)).rejects.toMatchObject({code:'validation'});
});
it('accepts the bounded larger Analyst result envelope without weakening its canonical relationship',async()=>{
 const fixture=providerTurn(),response={kind:'interview',interview:{statement:'Large synthetic structured result',operations:Array.from({length:50},()=>({kind:'set_metadata',value:{name:'Synthetic',purpose:'x'.repeat(3000)}}))}};
 const result={...fixture.provider_result!,response,output_canonical:JSON.stringify({output:response})};
 const payload={...fixture,status:'proposal',questions:[],proposal_id:proposalId,provider_result:result,provider_result_canonical:JSON.stringify(result)};
 expect(result.output_canonical.length).toBeGreaterThan(32768);expect(payload.provider_result_canonical.length).toBeGreaterThan(131072);
 const owner=await new AnalystHttpRepository({request:async()=>conversation}).get(conversationId),decoded=await new AnalystHttpRepository({request:async()=>payload}).turn(owner,turnId);
 if(decoded.execution_kind!=='provider_execution')throw new Error('Wrong receipt variant');
 expect(decoded.provider_result?.output_canonical).toBe(result.output_canonical);
 result.output_canonical=JSON.stringify({output:{kind:'questions',questions:['Forged']}});payload.provider_result_canonical=JSON.stringify(result);
 await expect(new AnalystHttpRepository({request:async()=>payload}).turn(owner,turnId)).rejects.toMatchObject({code:'validation'});
});
it.each(['output','result'])('rejects a valid JSON %s envelope above its explicit transport projection cap',async kind=>{
 const fixture=providerTurn();if(kind==='output')fixture.provider_result!.output_canonical+=' '.repeat(327680);fixture.provider_result_canonical=JSON.stringify(fixture.provider_result);if(kind==='result')fixture.provider_result_canonical+=' '.repeat(2097152);
 const owner=await new AnalystHttpRepository({request:async()=>conversation}).get(conversationId);
 await expect(new AnalystHttpRepository({request:async()=>fixture}).turn(owner,turnId)).rejects.toMatchObject({code:'validation'});
});
it('cancels the exact provider Turn via HTTP and preserves the unknown readback without invoking again',async()=>{
 const original=providerTurn(null),cancelled={...original,status:'cancelled',revision:3},writes:unknown[]=[];
 const repository=new AnalystHttpRepository(new HttpRepository('/api',async(input,init)=>{const path=String(input);if(init?.method==='POST'){expect(path).toMatch(/\/cancel$/);writes.push(JSON.parse(String(init.body)));return Response.json(cancelled);}return Response.json(path.endsWith('/execution-status')?{conversation_id:conversationId,turn_id:turnId,turn_revision:3,execution_state:'unknown',diagnostic_code:'timeout',completed_at:timestamp}:path.endsWith('/turns/'+turnId)?cancelled:conversation);}));
 const owner=await repository.get(conversationId);const retained=await repository.cancel(owner,turnId,{expected_conversation_revision:1,expected_turn_revision:2});
 const fresh=await repository.turn(owner,turnId);expect(fresh).toEqual(retained);expect(await repository.executionStatus(owner,fresh)).toMatchObject({execution_state:'unknown',diagnostic_code:'timeout',turn_revision:3});expect(writes).toEqual([{expected_conversation_revision:1,expected_turn_revision:2}]);
});

it.each(['real_provider','synthetic_transport',null] as const)('preserves the actual Provider receipt kind %s without relabeling legacy evidence',async kind=>{
 const fixture=providerTurn(kind),repo=new AnalystHttpRepository({request:async()=>fixture});
 const owner=await new AnalystHttpRepository({request:async()=>conversation}).get(conversationId);
 const turn=await repo.turn(owner,turnId);
 expect(turn.evidence_kind).toBe(kind);
 expect(turn.execution_kind).toBe('provider_execution');
 if(turn.execution_kind!=='provider_execution')throw new Error('wrong variant');
 expect(turn.provider_result?.receipt.evidence_kind??null).toBe(kind);
 expect(turn.job.context).not.toHaveProperty('model_policy_ref');
});

it.each(['kind','claim','job','turn','context','output','canonical','unproven','missing','legacy_marker'])('rejects a mismatched Provider %s receipt',async fault=>{
 const fixture=providerTurn(),result=fixture.provider_result!;
 if(fault==='kind')result.receipt.evidence_kind='real_provider';
 if(fault==='claim')result.receipt.claim_id=ownerId;
 if(fault==='job')result.job_id=ownerId;
 if(fault==='turn')result.turn_id=ownerId;
 if(fault==='context')result.context_hash='e'.repeat(64);
 if(fault==='output')result.response.questions=['Forged'];
 if(fault==='canonical')fixture.job.context_canonical='{}';
 if(fault==='unproven')fixture.status='generating';
 if(fault==='missing')fixture.provider_result=null;
 if(fault==='legacy_marker')Object.assign(fixture.job.context,{evidence_kind:'test_adapter'});
 fixture.provider_result_canonical=fixture.provider_result===null?null:JSON.stringify(fixture.provider_result);
 const owner=await new AnalystHttpRepository({request:async()=>conversation}).get(conversationId);
 await expect(new AnalystHttpRepository({request:async()=>fixture}).turn(owner,turnId)).rejects.toMatchObject({code:'validation'});
});

it.each(['cancelled','failed'])('reads retained Provider %s without inventing evidence',async status=>{
 const fixture={...providerTurn(null),status,revision:3};
 const owner=await new AnalystHttpRepository({request:async()=>conversation}).get(conversationId);
 const turn=await new AnalystHttpRepository({request:async()=>fixture}).turn(owner,turnId);
 expect(turn.status).toBe(status);expect(turn.evidence_kind).toBeNull();
});

it('reads a Provider interview proposal with its actual receipt and no implicit confirmation',async()=>{
 const base=providerTurn(),response={kind:'interview',interview:pendingProposal.interview};
 const result={...base.provider_result!,response,output_canonical:JSON.stringify({output:response})};
 const fixture={...base,status:'proposal',questions:[],proposal_id:proposalId,provider_result:result,provider_result_canonical:JSON.stringify(result)};
 const owner=await new AnalystHttpRepository({request:async()=>conversation}).get(conversationId);
 const turn=await new AnalystHttpRepository({request:async()=>fixture}).turn(owner,turnId);
 expect(turn.status).toBe('proposal');expect(turn.proposal_id).toBe(proposalId);
 expect(turn.evidence_kind).toBe('synthetic_transport');
});

it('discovers only existing conversations scoped to one Business through GET',async()=>{
 const requests:{path:string;method:string}[]=[];
 const repository=new AnalystHttpRepository(new HttpRepository('/api',async(input,init)=>{requests.push({path:String(input),method:init?.method??'GET'});return Response.json([conversation]);}));
 expect(await new AnalystWorkspaceService(repository).list(businessId)).toEqual([conversation]);
 expect(requests).toEqual([{path:'/api/v1/analyst-conversations?business_id='+businessId,method:'GET'}]);
});
it.each(['foreign business','duplicate','too many'])('rejects invalid scoped discovery %s',async fault=>{
 const rows=fault==='foreign business'?[{...conversation,business_id:traceId}]:fault==='duplicate'?[conversation,conversation]:Array.from({length:51},()=>conversation);
 const repository=new AnalystHttpRepository(new HttpRepository('/api',async()=>Response.json(rows)));
 await expect(repository.list(businessId)).rejects.toMatchObject({code:'validation'});
});
it('accepts discovery rows owned by different Humans of the same Business',async()=>{
 const other={...conversation,id:turnId,owner_id:traceId};
 const repository=new AnalystHttpRepository(new HttpRepository('/api',async()=>Response.json([conversation,other])));
 expect(await repository.list(businessId)).toEqual([conversation,other]);
});

it.each(['not_started','pending','unknown','blocked','result_pending','completed'] as const)('reads exact %s execution evidence without a write',async execution_state=>{
 const owner=await new AnalystHttpRepository({request:async()=>conversation}).get(conversationId);
 const observed=await new AnalystHttpRepository({request:async()=>providerTurn(null)}).turn(owner,turnId);
 const hasCompletion=['unknown','blocked','result_pending'].includes(execution_state);
 const evidence={conversation_id:conversationId,turn_id:turnId,turn_revision:observed.revision,execution_state,diagnostic_code:execution_state==='unknown'?'timeout':null,completed_at:hasCompletion?timestamp:null};
 const calls:{path:string;method:string}[]=[];
 const repository=new AnalystHttpRepository(new HttpRepository('/api',async(input,init)=>{calls.push({path:String(input),method:init?.method??'GET'});return Response.json(evidence);}));
 expect(await new AnalystWorkspaceService(repository).executionStatus(owner,observed)).toEqual(evidence);
 expect(calls).toEqual([{path:'/api/v1/analyst-conversations/'+conversationId+'/turns/'+turnId+'/execution-status',method:'GET'}]);
});
it.each(['conversation','turn','revision','extra','missing','state','diagnostic','time','no completion','pending diagnostic','completed diagnostic without time'])('rejects execution status with invalid %s',async fault=>{
 const owner=await new AnalystHttpRepository({request:async()=>conversation}).get(conversationId);
 const observed=await new AnalystHttpRepository({request:async()=>providerTurn(null)}).turn(owner,turnId);
 const evidence:Record<string,unknown>={conversation_id:conversationId,turn_id:turnId,turn_revision:observed.revision,execution_state:'unknown',diagnostic_code:'timeout',completed_at:timestamp};
 if(fault==='conversation')evidence.conversation_id=businessId;
 if(fault==='turn')evidence.turn_id=businessId;
 if(fault==='revision')evidence.turn_revision=observed.revision+1;
 if(fault==='extra')evidence.raw_error='MUST NOT BE ACCEPTED';
 if(fault==='missing')delete evidence.completed_at;
 if(fault==='state')evidence.execution_state='success';
 if(fault==='diagnostic')evidence.diagnostic_code='RAW_PROVIDER_MESSAGE';
 if(fault==='time')evidence.completed_at='October 14, 2026';
 if(fault==='no completion')evidence.completed_at=null;
 if(fault==='pending diagnostic'){evidence.execution_state='pending';evidence.completed_at=null;}
 if(fault==='completed diagnostic without time'){evidence.execution_state='completed';evidence.completed_at=null;}
 const repository=new AnalystHttpRepository({request:async()=>evidence});
 await expect(repository.executionStatus(owner,observed)).rejects.toMatchObject({code:'validation'});
});
it.each([401,403,409,503])('preserves execution status HTTP %s without fallback',async status=>{
 const owner=await new AnalystHttpRepository({request:async()=>conversation}).get(conversationId);
 const observed=await new AnalystHttpRepository({request:async()=>providerTurn(null)}).turn(owner,turnId);
 const calls:string[]=[];
 const repository=new AnalystHttpRepository(new HttpRepository('/api',async(_input,init)=>{calls.push(init?.method??'GET');return Response.json({code:'synthetic_status_unavailable'},{status});}));
 await expect(repository.executionStatus(owner,observed)).rejects.toMatchObject({status});expect(calls).toEqual(['GET']);
});
it.each(['failed','cancelled'])('preserves an existing bounded diagnostic on completed execution for a %s turn',async status=>{
 const owner=await new AnalystHttpRepository({request:async()=>conversation}).get(conversationId);
 const observed=await new AnalystHttpRepository({request:async()=>({...providerTurn(null),status,revision:3})}).turn(owner,turnId);
 const evidence={conversation_id:conversationId,turn_id:turnId,turn_revision:observed.revision,execution_state:'completed',diagnostic_code:'unknown',completed_at:timestamp};
 const repository=new AnalystHttpRepository({request:async()=>evidence});
 expect(await repository.executionStatus(owner,observed)).toEqual(evidence);
});

it('reads the bounded failure code and vendor detail of a blocked call and nothing else',async()=>{
 const owner=await new AnalystHttpRepository({request:async()=>conversation}).get(conversationId);
 const observed=await new AnalystHttpRepository({request:async()=>providerTurn(null)}).turn(owner,turnId);
 const base={conversation_id:conversationId,turn_id:turnId,turn_revision:observed.revision,execution_state:'blocked',diagnostic_code:'provider_rejected',completed_at:timestamp};
 const read=(extra:Record<string,unknown>)=>new AnalystWorkspaceService(new AnalystHttpRepository(new HttpRepository('/api',async()=>Response.json({...base,...extra})))).executionStatus(owner,observed);
 expect(await read({failure_code:'provider_request_rejected',failure_detail:'prompt is longer than the context length'})).toMatchObject({failure_code:'provider_request_rejected',failure_detail:'prompt is longer than the context length'});
 expect(await read({failure_code:'provider_request_rejected'})).toMatchObject({failure_code:'provider_request_rejected'});
 await expect(read({failure_detail:'orphan'})).rejects.toBeTruthy();
 await expect(read({failure_code:'Bad Code'})).rejects.toBeTruthy();
 await expect(read({failure_code:'provider_request_rejected',failure_detail:'x'.repeat(301)})).rejects.toBeTruthy();
 await expect(read({failure_code:'provider_request_rejected',raw_error:'no'})).rejects.toBeTruthy();
});

it('reads the routing phase of a pending call and a reply flag, and nothing else',async()=>{
 const owner=await new AnalystHttpRepository({request:async()=>conversation}).get(conversationId);
 const observed=await new AnalystHttpRepository({request:async()=>providerTurn(null)}).turn(owner,turnId);
 const base={conversation_id:conversationId,turn_id:turnId,turn_revision:observed.revision,execution_state:'pending',diagnostic_code:null,completed_at:null};
 const read=(extra:Record<string,unknown>)=>new AnalystWorkspaceService(new AnalystHttpRepository(new HttpRepository('/api',async()=>Response.json({...base,...extra})))).executionStatus(owner,observed);
 expect(await read({phase:'routing'})).toMatchObject({execution_state:'pending',phase:'routing'});
 expect((await read({})).phase).toBeUndefined();
 await expect(read({phase:'analysis'})).rejects.toBeTruthy();
 const fixture=providerTurn(),result=fixture.provider_result!;
 const flagged={...result,reply:true};
 const turnWithReply={...fixture,provider_result:flagged,provider_result_canonical:JSON.stringify(flagged)};
 const decoded=await new AnalystHttpRepository({request:async()=>turnWithReply}).turn(owner,turnId);
 expect((decoded as {provider_result?:{reply?:boolean}}).provider_result?.reply).toBe(true);
});
