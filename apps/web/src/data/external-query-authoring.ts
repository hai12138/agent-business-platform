import {platformId} from './access';
import {decodeBlueprint,proposalDefinition,realBlueprint} from './business-api';
import {canonicalCapabilityValue} from './business-capability-authoring';
import type {BusinessBlueprint,CapabilityContract,CapabilityDeclaration,CapabilityDeclarationV4,CapabilityActionBinding,CapabilityQueryBinding,Interview,MappingDefinition} from './business-modeling-contract';
import {DataError,type RecordModel} from './contracts';
import { randomId, subtleDigest } from './webcrypto';

export const CALLER_USER='caller:user_id',CALLER_UNITS='caller:organization_unit_ids',FIELD_PREFIX='field:';
export interface ExternalQueryInput {declarationId:string;serviceId:string;inputs:Record<string,string>;mode:'record'|'rows';rowsPath:string;outputs:Record<string,string>;maxRows:number}
type Schema={type?:string;properties?:Record<string,Schema>;items?:Schema|null};
const equal=(a:unknown,b:unknown)=>canonicalCapabilityValue(a)===canonicalCapabilityValue(b);
const fail=(message='外部查询提案无法核实'):never=>{throw new DataError('validation',message);};
const NAMESPACE='6ba7b8119dad11d180b400c04fd430c8';
export async function interviewRequirementId(description:string):Promise<string>{
 const ns=Uint8Array.from(NAMESPACE.match(/../g)!.map(v=>parseInt(v,16))),name=new TextEncoder().encode('interview:enterprise_capability:'+description),data=new Uint8Array(ns.length+name.length);
 data.set(ns);data.set(name,ns.length);
 const bytes=new Uint8Array(await subtleDigest('SHA-1',data)).slice(0,16);bytes[6]=(bytes[6]&15)|80;bytes[8]=(bytes[8]&63)|128;
 const hex=Array.from(bytes,v=>v.toString(16).padStart(2,'0')).join('');return [hex.slice(0,8),hex.slice(8,12),hex.slice(12,16),hex.slice(16,20),hex.slice(20)].join('-');
}
export function contractOf(capability:RecordModel):CapabilityContract{return JSON.parse(String(capability.fields.contract)) as CapabilityContract;}
export function inputProperties(contract:CapabilityContract):string[]{return Object.keys((contract.input_schema as Schema).properties??{});}
export function outputProperties(contract:CapabilityContract,mode:'record'|'rows',rowsPath:string):string[]{
 const root=contract.output_schema as Schema;
 if(mode==='record')return Object.keys(root.properties??{});
 const array=rowsPath?root.properties?.[rowsPath]:undefined;
 return Object.keys(array?.items?.properties??{});
}
export function arrayProperties(contract:CapabilityContract):string[]{return Object.entries((contract.output_schema as Schema).properties??{}).filter(([,v])=>v.type==='array').map(([k])=>k);}
const boundDeclarations=(b:BusinessBlueprint)=>new Set([...(b.runtime_definition?.capability_queries??[]),...(b.runtime_definition?.capability_actions??[])].map(q=>q.declaration_id));
export function queryDeclarations(b:BusinessBlueprint):(CapabilityDeclaration|CapabilityDeclarationV4)[]{
 const bound=boundDeclarations(b);
 return b.capabilities.filter(c=>c.kind==='Query'&&!bound.has(c.id));
}
export function actionDeclarations(b:BusinessBlueprint):(CapabilityDeclaration|CapabilityDeclarationV4)[]{
 const bound=boundDeclarations(b);
 return b.capabilities.filter(c=>c.kind==='Action'&&!bound.has(c.id));
}
export function writeContractUsable(contract:CapabilityContract):boolean{
 return contract.kind==='Action'&&contract.side_effect==='external_write'&&contract.intent==='sync'&&contract.environment==='TEST'&&contract.idempotency!=='none'&&!!contract.verification?.query;
}
function mappedInputs(b:BusinessBlueprint,declaration:CapabilityDeclaration|CapabilityDeclarationV4,contract:CapabilityContract,inputs:Record<string,string>){
 const declared=new Set(declaration.input_fields);
 return inputProperties(contract).flatMap(property=>{
  const choice=inputs[property]??'';if(!choice)return [];
  if(choice===CALLER_USER)return [{source:['caller','user_id'],target:property,transform:'identity' as const,required:true}];
  if(choice===CALLER_UNITS)return [{source:['caller','organization_unit_ids'],target:property,transform:'identity' as const,required:true}];
  const id=choice.startsWith(FIELD_PREFIX)?choice.slice(FIELD_PREFIX.length):'';
  if(!declared.has(id)||!b.fields.some(f=>f.id===id))return fail('输入只可来自本能力声明的输入字段或调用者身份');
  return [{source:['fields',id],target:property,transform:'identity' as const,required:true}];
 });
}
export function externalQueryBinding(b:BusinessBlueprint,input:ExternalQueryInput,capability:RecordModel):CapabilityQueryBinding{
 const declaration=queryDeclarations(b).find(c=>c.id===input.declarationId);
 if(!declaration)return fail('请选择尚未绑定外部来源的查询能力');
 if(capability.source!=='api'||capability.module!=='capabilities'||capability.status!=='Published')fail('请选择已发布企业能力');
 const contract=contractOf(capability),version=Number(capability.fields.version),capId=platformId(capability.fields.capability_id);
 if(contract.kind!=='Query'||contract.side_effect!=='none'||contract.intent!=='sync'||contract.environment!=='TEST'||!Number.isSafeInteger(version)||version<1||capability.id!==capId+'@'+version)fail('只可绑定同步只读查询能力');
 platformId(input.serviceId);
 const inputFields=mappedInputs(b,declaration,contract,input.inputs);
 const outputs=declaration.output_fields,names=outputProperties(contract,input.mode,input.rowsPath);
 const resultFields=names.flatMap(name=>{
  const id=input.outputs[name]??'';if(!id)return [];
  if(!outputs.includes(id)||!b.fields.some(f=>f.id===id&&f.source.kind==='PlatformOwned'))return fail('结果只可写入本能力声明的平台自有输出字段');
  return [{source:[name],target:id,transform:'identity' as const,required:true}];
 });
 if(!resultFields.length)fail('请至少映射一个输出字段');
 const mapping:MappingDefinition={fields:resultFields};
 const base:CapabilityQueryBinding={declaration_id:declaration.id,capability:{capability_id:capId,version},contract,service_identity_id:input.serviceId,input_mapping:inputFields.length?{fields:inputFields}:null};
 if(input.mode==='record')return {...base,result_mapping:mapping};
 if(!input.rowsPath||!arrayProperties(contract).includes(input.rowsPath)||!Number.isInteger(input.maxRows)||input.maxRows<1||input.maxRows>20)fail('列表需选择数组路径，最多 20 行');
 return {...base,rows:{source:[input.rowsPath],item_mapping:mapping,max_rows:input.maxRows}};
}
export function externalActionBinding(b:BusinessBlueprint,input:ExternalQueryInput,capability:RecordModel):CapabilityActionBinding{
 const declaration=actionDeclarations(b).find(c=>c.id===input.declarationId);
 if(!declaration)return fail('请选择尚未配置外部写入的操作能力');
 if(capability.source!=='api'||capability.module!=='capabilities'||capability.status!=='Published')fail('请选择已发布企业能力');
 const contract=contractOf(capability),version=Number(capability.fields.version),capId=platformId(capability.fields.capability_id);
 if(!writeContractUsable(contract)||!Number.isSafeInteger(version)||version<1||capability.id!==capId+'@'+version)fail('只可绑定带核实查询的同步幂等写入能力');
 platformId(input.serviceId);
 const inputFields=mappedInputs(b,declaration,contract,input.inputs);
 return {declaration_id:declaration.id,capability:{capability_id:capId,version},contract,service_identity_id:input.serviceId,input_mapping:inputFields.length?{fields:inputFields}:null};
}
type BindingKey='capability_queries'|'capability_actions';
async function bindingInterview(record:RecordModel,key:BindingKey,build:(b:BusinessBlueprint)=>CapabilityQueryBinding|CapabilityActionBinding,capability:RecordModel,label:string,statement:string):Promise<Interview>{
 const b=realBlueprint(record);
 if(record.status!=='Draft'||!['3','4','5'].includes(b.schema_version)||!b.runtime_definition||!b.workflow)fail('请使用已有流程的当前运行草稿');
 const workflow=b.workflow!,binding=build(b),description=label+'：'+capability.name+' v'+String(capability.fields.version)+'（'+binding.declaration_id+'）';
 const need=await interviewRequirementId(description);
 const capabilities=b.capabilities.map(c=>c.id===binding.declaration_id?{...c,capability_requirement_ids:[...c.capability_requirement_ids,need]}:c);
 return {statement:statement+capability.name+' v'+String(capability.fields.version)+'，固定精确版本与服务身份。确认后需绑定该能力需求。\n请求标识：'+randomId(),operations:[{kind:'set_workflow',value:{...workflow,revision:workflow.revision+1}},{kind:'detect_need',value:{kind:'enterprise_capability',description,mandatory:true}},{kind:'set_capabilities',value:capabilities as never},{kind:'set_runtime_definition',value:{...b.runtime_definition!,[key]:[...(b.runtime_definition![key]??[]),binding]}}]} as Interview;
}
export function externalQueryInterview(record:RecordModel,input:ExternalQueryInput,capability:RecordModel):Promise<Interview>{
 return bindingInterview(record,'capability_queries',b=>externalQueryBinding(b,input,capability),capability,'外部查询','为查询能力绑定外部数据来源：');
}
export function externalActionInterview(record:RecordModel,input:ExternalQueryInput,capability:RecordModel):Promise<Interview>{
 return bindingInterview(record,'capability_actions',b=>externalActionBinding(b,input,capability),capability,'外部写入','为操作能力配置外部写入（测试会向外部测试系统真实写入）：');
}
function checkedProposal(key:BindingKey,base:RecordModel,interview:Interview,proposal:RecordModel,actor:string):BusinessBlueprint{
 const d=proposalDefinition(proposal),before=realBlueprint(base),ops=interview.operations;
 if(ops.length!==4||ops[0].kind!=='set_workflow'||ops[1].kind!=='detect_need'||ops[2].kind!=='set_capabilities'||ops[3].kind!=='set_runtime_definition'||!before.runtime_definition||!before.workflow||!equal(ops[0].value,{...before.workflow,revision:before.workflow.revision+1})||d.actor_id!==actor||d.business_id!==base.id||d.base_revision!==base.revision||!equal(d.interview,interview))return fail();
 const [,need,caps,runtime]=ops as [unknown,Extract<Interview['operations'][number],{kind:'detect_need'}>,Extract<Interview['operations'][number],{kind:'set_capabilities'}>,Extract<Interview['operations'][number],{kind:'set_runtime_definition'}>];
 const old:{declaration_id:string}[]=before.runtime_definition[key]??[],next:{declaration_id:string}[]=runtime.value[key]??[];
 const added=next.filter(q=>!old.some(o=>o.declaration_id===q.declaration_id));
 if(added.length!==1||need.value.kind!=='enterprise_capability'||!equal(runtime.value,{...before.runtime_definition,[key]:[...old,added[0]]}))return fail();
 const proposed=decodeBlueprint(d.proposed),without=(x:BusinessBlueprint)=>({...x,requirements:undefined});
 const expected=decodeBlueprint({...before,workflow:{...before.workflow,revision:before.workflow.revision+1},capabilities:caps.value,runtime_definition:runtime.value});
 const known=new Set(before.requirements.map(r=>r.id));
 const extra=proposed.requirements.filter(r=>!known.has(r.id));
 if(!equal(without(proposed),without(expected))||extra.length!==1||extra[0].kind!=='enterprise_capability'||extra[0].description!==need.value.description||before.requirements.some(r=>!equal(proposed.requirements.find(p=>p.id===r.id),r)))return fail();
 return proposed;
}
export const externalQueryProposal=(base:RecordModel,interview:Interview,proposal:RecordModel,actor:string)=>checkedProposal('capability_queries',base,interview,proposal,actor);
export const externalActionProposal=(base:RecordModel,interview:Interview,proposal:RecordModel,actor:string)=>checkedProposal('capability_actions',base,interview,proposal,actor);
