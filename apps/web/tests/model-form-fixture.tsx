/** Synthetic browser-only form evidence. No credential persistence or real API fallback. */
import {createRoot} from 'react-dom/client';
import {accessToken} from '../src/data/access';
import {defaultModelCallSettings,type MetadataRecord,type ModelConfiguration} from '../src/data/model-governance';
import {RealModelRegistry} from '../src/features/RealModelRegistry';
import {initialModelConfiguration} from '../src/features/model-provider-presets';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';
const id=(n:number)=>'a8820000-0000-4000-8000-'+String(n).padStart(12,'0');
const stamp=new Date().toISOString();
const fault=new URLSearchParams(location.search).get('fault')==='lost-confirm'?'lost-confirm':null;
const row:MetadataRecord<ModelConfiguration>={id:id(1),revision:1,selected_revision:1,disabled:false,configuration:{...initialModelConfiguration(),name:'Fixture model'},verification_status:'unverified',credential_status:'unresolved',verified_capabilities:[],runtime_eligible:false,effective:false,actor_id:id(90),trace_id:id(91),reason:'Synthetic fixture',created_at:stamp,updated_at:stamp};
const fixture={rows:[] as typeof row[],calls:[] as {path:string;method:string;hasSecret:boolean}[],hasKey:false,savedKey:'',passed:false,confirms:0,pollReads:0,revealReads:0,revealDelayMs:0,statusDelayMs:0,statusMode:'stored' as 'stored'|'rejected'|'403'|'404'|'featureoff'|'nonowner',mode:'pass',persistent:true,runtimeReady:true,revoked:false,replaceSession:()=>accessToken.accept('synthetic-replacement-session',600)};
declare global{interface Window{modelFormFixture:typeof fixture}}
window.modelFormFixture=fixture;
const nativeFetch=window.fetch.bind(window);
window.fetch=async(input,init)=>{
 const url=new URL(String(input),location.origin);if(!url.pathname.startsWith('/api/v1/'))return nativeFetch(input,init);
 const path=url.pathname.slice('/api/v1/'.length),method=init?.method??'GET',body=init?.body?JSON.parse(String(init.body)):undefined;
 fixture.calls.push({path,method,hasSecret:!!body?.secret});
 if(path==='model-registry')return Response.json({items:fixture.rows,next_offset:null});
 if(path==='model-registry/configuration'||path.endsWith('/configuration')){
  const changed=JSON.stringify(body.configuration)!==JSON.stringify(row.configuration)||!!body.secret;
  row.configuration={...body.configuration,call_settings:body.configuration.call_settings??row.configuration.call_settings??{...defaultModelCallSettings}};if(changed)fixture.passed=false;
  if(fixture.rows.length&&changed)row.revision++;row.selected_revision=row.revision;
  fixture.hasKey ||= !!body.secret;if(body.secret){fixture.revoked=false;fixture.savedKey=body.secret;}
  if(fixture.hasKey)row.configuration.credential_reference=`credential://encrypted/${id(80)}/${id(10+row.revision)}`;
  fixture.rows=[row];return Response.json(row,{status:201});
 }
 if(path.endsWith('/revisions'))return Response.json({items:[row],next_offset:null});
 const generation=id(10+row.revision);
 const credential={registry_id:row.id,registry_revision:row.revision,credential_reference:fixture.hasKey?`credential://${fixture.persistent?'encrypted':'test-memory'}/${id(80)}/${generation}`:null,generation:fixture.hasKey?generation:null,owner_id:fixture.hasKey?id(90):null,status:fixture.revoked?'revoked':fixture.hasKey?'available':'missing',expires_at:fixture.hasKey&&!fixture.persistent?new Date(Date.now()+600000).toISOString():null,storage:fixture.persistent?'encrypted_postgres':'process_memory',test_admission:'provider'};
 if(path.endsWith('/credential/reveal-status')){
  if(fixture.statusDelayMs)await new Promise(resolve=>setTimeout(resolve,fixture.statusDelayMs));
  if(fixture.statusMode==='rejected')throw new Error('synthetic status request failed');
  if(fixture.statusMode==='403'||fixture.statusMode==='404')return Response.json({code:'synthetic_denial'},{status:Number(fixture.statusMode)});
  return Response.json({registry_id:row.id,registry_revision:row.revision,generation:credential.generation,status:fixture.hasKey?'stored':'missing',feature_enabled:fixture.statusMode!=='featureoff',reveal_allowed:fixture.hasKey&&fixture.statusMode==='stored'});
 }
 if(path.endsWith('/credential/reveal')){fixture.revealReads++;if(fixture.revealDelayMs)await new Promise(resolve=>setTimeout(resolve,fixture.revealDelayMs));return Response.json({registry_id:row.id,registry_revision:row.revision,generation,secret:fixture.savedKey});}
 if(path.endsWith('/credential/revoke')){fixture.revoked=true;fixture.passed=false;row.revision++;row.selected_revision=row.revision;return Response.json({...credential,status:'revoked',registry_revision:row.revision});}
 if(path.endsWith('/offer')&&!fixture.runtimeReady)return Response.json({code:'probe_runtime_not_loaded'},{status:503});
 if(path.endsWith('/readiness'))return Response.json({schema_version:'model-probe-readiness/1',registry_id:row.id,registry_revision:row.revision,credential_status:credential.status,credential_expires_at:credential.expires_at,ready:false,checks:['model','credential','permission','runtime','profile','binding','egress','budget'].map(key=>({key,status:key==='credential'&&!fixture.hasKey?'blocked':['profile','egress','budget'].includes(key)?'blocked':'ready',code:key==='credential'&&!fixture.hasKey?'credential_missing':key==='profile'?'probe_profile_missing_or_expired':key==='egress'?'missing_mandatory_policy':key==='budget'?'budget_not_configured':'ready'}))});
 const finished=fixture.pollReads>=2;
 const testId=id(60+fixture.confirms);
 const test={id:testId,registry_id:row.id,registry_revision:row.revision,credential_generation:generation,status:finished?fixture.mode==='pass'?'passed':'unknown':fixture.pollReads?'unknown':'accepted',evidence_kind:finished&&fixture.mode==='pass'?'synthetic_transport':null,code:finished&&fixture.mode!=='pass'?'connection_test_unknown':null,attempt_count:fixture.pollReads?1:0,created_at:stamp,completed_at:finished?stamp:null,...(finished&&fixture.mode==='pass'?{provider_completion_id:testId}:{})};
 if(path.endsWith('/credential'))return Response.json(credential);
 if(path.endsWith('/qualification')){if(fixture.passed)fixture.pollReads++;const latest={...test,status:fixture.pollReads>=2?fixture.mode==='pass'?'passed':'unknown':fixture.pollReads?'unknown':'accepted',attempt_count:fixture.pollReads?1:0,completed_at:fixture.pollReads>=2?stamp:null,code:fixture.pollReads>=2&&fixture.mode==='unknown'?'connection_test_unknown':null,evidence_kind:fixture.pollReads>=2&&fixture.mode==='pass'?'synthetic_transport':null,...(fixture.pollReads>=2&&fixture.mode==='pass'?{provider_completion_id:testId}:{})};return Response.json({registry_id:row.id,registry_revision:row.revision,credential,test:fixture.passed?latest:null,runtime_eligible:fixture.passed&&fixture.pollReads>=2&&fixture.mode==='pass',evidence_kind:fixture.passed?latest.evidence_kind:null,diagnostic_code:fixture.passed&&fixture.pollReads>=2&&fixture.mode!=='pass'?'unknown':null});}
 if(path.endsWith('/offer'))return Response.json({offer_hash:'a'.repeat(64),offer:{registry_id:row.id,registry_revision:row.revision,credential_generation:generation,policy_id:id(70),policy_revision:1,operator_policy_hash:'b'.repeat(64),protocol:'deepseek-chat/1',endpoint:row.configuration.endpoint,model_id:row.configuration.model_id,currency:'USD',max_cost_minor_units:5,attempts:1,expires_at:new Date(Date.now()+60000).toISOString(),probe:'Synthetic connection check'}});
 if(path.endsWith('/confirm')){fixture.confirms++;fixture.passed=true;fixture.pollReads=0;if(fault==='lost-confirm')throw new TypeError('synthetic lost confirmation receipt');return Response.json({...test,id:id(60+fixture.confirms),status:'accepted',attempt_count:0,completed_at:null,evidence_kind:null,code:null},{status:202});}
 return Response.json({code:'fixture_route_not_found'},{status:404});
};
accessToken.accept('synthetic-form-only',600);
createRoot(document.getElementById('root')!).render(<main style={{padding:24}}><RealModelRegistry/></main>);
