import {platformId,type DataScope} from './access';
import {decodeBlueprint,realBlueprint} from './business-api';
import {DataError,type RecordModel} from './contracts';
import type {BusinessBlueprint,CapabilityDeclarationV4,Interview,ResourceReference} from './business-modeling-contract';
import type {RuntimeActionName} from './workflow-runtime-contract';
import type {SubjectModel} from './subjects';

export type CapabilityOperation='instances'|'instance'|'task'|'start'|'task_action'|'enterprise_query'|'enterprise_action';
export interface CapabilityDraftInput {
 id:string;version:string;name:string;semantics:string;sideEffects:string;
 operation:CapabilityOperation|'';nodeId:string;taskAction:RuntimeActionName|'';
 inputFields:string[];outputFields:string[];roles:ResourceReference[];subjects?:SubjectModel[];scope:DataScope|'';
}
export const capabilityOperationLabels:Record<CapabilityOperation,string>={instances:'查询本版本实例集合',instance:'查询一个业务实例',task:'查询一个人员任务',start:'发起业务实例',task_action:'执行声明的任务动作',enterprise_query:'读取外部数据来源（需另行配置来源）',enterprise_action:'写入外部系统（需另行配置外部写入）'};
export const capabilityScopeLabels:Record<DataScope,string>={explicit_resources:'仅此能力资源（仍检查实例与任务权限）',self_owned:'本人拥有',all:'全部（仍受当前执行权限限制）',organization:'所在组织',organization_unit:'所在部门',organization_subtree:'所在部门及下级'};
export function usableCapabilityRoles(rows:RecordModel[]){return rows.filter(r=>r.source==='api'&&r.module==='business-roles'&&r.fields.evidence_origin==='authoritative'&&(r.status==='enabled'||r.status==='Published')&&typeof r.fields.version==='string'&&r.fields.version.length>0);}
export function capabilityFields(blueprint:BusinessBlueprint,operation:CapabilityOperation|'',nodeId:string,direction:'input'|'output'){
 const node=blueprint.runtime_definition?.human_tasks.find(n=>n.node_id===nodeId);
 if(operation==='enterprise_action')return direction==='input'?blueprint.fields.filter(field=>field.field_type!=='file'):[];
 if(operation==='enterprise_query')return blueprint.fields.filter(field=>field.field_type!=='file'&&(direction==='input'||field.source.kind==='PlatformOwned'));
 const query=['instances','instance','task'].includes(operation);
 if(!operation||operation==='instances'||query&&direction==='input'||!query&&direction==='output')return [];
 return blueprint.fields.filter(field=>blueprint.ui_fields.some(ui=>ui.field_id===field.id&&ui.visible&&(direction==='output'||ui.editable)&&(!['task','task_action'].includes(operation)||!ui.node_ids?.length||ui.node_ids.includes(nodeId)))&&(direction==='output'||field.source.kind==='PlatformOwned'&&(operation!=='task_action'||!!node?.editable_field_ids.includes(field.id))));
}
export function capabilityInterview(record:RecordModel,input:CapabilityDraftInput,roles:RecordModel[]):Interview {
 const blueprint=realBlueprint(record),fail=(message:string):never=>{throw new DataError('validation',message);};
 if(record.status!=='Draft'||!['4','5'].includes(blueprint.schema_version))fail('需要支持明确授权要求的当前 v4/v5 草稿，不会自动升级定义');
 platformId(input.id);
 if(!input.operation||!Object.hasOwn(capabilityOperationLabels,input.operation))fail('请选择明确的执行绑定');
 const operation=input.operation as CapabilityOperation,query=['instances','instance','task','enterprise_query'].includes(operation),node=blueprint.runtime_definition?.human_tasks.find(n=>n.node_id===input.nodeId);
 if(['task','task_action'].includes(operation)&&!node)fail('请选择本草稿已有人员任务节点');
 if(operation==='task_action'&&(!input.taskAction||!node?.actions.some(a=>a.action===input.taskAction)))fail('请选择该节点已声明的任务动作');
 if(!input.scope||!Object.hasOwn(capabilityScopeLabels,input.scope))fail('请明确选择权限范围');
 const eligible=usableCapabilityRoles(roles);
 const subjects=input.subjects??[];
 if(new Set(input.roles.map(r=>r.resource_id)).size!==input.roles.length||input.roles.some(ref=>!eligible.some(r=>r.id===ref.resource_id&&r.fields.version===ref.version)))fail('原业务角色引用已不可用，请移除后改为人员或部门');
 const checked=(ids:string[],direction:'input'|'output')=>{const available=capabilityFields(blueprint,operation,input.nodeId,direction);if(new Set(ids).size!==ids.length||ids.some(id=>!available.some(f=>f.id===id)))fail('输入或输出必须选择当前执行绑定支持的已有字段');return [...ids];};
 const name=input.name.trim(),version=input.version.trim(),semantics=input.semantics.trim(),side_effects=input.sideEffects.trim();
 if(!name||name.length>160||!version||version.length>80||!semantics||semantics.length>2000||!side_effects||side_effects.length>2000)fail('请填写完整且有效的名称、版本、业务含义和副作用');
 const existing=blueprint.capabilities.find(c=>c.id===input.id);
 if(existing&&existing.version===version)fail('修改已有能力须明确填写新能力版本，旧版本引用保持不变');
 const declaration:CapabilityDeclarationV4={id:input.id,version,name,kind:query?'Query':'Action',input_fields:checked(input.inputFields,'input'),output_fields:checked(input.outputFields,'output'),semantics,side_effects,intent:query||operation==='enterprise_action'?'sync':'async',capability_requirement_ids:existing?.capability_requirement_ids??[],authorization_requirement:{resource_type:'business_capability',action:query?'query':'action',any_of_roles:input.roles.map(r=>({...r})),...(subjects.length?{any_of_subjects:subjects.map(item=>structuredClone(item))}:{}),scope:input.scope as DataScope,resource_ids:input.scope==='explicit_resources'?[input.id]:[],...(!query?{workflow_operation:operation==='start'||operation==='enterprise_action'?'start' as const:input.taskAction as RuntimeActionName}:{})}};
 const value=existing?blueprint.capabilities.map(c=>c.id===input.id?declaration:c):[...blueprint.capabilities,declaration];
 decodeBlueprint({...blueprint,capabilities:value});
 const target=node&&['task','task_action'].includes(operation)?'；节点 '+(blueprint.workflow?.nodes.find(n=>n.id===node.node_id)?.name??node.node_id)+'（'+node.node_id+'）'+(operation==='task_action'?'；动作 '+input.taskAction:''):'';
 return {statement:'明确声明业务能力：'+name+'；拟测试映射 '+capabilityOperationLabels[operation]+target+'。发布时另行确认精确映射；不授予执行权限。',operations:[{kind:'set_capabilities',value}]};
}
// The platform omits empty role / subject lists in what it echoes back; an empty list and an
// omitted one are the same requirement.
const omittedWhenEmpty=new Set(['any_of_roles','any_of_subjects']);
export function canonicalCapabilityValue(value:unknown):string {
 if(Array.isArray(value))return '['+value.map(canonicalCapabilityValue).join(',')+']';
 if(value&&typeof value==='object')return '{'+Object.keys(value).filter(key=>!(omittedWhenEmpty.has(key)&&Array.isArray(Reflect.get(value,key))&&(Reflect.get(value,key) as unknown[]).length===0)).sort().map(key=>JSON.stringify(key)+':'+canonicalCapabilityValue(Reflect.get(value,key))).join(',')+'}';
 return JSON.stringify(value);
}
