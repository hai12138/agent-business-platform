/** Explicit transport double; production Business detail, comparison and readiness components. */
import {createRoot} from 'react-dom/client';
import {BusinessDetail} from '../src/features/BusinessDetailWorkspace';
import {accessToken} from '../src/data/access';
import {useLocation} from '../src/ui/router';
import type {BusinessBlueprint,Configuration} from '../src/data/business-modeling-contract';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';
import '../src/ui/responsive.css';
const id=(n:number)=>'a6700000-0000-4000-8000-'+String(n).padStart(12,'0');
const now='2026-10-05T00:00:00Z',reference=(version='v2')=>({resource_id:id(10),version});
const config=(old=false):Configuration=>({plugins:[{plugin:reference(),credential:reference('credential-1'),settings:[{name:'enabled',value:false},{name:'limit',value:old?1:0}]}],triggers:[{name:'Morning',kind:'schedule',event_name:null,schedule:'0 9 * * *',timezone:old?'UTC':'Asia/Shanghai'}],sla:[{node_id:'review',deadline_minutes:60,calendar:reference(old?'calendar-1':'calendar-2')}],notifications:[{event_name:'done',channel:reference(old?'channel-1':'channel-2'),message:'Saved'}],metrics:[{id:id(11),name:'Total',aggregate:old?'count':'sum',field_id:null}],views:[{id:id(12),name:'Inbox',field_ids:['amount'],status_ids:[old?'new':'closed']}]});
const blueprint=(business:string,old=false):BusinessBlueprint=>({schema_version:'1',metadata:{name:business===id(1)?'证据业务 A':'证据业务 B',purpose:'限定页面检查'},workflow:null,fields:[],ui_fields:[],rules:[],statuses:[],transitions:[],requirements:[],bindings:[],configuration:config(old),capabilities:[],permission_policies:[]});
const dto=(business:string)=>({id:business,draft_id:business,owner_id:id(9),revision:2,blueprint:blueprint(business),created_at:now,updated_at:now});
const ready=(business:string)=>({facts:[{key:'configuration/plugins',state:'Conflict',detail:business===id(1)?'A 精确版本冲突':'B 精确版本冲突',mandatory:true,requirement_state:null},{key:'configuration/plugins',state:'MissingDependency',detail:'Shared path without per-resource identity',mandatory:true,requirement_state:null}],design_ready:true,test_ready:false,production_ready:false,evidence_origin:'synthetic'});
const deps=[{kind:'plugin',...reference(),path:'configuration/plugins'},{kind:'plugin',...reference('other-version'),path:'configuration/plugins'},{kind:'credential',...reference('credential-1'),path:'configuration/credentials'}];
const fixture={calls:[] as {path:string;method:string}[],deny:false,failVersions:false,loseDependencies:false,holdVersions:false,holdDependencies:false,stale:false,empty:false,pending:[] as (()=>void)[],recheck:()=>accessToken.recheck(),release:()=>{fixture.pending.splice(0).forEach(fn=>fn());}};
Object.assign(window,{pluginPageFixture:fixture});
accessToken.accept('synthetic-plugin-page-token',3600);
const original=window.fetch.bind(window);
window.fetch=async(input,init)=>{
 const url=new URL(String(input),location.origin);if(!url.pathname.startsWith('/api/v1/'))return original(input,init);
 const path=url.pathname.slice('/api/v1'.length),method=init?.method??'GET';fixture.calls.push({path,method});
 if(method!=='GET')throw new Error('Read-only fixture prohibits writes');
 if(fixture.deny)return Response.json({}, {status:403});
 if(path==='/businesses')return Response.json([dto(id(1)),dto(id(2))]);
 const business=path.split('/')[2];
 if(path.endsWith('/readiness'))return Response.json(ready(business));
 if(path.endsWith('/dependencies')){if(fixture.loseDependencies)throw new TypeError('synthetic response loss');const result=fixture.empty?[]:deps;if(fixture.holdDependencies)await new Promise<void>(resolve=>fixture.pending.push(resolve));return Response.json(result);}
 if(path.endsWith('/versions')){
  if(fixture.failVersions)return Response.json({}, {status:503});
  const result=[{id:id(business===id(1)?21:22),business_id:business,revision:1,status:'Frozen',integrity_hash:'a'.repeat(64),frozen_at:now,actor_id:id(9),trace_id:id(9),blueprint:blueprint(business,true),dependencies:deps,readiness:ready(business)}];
  if(fixture.holdVersions)await new Promise<void>(resolve=>fixture.pending.push(resolve));return Response.json(result);
 }
 if(path.includes('/resources/'))return Response.json({state:'missing_dependency',resource:null,candidates:[]});
 if(path.endsWith('/proposals')||path.endsWith('/revisions'))return Response.json([]);
 if(/^\/businesses\/[\w-]+$/.test(path))return Response.json({...dto(business),revision:fixture.stale?3:2});
 throw new Error('Unhandled fixture route '+path);
};
function Fixture(){const route=useLocation();const business=new URLSearchParams(route.split('?')[1]).get('business')??id(1);return <main style={{padding:20}}><BusinessDetail id={business} view="versions"/></main>;}
createRoot(document.getElementById('root')!).render(<Fixture/>);
