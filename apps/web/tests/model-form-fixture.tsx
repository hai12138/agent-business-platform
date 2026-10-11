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
const row:MetadataRecord<ModelConfiguration>={id:id(1),revision:1,selected_revision:1,disabled:false,configuration:{...initialModelConfiguration(),name:'Fixture model'},verification_status:'unverified',credential_status:'unresolved',verified_capabilities:[],runtime_eligible:false,effective:false,actor_id:id(90),trace_id:id(91),reason:'Synthetic fixture',created_at:stamp,updated_at:stamp};
const fixture={rows:[] as typeof row[],calls:[] as {path:string;method:string;hasSecret:boolean}[],hasKey:false,passed:false,confirms:0,mode:'pass',persistent:false,runtimeReady:true,revoked:false};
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
  fixture.hasKey ||= !!body.secret;if(body.secret)fixture.revoked=false;
  fixture.rows=[row];return Response.json(row,{status:201});
 }
 if(path.endsWith('/revisions'))return Response.json({items:[row],next_offset:null});
 const credential={registry_id:row.id,registry_revision:row.revision,credential_reference:fixture.hasKey?`credential://${fixture.persistent?'encrypted':'test-memory'}/${id(80)}/${id(10)}`:null,generation:fixture.hasKey?id(10):null,owner_id:fixture.hasKey?id(90):null,status:fixture.revoked?'revoked':fixture.hasKey?'available':'missing',expires_at:fixture.hasKey&&!fixture.persistent?new Date(Date.now()+600000).toISOString():null,storage:fixture.persistent?'encrypted_postgres':'process_memory',test_admission:'unconfigured'};
 if(path.endsWith('/credential/revoke')){fixture.revoked=true;fixture.passed=false;row.revision++;row.selected_revision=row.revision;return Response.json({...credential,status:'revoked',registry_revision:row.revision});}
 if(path.endsWith('/offer')&&!fixture.runtimeReady)return Response.json({code:'probe_runtime_not_loaded'},{status:503});
 if(path.endsWith('/readiness'))return Response.json({schema_version:'model-probe-readiness/1',registry_id:row.id,registry_revision:row.revision,credential_status:credential.status,credential_expires_at:credential.expires_at,ready:false,checks:['model','credential','permission','runtime','profile','binding','egress','budget'].map(key=>({key,status:key==='credential'&&!fixture.hasKey?'blocked':['profile','egress','budget'].includes(key)?'blocked':'ready',code:key==='credential'&&!fixture.hasKey?'credential_missing':key==='profile'?'probe_profile_missing_or_expired':key==='egress'?'missing_mandatory_policy':key==='budget'?'budget_not_configured':'ready'}))});
 const test={id:id(60),registry_id:row.id,registry_revision:row.revision,credential_generation:id(10),status:fixture.mode==='pass'?'passed':'unknown',evidence_kind:fixture.mode==='pass'?'synthetic_transport':null,code:fixture.mode==='pass'?null:'connection_test_unknown',attempt_count:1,created_at:stamp,completed_at:stamp,...(fixture.mode==='pass'?{provider_completion_id:id(60)}:{})};
 if(path.endsWith('/credential'))return Response.json(credential);
 if(path.endsWith('/qualification'))return Response.json({registry_id:row.id,registry_revision:row.revision,credential,test:fixture.passed?test:null,runtime_eligible:fixture.passed&&fixture.mode==='pass',evidence_kind:fixture.passed?test.evidence_kind:null,diagnostic_code:fixture.passed&&fixture.mode!=='pass'?fixture.mode:null});
 if(path.endsWith('/offer'))return Response.json({offer_hash:'a'.repeat(64),offer:{registry_id:row.id,registry_revision:row.revision,credential_generation:id(10),policy_id:id(70),policy_revision:1,operator_policy_hash:'b'.repeat(64),protocol:'deepseek-chat/1',endpoint:row.configuration.endpoint,model_id:row.configuration.model_id,currency:'USD',max_cost_minor_units:5,attempts:1,expires_at:new Date(Date.now()+60000).toISOString(),probe:'Synthetic connection check'}});
 if(path.endsWith('/confirm')){fixture.confirms++;fixture.passed=true;return Response.json(test,{status:202});}
 return Response.json({code:'fixture_route_not_found'},{status:404});
};
accessToken.accept('synthetic-form-only',600);
createRoot(document.getElementById('root')!).render(<main style={{padding:24}}><RealModelRegistry/></main>);
