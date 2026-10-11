/** Synthetic records/public HTTP only. No SSO, real Key, database or supplier access. */
import {createRoot} from 'react-dom/client';
import {accessToken} from '../src/data/access';
import type {MetadataRecord,ModelConfiguration} from '../src/data/model-governance';
import {RealModelRegistry} from '../src/features/RealModelRegistry';
import {initialModelConfiguration} from '../src/features/model-provider-presets';
import {matchRoute,useLocation} from '../src/ui/router';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';
import '../src/ui/responsive.css';
const id=(n:number)=>'a8810000-0000-4000-8000-'+String(n).padStart(12,'0');
const stamp=new Date().toISOString();
const rows:MetadataRecord<ModelConfiguration>[]=[1,2].map(n=>({id:id(n),revision:2,selected_revision:2,disabled:n===1,configuration:{...initialModelConfiguration(),name:n===1?'第一条已停用模型':'第二条启用模型'},verification_status:'unverified',credential_status:'unresolved',verified_capabilities:[],runtime_eligible:false,effective:false,actor_id:id(90),trace_id:id(91),reason:n===1?'第一条历史记录':'第二条历史记录',created_at:stamp,updated_at:stamp}));
const fixture={rows:JSON.parse(sessionStorage.getItem("synthetic-model-rows")??JSON.stringify(rows)) as typeof rows,calls:[] as {path:string;method:string;body?:Record<string,unknown>}[],holdHistory:false,holdCredential:false,denied:false,held:[] as (()=>void)[],release(){this.held.splice(0).forEach(resolve=>resolve());}};
declare global{interface Window{modelSelectionFixture:typeof fixture}}
window.modelSelectionFixture=fixture;
const nativeFetch=window.fetch.bind(window);
window.fetch=async(input,init)=>{
 const url=new URL(String(input),location.origin);if(!url.pathname.startsWith('/api/v1/'))return nativeFetch(input,init);
 const path=url.pathname.slice('/api/v1/'.length),method=init?.method??'GET',body=init?.body?JSON.parse(String(init.body)):undefined;
 fixture.calls.push({path,method,body});
 if(path==='access/decisions')return Response.json({resource_id:null,...body,subject_id:id(90),subject_type:'human',policy_version:1,decision:fixture.denied?'deny':'allow',decision_code:'synthetic',reason:'Synthetic only',trace_id:id(91),timestamp:stamp});
 if(path==='model-registry'){
  if(method==='POST'){
   const created={...structuredClone(rows[1]),id:id(3),configuration:body.configuration,revision:1,selected_revision:1,reason:body.reason};
   fixture.rows.push(created);sessionStorage.setItem('synthetic-model-rows',JSON.stringify(fixture.rows));return Response.json(created,{status:201});
  }
  return Response.json({items:fixture.rows,next_offset:null});
 }
 const parts=path.split('/'),row=fixture.rows.find(r=>r.id===parts[1]);if(!row)return Response.json({},{status:404});
 if(parts[2]==='enable'){
  if(fixture.denied)return Response.json({code:'access_denied'},{status:403});
  if(!row.disabled||body.expected_revision!==row.revision||body.confirmed!==true)return Response.json({code:'metadata_revision_conflict'},{status:409});
  row.disabled=false;row.revision+=1;row.selected_revision=row.revision;row.reason=body.reason;
  sessionStorage.setItem('synthetic-model-rows',JSON.stringify(fixture.rows));return Response.json(row);
 }
 if(parts[2]==='revisions'){
  const captured=structuredClone(row);if(fixture.holdHistory)await new Promise<void>(resolve=>fixture.held.push(resolve));
  return Response.json({items:[captured],next_offset:null});
 }
 if(parts[2]==='credential'){
  if(row.id===id(3))return Response.json({registry_id:row.id,registry_revision:row.revision,credential_reference:null,generation:null,owner_id:null,status:'missing',expires_at:null,storage:'process_memory',test_admission:'unconfigured'});
  if(fixture.holdCredential)await new Promise<void>(resolve=>fixture.held.push(resolve));
  return Response.json({registry_id:row.id,registry_revision:row.revision,credential_reference:`credential://test-memory/${id(80)}/${id(10+Number(row.id.slice(-1)))}`,generation:id(10+Number(row.id.slice(-1))),owner_id:id(90),status:row.disabled?'unavailable':'available',expires_at:new Date(Date.now()+600000).toISOString(),storage:'process_memory',test_admission:'unconfigured'});
 }
 if(parts[2]==='connection-tests'){
  const generation=id(10+Number(row.id.slice(-1)));
  if(parts[3]==='readiness')return Response.json({schema_version:'model-probe-readiness/1',registry_id:row.id,registry_revision:row.revision,credential_status:'available',credential_expires_at:new Date(Date.now()+600000).toISOString(),ready:false,checks:[['model','ready','ready'],['credential','ready','ready'],['permission','ready','ready'],['runtime','blocked','probe_runtime_not_loaded'],['profile','blocked','probe_profile_missing_or_expired'],['binding','blocked','model_policy_binding_missing'],['egress','blocked','missing_mandatory_policy'],['budget','unknown','budget_not_configured']].map(([key,status,code])=>({key,status,code}))});
  if(parts[3]==='setup-preview')return Response.json({schema_version:'model-probe-setup-preview/1',status:'draft_not_applied',registry_id:row.id,registry_revision:row.revision,credential_generation:generation,endpoint:row.configuration.endpoint,protocol:'deepseek-chat/1',model_id:'deepseek-flash',proposed:body,required_operator_inputs:['qualified_model_and_current_tariff'],writes_model_policy:false,grants_egress:false,dispatches:false});
  if(parts[3]==='offer')return Response.json({offer_hash:'a'.repeat(64),offer:{registry_id:row.id,registry_revision:row.revision,credential_generation:generation,policy_id:id(70),policy_revision:1,operator_policy_hash:'b'.repeat(64),protocol:'deepseek-chat/1',endpoint:row.configuration.endpoint,model_id:'deepseek-flash',currency:'USD',max_cost_minor_units:5,attempts:1,expires_at:new Date(Date.now()+60000).toISOString(),probe:'Synthetic connection check'}});
  return Response.json({id:id(60),registry_id:row.id,registry_revision:row.revision,credential_generation:generation,status:method==='POST'?'accepted':'unknown',evidence_kind:null,code:method==='POST'?null:'connection_test_unknown',attempt_count:method==='POST'?0:1,created_at:stamp,completed_at:null},{status:method==='POST'?202:200});
 }
 if(method==='PUT'||parts[2]==='disable')return Response.json({code:'synthetic_write_disabled'},{status:403});
 return Response.json(row);
};
accessToken.accept('synthetic-selection-only',600);
function Fixture(){const location=useLocation();return <main style={{padding:24}}><RealModelRegistry id={matchRoute('/settings/models/:id',location)?.id}/></main>;}
createRoot(document.getElementById('root')!).render(<Fixture/>);
