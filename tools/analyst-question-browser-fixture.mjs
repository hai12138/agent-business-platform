import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import fixture from './silent-renewal-api-fixture.cjs';
const {IDS}=fixture,base='/analyst-conversations/'+IDS.conversation,model='/model-registry/'+IDS.model;
const id=n=>'a9170000-0000-4000-8000-'+String(n).padStart(12,'0');
const hash=value=>createHash('sha256').update(JSON.stringify(value)).digest('hex');
const json=(status,value)=>({status,contentType:'application/json',body:JSON.stringify(value)});
const exact=(value,keys)=>value&&typeof value==='object'&&Object.keys(value).sort().join(',')===keys.sort().join(',');

/** No supplier transport: every object is synthetic and only the harness origin can be reached. */
export function createQuestionScenario({legacy=false,long=false}={}){
 const items=Array.from({length:long?12:2},(_,i)=>({id:'q'+i,question:long?`第${i+1}题：`.padEnd(1000,'问'):['谁可以申请？','还有哪些要求？'][i],
  options:legacy||i===1?[]:[{id:'custom',label:long?'员工'.repeat(80):'全体员工',description:long?'说明'.repeat(250):'合成选项说明'},{id:'b',label:'指定员工'}]}));
 const questions=items.map(item=>item.question),stamp='2026-10-20T00:00:00Z';
 let accepted,submitted,invokes=0;
 const paths=[base+'/turns/'+id(1),base+'/turns/'+IDS.turn+'/execution-status',model+'/connection-tests/invoke'].map(p=>'/api/v1'+p);
 function handle({method,apiPath,params,body,data}){
  const old=data.routes.get(base+'/turns/'+IDS.turn),message=data.routes.get(base+'/messages')[0];
  const context={schema_version:'provider-analyst-context/1',pool_kind:'platform_ai',task:'business_modeling',business_id:IDS.business,business_revision:1,
   authoritative_draft:data.routes.get('/businesses/'+IDS.business).blueprint,message,conversation_history:[message]};
  const job={id:id(2),turn_id:IDS.turn,context_hash:hash(context),context,context_canonical:JSON.stringify(context),provider_admission_id:id(3)};
  const response={kind:'questions',questions,...(legacy?{}:{question_set:{schema_version:'analyst-question-set/1',items}})};
  const result={job_id:job.id,turn_id:IDS.turn,context_hash:job.context_hash,response,receipt:{claim_id:job.id,evidence_kind:'synthetic_transport'},output_canonical:JSON.stringify({output:response})};
  const turn=legacy?{...old,questions}:{...old,revision:3,execution_kind:'provider_execution',job,evidence_kind:'synthetic_transport',questions,
   result_hash:hash(result),provider_result:result,provider_result_canonical:JSON.stringify(result)};
  if(method==='GET'&&!params.size){
   if(apiPath===base+'/turns/'+IDS.turn)return json(200,turn);
   if(apiPath===base+'/turns/'+id(1))return json(accepted?200:404,accepted??{error:'not_found'});
   if(apiPath===base+'/turns/'+IDS.turn+'/execution-status')return json(200,{conversation_id:IDS.conversation,turn_id:IDS.turn,turn_revision:turn.revision,execution_state:'completed',diagnostic_code:null,completed_at:stamp});
   if(apiPath===base+'/messages')return json(200,[message,{...message,id:id(4),role:'assistant',text:questions.join('\n')},...(submitted?[{...message,id:id(5),turn_id:id(1),text:submitted.text}]:[])]);
   if(apiPath===model+'/connection-tests/qualification'){
    const original=data.routes.get(apiPath),test={id:id(6),registry_id:IDS.model,registry_revision:1,credential_generation:IDS.credential,status:'passed',evidence_kind:'synthetic_transport',code:null,attempt_count:1,created_at:stamp,completed_at:stamp,provider_completion_id:id(6)};
    return json(200,{...original,credential:{...original.credential,test_admission:'synthetic'},test,runtime_eligible:true,evidence_kind:'synthetic_transport',runtime_blocker:null});
   }
  }
  if(method==='POST'&&!params.size&&apiPath===base+'/messages'){
   if(submitted||!exact(body,['expected_conversation_revision','expected_business_revision','idempotency_key','text'])||body.expected_conversation_revision!==1||body.expected_business_revision!==1||typeof body.idempotency_key!=='string'||typeof body.text!=='string'||!body.text.trim()||[...body.text].length>8000)return json(409,{error:'fixture_rejected'});
   submitted=structuredClone(body);accepted={...old,id:id(1),status:'accepted',questions:[],request:submitted,input_hash:hash(submitted),message_id:id(5)};
   return json(202,accepted);
  }
  if(method==='POST'&&!params.size&&apiPath===model+'/connection-tests/invoke'){
   if(!accepted||invokes||!exact(body,['conversation_id','turn_id'])||body.conversation_id!==IDS.conversation||body.turn_id!==id(1))return json(409,{error:'fixture_rejected'});
   invokes++;return json(202,{conversation_id:IDS.conversation,turn_id:id(1)});
  }
 }
 return {paths,handle,items,
  assertSubmitted(text){assert.equal(submitted?.text,text);assert.equal(invokes,1);},
  snapshot:()=>({messages:submitted?1:0,invokes,answerCodePoints:submitted?[...submitted.text].length:0,evidence:'synthetic_transport'}),
 };
}
