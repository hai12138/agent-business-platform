import {DataError} from './contracts';
import {platformId, type DataScope} from './access';
import type {ResourceReference} from './business-modeling-contract';
import type {SubjectModel} from './subjects';

export const policyOperations=['start','complete','submit','approve','reject','return','claim','release','transfer','delegate','add_participant','withdraw','cancel'] as const;
export const policyScopes=['all','organization','organization_unit','organization_subtree','self_owned','explicit_resources'] as const;
export type PolicyOperation='create'|'revise'|'enable'|'disable';
export interface PolicyDefinition {name:string;resource_type:'business_capability';action:'query'|'action';any_of_roles:ResourceReference[];any_of_subjects?:SubjectModel[];scope:DataScope;resource_ids:string[];workflow_operation?:typeof policyOperations[number]}
export interface PolicyHead {id:string;business_id:string;current_version:number;enabled:boolean;etag:number}
export interface PolicyVersion {policy_id:string;business_id:string;version:number;definition:PolicyDefinition;created_by:string;created_at:string}
export interface PolicyDetail {head:PolicyHead;selected:PolicyVersion}
export interface PolicyItem {head:PolicyHead;name:string}
export interface PolicyImpact {business_version_id:string;policy_version:number;release_state:'frozen'|'published'}
export interface PolicyReceipt {idempotency_key:string;business_id:string;policy_id:string;operation:PolicyOperation;definition_version:number;head_etag:number;enabled:boolean;actor_id:string;applied_at:string}
export interface PolicyPage<T> {items:T[];limit:number;offset:number;next_offset:number|null}
export function invalidPolicy():never {throw new DataError('validation','策略响应或输入无效，请重新读取；已提交操作请核查回执');}
export function closed(value:unknown,keys:readonly string[],optional:readonly string[]=[]):Record<string,unknown>{
 if(!value||typeof value!=='object'||Array.isArray(value))return invalidPolicy();
 const row=value as Record<string,unknown>;
 if(keys.some(key=>!Object.hasOwn(row,key))||Object.keys(row).some(key=>!keys.includes(key)&&!optional.includes(key)))return invalidPolicy();
 return row;
}
export function positive(value:unknown,zero=false):number {if(typeof value!=='number'||!Number.isSafeInteger(value)||value<(zero?0:1))return invalidPolicy();return value;}
function bool(value:unknown):boolean {if(typeof value!=='boolean')return invalidPolicy();return value;}
function text(value:unknown,max:number):string {if(typeof value!=='string'||!value.trim()||value!==value.trim()||value.length>max)return invalidPolicy();return value;}
function utc(value:unknown):string {const s=text(value,40);if(!/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|\+00:00)$/.test(s)||!Number.isFinite(Date.parse(s))||new Date(s).toISOString().slice(0,19)!==s.slice(0,19))return invalidPolicy();return s;}
export function policyReferenceVersion(value:unknown):string {const s=text(value,16);if(!/^[1-9][0-9]*$/.test(s)||!Number.isSafeInteger(Number(s)))return invalidPolicy();return s;}
export function decodePolicyDefinition(value:unknown):PolicyDefinition{
 const r=closed(value,['name','resource_type','action','scope','resource_ids'],['workflow_operation','any_of_roles','any_of_subjects']);
 const rawRoles=r.any_of_roles===undefined?[]:r.any_of_roles,rawSubjects=r.any_of_subjects===undefined?[]:r.any_of_subjects;
 if(!Array.isArray(rawSubjects)||rawSubjects.length>50)return invalidPolicy();
 r.any_of_roles=rawRoles;
 if(r.resource_type!=='business_capability'||r.action!=='query'&&r.action!=='action'||!policyScopes.includes(r.scope as DataScope)||!Array.isArray(r.any_of_roles)||!(r.any_of_roles.length||rawSubjects.length)||r.any_of_roles.length>100||!Array.isArray(r.resource_ids)||r.resource_ids.length>200)return invalidPolicy();
 const roles=r.any_of_roles.map(value=>{const ref=closed(value,['resource_id','version']);return {resource_id:platformId(ref.resource_id),version:text(ref.version,200)};});
 const ids=r.resource_ids.map(platformId);
 if(new Set(roles.map(r=>r.resource_id.toLowerCase())).size!==roles.length||new Set(ids.map(id=>id.toLowerCase())).size!==ids.length||(r.scope==='explicit_resources')!==(ids.length>0))return invalidPolicy();
 if(r.action==='query'?Object.hasOwn(r,'workflow_operation'):!policyOperations.includes(r.workflow_operation as typeof policyOperations[number]))return invalidPolicy();
 return {name:text(r.name,160),resource_type:'business_capability',action:r.action as PolicyDefinition['action'],any_of_roles:roles,...(rawSubjects.length?{any_of_subjects:rawSubjects as SubjectModel[]}:{}),scope:r.scope as DataScope,resource_ids:ids,...(r.action==='action'?{workflow_operation:r.workflow_operation as typeof policyOperations[number]}:{})};
}
export function decodePolicyHead(value:unknown,business:string,id?:string):PolicyHead{
 const r=closed(value,['id','business_id','current_version','enabled','etag']);
 if(r.business_id!==business||id!==undefined&&r.id!==id)return invalidPolicy();
 return {id:platformId(r.id),business_id:platformId(r.business_id),current_version:positive(r.current_version),enabled:bool(r.enabled),etag:positive(r.etag)};
}
export function decodePolicyVersion(value:unknown,business:string,id:string):PolicyVersion{
 const r=closed(value,['policy_id','business_id','version','definition','created_by','created_at']);
 if(r.business_id!==business||r.policy_id!==id)return invalidPolicy();
 return {policy_id:id,business_id:business,version:positive(r.version),definition:decodePolicyDefinition(r.definition),created_by:platformId(r.created_by),created_at:utc(r.created_at)};
}
export function decodePolicyDetail(value:unknown,business:string,id:string,version?:number):PolicyDetail{
 const r=closed(value,['head','selected']),head=decodePolicyHead(r.head,business,id),selected=decodePolicyVersion(r.selected,business,id);
 if(selected.version!==(version??head.current_version)||selected.version>head.current_version)return invalidPolicy();
 return {head,selected};
}
export function decodePolicyItem(value:unknown,business:string):PolicyItem{const r=closed(value,['head','name']);return {head:decodePolicyHead(r.head,business),name:text(r.name,160)};}
export function decodePolicyImpact(value:unknown):PolicyImpact{const r=closed(value,['business_version_id','policy_version','release_state']);if(r.release_state!=='frozen'&&r.release_state!=='published')return invalidPolicy();return {business_version_id:platformId(r.business_version_id),policy_version:positive(r.policy_version),release_state:r.release_state};}
export function decodePolicyPage<T>(r:Record<string,unknown>,offset:number,decode:(value:unknown)=>T):PolicyPage<T>{
 if(!Array.isArray(r.items)||r.limit!==20||r.offset!==offset||r.items.length>20)return invalidPolicy();
 const next=r.next_offset===null?null:positive(r.next_offset);
 if(next!==null&&(r.items.length!==20||next!==offset+r.items.length))return invalidPolicy();
 return {items:r.items.map(decode),limit:20,offset,next_offset:next};
}
export function decodePolicyReceipt(value:unknown,business:string,key:string):PolicyReceipt{
 const r=closed(value,['idempotency_key','business_id','policy_id','operation','definition_version','head_etag','enabled','actor_id','applied_at']);
 if(r.business_id!==business||r.idempotency_key!==key||typeof r.operation!=='string'||!['create','revise','enable','disable'].includes(r.operation))return invalidPolicy();
 return {idempotency_key:platformId(r.idempotency_key),business_id:business,policy_id:platformId(r.policy_id),operation:r.operation as PolicyOperation,definition_version:positive(r.definition_version),head_etag:positive(r.head_etag),enabled:bool(r.enabled),actor_id:platformId(r.actor_id),applied_at:utc(r.applied_at)};
}
