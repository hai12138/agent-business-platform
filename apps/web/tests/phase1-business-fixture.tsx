/** Isolated UI transport double. No real API, model, Key, database or acceptance claim. */
import {createRoot} from 'react-dom/client';
import {accessToken} from '../src/data/access';
import {AnalystMockRepository} from '../src/data/analyst-mock';
import {analystPreviewGenerator} from '../src/data/analyst-preview';
import {MockRepository} from '../src/data/mock';
import type {AnalystConversation} from '../src/data/analyst-contract';
import {defaultModelCallSettings,type MetadataRecord,type ModelConfiguration} from '../src/data/model-governance';
import {initialModelConfiguration} from '../src/features/model-provider-presets';
import {BusinessInterview} from '../src/features/BusinessWorkspace';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';

const id=(n:number)=>'a8840000-0000-4000-8000-'+String(n).padStart(12,'0');
const stamp=new Date().toISOString(),owner=id(90);
const model:MetadataRecord<ModelConfiguration>={id:id(1),revision:1,selected_revision:1,disabled:false,configuration:{...initialModelConfiguration(),name:'隔离分析模型',call_settings:{...defaultModelCallSettings}},verification_status:'unverified',credential_status:'unresolved',verified_capabilities:[],runtime_eligible:false,effective:false,actor_id:owner,trace_id:id(91),reason:'Synthetic fixture',created_at:stamp,updated_at:stamp};
const records=new MockRepository(undefined,[]);
const fixture={calls:[] as {path:string;method:string}[],invokes:0,confirms:0,messages:0,ready:true,loss:false,rejectInvoke:false,invalidResourceId:false,holdQualification:false,qualificationWaits:0,releaseQualification:undefined as (()=>void)|undefined,holdInvoke:false,invokeWaits:0,releaseInvoke:undefined as (()=>void)|undefined,conversation:undefined as AnalystConversation|undefined,readBusiness:()=>business(),readReadiness:()=>repository.readiness(fixture.conversation!)};
const repository=new AnalystMockRepository(records,owner,{generate:async job=>{
  if(job.context.conversation_history.filter(m=>m.role==='user').length===1)return {kind:'questions',questions:['请补充需要登记、复核和归档的步骤。']};
  const text=job.context.message.text.startsWith('请根据以下修改')?'登记 → 复核资料 → 归档':'登记 → 复核 → 归档';
  return analystPreviewGenerator.generate({...job,context:{...job.context,message:{...job.context.message,text}}});
}});
declare global{interface Window{phase1BusinessFixture:typeof fixture}}
window.phase1BusinessFixture=fixture;
async function business(){
  if(!fixture.conversation)throw new Error('fixture conversation required');
  const row=await records.get('businesses',fixture.conversation.business_id);
  return {id:row.id,draft_id:row.fields.draft_id,owner_id:owner,revision:row.revision,blueprint:JSON.parse(String(row.fields.s2_blueprint)),created_at:row.fields.analyst_created_at,updated_at:row.updatedAt};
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
      return Response.json({registry_id:model.id,registry_revision:1,credential,test,runtime_eligible:fixture.ready,evidence_kind:'synthetic_transport',diagnostic_code:null});
    }
    if(path.endsWith('/connection-tests/invoke')){
      fixture.invokes++;if(!fixture.conversation||body.conversation_id!==fixture.conversation.id)throw new Error('wrong fixture source');
      if(fixture.rejectInvoke)return Response.json({code:'synthetic_service_unavailable'},{status:503});
      await repository.runPending(fixture.conversation,body.turn_id);
      if(fixture.holdInvoke){fixture.invokeWaits++;await new Promise<void>(resolve=>{fixture.releaseInvoke=()=>{fixture.releaseInvoke=undefined;resolve();};});}
      if(fixture.loss)throw new TypeError('Synthetic response loss');
      return Response.json({conversation_id:body.conversation_id,turn_id:body.turn_id},{status:202});
    }
    if(path==='/analyst-conversations'&&method==='POST'){fixture.conversation=await repository.start(body);return Response.json(fixture.conversation,{status:201});}
    if(path.startsWith('/analyst-conversations/')&&fixture.conversation){
      const suffix=path.slice(('/analyst-conversations/'+fixture.conversation.id).length);
      if(suffix==='')return Response.json(await repository.get(fixture.conversation.id));
      if(suffix==='/messages'){
        if(method==='POST'){fixture.messages++;return Response.json(await repository.send(fixture.conversation,body),{status:202});}
        return Response.json(await repository.messages(fixture.conversation));
      }
      if(suffix==='/readiness')return Response.json(await repository.readiness(fixture.conversation));
      if(suffix.startsWith('/resources/'))return Response.json(resourceResponse());
      const match=/^\/turns\/([^/]+)(?:\/(proposal|confirm))?$/.exec(suffix);
      if(match){if(match[2]==='proposal')return Response.json(await repository.proposal(fixture.conversation,match[1]));if(match[2]==='confirm'){fixture.confirms++;return Response.json(await repository.confirm(fixture.conversation,match[1],body));}return Response.json(await repository.turn(fixture.conversation,match[1]));}
    }
    if(path.startsWith('/businesses/')&&fixture.conversation){
      if(path.endsWith('/readiness'))return Response.json(await repository.readiness(fixture.conversation));
      if(path.includes('/resources/'))return Response.json(resourceResponse());
      return Response.json(await business());
    }
    if(['/businesses','/business-roles','/platform-roles'].includes(path))return Response.json([]);
    return Response.json({code:'fixture_route_unavailable'},{status:404});
  }catch(error){if(error instanceof TypeError)throw error;return Response.json({code:'synthetic_fixture_rejected'},{status:422});}
};
accessToken.accept('synthetic-phase1-only',600);
window.history.replaceState({},'', '/businesses/new');
createRoot(document.getElementById('root')!).render(<main style={{padding:24}}><p>隔离 UI 合成验证；不代表真实模型或数据库。</p><BusinessInterview/></main>);
