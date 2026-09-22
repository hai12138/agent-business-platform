import { DataError,type RecordModel } from './contracts';
import { platform,type PlatformService } from './service';
import { BusinessWorkspaceService } from './business-workspace';
import { stringList } from './runtime';
import { realBlueprint } from './business-api';

export interface BusinessListSummary {capabilityCount:number;knowledgeCount:number;integrationCount:number|null;agentCount:number|null}
export interface CapabilityInput {code:string;type:string;required:boolean|null;meaning:string}
export interface BusinessCapabilityDetail {capability:RecordModel;business:RecordModel;inputs:CapabilityInput[];roles:RecordModel[];bindings:RecordModel[];knowledge:RecordModel[];runtimeEntry:string;successCondition:string;events:string[];exceptionPolicy:string;agentCount:number;deploymentCount:number;evidenceSource:string}
/** Read-only frontend projection. Counts describe explicit references, not resource readiness. */
export class BusinessReadModel {
 constructor(private readonly data:PlatformService){}
 async summary(record:RecordModel):Promise<BusinessListSummary>{
  if(record.source==='api'){
   const blueprint=realBlueprint(record),bound=(kind:string)=>blueprint.bindings.filter(b=>blueprint.requirements.some(r=>r.id===b.requirement_id&&r.kind===kind));
   const sources=new Set([...bound('data_source').map(b=>b.reference.resource_id),...blueprint.fields.flatMap(f=>f.source.source?[f.source.source.resource_id]:[])]);
   return {capabilityCount:blueprint.capabilities.length,knowledgeCount:new Set(bound('knowledge_asset').map(b=>b.reference.resource_id)).size,integrationCount:bound('enterprise_capability').length?null:sources.size,agentCount:null};
  }
  const [caps,agents]=await Promise.all([this.data.list('capabilities'),this.data.list('agents')]);
  const blueprint=new BusinessWorkspaceService(this.data).blueprint(record),owned=caps.filter(cap=>cap.fields.scope==='business'&&cap.fields.business===record.id);
  const referenced=new Set([...record.links,...blueprint.nodes.map(node=>node.capabilityRef),...owned.map(cap=>String(cap.fields.execution_binding??''))]);
  const providers=new Set(caps.filter(cap=>cap.fields.scope==='enterprise'&&referenced.has(cap.id)).map(cap=>String(cap.fields.provider??'')).filter(Boolean));
  return {capabilityCount:owned.length,knowledgeCount:new Set(blueprint.requiredKnowledge).size,integrationCount:providers.size,agentCount:agents.filter(agent=>agent.links.some(id=>owned.some(cap=>cap.id===id))).length};
 }
 async capability(businessId:string,capabilityId:string):Promise<BusinessCapabilityDetail>{
  const [business,capability,caps,roles,knowledge,agents,deployments]=await Promise.all([this.data.get('businesses',businessId),this.data.get('capabilities',capabilityId),this.data.list('capabilities'),this.data.list('business-roles'),this.data.list('knowledge'),this.data.list('agents'),this.data.list('deployments')]);
  if(capability.fields.scope!=='business'||capability.fields.business!==business.id)throw new DataError('validation','能力不属于当前所属业务');
  const blueprint=new BusinessWorkspaceService(this.data).blueprint(business),declaration=String(capability.fields.input??'');
  let schema:CapabilityInput[]=[];
  if(capability.fields.input_schema_source===declaration){try{const raw:unknown=JSON.parse(String(capability.fields.input_schema));if(Array.isArray(raw))schema=raw.filter((row):row is CapabilityInput=>!!row&&typeof row==='object'&&typeof row.code==='string'&&typeof row.type==='string'&&typeof row.required==='boolean'&&typeof row.meaning==='string');}catch{ /* Incomplete schema remains explicitly unknown. */ }}
  const inputs=declaration.split(/[,;；]/).filter(item=>item.trim()).map(item=>{
   const code=/^[A-Za-z_][\w.]*/.exec(item.trim())?.[0]??item.trim(),declared=schema.find(field=>field.code===code),field=blueprint.fields.find(field=>field.code===code),type=/:\s*([A-Za-z]+)/.exec(item)?.[1];
   return declared??{code,type:type??field?.type??'待声明',required:/必填/.test(item)?true:field?.required??null,meaning:field?.name??'待声明业务含义'};
  });
  const bindingId=String(capability.fields.execution_binding??''),bindings=caps.filter(cap=>cap.id===bindingId&&cap.fields.scope==='enterprise');
  const nodes=blueprint.nodes.filter(node=>bindingId&&node.capabilityRef===bindingId),roleIds=new Set(nodes.map(node=>node.roleRef)),referencing=agents.filter(agent=>agent.links.includes(capability.id));
  return {capability,business,inputs,roles:roles.filter(role=>roleIds.has(role.id)),bindings,knowledge:knowledge.filter(row=>blueprint.requiredKnowledge.includes(row.id)),runtimeEntry:String(capability.fields.runtime_entry??nodes.map(node=>node.name).join('、')),successCondition:String(capability.fields.success_condition??''),events:stringList(capability.fields.contract_events),exceptionPolicy:String(capability.fields.exception_policy??''),agentCount:referencing.length,deploymentCount:deployments.filter(deployment=>deployment.fields.environment==='PROD'&&referencing.some(agent=>agent.id===deployment.fields.agent&&agent.fields.version===deployment.fields.version)).length,evidenceSource:String(capability.fields.evidence_source??'')};
 }
}
export const businessReadModel=new BusinessReadModel(platform);
