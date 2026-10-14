/** Isolated UI transport double. No real API, model, Key, database or acceptance claim. */
import {createRoot} from 'react-dom/client';
import {accessToken} from '../src/data/access';
import {AnalystMockRepository} from '../src/data/analyst-mock';
import {analystPreviewGenerator} from '../src/data/analyst-preview';
import {MockRepository} from '../src/data/mock';
import type {AnalystConversation,AnalystTurn} from '../src/data/analyst-contract';
import {defaultModelCallSettings,type MetadataRecord,type ModelConfiguration} from '../src/data/model-governance';
import {initialModelConfiguration} from '../src/features/model-provider-presets';
import {platform} from '../src/data/service';
import {useLocation,navigate} from '../src/ui/router';
import {Button} from '../src/ui/components';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';

const id=(n:number)=>'a8840000-0000-4000-8000-'+String(n).padStart(12,'0');
const stamp=new Date().toISOString(),owner=id(90);
const model:MetadataRecord<ModelConfiguration>={id:id(1),revision:1,selected_revision:1,disabled:false,configuration:{...initialModelConfiguration(),name:'隔离分析模型',call_settings:{...defaultModelCallSettings}},verification_status:'unverified',credential_status:'unresolved',verified_capabilities:[],runtime_eligible:false,effective:false,actor_id:owner,trace_id:id(91),reason:'Synthetic fixture',created_at:stamp,updated_at:stamp};
platform.overrides.businesses='api';
const records=new MockRepository(window.sessionStorage,[]);
let releaseGeneration:(()=>void)|undefined;
let answer:'questions'|'proposal'='questions';
const unknownTurns=new Set<string>(JSON.parse(window.sessionStorage.getItem('s6-dialogue-unknown-turns')??'[]'));
const historicalUnknownTurns=new Set<string>(JSON.parse(window.sessionStorage.getItem('s6-dialogue-historical-turns')??'[]'));
let staleBusiness:unknown;
const fixture={providerOutcome:null as null|'unknown'|'historical_unknown',hold:true,release:(next:'questions'|'proposal'='questions')=>{answer=next;releaseGeneration?.();releaseGeneration=undefined;},readError:0,discoveryError:0,openResume:()=>{if(fixture.conversation)navigate('/businesses/'+fixture.conversation.business_id);},calls:[] as {path:string;method:string}[],invokes:0,confirms:0,messages:0,cancels:0,cancelResponseLoss:false,confirmReadError:0,businessReadError:0,confirmStaleRead:false,ready:true,scopeDenied:false,loss:false,rejectInvoke:false,invalidResourceId:false,holdQualification:false,qualificationWaits:0,releaseQualification:undefined as (()=>void)|undefined,holdInvoke:false,invokeWaits:0,releaseInvoke:undefined as (()=>void)|undefined,conversation:JSON.parse(window.sessionStorage.getItem('s6-dialogue-conversation')??'null') as AnalystConversation|undefined,readBusiness:()=>business(),readReadiness:()=>repository.readiness(fixture.conversation!)};
const repository=new AnalystMockRepository(records,owner,{generate:async job=>{
  if(historicalUnknownTurns.has(job.turn_id))throw new Error('Synthetic historical failed Turn with retained unknown receipt');
  if(fixture.hold)await new Promise<void>(resolve=>{releaseGeneration=resolve;});
  if(answer==='questions')return {kind:'questions',questions:['请补充需要登记、复核和归档的步骤。\n\n这些步骤中有哪些例外情况？']};
  const text=job.context.message.text.startsWith('请根据以下修改')?'登记 → 复核资料 → 归档':'登记 → 复核 → 归档';
  return analystPreviewGenerator.generate({...job,context:{...job.context,message:{...job.context.message,text}}});
}});
declare global{interface Window{s6DialogueFixture:typeof fixture}}
window.s6DialogueFixture=fixture;
async function business(){
  if(!fixture.conversation)throw new Error('fixture conversation required');
  const row=await records.get('businesses',fixture.conversation.business_id);
  return {id:row.id,draft_id:row.fields.draft_id,owner_id:owner,revision:row.revision,blueprint:JSON.parse(String(row.fields.s2_blueprint)),created_at:row.fields.analyst_created_at,updated_at:row.updatedAt};
}
function observedTurn(turn:AnalystTurn):AnalystTurn{
  if(!unknownTurns.has(turn.id)||turn.execution_kind==='provider_execution'||!['generating','cancelled','failed'].includes(turn.status)||!turn.job)return turn;
  const {model_policy_ref:_policy,evidence_kind:_evidence,...contextBase}=turn.job.context;
  void _policy;void _evidence;
  const context={...contextBase,schema_version:'provider-analyst-context/1' as const};
  return {...turn,status:turn.status==='cancelled'?'cancelled':turn.status==='failed'?'failed':'generating',execution_kind:'provider_execution',evidence_kind:null,job:{...turn.job,context,provider_admission_id:id(92),context_canonical:JSON.stringify(context)},provider_result:null,provider_result_canonical:null};
}
// Empty catalog is intentional: the normal proposal needs roles, not external APIs.
// The negative case injects an invalid API candidate; the production decoder stays strict.
function resourceResponse(){return fixture.invalidResourceId?{state:'candidate',candidates:[{id:'preview-role-invalid',kind:'business_role',name:'Invalid role fixture',version:'1',usable:true,published:false,coverage:[],validity_verified:false,access_verified:false,evidence_origin:'synthetic'}],resource:null}:{state:'missing_dependency',candidates:[],resource:null};}
const nativeFetch=window.fetch.bind(window);
window.fetch=async(input,init)=>{
  const url=new URL(String(input),location.origin);if(!url.pathname.startsWith('/api/v1/'))return nativeFetch(input,init);
  const path=url.pathname.slice('/api/v1'.length),method=init?.method??'GET',body=init?.body?JSON.parse(String(init.body)):undefined;
  fixture.calls.push({path,method});
  try{
    if(path==='/model-registry')return Response.json({items:[model],next_offset:null});
    if(path.endsWith('/connection-tests/qualification')){
      if(fixture.holdQualification){fixture.qualificationWaits++;await new Promise<void>(resolve=>{fixture.releaseQualification=()=>{fixture.releaseQualification=undefined;resolve();};});}
      const credential={registry_id:model.id,registry_revision:1,credential_reference:`credential://encrypted/${id(80)}/${id(10)}`,generation:id(10),owner_id:owner,status:'available',expires_at:null,storage:'encrypted_postgres',test_admission:'provider'};
      const test={id:id(60),registry_id:model.id,registry_revision:1,credential_generation:id(10),status:'passed',evidence_kind:'synthetic_transport',code:null,attempt_count:1,created_at:stamp,completed_at:stamp,provider_completion_id:id(60)};
      return Response.json({registry_id:model.id,registry_revision:1,credential,test,runtime_eligible:fixture.ready,evidence_kind:'synthetic_transport',diagnostic_code:null,analyst_execution_profile:'business-analyst-max/1'});
    }
    if(path.endsWith('/connection-tests/invoke')){
      fixture.invokes++;if(!fixture.conversation||body.conversation_id!==fixture.conversation.id)throw new Error('wrong fixture source');
      if(fixture.scopeDenied)return Response.json({code:'analyst_scope_denied'},{status:403});
      if(fixture.rejectInvoke)return Response.json({code:'synthetic_service_unavailable'},{status:503});
      if(fixture.providerOutcome){unknownTurns.add(body.turn_id);window.sessionStorage.setItem('s6-dialogue-unknown-turns',JSON.stringify([...unknownTurns]));if(fixture.providerOutcome==='historical_unknown'){historicalUnknownTurns.add(body.turn_id);window.sessionStorage.setItem('s6-dialogue-historical-turns',JSON.stringify([...historicalUnknownTurns]));}}
      void repository.runPending(fixture.conversation,body.turn_id).catch(()=>undefined);
      if(fixture.holdInvoke){fixture.invokeWaits++;await new Promise<void>(resolve=>{fixture.releaseInvoke=()=>{fixture.releaseInvoke=undefined;resolve();};});}
      if(fixture.loss)throw new TypeError('Synthetic response loss');
      return Response.json({conversation_id:body.conversation_id,turn_id:body.turn_id},{status:202});
    }
    if(path==='/analyst-conversations'&&method==='GET'){if(fixture.discoveryError)return Response.json({code:'synthetic_denied'},{status:fixture.discoveryError});return Response.json(await repository.list(url.searchParams.get('business_id')??''));}
    if(path==='/analyst-conversations'&&method==='POST'){fixture.conversation=await repository.start(body);window.sessionStorage.setItem('s6-dialogue-conversation',JSON.stringify(fixture.conversation));return Response.json(fixture.conversation,{status:201});}
    if(path.startsWith('/analyst-conversations/')&&fixture.conversation){
      const suffix=path.slice(('/analyst-conversations/'+fixture.conversation.id).length);
      if(suffix==='')return Response.json(await repository.get(fixture.conversation.id));
      if(suffix==='/messages'){
        if(method==='POST'){fixture.messages++;return Response.json(await repository.send(fixture.conversation,body),{status:202});}
        return Response.json(await repository.messages(fixture.conversation));
      }
      if(suffix==='/readiness')return Response.json(await repository.readiness(fixture.conversation));
      if(suffix.startsWith('/resources/'))return Response.json(resourceResponse());
      const match=/^\/turns\/([^/]+)(?:\/(proposal|confirm|cancel|execution-status))?$/.exec(suffix);
      if(match){if(fixture.readError&&method==='GET'){const status=fixture.readError;fixture.readError=0;return Response.json({code:'synthetic_read_failed'},{status});}if(match[2]==='execution-status'){const retained=observedTurn(await repository.turn(fixture.conversation,match[1]));return Response.json(unknownTurns.has(retained.id)?{conversation_id:retained.conversation_id,turn_id:retained.id,turn_revision:retained.revision,execution_state:'unknown',diagnostic_code:'timeout',completed_at:stamp}:await repository.executionStatus(fixture.conversation,retained));}if(match[2]==='proposal')return Response.json(await repository.proposal(fixture.conversation,match[1]));if(match[2]==='confirm'){fixture.confirms++;const before=fixture.confirmStaleRead?await business():undefined;const result=await repository.confirm(fixture.conversation,match[1],body);fixture.businessReadError=fixture.confirmReadError;fixture.confirmReadError=0;fixture.confirmStaleRead=false;staleBusiness=before;return Response.json(result);}if(match[2]==='cancel'){fixture.cancels++;const cancelled=await repository.cancel(fixture.conversation,match[1],body);if(fixture.cancelResponseLoss)throw new TypeError('Synthetic cancellation response loss');return Response.json(observedTurn(cancelled));}return Response.json(observedTurn(await repository.turn(fixture.conversation,match[1])));}
    }
    if(path.startsWith('/businesses/')&&fixture.conversation){
      if(path.endsWith('/readiness'))return Response.json(await repository.readiness(fixture.conversation));
      if(path.includes('/resources/'))return Response.json(resourceResponse());
      if(fixture.businessReadError){const status=fixture.businessReadError;fixture.businessReadError=0;return Response.json({code:'synthetic_business_read_failed'},{status});}
      if(staleBusiness){const saved=staleBusiness;staleBusiness=undefined;return Response.json(saved);}
      return Response.json(await business());
    }
    if(['/businesses','/business-roles','/platform-roles'].includes(path))return Response.json([]);
    return Response.json({code:'fixture_route_unavailable'},{status:404});
  }catch(error){if(error instanceof TypeError)throw error;return Response.json({code:'synthetic_fixture_rejected'},{status:422});}
};
accessToken.accept('synthetic-s6-dialogue-only',600);
if(!window.location.pathname.startsWith('/businesses'))window.history.replaceState({},'', '/businesses/new');
const {BusinessInterview}=await import('../src/features/BusinessWorkspace');
const {BusinessAnalystResume}=await import('../src/features/BusinessAnalystResume');
function FixturePage(){const path=useLocation();return <main style={{padding:24,maxWidth:1262,margin:'0 auto'}}><p>隔离 UI 合成验证；不代表真实模型或数据库。</p>{path.split('?')[0]==='/businesses/new'?<BusinessInterview/>:<><h1>合成业务详情</h1>{fixture.conversation&&<BusinessAnalystResume businessId={fixture.conversation.business_id}/>}<Button onClick={()=>navigate('/businesses/new')}>创建另一业务</Button></>}</main>;}
createRoot(document.getElementById('root')!).render(<FixturePage/>);
