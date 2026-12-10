import {platformId} from './access';
import {decodeBlueprint,proposalDefinition,realBlueprint} from './business-api';
import {canonicalCapabilityValue} from './business-capability-authoring';
import {readBpmnProcess,withBpmnDiagram} from './bpmn-layout';
import type {BusinessBlueprint,CapabilityContract,CapabilityNodeDefinition,Interview,MappingDefinition,Requirement} from './business-modeling-contract';
import {DataError,type RecordModel} from './contracts';
import { randomId, subtleDigest } from './webcrypto';

const equal=(a:unknown,b:unknown)=>canonicalCapabilityValue(a)===canonicalCapabilityValue(b);
const fail=(message='外部能力节点提案无法核实'):never=>{throw new DataError('validation',message);};
const escape=(v:string)=>v.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
export function nodeCapabilityMatches(record:RecordModel,nodeId:string,candidate:RecordModel):boolean{
 const declaration=realBlueprint(record).runtime_definition?.capability_nodes?.find(n=>n.node_id===nodeId);
 return !!declaration&&candidate.source==='api'&&candidate.module==='capabilities'&&candidate.status==='Published'&&candidate.fields.usable===true&&candidate.fields.evidence_origin==='authoritative'&&declaration.capability.capability_id===candidate.id&&String(declaration.capability.version)===candidate.fields.version;
}
export function capabilityFlows(record:RecordModel){return readBpmnProcess(realBlueprint(record).workflow?.bpmn_xml??'')?.flows??[];}
export function insertCapabilityXml(xml:string,flowId:string,nodeId:string,name:string):string{
 const process=readBpmnProcess(xml),flow=process?.flows.find(f=>f.id===flowId);
 if(!process||!flow||!/^cap_[a-f0-9]{32}$/.test(nodeId)||process.nodes.some(n=>n.id===nodeId)||process.flows.some(f=>f.id===nodeId+'_next'))fail('请选择唯一流程连线与新的节点标识');
 const prefix=xml.match(/<((?:[\w.-]+:)?)process\b/)?.[1]??'';
 let replaced=0;
 const changed=xml.replace(/<(?:[\w.-]+:)?sequenceFlow\b[^>]*>/g,tag=>{
  if(tag.match(/\bid\s*=\s*(["'])(.*?)\1/)?.[2]!==flowId)return tag;
  replaced++;return tag.replace(/\btargetRef\s*=\s*(["']).*?\1/,'targetRef="'+nodeId+'"');
 }).replace(/<((?:[\w.-]+:)?)incoming\b[^>]*>([^<]*)<\/\1incoming>/g,(tag,p:string,value:string)=>value.trim()===flowId?'<'+p+'incoming>'+nodeId+'_next</'+p+'incoming>':tag);
 if(replaced!==1)fail('流程连线不唯一');
 const addition='<'+prefix+'serviceTask id="'+nodeId+'" name="'+escape(name)+'"/><'+prefix+'sequenceFlow id="'+nodeId+'_next" sourceRef="'+nodeId+'" targetRef="'+escape(flow!.target)+'"/>';
 return withBpmnDiagram(changed.replace(/<\/(?:[\w.-]+:)?process>/,tag=>addition+tag));
}
async function requirementId(workflow:string,node:string,description:string){
 const ns=Uint8Array.from('6ba7b8119dad11d180b400c04fd430c8'.match(/../g)!.map(v=>parseInt(v,16))),name=new TextEncoder().encode(workflow+':'+node+':enterprise_capability:'+description),data=new Uint8Array(ns.length+name.length);data.set(ns);data.set(name,ns.length);
 const bytes=new Uint8Array(await subtleDigest('SHA-1',data)).slice(0,16);bytes[6]=(bytes[6]&15)|80;bytes[8]=(bytes[8]&63)|128;
 const hex=Array.from(bytes,v=>v.toString(16).padStart(2,'0')).join('');return [hex.slice(0,8),hex.slice(8,12),hex.slice(12,16),hex.slice(16,20),hex.slice(20)].join('-');
}
export function nodeMapping(value:unknown,b:BusinessBlueprint,direction:'input'|'result'):MappingDefinition|null{
 if(value===null)return null;
 if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).join(',')!=='fields')fail('映射须为 null 或 fields 对象');
 const fields=Reflect.get(value as object,'fields');if(!Array.isArray(fields)||!fields.length||fields.length>200)fail('映射字段数量无效');
 const targets=new Set<string>();
 for(const f of fields){
  if(!f||typeof f!=='object'||Object.keys(f).some(k=>!['source','target','transform','required'].includes(k))||!Array.isArray(f.source)||!f.source.length||f.source.some((p:unknown)=>typeof p!=='string'&&!(typeof p==='number'&&Number.isSafeInteger(p)&&p>=0))||typeof f.target!=='string'||!f.target||targets.has(f.target)||!['identity','trim','mask_phone'].includes(f.transform)||typeof f.required!=='boolean')fail('请填写完整且不重复的字段映射');
  targets.add(f.target);
  if(direction==='input'&&(f.source.length!==2||f.source[0]!=='fields'||!b.fields.some(v=>v.id===f.source[1])))fail('输入只可选择当前业务字段');
  if(direction==='result'&&!b.fields.some(v=>v.id===f.target&&v.source.kind==='PlatformOwned'))fail('结果只可写入平台自有业务字段');
 }
 return value as MappingDefinition;
}
export async function capabilityNodeInterview(record:RecordModel,input:{flowId:string;name:string;serviceId:string;input:unknown;result:unknown},capability:RecordModel,history:RecordModel[]):Promise<Interview>{
 const b=realBlueprint(record),workflow=b.workflow;
 if(record.status!=='Draft'||!['3','4','5'].includes(b.schema_version)||!workflow||!b.runtime_definition||b.requirements.some(r=>!r.confirmed))fail('请使用需求已确认的当前运行草稿');
 if(capability.source!=='api'||capability.module!=='capabilities'||capability.status!=='Published')fail('请选择已发布企业能力');
 const contract=JSON.parse(String(capability.fields.contract)) as CapabilityContract;
 const version=Number(capability.fields.version),capId=platformId(capability.fields.capability_id);
 if(contract.environment!=='TEST'||!Number.isSafeInteger(version)||version<1||capability.id!==capId+'@'+version)fail('能力版本不匹配');
 const name=input.name.trim();if(!name||name.length>160)fail('填写节点名称');platformId(input.serviceId);
 const revisions=history.map(r=>{if(r.source!=='api'||r.module!=='revisions'||r.fields.target!==record.id)fail('修订历史不匹配');return {revision:r.revision,blueprint:decodeBlueprint(JSON.parse(String(r.fields.s2_blueprint)))};}).sort((a,c)=>a.revision-c.revision);
 if(revisions.length!==record.revision||revisions.some((r,i)=>r.revision!==i+1)||!equal(revisions.at(-1)?.blueprint,b))fail('修订历史不完整或草稿已变化');
 const revision=Math.max(...revisions.filter(r=>r.blueprint.workflow?.id===workflow!.id).map(r=>r.blueprint.workflow!.revision))+1;
 if(!Number.isSafeInteger(revision))fail('流程修订无效');
 const nodeId='cap_'+randomId().replaceAll('-',''),need=await requirementId(workflow!.id,nodeId,capability.name);
 const declaration:CapabilityNodeDefinition={node_id:nodeId,capability:{capability_id:capId,version},contract,service_identity_id:input.serviceId,input_mapping:nodeMapping(input.input,b,'input'),result_mapping:nodeMapping(input.result,b,'result')};
 const value={...workflow!,revision,bpmn_xml:insertCapabilityXml(workflow!.bpmn_xml,input.flowId,nodeId,name),nodes:[...workflow!.nodes,{id:nodeId,name,kind:'capability' as const,role_requirement_id:null,capability_requirement_id:need,permission_policy:null,knowledge_needs:[],role_need:null,capability_need:capability.name,execution_mode:'external' as const,precondition_rule_id:null}]};
 return {statement:'在连线 '+input.flowId+' 插入外部能力节点「'+name+'」，固定 '+capability.name+' v'+version+' 与服务身份。确认后需绑定该能力需求。\n请求标识：'+randomId(),operations:[{kind:'set_workflow',value},{kind:'set_runtime_definition',value:{...b.runtime_definition!,capability_nodes:[...(b.runtime_definition!.capability_nodes??[]),declaration]}}]};
}
export function capabilityNodeProposal(base:RecordModel,interview:Interview,proposal:RecordModel,actor:string):BusinessBlueprint{
 const d=proposalDefinition(proposal),before=realBlueprint(base),[w,r]=interview.operations;
 if(interview.operations.length!==2||w.kind!=='set_workflow'||r.kind!=='set_runtime_definition'||!before.workflow||!before.runtime_definition||d.actor_id!==actor||d.business_id!==base.id||d.base_revision!==base.revision||!equal(d.interview,interview))fail();
 if(w.kind!=='set_workflow'||r.kind!=='set_runtime_definition'||!before.workflow||!before.runtime_definition)return fail();
 const original=before.workflow,added=w.value.nodes.filter(n=>!original.nodes.some(o=>o.id===n.id)),declared=r.value.capability_nodes?.filter(n=>!before.runtime_definition!.capability_nodes?.some(o=>o.node_id===n.node_id))??[];
 if(added.length!==1||added[0].kind!=='capability'||declared.length!==1||declared[0].node_id!==added[0].id||w.value.id!==original.id||w.value.revision<=original.revision||!equal(w.value.nodes.filter(n=>n.id!==added[0].id),original.nodes)||!equal({...r.value,capability_nodes:[]},{...before.runtime_definition,capability_nodes:[]})||!equal(r.value.capability_nodes?.filter(n=>n.node_id!==added[0].id),before.runtime_definition.capability_nodes??[]))fail();
 const matches=capabilityFlows(base).filter(flow=>insertCapabilityXml(original.bpmn_xml,flow.id,added[0].id,added[0].name)===w.value.bpmn_xml);if(matches.length!==1)fail('提案必须只拆分一条已有连线');
 const need:Requirement={id:platformId(added[0].capability_requirement_id),kind:'enterprise_capability',description:added[0].capability_need!,source_node_id:added[0].id,origin:'blueprint_analysis',mandatory:true,confirmed:false};
 const expected=decodeBlueprint({...before,workflow:w.value,runtime_definition:r.value,requirements:[...before.requirements,need]});
 if(!equal(d.proposed,expected)||d.diff.some(part=>!['workflow','runtime_definition','requirements'].includes(part.section)||!equal(JSON.parse(part.before),Reflect.get(before,part.section)??null)||!equal(JSON.parse(part.after),Reflect.get(expected,part.section))))fail();
 return expected;
}
