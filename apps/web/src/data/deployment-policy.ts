import { DataError,type RecordModel } from './contracts';
import { platform,type PlatformService } from './service';
import { readReleaseSnapshot } from './release-snapshot';
export interface DeploymentPolicyInput {concurrency:number;dailyTokens:number;timeout:number}
function ceiling(value:unknown):number|undefined{return typeof value==='number'&&Number.isFinite(value)&&Number.isInteger(value)&&value>0?value:undefined;}
function narrower(agent:unknown,upper:unknown){const a=ceiling(agent),b=ceiling(upper);return a===undefined?undefined:b===undefined?a:Math.min(a,b);}
export async function deploymentPolicyView(deployment:RecordModel,service:PlatformService=platform){
  const policy=(await service.list('policies')).find(row=>row.fields.scope==='platform'&&row.status==='enabled');
  const snapshot=readReleaseSnapshot(deployment),base=snapshot?.modelPolicy??{};
  const maxTimeout=ceiling(policy?.fields.max_timeout),agentTimeout=ceiling(base.timeout);
  const limits={concurrency:narrower(base.concurrency,policy?.fields.max_concurrency),dailyTokens:narrower(base.dailyTokens,policy?.fields.max_daily_tokens),timeout:maxTimeout!==undefined&&agentTimeout!==undefined?Math.min(maxTimeout,agentTimeout):undefined};
  let override:Partial<DeploymentPolicyInput>={};
  try{const parsed:unknown=JSON.parse(String(deployment.fields.model_policy_override??'{}'));if(parsed&&typeof parsed==='object'&&!Array.isArray(parsed))override=parsed;}catch{ /* No trustworthy override; base remains visible, save still needs validation. */ }
  const inherited={concurrency:ceiling(override.concurrency)??ceiling(base.concurrency),dailyTokens:ceiling(override.dailyTokens)??ceiling(base.dailyTokens),timeout:ceiling(override.timeout)??ceiling(base.timeout)};
  const missing=[!snapshot?'缺少固定 Deployment 依赖及模型策略快照':'',!policy?'缺少启用的平台策略':'',maxTimeout===undefined?'平台 max_timeout 尚未明确定义':'',limits.concurrency===undefined?'Agent 模型并发上限尚未明确定义':'',limits.dailyTokens===undefined?'Agent 每日Token上限尚未明确定义':'',agentTimeout===undefined?'Agent 请求超时上限尚未明确定义':''].filter(Boolean);
  const pools=['fast','reasoning','vision','reranker','fallback'].map(purpose=>{const id=String(base[purpose]??''),row=snapshot?.dependencies.find(item=>item.module==='models'&&item.id===id);return {purpose,id,name:row?.name??(id?'证据缺失':'未配置'),version:row?.version??'',revision:row?.revision??0};});
  return {policy,snapshot,limits,inherited,missing,pools,dataLocation:policy?.fields.data_location==='local'?'local':String(base.dataLocation??'未确认'),cloudFallback:policy?.fields.cloud_fallback===false?false:base.cloudFallback===true,monetaryBudgetCeiling:ceiling(policy?.fields.max_budget)};
}
export type DeploymentPolicyView=Awaited<ReturnType<typeof deploymentPolicyView>>;
export function validateDeploymentPolicy(view:DeploymentPolicyView,input:DeploymentPolicyInput):string[]{
  const errors=[...view.missing];
  for(const [key,label] of [['concurrency','并发'],['dailyTokens','每日Token预算'],['timeout','请求超时']] as const){
    const value=input[key],max=view.limits[key];
    if(!Number.isFinite(value)||!Number.isInteger(value)||value<1||max===undefined||value>max)errors.push(label+'必须为正整数且不超过明确上限 '+(max??'未定义'));
  }
  return errors;
}
/** Saves a new Mock override revision, never writes into a running deployment. */
export async function saveDeploymentPolicyOverride(deployment:RecordModel,input:DeploymentPolicyInput,reason:string,service:PlatformService=platform){
  if(service.modeFor('deployments')==='api')throw new DataError('unsupported','部署策略 API 尚未提供');
  const current=await service.get('deployments',deployment.id);
  if(current.revision!==deployment.revision||current.fields.snapshot!==deployment.fields.snapshot)throw new DataError('conflict','部署已变化，请保留输入并重新复核');
  const view=await deploymentPolicyView(current,service),errors=validateDeploymentPolicy(view,input);
  if(!reason.trim())errors.push('请填写变更说明');if(errors.length)throw new DataError('validation',errors.join('；'));
  return service.create('revisions',{name:deployment.name+' · 模型策略修订',description:reason.trim(),status:'Draft',fields:{kind:'deployment-policy',deployment:deployment.id,parent_revision:deployment.revision,parent_policy:view.policy!.id,parent_policy_revision:view.policy!.revision,...input,budget_unit:'tokens/day',model_policy_override:JSON.stringify(input),model_policy_snapshot:JSON.stringify(view.snapshot!.modelPolicy),dependency_snapshot:String(deployment.fields.snapshot),data_location:view.dataLocation,cloud_fallback:view.cloudFallback,requires_revalidation:true},links:[deployment.id,view.policy!.id]});
}
