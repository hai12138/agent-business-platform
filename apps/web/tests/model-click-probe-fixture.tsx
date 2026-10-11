/** Browser-only synthetic public transport fixture. No Key, supplier, database or SSO. */
import {createRoot} from 'react-dom/client';
import {useState} from 'react';
import {accessToken} from '../src/data/access';
import {ManualModelProbe} from '../src/features/ManualModelProbe';
import {initialModelConfiguration} from '../src/features/model-provider-presets';
import type {MetadataRecord,ModelConfiguration} from '../src/data/model-governance';
import type {CredentialState} from '../src/data/model-credentials';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';
import '../src/ui/responsive.css';
const id='a8800000-0000-4000-8000-000000000001',gen='a8800000-0000-4000-8000-000000000002';
const row={id,revision:2,selected_revision:2,disabled:false,configuration:initialModelConfiguration()} as MetadataRecord<ModelConfiguration>;
const state={registry_id:id,registry_revision:2,generation:gen,status:'available',test_admission:'unconfigured'} as CredentialState;
const mode=new URLSearchParams(location.search).get('mode');
if(mode==='unsupported')row.configuration.model_id='not-implemented';
const calls:{method:string;path:string}[]=[];
declare global{interface Window{probeFixtureCalls:typeof calls}}
window.probeFixtureCalls=calls;
const nativeFetch=window.fetch.bind(window);
window.fetch=async(input,init)=>{
  const url=new URL(String(input),location.origin);
  if(!url.pathname.startsWith('/api/v1/'))return nativeFetch(input,init);
  const method=init?.method??'GET';calls.push({method,path:url.pathname});
  if(mode==='denied')return Response.json({code:'access_denied'},{status:403});
  if(url.pathname.endsWith('/offer'))return Response.json({offer_hash:'a'.repeat(64),offer:{registry_id:id,registry_revision:2,credential_generation:gen,policy_id:id,policy_revision:1,operator_policy_hash:'b'.repeat(64),protocol:'deepseek-chat/1',endpoint:row.configuration.endpoint,model_id:'deepseek-flash',currency:'USD',max_cost_minor_units:5,attempts:1,expires_at:new Date(Date.now()+60000).toISOString(),probe:'Synthetic connection check'}});
  if(method==='POST'){
    const body=JSON.parse(String(init?.body));
    if(!body.confirmed||body.credential_generation!==gen)throw new Error('invalid fixture request');
    if(mode==='unknown')throw new TypeError('synthetic network loss');
    return Response.json({id:gen,registry_id:id,registry_revision:2,credential_generation:gen,status:'accepted',evidence_kind:null,code:null,attempt_count:0,created_at:new Date().toISOString(),completed_at:null},{status:202});
  }
  return Response.json({id:gen,registry_id:id,registry_revision:2,credential_generation:gen,status:'unknown',evidence_kind:null,code:'connection_test_unknown',attempt_count:1,created_at:new Date().toISOString(),completed_at:new Date().toISOString()});
};
accessToken.accept('synthetic-browser-only',600);
function Fixture(){
  const [expired,setExpired]=useState(false);
  return <main style={{maxWidth:760,margin:'40px auto',padding:24}}><h1>连接探针确认 · 合成验证</h1><ManualModelProbe row={row} state={expired?{...state,status:'expired'}:state} generation={accessToken.snapshot()} allowed={mode!=='permission'}/>{mode==='expired'&&<button onClick={()=>setExpired(true)}>模拟凭据过期</button>}</main>;
}
createRoot(document.getElementById('root')!).render(<Fixture/>);
