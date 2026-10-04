/** Transport double only. Never part of the product entry, credentials or model integration. */
import {createRoot} from 'react-dom/client';
import {App} from '../src/App';
import {accessToken} from '../src/data/access';
import type {MetadataRecord,ModelConfiguration,PolicyConfiguration} from '../src/data/model-governance';
import {platform} from '../src/data/service';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';
import '../src/ui/responsive.css';

const id=(n:number)=>'a6600000-0000-4000-8000-'+String(n).padStart(12,'0');
const stamp='2026-10-04T00:00:00Z';
const record=(n:number,configuration:ModelConfiguration|PolicyConfiguration):MetadataRecord=>({id:id(n),revision:1,selected_revision:1,configuration,disabled:false,verification_status:'unverified',credential_status:'unresolved',verified_capabilities:[],runtime_eligible:false,effective:false,actor_id:id(90),trace_id:id(91),reason:'初始草稿',created_at:stamp,updated_at:stamp});
const model=record(1,{name:'S6 已保存模型',provider:'metadata',model_id:'synthetic-only',endpoint:'https://model.example.test/v1',type:'Chat',location:'cloud',environment:'TEST',credential_reference:null});
const policy=record(2,{name:'平台 Runtime 父策略',scope:'platform',pool:'agent_runtime',environment:'TEST',agent_id:null,parent_policy:null,bindings:{fast:{resource_id:id(1),version:'1'}},limits:{concurrency:2,timeout_seconds:30,daily_tokens:1000},data_location:'cloud',cloud_fallback:false});
const persisted=JSON.parse(sessionStorage.getItem('s6-transport-only')??'null') as MetadataRecord[]|null;
const state={rows:persisted??[model,policy],revoked:false,conflict:false,hold:false,held:[] as (()=>void)[],calls:[] as {path:string;method:string;body?:unknown}[],recheck:()=>accessToken.recheck(),release:()=>{state.held.splice(0).forEach(fn=>fn());}};
declare global {interface Window {s6MetadataFixture:typeof state}}
window.s6MetadataFixture=state;
const originalFetch=window.fetch.bind(window);
window.fetch=async(input,init)=>{
  const url=new URL(String(input),location.origin);if(!url.pathname.startsWith('/api/v1/'))return originalFetch(input,init);
  const path=url.pathname.slice('/api/v1/'.length),method=init?.method??'GET',body=init?.body?JSON.parse(String(init.body)):undefined;
  state.calls.push({path:path+url.search,method,body});
  if(path==='access/session')return Response.json({subject_id:id(90),subject_type:'human',policy_version:1});
  if(path.startsWith('agents/'))return Response.json({id:path.split('/')[1],revision:1,configuration:{name:'精确 S6 Agent',description:'',instruction:'',model_policy:null,publication_ids:[],extra_knowledge:[],channel_intent:['web','h5'],router:{mode:'authorized_intent',ambiguous:'clarify',no_match:'clarify'}},created_by:id(90),created_at:stamp,updated_at:stamp});
  const parts=path.split('/'),kind=parts[0],identity=parts[1];
  if(!['model-registry','model-policies'].includes(kind))return Response.json({}, {status:404});
  if(state.hold&&method==='GET')await new Promise<void>(resolve=>state.held.push(resolve));
  if(state.revoked)return Response.json({code:'access_denied'}, {status:403});
  const rows=state.rows.filter(row=>kind==='model-policies'?'scope'in row.configuration:!('scope'in row.configuration));
  const row=rows.find(row=>row.id===identity);
  if(method==='GET'){
    if(!identity)return Response.json({items:rows,next_offset:null});
    if(!row)return Response.json({}, {status:404});
    if(parts[2]==='revisions')return Response.json({items:[row],next_offset:null});
    if(parts[2]==='constraint-projection')return Response.json({policy_id:row.id,revision:row.revision,parent_policy:(row.configuration as PolicyConfiguration).parent_policy,limits:(row.configuration as PolicyConfiguration).limits,reasons:['draft_not_effective','models_unverified'],runtime_eligible:false,effective:false});
    return Response.json(row);
  }
  if(state.conflict||row&&body.expected_revision!==row.revision){state.conflict=false;return Response.json({}, {status:409});}
  let saved:MetadataRecord;
  if(row){saved={...row,revision:row.revision+1,selected_revision:row.revision+1,configuration:body.configuration??row.configuration,reason:body.reason,disabled:parts[2]==='disable'||row.disabled};state.rows=state.rows.map(value=>value.id===row.id?saved:value);}
  else{saved=record(10+state.rows.length,body.configuration);saved.reason=body.reason;state.rows.push(saved);}
  sessionStorage.setItem('s6-transport-only',JSON.stringify(state.rows));
  return Response.json(saved,{status:row?200:201});
};
accessToken.accept('s6-browser-transport-double-only',3600);
platform.overrides.models='api';platform.overrides.policies='api';platform.overrides.agents='api';
createRoot(document.getElementById('root')!).render(<App/>);
