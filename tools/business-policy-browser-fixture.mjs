import assert from 'node:assert/strict';
import fixture from './silent-renewal-api-fixture.cjs';
import {createCatalogScenario} from './catalog-browser-fixture.mjs';
const {IDS}=fixture,json=(status,body)=>({status,contentType:'application/json',body:JSON.stringify(body)}),stamp='2026-10-25T00:00:00Z';
export function createPolicyScenario(){
 const catalog=createCatalogScenario(),base=catalog.base+'/permission-policies',role='a9250000-0000-4000-8000-000000000001';
 const definition={name:'策略原名（合成）',resource_type:'business_capability',action:'query',any_of_roles:[{resource_id:role,version:stamp}],scope:'self_owned',resource_ids:[]};
 let head={id:IDS.policy,business_id:IDS.business,current_version:1,enabled:false,etag:1},versions=[{policy_id:IDS.policy,business_id:IDS.business,version:1,definition,created_by:IDS.human1,created_at:stamp}],attempts=0,writes=0,next='success';
 const receipts=new Map(),reads=[];
 const paths=[...catalog.paths,'/api/v1'+base,...['', '/versions','/versions/1','/versions/2','/impact','/revisions','/enable','/disable'].map(s=>'/api/v1'+base+'/'+IDS.policy+s),...['business_role','business_permission_policy'].map(kind=>'/api/v1'+catalog.base+'/resources/'+kind)];
 function handle(input){
  const {method,apiPath,params,body}=input;
  if(method==='GET'){
   reads.push(apiPath);
   if(apiPath===catalog.base+'/resources/business_role')return json(200,{state:'candidate',resource:null,candidates:[{id:role,kind:'business_role',name:'业务角色（合成）',version:stamp,usable:true,published:false,evidence_origin:'authoritative'}]});
   if(apiPath===catalog.base+'/resources/business_permission_policy')return json(200,{state:'candidate',resource:null,candidates:head.enabled?[{id:head.id,kind:'business_permission_policy',name:versions.at(-1).definition.name,version:String(head.current_version),usable:true,published:false,evidence_origin:'authoritative'}]:[]});
   if(apiPath===base)return json(200,{items:params.get('query')==='无匹配'?[]:[{head,name:versions.at(-1).definition.name}],limit:20,offset:Number(params.get('offset')),next_offset:null});
   if(apiPath===base+'/'+head.id)return json(200,{head,selected:versions.at(-1)});
   if(apiPath===base+'/'+head.id+'/versions')return json(200,{items:[...versions].reverse(),limit:20,offset:Number(params.get('offset')),next_offset:null});
   if(apiPath.startsWith(base+'/'+head.id+'/versions/'))return json(200,{head,selected:versions[Number(apiPath.split('/').at(-1))-1]});
   if(apiPath===base+'/'+head.id+'/impact')return json(200,{head,items:[],limit:20,offset:Number(params.get('offset')),next_offset:null});
   if(apiPath.startsWith(base+'/commands/')){const r=receipts.get(apiPath.split('/').at(-1));return r?json(200,r):json(404,{detail:{code:'policy_not_found',message:'unavailable'}});}
  }
  if(method==='POST'&&apiPath.startsWith(base)){
   attempts++;const outcome=next;next='success';if(outcome==='conflict'){head={...head,etag:head.etag+1};return json(409,{detail:{code:'policy_etag_conflict',message:'changed'}});}
   const operation=apiPath===base?'create':apiPath.endsWith('/revisions')?'revise':apiPath.split('/').at(-1);assert(['create','revise','enable','disable'].includes(operation));
   assert.deepEqual(Object.keys(body).sort(),['expected_etag','idempotency_key',operation==='create'||operation==='revise'?'definition':'confirmed'].sort());
   assert.equal(body.expected_etag,operation==='create'?0:head.etag);assert(!receipts.has(body.idempotency_key));
   if(operation==='create'){head={...head,etag:1,enabled:false,current_version:1};versions=[];}
   else head={...head,etag:head.etag+1,...(operation==='revise'?{current_version:head.current_version+1}:{enabled:operation==='enable'})};
   if(operation==='create'||operation==='revise')versions.push({policy_id:head.id,business_id:head.business_id,version:head.current_version,definition:body.definition,created_by:IDS.human1,created_at:stamp});
   const receipt={idempotency_key:body.idempotency_key,business_id:head.business_id,policy_id:head.id,operation,definition_version:head.current_version,head_etag:head.etag,enabled:head.enabled,actor_id:IDS.human1,applied_at:stamp};receipts.set(body.idempotency_key,receipt);writes++;
   return outcome==='unknown'?{networkError:true}:json(operation==='create'?201:200,receipt);
  }
  return catalog.handle(input);
 }
 return {paths,spaPaths:catalog.spaPaths,base,handle,next(outcome){assert(['unknown','conflict','success'].includes(outcome));next=outcome;},snapshot:()=>({attempts,writes,head:structuredClone(head),versions:structuredClone(versions),reads:[...reads],receipts:[...receipts.keys()]})};
}
/** UI-only decision seam. Real authority is tested separately through the owned formal API. */
export async function syntheticPolicyDecisions(h){
 await h.context.route('**/api/v1/access/decisions',async route=>{
  const b=route.request().postDataJSON();if(!['business_policy_management','business_definition'].includes(b.resource_type))return route.fallback();
  assert.equal(b.resource_id,IDS.business);assert(['read','create','update','enable','disable','propose','confirm','bind'].includes(b.action));
  await route.fulfill(json(200,{subject_id:IDS.human1,subject_type:'human',policy_version:1,...b,decision:'allow',decision_code:'policy_allow',reason:'合成 UI 测试',trace_id:IDS.trace,timestamp:stamp}));
 });
}
