import {releaseStatus} from './release-display';
import type { Module, RecordModel, Scalar } from './contracts';
export type ReleaseDependencyCategory='Business'|'Business Capability'|'Enterprise Capability'|'Knowledge'|'Business Role'|'Provider'|'Model'|'Model Policy';
export interface ReleaseDependency {id:string;module:Module;name:string;category:ReleaseDependencyCategory;version:string;revision:number;status:string;facts:Record<string,Scalar>}
export interface ReleaseSnapshot {schema:'release-snapshot-v1';agent:{id:string;version:string;revision:number};dependencies:ReleaseDependency[];modelPolicy:Record<string,Scalar>;agentLinks:string[]}
const facts=['scope','business','business_version','source_revision','execution_binding','provider','verified','health','index','index_id','verification_confirmed','coverage_confirmed','validity_confirmed','access_confirmed','credential_ref','environment','location','verified_capabilities','idempotency','permission','precondition','data_location','cloud_fallback','max_timeout','max_budget','model_revision'] as const;
function object(value:unknown):Record<string,unknown>{try{const parsed:unknown=JSON.parse(String(value??'{}'));return parsed&&typeof parsed==='object'&&!Array.isArray(parsed)?parsed as Record<string,unknown>:{};}catch{return {};}}
function ids(value:unknown):string[]{try{const parsed:unknown=JSON.parse(String(value??'[]'));return Array.isArray(parsed)?parsed.filter((id):id is string=>typeof id==='string'):[];}catch{return [];}}
/** Capture only on TEST creation or fresh synthetic fixture construction, never on read. */
export function captureReleaseSnapshot(agent:RecordModel,records:RecordModel[]):ReleaseSnapshot{
  const dependencies:ReleaseDependency[]=[],seen=new Set<string>();
  const add=(module:Module,id:string,category:ReleaseDependencyCategory)=>{
    if(!id||seen.has(module+':'+id))return;
    seen.add(module+':'+id);const row=records.find(item=>item.module===module&&item.id===id);
    dependencies.push({id,module,name:row?.name??id,category,version:String(row?.fields.version??row?.fields.model_revision??''),revision:row?.revision??0,status:row?.status??'Missing',facts:row?Object.fromEntries(facts.filter(key=>row.fields[key]!==undefined).map(key=>[key,row.fields[key]])):{}});
    if(!row)return;
    if(module==='capabilities'){
      if(row.fields.scope==='business')add('businesses',String(row.fields.business??''),'Business');
      if(row.fields.execution_binding)add('capabilities',String(row.fields.execution_binding),'Enterprise Capability');
      if(row.fields.provider)add('data-sources',String(row.fields.provider),'Provider');
    }
    if(module==='businesses'){
      const blueprint=object(row.fields.blueprint);
      if(Array.isArray(blueprint.requiredKnowledge))for(const knowledge of blueprint.requiredKnowledge)if(typeof knowledge==='string')add('knowledge',knowledge,'Knowledge');
      if(Array.isArray(blueprint.extraDependencies))for(const dependency of blueprint.extraDependencies)if(typeof dependency==='string'){const target=records.find(item=>item.id===dependency);add(target?.module??'data-sources',dependency,target?.module==='capabilities'?'Enterprise Capability':'Provider');}
      if(Array.isArray(blueprint.nodes))for(const node of blueprint.nodes)if(node&&typeof node==='object'){
        if('roleRef'in node&&typeof node.roleRef==='string')add('business-roles',node.roleRef,'Business Role');
        if('capabilityRef'in node&&typeof node.capabilityRef==='string')add('capabilities',node.capabilityRef,'Enterprise Capability');
      }
      for(const linked of row.links){const target=records.find(item=>item.id===linked);if(target?.module==='knowledge')add('knowledge',linked,'Knowledge');if(target?.module==='capabilities')add('capabilities',linked,'Enterprise Capability');}
    }
    if(module==='knowledge'&&row.fields.model)add('models',String(row.fields.model),'Model');
  };
  for(const id of agent.links){const row=records.find(item=>item.id===id);add(row?.module??'capabilities',id,row?.module==='knowledge'?'Knowledge':'Business Capability');}
  for(const id of ids(agent.fields.business_ids))add('businesses',id,'Business');
  for(const id of ids(agent.fields.required_knowledge))add('knowledge',id,'Knowledge');
  const parsed=object(agent.fields.model_policy),modelPolicy:Record<string,Scalar>={};
  for(const [key,value] of Object.entries(parsed))if(['string','number','boolean'].includes(typeof value))modelPolicy[key]=value as Scalar;
  for(const key of ['fast','reasoning','vision','reranker','fallback'])if(typeof modelPolicy[key]==='string')add('models',String(modelPolicy[key]),'Model');
  if(agent.fields.model)add('models',String(agent.fields.model),'Model');
  const platform=records.find(row=>row.module==='policies'&&row.fields.scope==='platform');if(platform)add('policies',platform.id,'Model Policy');
  return {schema:'release-snapshot-v1',agent:{id:agent.id,version:String(agent.fields.version??''),revision:agent.revision},dependencies:dependencies.sort((a,b)=>(a.category+a.id).localeCompare(b.category+b.id)),modelPolicy,agentLinks:[...agent.links].sort()};
}
export function readReleaseSnapshot(deployment:RecordModel|undefined):ReleaseSnapshot|null{
  if(!deployment)return null;
  const value=object(deployment.fields.snapshot);
  if(value.schema!=='release-snapshot-v1'||!value.agent||typeof value.agent!=='object'||!Array.isArray(value.dependencies)||!value.dependencies.length||!Array.isArray(value.agentLinks)||!value.modelPolicy||typeof value.modelPolicy!=='object')return null;
  const agent=value.agent as Record<string,unknown>;
  if(agent.id!==deployment.fields.agent||agent.version!==deployment.fields.version||!Number.isInteger(agent.revision)||Number(agent.revision)<1)return null;
  if(value.dependencies.some(row=>!row||typeof row!=='object'||typeof row.id!=='string'||typeof row.category!=='string'||typeof row.module!=='string'||typeof row.name!=='string'||typeof row.version!=='string'||!Number.isInteger(row.revision)||typeof row.status!=='string'||!row.facts||typeof row.facts!=='object'))return null;
  return value as unknown as ReleaseSnapshot;
}
export interface ReleaseComparisonRow {key:string;category:string;name:string;current:string;candidate:string;change:string}
export function compareReleaseSnapshots(current:RecordModel|undefined,candidate:RecordModel|undefined):ReleaseComparisonRow[]{
  const before=readReleaseSnapshot(current),after=readReleaseSnapshot(candidate);
  const keys=[...new Set([...(before?.dependencies??[]),...(after?.dependencies??[])].map(row=>row.module+':'+row.id))];
  const summary=(row:ReleaseDependency|undefined,known:boolean)=>!row?(known?'未引用':'证据缺失'):('v'+(row.version||'—')+' / r'+row.revision+' · '+releaseStatus(row.status)+(row.facts.index_id?' / '+row.facts.index_id:''));
  const rows:ReleaseComparisonRow[]=keys.map(key=>{const a=before?.dependencies.find(row=>row.module+':'+row.id===key),b=after?.dependencies.find(row=>row.module+':'+row.id===key);return {key,category:(b??a)!.category,name:(b??a)!.name,current:summary(a,!!before),candidate:summary(b,!!after),change:!before||!after?'缺少可验证快照':JSON.stringify(a)===JSON.stringify(b)?'无变化':!a?'新增固定依赖':!b?'不再引用':'版本 / 修订 / 证据变化'};});
  if(!rows.length)rows.push({key:'missing',category:'Dependency Snapshot',name:'分类依赖快照',current:'证据缺失',candidate:'证据缺失',change:'重新创建测试候选；不补造历史证据'});
  rows.push({key:'model-policy',category:'Model Policy',name:'固定智能体模型策略',current:before?JSON.stringify(before.modelPolicy):'证据缺失',candidate:after?JSON.stringify(after.modelPolicy):'证据缺失',change:before&&after&&JSON.stringify(before.modelPolicy)===JSON.stringify(after.modelPolicy)?'无变化':'需验证策略变化'});
  return rows;
}
