import {platformId} from './access';
import {decodeBlueprint,realBlueprint} from './business-api';
import {canonicalCapabilityValue,usableCapabilityRoles} from './business-capability-authoring';
import type {BusinessBlueprint,Interview,RuntimeDefinition} from './business-modeling-contract';
import type {SubjectModel} from './subjects';
import {DataError,type RecordModel} from './contracts';

export interface RuntimeRoleInput {nodeId:string;scopes:{key:string;roleIds:string[];subjects?:SubjectModel[]}[]}
export interface RuntimeRoleScope {key:string;label:string;roleIds:string[];organizationUnitIds:string[];subjects:SubjectModel[]}
export const usableRuntimeRoles=(rows:RecordModel[])=>usableCapabilityRoles(rows).filter(role=>role.status==='enabled');
export const sameRuntimeValue=(a:unknown,b:unknown)=>canonicalCapabilityValue(a)===canonicalCapabilityValue(b);
const fail=(message:string):never=>{throw new DataError('validation',message);};
export function runtimeRoleScopes(blueprint:BusinessBlueprint,nodeId:string):RuntimeRoleScope[]{
 const tasks=blueprint.runtime_definition?.human_tasks.filter(task=>task.node_id===nodeId)??[];
 if(tasks.length!==1||!blueprint.workflow?.nodes.some(node=>node.id===nodeId&&node.kind==='human_task'))return [];
 const task=tasks[0];if(new Set(task.actions.map(action=>action.action)).size!==task.actions.length)fail('节点动作重复，不能编辑运行角色');
 const scopes:RuntimeRoleScope[]=[];
 if(task.assignment.scope)scopes.push({key:'assignment',label:'候选人员范围',roleIds:task.assignment.scope.role_ids??[],organizationUnitIds:task.assignment.scope.organization_unit_ids,subjects:task.assignment.scope.subjects??[]});
 for(const action of task.actions)if(action.target_scope)scopes.push({key:'action:'+action.action,label:action.action+' 目标人员范围',roleIds:action.target_scope.role_ids??[],organizationUnitIds:action.target_scope.organization_unit_ids,subjects:action.target_scope.subjects??[]});
 for(const scope of scopes){if(!Array.isArray(scope.roleIds)||!(scope.roleIds.length||scope.subjects.length)||scope.roleIds.length>100||new Set(scope.roleIds).size!==scope.roleIds.length||!Array.isArray(scope.organizationUnitIds)||scope.organizationUnitIds.length>100||new Set(scope.organizationUnitIds).size!==scope.organizationUnitIds.length)fail('当前人员范围不符合正式定义');scope.roleIds.forEach(platformId);scope.organizationUnitIds.forEach(platformId);}
 return scopes;
}
/** Starts from the current scope: legacy roles stay unless subjects are chosen. */
export function emptyRuntimeRoleInput(record:RecordModel,nodeId:string):RuntimeRoleInput {return {nodeId,scopes:runtimeRoleScopes(realBlueprint(record),nodeId).map(scope=>({key:scope.key,roleIds:scope.subjects.length?[]:[...scope.roleIds],subjects:scope.subjects.map(item=>structuredClone(item))}))};}
/** The existing scope is the boundary. No assignment, action or scope is inferred from bindings. */
export function changedRuntimeRoles(record:RecordModel,input:RuntimeRoleInput,roles:RecordModel[]):RuntimeDefinition{
 const blueprint=realBlueprint(record),scopes=runtimeRoleScopes(blueprint,input.nodeId);
 if(blueprint.requirements.some(need=>!need.confirmed))fail('请先独立审阅并确认原有需求，运行角色提案不会代为确认');
 if(record.status!=='Draft'||blueprint.schema_version==='1'||!scopes.length)fail('仅可编辑当前草稿已有人员任务的现有范围');
 if(input.scopes.length!==scopes.length||new Set(input.scopes.map(scope=>scope.key)).size!==scopes.length||input.scopes.some(scope=>!scopes.some(current=>current.key===scope.key)))fail('范围必须与此节点当前声明逐一对应');
 const eligible=usableRuntimeRoles(roles);
 for(const scope of input.scopes){if(scope.subjects?.length){if(scope.roleIds.length)fail('同一范围不能同时选择角色与人员或部门');continue;}const current=scopes.find(item=>item.key===scope.key)!;const unchanged=sameRuntimeValue(scope.roleIds,current.roleIds);if(!scope.roleIds.length||scope.roleIds.length>100||new Set(scope.roleIds).size!==scope.roleIds.length||!unchanged&&scope.roleIds.some(id=>!eligible.some(role=>role.id===id)))fail('请为每个范围指定人员、部门或部门负责人');scope.roleIds.forEach(platformId);}
 const value=structuredClone(blueprint.runtime_definition!);
 const task=value.human_tasks.find(task=>task.node_id===input.nodeId)!;
 for(const scope of input.scopes){const target=scope.key==='assignment'?task.assignment.scope:task.actions.find(action=>'action:'+action.action===scope.key)?.target_scope;if(!target)fail('当前范围已改变');if(scope.subjects?.length){delete target!.role_ids;target!.subjects=scope.subjects.map(item=>structuredClone(item));target!.organization_unit_ids=[];}else{target!.role_ids=[...scope.roleIds];delete target!.subjects;}}
 if(sameRuntimeValue(value,blueprint.runtime_definition))fail('运行角色未变化，无需生成提案');
 decodeBlueprint({...blueprint,runtime_definition:value});return value;
}
export function runtimeRoleInterview(record:RecordModel,input:RuntimeRoleInput,roles:RecordModel[],history:RecordModel[]):Interview{
 const blueprint=realBlueprint(record),runtime=changedRuntimeRoles(record,input,roles),workflow=blueprint.workflow;
 if(!workflow||!history.length||history.some(row=>row.source!=='api'||row.module!=='revisions'||row.fields.target!==record.id||!Number.isSafeInteger(row.revision)||row.revision<1)||new Set(history.map(row=>row.revision)).size!==history.length)fail('无法核实完整业务修订历史');
 const revisions=history.map(row=>({revision:row.revision,blueprint:decodeBlueprint(JSON.parse(String(row.fields.s2_blueprint)))})).sort((a,b)=>a.revision-b.revision);
 if(revisions.length!==record.revision||revisions.some((row,index)=>row.revision!==index+1)||!sameRuntimeValue(revisions.at(-1)?.blueprint,blueprint))fail('修订历史不完整或草稿已变化，请重新读取');
 const numbers=revisions.filter(row=>row.blueprint.workflow?.id===workflow!.id).map(row=>row.blueprint.workflow!.revision);
 if(numbers.some(value=>!Number.isSafeInteger(value)||value<1))fail('流程修订无效');
 const revision=Math.max(workflow!.revision,...numbers)+1;if(!Number.isSafeInteger(revision))fail('流程修订已超出可验证范围');
 return {statement:'显式修改节点 '+input.nodeId+' 的运行候选/目标角色；流程工件修订 '+workflow!.revision+' → '+revision+'。保留其他定义，不授予人员权限。',operations:[{kind:'set_runtime_definition',value:runtime},{kind:'set_workflow',value:{...workflow!,revision}}]};
}
/** A server-validated proposal is reviewable only when its complete definition matches this bounded change. */
export function verifyRuntimeRoleInterview(base:RecordModel,nodeId:string,interview:Interview,proposed:BusinessBlueprint):void{
 const before=realBlueprint(base),[runtime,workflow]=interview.operations;
 if(before.requirements.some(need=>!need.confirmed))fail('原需求尚未确认，不能作为仅运行角色变更接受');
 if(interview.operations.length!==2||runtime?.kind!=='set_runtime_definition'||workflow?.kind!=='set_workflow'||!before.workflow)fail('运行角色提案操作不匹配');
 if(runtime.kind!=='set_runtime_definition'||workflow.kind!=='set_workflow')return;
 if(!Number.isSafeInteger(workflow.value.revision)||workflow.value.revision<=before.workflow!.revision||!sameRuntimeValue({...workflow.value,revision:before.workflow!.revision},before.workflow))fail('提案修改了未授权的流程内容');
 const currentScopes=runtimeRoleScopes(before,nodeId),nextBlueprint=decodeBlueprint({...before,runtime_definition:runtime.value});
 const nextScopes=runtimeRoleScopes(nextBlueprint,nodeId);
 if(!currentScopes.length||!sameRuntimeValue(currentScopes.map(scope=>scope.key),nextScopes.map(scope=>scope.key)))fail('提案新增或删除了人员范围');
 const restored=structuredClone(runtime.value),task=restored.human_tasks.find(task=>task.node_id===nodeId)!;
 for(const scope of currentScopes){const target=scope.key==='assignment'?task.assignment.scope:task.actions.find(action=>'action:'+action.action===scope.key)?.target_scope;if(!target)fail('提案范围不匹配');if(scope.roleIds.length)target!.role_ids=[...scope.roleIds];else delete target!.role_ids;if(scope.subjects.length)target!.subjects=scope.subjects.map(item=>structuredClone(item));else delete target!.subjects;}
 if(!sameRuntimeValue(restored,before.runtime_definition)||sameRuntimeValue(runtime.value,before.runtime_definition)||!sameRuntimeValue(proposed,{...before,runtime_definition:runtime.value,workflow:workflow.value}))fail('提案含未审阅的其他定义变更');
 decodeBlueprint(proposed);
}
export function proposalRoleInput(blueprint:BusinessBlueprint,nodeId:string):RuntimeRoleInput{return {nodeId,scopes:runtimeRoleScopes(blueprint,nodeId).map(scope=>({key:scope.key,roleIds:[...scope.roleIds],...(scope.subjects.length?{subjects:scope.subjects.map(item=>structuredClone(item))}:{})}))};}
