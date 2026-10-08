import { platformId } from './access';
import { DataError } from './contracts';
import type { ResourceKind, ResourceReference } from './business-modeling-contract';

export interface PluginRuntimeParameter {name:string;value:boolean|number|string|ResourceReference;resource_kind?:ResourceKind|null}
export interface PluginRuntimeBinding {id:string;manifest:ResourceReference;mechanism:'sla'|'calendar'|'trigger'|'notification';service_identity:ResourceReference;node_id?:string|null;calendar?:ResourceReference|null;channel?:ResourceReference|null;parameters:PluginRuntimeParameter[]}
export interface PluginRuntimeConfiguration {bindings:PluginRuntimeBinding[]}

const kinds:ResourceKind[]=['business_role','data_source','enterprise_capability','model','credential','service_identity','knowledge_asset','plugin','channel','business_permission_policy','data_egress_policy'];
function invalid():never {throw new DataError('validation','插件配置声明无效');}
function object(value:unknown,keys:string[]):Record<string,unknown>{
 if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).some(key=>!keys.includes(key)))return invalid();
 return value as Record<string,unknown>;
}
function reference(value:unknown,manifest=false):ResourceReference{
 const row=object(value,['resource_id','version']);platformId(row.resource_id);
 if(typeof row.version!=='string'||!row.version.trim()||[...row.version].length>200||['latest','current','default','*'].includes(row.version.trim().toLowerCase()))return invalid();
 if(manifest&&(!/^[1-9][0-9]{0,9}$/.test(row.version)||Number(row.version)>1000000000))return invalid();
 return row as unknown as ResourceReference;
}
export function decodePluginRuntime(value:unknown):PluginRuntimeConfiguration{
 const row=object(value,['bindings']);
 if(!Array.isArray(row.bindings)||row.bindings.length>50)return invalid();
 const identities=new Set<string>();
 for(const item of row.bindings){
  const binding=object(item,['id','manifest','mechanism','service_identity','node_id','calendar','channel','parameters']);
  const id=platformId(binding.id).toLowerCase();if(identities.has(id))return invalid();identities.add(id);
  reference(binding.manifest,true);reference(binding.service_identity);
  if(typeof binding.mechanism!=='string'||!['sla','calendar','trigger','notification'].includes(binding.mechanism))return invalid();
  if(binding.node_id!==undefined&&binding.node_id!==null&&(typeof binding.node_id!=='string'||!binding.node_id.trim()||[...binding.node_id].length>160))return invalid();
  for(const field of ['calendar','channel'])if(binding[field]!==undefined&&binding[field]!==null)reference(binding[field]);
  if(!Array.isArray(binding.parameters)||binding.parameters.length>50)return invalid();
  const names=new Set<string>();
  for(const item of binding.parameters){
   const parameter=object(item,['name','value','resource_kind']);
   if(typeof parameter.name!=='string'||!/^[a-z][a-z0-9_]{0,39}$/.test(parameter.name)||names.has(parameter.name))return invalid();names.add(parameter.name);
   const supplied=parameter.value;
   if(supplied!==null&&typeof supplied==='object'){
    reference(supplied);if(!kinds.includes(parameter.resource_kind as ResourceKind))return invalid();
   }else{
    if(['password','secret','token','api_key'].some(word=>String(parameter.name).includes(word)))return invalid();
    if(parameter.resource_kind!==undefined&&parameter.resource_kind!==null)return invalid();
    if(!(typeof supplied==='boolean'||typeof supplied==='string'&&[...supplied].length<=2000||typeof supplied==='number'&&Number.isInteger(supplied)&&supplied>=0&&supplied<=31536000))return invalid();
   }
  }
 }
 return row as unknown as PluginRuntimeConfiguration;
}
