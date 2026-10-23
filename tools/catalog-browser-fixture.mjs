import assert from 'node:assert/strict';
import fixture from './silent-renewal-api-fixture.cjs';
const {IDS}=fixture,base='/businesses/'+IDS.business,stamp='2026-10-23T00:00:00Z';
const id=n=>'a9010000-0000-4000-8000-'+String(n).padStart(12,'0');
const json=(status,value)=>({status,contentType:'application/json',body:JSON.stringify(value)});
const exact=(value,keys)=>value&&typeof value==='object'&&Object.keys(value).sort().join(',')===[...keys].sort().join(',');
export function createCatalogScenario(){
 const needs=['model','data_egress_policy'].map((kind,i)=>({id:id(i+1),kind,description:kind==='model'?'业务分析使用的模型（合成）':'业务数据出域约束（合成）',source_node_id:null,origin:'business_interview',mandatory:true,confirmed:true}));
 const candidate=(kind,identity,name,version)=>({id:identity,kind,name,version,usable:true,published:false,coverage:[],validity_verified:false,access_verified:false,evidence_origin:'authoritative'});
 const catalogs={model:[candidate('model',IDS.model,'业务分析模型（合成）','3'),candidate('model',id(9),'另一个模型（合成）','7')],data_egress_policy:[candidate('data_egress_policy',IDS.policy,'出域策略 '+IDS.policy,'4')]};
 const paths=['/businesses','/analyst-conversations',base,...['proposals','revisions','versions','dependencies','readiness','bindings'].map(s=>base+'/'+s),...['model','data_egress_policy','data_source','knowledge_asset'].map(k=>base+'/resources/'+k)].map(p=>'/api/v1'+p);
 let row,attempts=0,writes=0,next='success';const reads={};
 function handle({method,apiPath,params,body,data}){
  if(!row){row=structuredClone(data.routes.get(base));row.revision=2;row.blueprint.metadata={name:'目录绑定业务（合成）',purpose:'检查已有资源显式引用'};row.blueprint.requirements=needs;}
  if(method==='GET'){
   reads[apiPath]=(reads[apiPath]??0)+1;
   if(apiPath==='/businesses'&&!params.size)return json(200,[row]);
   if(apiPath==='/analyst-conversations'&&params.size===1&&params.get('business_id')===IDS.business)return json(200,[]);
   if(apiPath===base&&!params.size)return json(200,row);
   if([base+'/proposals',base+'/versions'].includes(apiPath)&&!params.size)return json(200,[]);
   if(apiPath===base+'/revisions'&&!params.size)return json(200,[{business_id:row.id,number:row.revision,blueprint:row.blueprint,created_at:stamp}]);
   if(apiPath===base+'/dependencies'&&!params.size)return json(200,row.blueprint.bindings.map(b=>({kind:needs.find(n=>n.id===b.requirement_id).kind,...b.reference,path:'requirement/'+b.requirement_id})));
   if(apiPath===base+'/readiness'&&!params.size)return json(200,{facts:needs.map(n=>({key:'requirement/'+n.id,state:row.blueprint.bindings.some(b=>b.requirement_id===n.id)?'Ready':'MissingDependency',detail:n.description,mandatory:true,requirement_state:null})),design_ready:false,test_ready:false,production_ready:false,evidence_origin:'synthetic'});
   if(apiPath.startsWith(base+'/resources/')&&params.size===1&&params.has('query')){
    const kind=apiPath.split('/').at(-1),query=params.get('query').toLowerCase();
    const candidates=(catalogs[kind]??[]).filter(r=>(r.name+' '+r.id).toLowerCase().includes(query));
    return json(200,{state:candidates.length===0?'missing_dependency':candidates.length===1?'candidate':'ambiguous_candidate',candidates,resource:null});
   }
  }
  if(method==='POST'&&apiPath===base+'/bindings'&&!params.size){
   attempts++;const outcome=next;next='success';
   const need=needs.find(n=>n.id===body?.requirement_id),selected=need&&catalogs[need.kind].find(r=>r.id===body.resource_id&&r.version===body.version);
   if(outcome==='conflict'||!exact(body,['expected_revision','requirement_id','resource_id','version'])||body.expected_revision!==row.revision||!need?.confirmed||!selected)return json(409,{error:'revision_conflict'});
   row={...row,revision:row.revision+1,updated_at:stamp,blueprint:{...row.blueprint,bindings:[...row.blueprint.bindings.filter(b=>b.requirement_id!==need.id),{requirement_id:need.id,reference:{resource_id:selected.id,version:selected.version},confirmed_by:IDS.human1,confirmed_at:stamp}]}};writes++;
   return outcome==='unknown'?{networkError:true}:json(200,row);
  }
 }
 return {paths,spaPaths:[base+'/designer'],handle,base,needs,catalogs,
  nextBind(outcome){assert(['success','conflict','unknown'].includes(outcome));next=outcome;},
  snapshot:()=>({attempts,writes,revision:row?.revision,bindings:structuredClone(row?.blueprint.bindings??[]),reads:{...reads},evidence:'synthetic_transport'}),
 };
}
