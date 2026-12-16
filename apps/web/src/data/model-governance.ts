import {platformId} from './access';
import type {AgentResourceReference} from './agent-assembly';
import {DataError} from './contracts';
import {credentialError} from './model-credentials';
import { randomId } from './webcrypto';

/** API keys are typed only on a trusted HTTPS page; a plain-HTTP installation (config.js transport) allows it with a warning. */
export const plainHttpInstallation=():boolean=>typeof window!=='undefined'&&window.__ABP_CONFIG__?.transport==='http'&&window.location.protocol==='http:';
export const secretEntryAllowed=():boolean=>typeof window!=='undefined'&&(plainHttpInstallation()||window.location.protocol==='https:'&&window.isSecureContext);
export const PLAIN_HTTP_KEY_WARNING='当前通过 HTTP 访问，密钥会以明文在网络中传输。';

export interface ModelConfiguration {
  name:string;provider:string;model_id:string;endpoint:string;
  type:'Chat'|'Embedding'|'Vision'|'Reranker';location:'local'|'cloud';
  environment:'TEST';credential_reference:string|null;
  embedding_dimensions?:number|null;
  call_settings?:ModelCallSettings|null;
  reasoning?:ModelReasoning|null;
  /** The owner accepted that a public plain-http address carries the key and content in clear text. */
  allow_plaintext_public_http?:boolean;
}
export type ModelReasoning='deepseek'|'qwen'|'openai_effort'|'glm'|'vllm_template'|'ollama_think'|'none';
/** Highest-reasoning wire switch per vendor; the business analyst always uses it. */
export const modelReasoningLabels:Record<ModelReasoning,string>={deepseek:'DeepSeek 兼容（thinking 开启）',qwen:'通义千问 / 阿里百炼（enable_thinking 开启）',openai_effort:'OpenAI 推理强度（reasoning_effort = high）',glm:'智谱 GLM（thinking 开启）',vllm_template:'vLLM / 本地模板（chat_template_kwargs.enable_thinking）',ollama_think:'Ollama（think 开启）',none:'不支持推理'};
export const modelReasoningModes=Object.keys(modelReasoningLabels) as ModelReasoning[];
export interface ModelCallSettings {timeout_seconds:number;max_output_tokens:number|null;stream:false;retry_limit:0}
export const defaultModelCallSettings:ModelCallSettings={timeout_seconds:120,max_output_tokens:null,stream:false,retry_limit:0};
export interface ModelPricing {currency:'CNY'|'USD';input_minor_units_per_million:number;output_minor_units_per_million:number|null;price_reference?:{resource_id:string;version:string}}
export interface Money {amount:string;currency:string}
export interface PolicyLimits {
  concurrency?:number|null;modeling_concurrency?:number|null;evaluation_concurrency?:number|null;
  requests_per_minute?:number|null;tokens_per_minute?:number|null;timeout_seconds?:number|null;
  max_output_tokens?:number|null;context_tokens?:number|null;retry_limit?:number|null;
  daily_tokens?:number|null;daily_money?:Money|null;monthly_money?:Money|null;
}
export interface PolicyConfiguration {
  name:string;scope:'platform'|'agent';pool:'platform_ai'|'agent_runtime';environment:'TEST';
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
const integerLimits=['concurrency','modeling_concurrency','evaluation_concurrency','requests_per_minute','tokens_per_minute','timeout_seconds','max_output_tokens','context_tokens','retry_limit','daily_tokens'];
const moneyLimits=['daily_money','monthly_money'];
export function policyLimitIssues(value:PolicyLimits):string[]{
  const issues:string[]=[];
  for(const [key,v] of Object.entries(value)){
    if(![...integerLimits,...moneyLimits].includes(key)){issues.push('包含未知预算或并发字段');continue;}
    if(v===null||v===undefined)continue;
    if(integerLimits.includes(key)){
      if(!Number.isSafeInteger(v)||Number(v)<(key==='retry_limit'?0:1))issues.push('数量上限须为正整数；重试上限可为 0');
    }else if(typeof v!=='object'||Array.isArray(v)||Object.keys(v).some(k=>!['amount','currency'].includes(k))||typeof v.amount!=='string'||!/^(0|[1-9][0-9]{0,17})(\.[0-9]{1,6})?$/.test(v.amount)||typeof v.currency!=='string'||!/^[A-Z]{3}$/.test(v.currency)){
      issues.push('金额须为非负十进制数（最多六位小数），并填写三位大写币种');
    }
  }
  if(value.max_output_tokens!=null&&value.context_tokens!=null&&value.max_output_tokens>value.context_tokens)issues.push('输出词元上限不能超过上下文词元上限');
  return [...new Set(issues)];
}
export function modelConfigurationIssues(value:ModelConfiguration):string[]{
  const issues:string[]=[];
  const settings=value.call_settings;
  if(settings!=null&&(typeof settings!=='object'||Array.isArray(settings)||Object.keys(settings).sort().join(',')!=='max_output_tokens,retry_limit,stream,timeout_seconds'||!Number.isSafeInteger(settings.timeout_seconds)||settings.timeout_seconds<1||settings.timeout_seconds>600||settings.max_output_tokens!==null&&(!Number.isSafeInteger(settings.max_output_tokens)||settings.max_output_tokens<1||settings.max_output_tokens>393216)||settings.stream!==false||settings.retry_limit!==0))issues.push('调用参数须包含有效超时；输出上限可为空或 1–393216 的整数；当前适配器不支持流式或自动重试');
  if(value.credential_reference!==null&&(value.credential_reference.length>200||!/^credential:\/\/[A-Za-z0-9][A-Za-z0-9._/-]*$/.test(value.credential_reference)))issues.push('只接受非秘密 credential:// 引用标识；不要填写密钥');
  if(value.allow_plaintext_public_http!=null&&value.allow_plaintext_public_http!==true)issues.push('明文 HTTP 确认只能为勾选状态');
  if(value.reasoning!=null&&(value.type!=='Chat'||!modelReasoningModes.includes(value.reasoning)))issues.push('推理参数仅适用于对话模型，且须为列表中的取值');
  if(value.embedding_dimensions!=null&&(value.type!=='Embedding'||!Number.isInteger(value.embedding_dimensions)||value.embedding_dimensions<1||value.embedding_dimensions>65536))issues.push('声明维度仅适用于文本向量模型，须为 1–65536 的整数');
  return issues;
}
export const constraintReasonLabels:Record<string,string>={draft_not_effective:'草稿尚未生效',models_unverified:'模型尚未真实验证',credentials_unresolved:'凭据引用尚未解析',current_reference_unavailable:'当前精确引用不可用',bindings_incomplete:'模型绑定未完整配置',limits_incomplete:'超时或每日词元上限未配置',parent_limits_incomplete:'父策略的必要数量上限未完整配置',money_limits_incomplete:'每日或每月金额预算未配置'};
export function readMetadata(value:unknown,kind:Kind):MetadataRecord {
  const row=object(value);closed(row,['id','revision','selected_revision','configuration','disabled','verification_status','credential_status','verified_capabilities','runtime_eligible','effective','actor_id','trace_id','reason','created_at','updated_at']);
  if(row.runtime_eligible!==false||row.effective!==false||row.verification_status!=='unverified'||row.credential_status!=='unresolved'||!Array.isArray(row.verified_capabilities)||row.verified_capabilities.length||typeof row.disabled!=='boolean')throw invalid();
  platformId(row.id);platformId(row.actor_id);platformId(row.trace_id);
  if(revision(row.selected_revision)>revision(row.revision))throw invalid();
  for(const key of ['reason','created_at','updated_at'])if(typeof row[key]!=='string')throw invalid();
  const config=object(row.configuration);
  if(typeof config.name!=='string'||!['TEST'].includes(String(config.environment)))throw invalid();
  if(kind==='model-registry'){
    closed(config,['name','provider','model_id','endpoint','type','location','environment','credential_reference','embedding_dimensions','call_settings','reasoning','allow_plaintext_public_http']);
    for(const key of ['provider','model_id','endpoint'])if(typeof config[key]!=='string')throw invalid();
    if(!['Chat','Embedding','Vision','Reranker'].includes(String(config.type))||!['local','cloud'].includes(String(config.location))||config.credential_reference!==null&&typeof config.credential_reference!=='string')throw invalid();
    if(modelConfigurationIssues(config as unknown as ModelConfiguration).length)throw invalid();
  }else{
    closed(config,['name','scope','pool','environment','agent_id','parent_policy','bindings','limits','data_location','cloud_fallback']);
    if(!['platform','agent'].includes(String(config.scope))||!['platform_ai','agent_runtime'].includes(String(config.pool))||!['local','cloud'].includes(String(config.data_location))||typeof config.cloud_fallback!=='boolean')throw invalid();
    if(config.agent_id!==null)platformId(config.agent_id);reference(config.parent_policy);
    for(const ref of Object.values(object(config.bindings)))if(!reference(ref))throw invalid();
    if(policyLimitIssues(object(config.limits)).length)throw invalid();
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
  async saveConfiguration(configuration:ModelConfiguration,secret:string,current?:MetadataRecord<ModelConfiguration>,pricing?:ModelPricing){
    if(secret&&typeof window!=='undefined'&&!secretEntryAllowed())throw new DataError('validation','API 密钥只能通过可信 HTTPS 页面提交');
    if(secret&&(secret.length>4096||/[^!-~]/.test(secret)||JSON.stringify(configuration).includes(secret)))throw new DataError('validation','API 密钥格式无效，或被填入配置字段；请检查输入');
    const body={configuration,idempotency_key:randomId(),...(current?{expected_revision:current.revision}:{}),...(secret?{secret}:{}),...(pricing?{pricing}:{})};
    try{
      const result=readMetadata(await this.transport.request('/model-registry'+(current?'/'+platformId(current.id):'')+'/configuration','POST',body),'model-registry') as MetadataRecord<ModelConfiguration>;
      if(current&&(result.id!==current.id||result.revision<current.revision||result.revision>current.revision+2))throw invalid();
      return result;
    }catch(error){throw credentialError(error);}finally{if('secret'in body)body.secret='';}
  }
  policies(){return this.list<PolicyConfiguration>('model-policies');}
  async save<C extends ModelConfiguration|PolicyConfiguration>(kind:Kind,configuration:C,reason:string,current?:MetadataRecord<C>):Promise<MetadataRecord<C>>{
    if(!reason.trim())throw new DataError('validation','请填写修订说明');
    const issues='scope'in configuration?policyLimitIssues(configuration.limits):modelConfigurationIssues(configuration);
    if(issues.length)throw new DataError('validation',issues.join('；'));
    const path='/'+kind+(current?'/'+platformId(current.id):'');
    const result=readMetadata(await this.transport.request(path,current?'PUT':'POST',{configuration,reason,...(current?{expected_revision:current.revision}:{})}),kind) as MetadataRecord<C>;
    if(current&&(result.id!==current.id||result.revision!==current.revision+1))throw invalid();
    return result;
  }
  async disable(row:MetadataRecord<ModelConfiguration>,reason:string){
    return readMetadata(await this.transport.request('/model-registry/'+platformId(row.id)+'/disable','POST',{expected_revision:row.revision,reason}),'model-registry') as MetadataRecord<ModelConfiguration>;
  }
  async delete(row:MetadataRecord<ModelConfiguration>,reason:string){
    const result=readMetadata(await this.transport.request('/model-registry/'+platformId(row.id)+'/delete','POST',{expected_revision:row.revision,...(reason.trim()?{reason:reason.trim()}:{})}),'model-registry') as MetadataRecord<ModelConfiguration>;
    if(result.id!==row.id||!result.disabled)throw invalid();
    return result;
  }
  async enable(row:MetadataRecord<ModelConfiguration>,reason:string,confirmed:boolean){
    if(!row.disabled||row.configuration.environment!=='TEST'||!reason.trim()||confirmed!==true)throw new DataError('validation','请核对已停用模型并明确确认启用');
    const result=readMetadata(await this.transport.request('/model-registry/'+platformId(row.id)+'/enable','POST',{expected_revision:row.revision,reason,confirmed:true}),'model-registry') as MetadataRecord<ModelConfiguration>;
    if(result.id!==row.id||result.revision!==row.revision+1||result.selected_revision!==result.revision||result.disabled||Object.entries(row.configuration).some(([key,value])=>result.configuration[key as keyof ModelConfiguration]!==value)||Object.keys(result.configuration).length!==Object.keys(row.configuration).length)throw invalid();
    return result;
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
    revision(row.revision);reference(row.parent_policy);if(policyLimitIssues(object(row.limits)).length)throw invalid();return row as unknown as ConstraintProjection;
  }
}
