/** Explicit HTTP transport double. Real Web/H5 Instance components; no engine or provider. */
import {createRoot} from 'react-dom/client';
import {RealUserRuntime} from '../src/features/RealUserRuntime';
import {accessToken} from '../src/data/access';
import {useLocation} from '../src/ui/router';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';
import '../src/ui/responsive.css';
const id=(n:number)=>'a6600000-0000-4000-8000-'+String(n).padStart(12,'0');
accessToken.accept('synthetic-browser-token',3600);
const original=window.fetch.bind(window),now='2026-10-05T00:00:00Z';
type Row=Record<string,unknown>;
const state=JSON.parse(sessionStorage.getItem('fixture.instance-attachment.server')??'{"files":{},"rows":[],"receipts":{},"calls":[]}') as {files:Record<string,Row>;rows:Row[];receipts:Record<string,Row>;calls:Row[]};
const fixture={state,revision:1,terminal:false,otherCreator:false,loseUpload:true,loseAttach:true,loseRemove:false,revoked:false,otherActor:false,changed:()=>accessToken.clear()};
Object.assign(window,{instanceAttachmentFixture:fixture});
const save=()=>sessionStorage.setItem('fixture.instance-attachment.server',JSON.stringify(state));
window.fetch=async(input,init)=>{
 const url=new URL(String(input),window.location.origin);if(!url.pathname.startsWith('/api/v1/'))return original(input,init);
 const path=url.pathname.slice('/api/v1'.length),method=init?.method??'GET',body=init?.body?path==='/platform-user-account-labels'?String(init.body):JSON.parse(String(init.body)):{};
 state.calls.push({path,method});save();
 if(path==='/access/session')return Response.json({subject_id:fixture.otherActor?id(9):id(1),subject_type:'human',policy_version:1});
 const accountHeaders={'Cache-Control':'no-store','Pragma':'no-cache'};
 if(fixture.revoked)return Response.json(path==='/platform-user-account-labels'?{code:'permission_denied'}:{}, {status:403,...(path==='/platform-user-account-labels'?{headers:accountHeaders}:{})});
 if(path==='/platform-user-account-labels'){
   const ids=url.searchParams.getAll('user_id');
   const valid=method==='GET'&&init?.body==null&&ids.length>=1&&ids.length<=10
     &&new Set(ids).size===ids.length&&[...url.searchParams.keys()].every(key=>key==='user_id')
     &&ids.every(value=>/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value));
   if(!valid)return Response.json({code:'invalid_request'},{status:422,headers:accountHeaders});
   if(ids.some(value=>![id(1),id(9)].includes(value)))return Response.json({code:'permission_denied'},{status:403,headers:accountHeaders});
   return Response.json({items:ids.map(platform_user_id=>({platform_user_id,
     username:platform_user_id===id(1)?'Synthetic attachment owner':'Synthetic attachment applicant',status:'available'}))},
     {headers:accountHeaders});
 }
 const contextId=path.split('/')[2];
 const summary={id:contextId,business_id:id(4),version_id:id(5),deployment_id:id(6),business_name:'实例附件验证',business_status_id:id(7),business_status_label:'已受理',workflow_state:fixture.terminal?'completed':'running',integration_status:'succeeded',applicant_id:id(9),revision:fixture.revision,updated_at:now};
 if(/^\/business-instances\/[\w-]+$/.test(path))return Response.json(summary);
 if(path.endsWith('/detail'))return Response.json({summary,fields:[],workflow_nodes:[],tasks:[],next_task_cursor:null});
 if(path.endsWith('/timeline'))return Response.json({instance_id:contextId,events:[],diagnostics:[]});
 if(path.endsWith('/messages'))return Response.json([]);
 if(path==='/content-capabilities')return Response.json({media_types:['text/plain','text/markdown'],file_max_bytes:2097152,request_max_bytes:3145728,stored_bytes_limit:67108864,max_sources:20,processing_available:false,retrieval_available:false,publication_available:false,blockers:[]});
 if(path==='/files'&&method==='POST'){
   const fileId=id(10+Object.keys(state.files).length);state.files[fileId]={id:fileId,owner_id:id(1),name:body.name,environment:'TEST',media_type:body.media_type,byte_length:atob(body.content_base64).length,sha256:'a'.repeat(64),disabled:false,created_at:now,trace_id:id(1)};
   const receipt={operation:'file.create',idempotency_key:body.idempotency_key,resource_id:fileId,target_id:fileId,accepted_revision:null,event_id:id(1),created_at:now};state.receipts[body.idempotency_key]=receipt;save();if(fixture.loseUpload){fixture.loseUpload=false;throw new TypeError('synthetic response loss');}return Response.json(receipt);
 }
 if(path.startsWith('/content-command-receipts/'))return Response.json(state.receipts[path.split('/').at(-1)!]??{}, {status:state.receipts[path.split('/').at(-1)!]?200:404});
 if(path.startsWith('/files/'))return Response.json(state.files[path.split('/')[2]]??{}, {status:state.files[path.split('/')[2]]?200:404});
 const context=path.split('/')[2];
 if(path.endsWith('/attachments')&&method==='GET')return Response.json({items:state.rows.filter(row=>row.instance_id===context),next_offset:null});
 if(path.endsWith('/attachments')&&method==='POST'){
   let row=state.rows.find(row=>row.instance_id===context&&row.file_id===body.file_id);
   if(!row){row={id:id(100+state.rows.length),instance_id:context,creator_id:fixture.otherCreator?id(9):id(1),business_id:id(4),business_version_id:id(5),business_hash:'b'.repeat(64),file_id:body.file_id,file_sha256:'a'.repeat(64),purpose:body.purpose,revision:1,state:'attached',created_at:now,removed_at:null};state.rows.push(row);}
   const receipt={operation:'attach',idempotency_key:body.idempotency_key,instance_id:context,attachment_id:row.id,accepted_revision:1,event_id:id(1),created_at:now};state.receipts[body.idempotency_key]=receipt;save();if(fixture.loseAttach){fixture.loseAttach=false;throw new TypeError('synthetic response loss');}return Response.json(receipt);
 }
 if(path.includes('/attachment-receipts/'))return Response.json(state.receipts[path.split('/').at(-1)!]??{}, {status:state.receipts[path.split('/').at(-1)!]?200:404});
 if(path.endsWith('/remove')&&method==='POST'){
   const row=state.rows.find(row=>row.id===path.split('/').at(-2)&&row.instance_id===context);if(!row)return Response.json({}, {status:404});row.state='removed';row.revision=2;row.removed_at=now;
   const receipt={operation:'remove',idempotency_key:body.idempotency_key,instance_id:context,attachment_id:row.id,accepted_revision:2,event_id:id(1),created_at:now};state.receipts[body.idempotency_key]=receipt;save();if(fixture.loseRemove)throw new TypeError('synthetic response loss');return Response.json(receipt);
 }
 if(path.endsWith('/content'))return new Response('browser note',{headers:{'Content-Type':'application/octet-stream'}});
 return Response.json({}, {status:404});
};
function Fixture(){const location=useLocation(),params=new URLSearchParams(location.split('?')[1]);return <RealUserRuntime instanceId={params.get('instance')??id(2)} mobile={params.has('mobile')}/>;}
createRoot(document.getElementById('root')!).render(<Fixture/>);
