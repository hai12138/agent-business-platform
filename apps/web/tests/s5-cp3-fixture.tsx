/** Browser transport boundary double only; never imported by product or delivery code. */
import {createRoot} from 'react-dom/client';
import {App} from '../src/App';
import {accessToken} from '../src/data/access';
import {platform} from '../src/data/service';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';
import '../src/ui/responsive.css';

const id=(number:number)=>'a1100000-0000-4000-8000-'+String(number).padStart(12,'0');
const now='2026-10-04T00:00:00Z';
const source=(configuration:number)=>({configuration_id:id(configuration),configuration_revision:2,agent_id:id(1),agent_version_id:id(configuration+2),agent_hash:(configuration===2?'a':'b').repeat(64)});
const entry=(configuration:number)=>({...source(configuration),name:'精确装配 Agent',description:'仅公共 HTTP 传输替身',capabilities:[]});
const task=(configuration:number)=>({id:id(configuration+4),instance_id:id(configuration+6),engine_task_id:'opaque',node_id:configuration===2?'版本 A 复核':'版本 B 复核',state:'assigned',participants:[],candidate_ids:[],pending_command_id:null,revision:2,error_code:null,created_at:now,updated_at:now});
const summary=(configuration:number)=>({id:id(configuration+6),business_id:id(configuration+20),version_id:id(configuration+22),deployment_id:id(configuration+24),business_name:configuration===2?'版本 A 业务':'版本 B 业务',business_status_id:id(30),business_status_label:'待核实',workflow_state:'running',integration_status:'succeeded',applicant_id:id(1),revision:2,updated_at:now});
const action={action:'approve',enabled:true,confirmation:true,requires_reason:false,requires_input:false,eligible_target_ids:[],failure:null};
const state={holdA:false,held:[] as (()=>void)[],revoked:false,sourceMismatch:false,calls:[] as {path:string;method:string;body?:unknown}[]};
declare global{interface Window{cp3Fixture:typeof state&{release:()=>void;reauthenticate:()=>void}}}
window.cp3Fixture={...state,release:()=>{window.cp3Fixture.held.splice(0).forEach(resolve=>resolve());},reauthenticate:()=>accessToken.recheck()};
const originalFetch=window.fetch.bind(window);
window.fetch=async(input,init)=>{
 const url=new URL(String(input),window.location.origin);if(!url.pathname.startsWith('/api/v1/'))return originalFetch(input,init);
 const path=url.pathname.slice('/api/v1'.length),method=init?.method??'GET';
 const current=window.cp3Fixture;current.calls.push({path:path+url.search,method,body:init?.body?JSON.parse(String(init.body)):undefined});
 if(path==='/access/session')return Response.json({subject_id:id(1),subject_type:'human',policy_version:1});
 if(path==='/conversations')return Response.json([]);
 if(path==='/agent-runtime-entries')return Response.json(Number(url.searchParams.get('offset'))?[]:[entry(2),entry(3),{...entry(3),configuration_id:id(11),agent_id:id(10),name:'别的 Agent'}]);
 const match=path.match(/^\/agent-runtime-configurations\/([^/]+)\/my-work$/);
 if(match){
  const configuration=match[1]===id(2)?2:3,kind=url.searchParams.get('kind');
  const result={...source(configuration),kind,page:{items:kind==='tasks'?[task(configuration)]:[summary(configuration)],next_cursor:null}};
  if(current.revoked)return Response.json({code:'access_denied'},{status:403});
  if(current.sourceMismatch)return Response.json({...result,agent_hash:'f'.repeat(64)});
  if(configuration===2&&current.holdA)await new Promise<void>(resolve=>current.held.push(resolve));
  if(configuration===3&&kind==='tasks'&&!url.searchParams.has('after_id'))return Response.json({...result,page:{items:[],next_cursor:id(4)}});
  return Response.json(result);
 }
 if(path==='/human-tasks')return Response.json({items:[task(2),task(3)],next_cursor:null});
 if(path==='/business-instances')return Response.json({items:[summary(2),summary(3)],next_cursor:null});
 for(const configuration of [2,3]){
  const currentTask=task(configuration),currentSummary=summary(configuration);
  if(path==='/human-tasks/'+currentTask.id+'/interaction')return Response.json({task:currentTask,summary:currentSummary,node_name:currentTask.node_id,fields:[],actions:current.revoked?[]:[action]});
  if(path==='/business-instances/'+currentSummary.id+'/timeline')return Response.json({instance_id:currentSummary.id,events:[],diagnostics:[]});
  if(path==='/business-instances/'+currentSummary.id+'/detail')return Response.json({summary:currentSummary,fields:[],workflow_nodes:[],tasks:[currentTask],next_task_cursor:null});
  if(path==='/human-tasks/'+currentTask.id+'/actions'&&method==='POST')return Response.json({}, {status:403});
 }
 return Response.json({}, {status:404});
};
// Explicit synthetic session exists only in this fixture, never a normal image/default entry.
accessToken.accept('cp3-browser-transport-double-only',3600);
platform.overrides.work='api';platform.overrides.instances='api';
createRoot(document.getElementById('root')!).render(<App/>);
