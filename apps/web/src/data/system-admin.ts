import { DataError,type RecordModel,type Scalar } from './contracts';
import { platform,type PlatformService } from './service';
import { stringList } from './runtime';
import { requirePreviewCredentialReference } from './credential-references';
export const modelCapabilities=['Chat','Reasoning','ToolCalling','StructuredOutput','Streaming','Embedding','Vision','Rerank'] as const;
export const modelTasks=[['business_modeling','业务分析与建模','Reasoning'],['structured_extraction','结构化抽取','StructuredOutput'],['workflow_analysis','流程冲突分析','Reasoning'],['document_vision','图片与扫描件','Vision'],['test_generation','测试用例生成','Reasoning'],['background_evaluation','后台评估','Reasoning']] as const;
export const governanceDomains=[
  {key:'data_egress',label:'数据外发',options:['继承平台策略','禁止','仅允许受控出口']},
  {key:'anonymous_access',label:'匿名访问',options:['禁止','需要认证']},
  {key:'high_impact_change',label:'高影响变更',options:['需人工复核','禁止']},
  {key:'channel_fallback',label:'渠道降级',options:['认证 H5','拒绝请求']},
  {key:'retention',label:'数据保留',options:['继承平台策略','按法定保留期']},
  {key:'license_enforcement',label:'许可校验',options:['严格校验']},
];
export interface ModelDraft { name:string;fields:Record<string,Scalar> }
function validateModel(input:ModelDraft){
  if(!input.name.trim()||!input.fields.model_id||!input.fields.provider)throw new DataError('validation','名称、Provider 和 Model ID 必填');
  if(!['Chat','Embedding','Vision','Reranker'].includes(String(input.fields.type)))throw new DataError('validation','请选择已支持的模型类型');
  let endpoint:URL;try{endpoint=new URL(String(input.fields.endpoint));}catch{throw new DataError('validation','模型地址无效');}
  if(endpoint.username||endpoint.password||endpoint.search||!['https:','http:'].includes(endpoint.protocol)||(endpoint.protocol==='http:'&&!['localhost','127.0.0.1'].includes(endpoint.hostname)))throw new DataError('validation','模型地址不能嵌入凭据，非本机地址需要 HTTPS');
  if(!['local','cloud'].includes(String(input.fields.location))||!['TEST','PROD'].includes(String(input.fields.environment)))throw new DataError('validation','部署位置和环境需要独立指定');
  if(!String(input.fields.credential_ref??'').startsWith('credential://'))throw new DataError('validation','只保存 credential:// 凭据引用');
  if(Object.keys(input.fields).some(key=>/secret|password|api_key|access_token/i.test(key)))throw new DataError('validation','不接收或存储真实密钥');
}
export async function saveModelDraft(input:ModelDraft,original?:RecordModel,service:PlatformService=platform,actorId='u1'){
  validateModel(input);if(service.modeFor('models')==='api')throw new DataError('unsupported','Model Registry API 尚未提供');
  await requirePreviewCredentialReference(String(input.fields.credential_ref),{provider:String(input.fields.provider),environment:String(input.fields.environment),actorId},service);
  if(original){const current=await service.get('models',original.id);if(current.revision!==original.revision)throw new DataError('conflict','模型配置已变化，请重新复核');}
  const fields={...input.fields,health:'unverified',verified_capabilities:'[]',verification_evidence:'[]',model_revision:Number(original?.fields.model_revision??0)+1,derived_from:original?.id??''};
  return service.create('models',{name:input.name,description:original?'新模型修订草稿，既有引用保持原版本':'未验证模型草稿',status:'Draft',fields,links:original?[original.id]:[]});
}
export interface ModelEvidence { stage:string;status:'passed'|'failed';detail:string }
export interface ModelConnectionPreview { input:ModelDraft;health:'healthy'|'failed';capabilities:string[];evidence:ModelEvidence[];evidenceKind:'synthetic-preview';checkedAt:string;sourceRevision?:number }
/** Read-only form preview. Never writes registry state or certifies a real endpoint. */
export async function previewModelConnection(input:ModelDraft,original?:RecordModel,service:PlatformService=platform,actorId='u1'):Promise<ModelConnectionPreview>{
  validateModel(input);
  if(service.modeFor('models')==='api')throw new DataError('unsupported','模型验证 API 尚未提供');
  await requirePreviewCredentialReference(String(input.fields.credential_ref),{provider:String(input.fields.provider),environment:String(input.fields.environment),actorId},service);
  if(original){const current=await service.get('models',original.id);if(current.revision!==original.revision)throw new DataError('conflict','模型配置已变化，不能复用旧测试');}
  const passed=new URL(String(input.fields.endpoint)).hostname.endsWith('.example.test');
  const capabilities=passed?input.fields.type==='Embedding'?['Embedding']:input.fields.type==='Vision'?['Vision']:input.fields.type==='Reranker'?['Rerank']:['Chat','Reasoning','StructuredOutput','ToolCalling','Streaming']:[];
  const evidence:ModelEvidence[]=[{stage:'连接握手',status:passed?'passed':'failed',detail:passed?'合成 Adapter 连接示例通过；不是实际网关连通证明':'预览 Adapter 不访问该端点；没有真实联网结果'},{stage:'凭据引用',status:'passed',detail:'仅验证引用格式，不读取密钥'},{stage:'能力探测',status:passed?'passed':'failed',detail:passed?'仅验证合成 Adapter 明确返回的能力，不采用声明能力':'没有可用能力证据'}];
  return {input:structuredClone(input),health:passed?'healthy':'failed',capabilities,evidence,evidenceKind:'synthetic-preview',checkedAt:new Date().toISOString(),sourceRevision:original?.revision};
}
export async function testModelConnection(model:RecordModel,fail=false,service:PlatformService=platform,actorId='u1'){
  validateModel({name:model.name,fields:model.fields});const current=await service.get('models',model.id);if(current.revision!==model.revision)throw new DataError('conflict','模型配置已变化，不能复用旧测试');
  if(service.modeFor('models')==='api')throw new DataError('unsupported','模型验证 API 尚未提供');
  await requirePreviewCredentialReference(String(model.fields.credential_ref),{provider:String(model.fields.provider),environment:String(model.fields.environment),actorId},service);
  const fixtureHost=new URL(String(model.fields.endpoint)).hostname.endsWith('.example.test');
  const passed=fixtureHost&&!fail;const capabilities=passed?model.fields.type==='Embedding'?['Embedding']:model.fields.type==='Vision'?['Vision']:model.fields.type==='Reranker'?['Rerank']:['Chat','Reasoning','StructuredOutput','ToolCalling','Streaming']:[];
  const evidence:ModelEvidence[]=[{stage:'连接握手',status:passed?'passed':'failed',detail:passed?'合成 Adapter 连接示例通过':'预览 Adapter 不访问该端点；没有真实联网结果'},{stage:'凭据引用',status:'passed',detail:'仅验证引用格式，不读取密钥'},{stage:'能力探测',status:passed?'passed':'failed',detail:passed?'仅验证合成 Adapter 明确返回的能力':'没有可用能力证据'}];
  return service.save({...current,fields:{...current.fields,health:passed?'healthy':'failed',verified_capabilities:JSON.stringify(capabilities),verification_evidence:JSON.stringify(evidence),evidence_kind:'synthetic-preview',verified_at:new Date().toISOString()}});
}
export function readModelEvidence(model:RecordModel):ModelEvidence[]{
  try{const rows:unknown=JSON.parse(String(model.fields.verification_evidence??'[]'));return Array.isArray(rows)?rows.filter((row):row is ModelEvidence=>!!row&&typeof row==='object'&&'stage'in row&&typeof row.stage==='string'&&'status'in row&&(row.status==='passed'||row.status==='failed')&&'detail'in row&&typeof row.detail==='string'):[];}catch{return [];}
}
export async function modelUsage(model:RecordModel,service:PlatformService=platform){
  const resources=[...await service.list('agents'),...await service.list('knowledge'),...await service.list('policies')];
  return resources.filter(row=>{
    const keys=row.module==='agents'?['model']:row.module==='knowledge'?['model','reranker']:['chat','embedding',...modelTasks.map(([key])=>key)];
    if(keys.some(key=>row.fields[key]===model.id)||row.links.includes(model.id))return true;
    if(row.module!=='agents')return false;
    try{const policy:unknown=JSON.parse(String(row.fields.model_policy??'null'));return !!policy&&typeof policy==='object'&&!Array.isArray(policy)&&['fast','reasoning','vision','reranker','fallback'].some(key=>key in policy&&Reflect.get(policy,key)===model.id);}catch{return false;}
  });
}
export async function disableModel(model:RecordModel,service:PlatformService=platform){
  if((await modelUsage(model,service)).length)throw new DataError('conflict','模型仍被 Agent、知识索引或生效策略引用，先完成替代与验证');
  return service.setStatus(model,'disabled');
}
export async function saveModelPolicyDraft(policy:RecordModel,fields:Record<string,Scalar>,reason:string,service:PlatformService=platform){
  const models=await service.list('models');for(const [key,label,capability] of modelTasks){const model=models.find(row=>row.id===fields[key]);if(!model||model.status!=='enabled'||model.fields.health!=='healthy'||!stringList(model.fields.verified_capabilities).includes(capability))throw new DataError('validation',label+' 需要已启用且已验证 '+capability+' 的模型');if(fields.data_location==='local'&&model.fields.location!=='local')throw new DataError('validation',label+' 超出平台本地执行边界');}
  for(const key of ['modeling_concurrency','evaluation_concurrency','task_timeout','daily_budget'])if(!Number.isFinite(Number(fields[key]))||Number(fields[key])<=0)throw new DataError('validation','并发、超时和预算必须是正数');
  if(!reason.trim())throw new DataError('validation','请填写策略修订说明');
  return service.create('revisions',{name:policy.name+' · 新修订',description:reason,status:'Draft',fields:{...fields,kind:'model-policy',policy:policy.id,parent_revision:policy.revision},links:[policy.id]});
}
export async function saveGovernanceDraft(policy:RecordModel,fields:Record<string,Scalar>,reason:string,service:PlatformService=platform){
  if(!reason.trim())throw new DataError('validation','请填写策略修订说明');
  for(const domain of governanceDomains)if(!domain.options.includes(String(fields[domain.key])))throw new DataError('validation',domain.label+' 超出已批准的策略边界');
  for(const key of ['published_agent_limit','runtime_concurrency','daily_budget','queue_timeout'])if(!Number.isFinite(Number(fields[key]))||Number(fields[key])<0)throw new DataError('validation','规模和额度配置无效');
  const current=await service.get('policies',policy.id);if(current.revision!==policy.revision)throw new DataError('conflict','上层策略已更新，请刷新后重新确认');
  const revision=await service.create('revisions',{name:policy.name+' · 治理修订',description:reason,status:'Draft',fields:{...fields,kind:'governance-policy',policy:policy.id,parent_revision:policy.revision},links:[policy.id]});
  await service.create('audit',{name:'policy.revision.created',description:reason,status:'success',fields:{target:revision.id,previous:policy.id,effective_changed:false},links:[policy.id,revision.id]});return revision;
}
export async function createPreviewCredential(provider:string,environment:string,service:PlatformService=platform,actorId='u1'){
  if(!provider||!['TEST','PROD'].includes(environment))throw new DataError('validation','请选择 Provider 和环境');
  if(service.modeFor('models')==='api')throw new DataError('unsupported','凭据创建 API 尚未提供');
  const actor=await service.get('users',actorId);if(actor.status!=='enabled'||actor.fields.principal_kind!=='human')throw new DataError('permission','需要启用的 Human User');
  const reference='credential://preview/'+crypto.randomUUID();
  await service.create('revisions',{name:provider+' · 合成凭据引用',description:'仅用于前端预览；没有存储真实密钥',status:'available',fields:{kind:'credential-reference',provider,environment,credential_ref:reference,allowed_user_ids:JSON.stringify([actor.id]),synthetic:true},links:[]});return reference;
}
export async function synchronizeGatewayPreview(service:PlatformService=platform){
  if(service.modeFor('models')==='api')throw new DataError('unsupported','模型网关同步 API 尚未提供');
  const models=(await service.list('models')).filter(model=>model.status==='enabled');
  const invalid=models.filter(model=>model.fields.health!=='healthy'||!stringList(model.fields.verified_capabilities).length);
  if(invalid.length)throw new DataError('conflict','未验证模型不能同步：'+invalid.map(model=>model.name).join('、'));
  return service.create('revisions',{name:'模型网关同步预览',description:'只记录已验证模型与凭据引用；不连接真实网关',status:'Previewed',fields:{kind:'gateway-synchronization',model_ids:JSON.stringify(models.map(model=>model.id)),count:models.length},links:models.map(model=>model.id)});
}
