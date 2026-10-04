import {platformId} from './access';
import type {AgentResourceReference} from './agent-assembly';
import {DataError} from './contracts';

export interface ModelConfiguration {
  name:string;provider:string;model_id:string;endpoint:string;
  type:'Chat'|'Embedding'|'Vision'|'Reranker';location:'local'|'cloud';
  environment:'TEST'|'PROD';credential_reference:string|null;
}
export interface Money {amount:string;currency:string}
export interface PolicyLimits {
  concurrency?:number|null;modeling_concurrency?:number|null;evaluation_concurrency?:number|null;
  requests_per_minute?:number|null;tokens_per_minute?:number|null;timeout_seconds?:number|null;
  max_output_tokens?:number|null;context_tokens?:number|null;retry_limit?:number|null;
  daily_tokens?:number|null;daily_money?:Money|null;monthly_money?:Money|null;
}
export interface PolicyConfiguration {
  name:string;scope:'platform'|'agent';pool:'platform_ai'|'agent_runtime';environment:'TEST'|'PROD';
  agent_id:string|null;parent_policy:AgentResourceReference|null;
  bindings:Record<string,AgentResourceReference>;limits:PolicyLimits;
  data_location:'local'|'cloud';cloud_fallback:boolean;
}
export interface MetadataRecord<C=ModelConfiguration|PolicyConfiguration> {
  id:string;revision:number;selected_revision:number;configuration:C;disabled:boolean;
  verification_status:'unverified';credential_status:'unresolved';verified_capabilities:[];
  runtime_eligible:false;effective:false;actor_id:string;trace_id:string;reason:string;
  created_at:string;updated_at:string;
}
export interface ConstraintProjection {
  policy_id:string;revision:number;parent_policy:AgentResourceReference|null;limits:PolicyLimits;
  reasons:string[];runtime_eligible:false;effective:false;
}
type Kind='model-registry'|'model-policies';
interface Transport {request(path:string,method?:string,body?:unknown):Promise<unknown>}
const invalid=()=>new DataError('validation','模型元数据响应无效；未采用预览数据');
const object=(v:unknown):Record<string,unknown>=>{if(!v||typeof v!=='object'||Array.isArray(v))throw invalid();return v as Record<string,unknown>;};
function closed(row:Record<string,unknown>,keys:string[]){if(Object.keys(row).some(k=>!keys.includes(k)))throw invalid();}
function revision(v:unknown):number{if(!Number.isSafeInteger(v)||Number(v)<1)throw invalid();return Number(v);}
function reference(v:unknown):AgentResourceReference|null{
  if(v===null)return null;const row=object(v);closed(row,['resource_id','version']);
  if(typeof row.version!=='string'||!(/^[1-9][0-9]*$/).test(row.version))throw invalid();
  return {resource_id:platformId(row.resource_id),version:row.version};
}
export function readMetadata(value:unknown,kind:Kind):MetadataRecord {
  const row=object(value);closed(row,['id','revision','selected_revision','configuration','disabled','verification_status','credential_status','verified_capabilities','runtime_eligible','effective','actor_id','trace_id','reason','created_at','updated_at']);
  if(row.runtime_eligible!==false||row.effective!==false||row.verification_status!=='unverified'||row.credential_status!=='unresolved'||!Array.isArray(row.verified_capabilities)||row.verified_capabilities.length||typeof row.disabled!=='boolean')throw invalid();
  platformId(row.id);platformId(row.actor_id);platformId(row.trace_id);
  if(revision(row.selected_revision)>revision(row.revision))throw invalid();
  for(const key of ['reason','created_at','updated_at'])if(typeof row[key]!=='string')throw invalid();
  const config=object(row.configuration);
  if(typeof config.name!=='string'||!['TEST','PROD'].includes(String(config.environment)))throw invalid();
  if(kind==='model-registry'){
    closed(config,['name','provider','model_id','endpoint','type','location','environment','credential_reference']);
    for(const key of ['provider','model_id','endpoint'])if(typeof config[key]!=='string')throw invalid();
    if(!['Chat','Embedding','Vision','Reranker'].includes(String(config.type))||!['local','cloud'].includes(String(config.location))||config.credential_reference!==null&&typeof config.credential_reference!=='string')throw invalid();
  }else{
    closed(config,['name','scope','pool','environment','agent_id','parent_policy','bindings','limits','data_location','cloud_fallback']);
    if(!['platform','agent'].includes(String(config.scope))||!['platform_ai','agent_runtime'].includes(String(config.pool))||!['local','cloud'].includes(String(config.data_location))||typeof config.cloud_fallback!=='boolean')throw invalid();
    if(config.agent_id!==null)platformId(config.agent_id);reference(config.parent_policy);
    for(const ref of Object.values(object(config.bindings)))if(!reference(ref))throw invalid();
    object(config.limits);
  }
  return row as unknown as MetadataRecord;
}

export class ModelGovernanceClient {
  constructor(private transport:Transport){}
  async list<C>(kind:Kind,query=''):Promise<MetadataRecord<C>[]>{
    const rows:MetadataRecord<C>[]=[],seen=new Set<string>();let offset=0;
    for(let page=0;page<100;page++){
      const result=object(await this.transport.request('/'+kind+'?limit=100&offset='+offset+query));
      closed(result,['items','next_offset']);if(!Array.isArray(result.items)||result.items.length>100)throw invalid();
      for(const value of result.items){const record=readMetadata(value,kind) as MetadataRecord<C>;if(seen.has(record.id))throw invalid();seen.add(record.id);rows.push(record);}
      if(result.next_offset===null)return rows;
      const next=revision(result.next_offset);if(next<=offset)throw invalid();offset=next;
    }
    throw new DataError('validation','结果超出读取范围，请缩小筛选范围');
  }
  models(){return this.list<ModelConfiguration>('model-registry');}
  policies(){return this.list<PolicyConfiguration>('model-policies');}
  async save<C extends ModelConfiguration|PolicyConfiguration>(kind:Kind,configuration:C,reason:string,current?:MetadataRecord<C>):Promise<MetadataRecord<C>>{
    if(!reason.trim())throw new DataError('validation','请填写修订说明');
    const path='/'+kind+(current?'/'+platformId(current.id):'');
    const result=readMetadata(await this.transport.request(path,current?'PUT':'POST',{configuration,reason,...(current?{expected_revision:current.revision}:{})}),kind) as MetadataRecord<C>;
    if(current&&(result.id!==current.id||result.revision!==current.revision+1))throw invalid();
    return result;
  }
  async disable(row:MetadataRecord<ModelConfiguration>,reason:string){
    return readMetadata(await this.transport.request('/model-registry/'+platformId(row.id)+'/disable','POST',{expected_revision:row.revision,reason}),'model-registry') as MetadataRecord<ModelConfiguration>;
  }
  async history<C>(kind:Kind,id:string):Promise<MetadataRecord<C>[]>{
    const values:MetadataRecord<C>[]=[];let offset=0;
    for(let page=0;page<100;page++){
      const row=object(await this.transport.request('/'+kind+'/'+platformId(id)+'/revisions?limit=100&offset='+offset));
      if(!Array.isArray(row.items))throw invalid();
      for(const value of row.items){const record=readMetadata(value,kind) as MetadataRecord<C>;if(record.id!==id||values.some(r=>r.selected_revision===record.selected_revision))throw invalid();values.push(record);}
      if(row.next_offset===null)return values;const next=revision(row.next_offset);if(next<=offset)throw invalid();offset=next;
    }
    throw invalid();
  }
  async projection(id:string):Promise<ConstraintProjection>{
    const row=object(await this.transport.request('/model-policies/'+platformId(id)+'/constraint-projection'));
    closed(row,['policy_id','revision','parent_policy','limits','reasons','runtime_eligible','effective']);
    if(row.policy_id!==id||row.runtime_eligible!==false||row.effective!==false||!Array.isArray(row.reasons)||row.reasons.some(r=>typeof r!=='string'))throw invalid();
    revision(row.revision);reference(row.parent_policy);object(row.limits);return row as unknown as ConstraintProjection;
  }
}
