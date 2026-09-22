import { DataError,type RecordModel,type RepositoryMutation,type Scalar } from './contracts';
import { platform,type PlatformService } from './service';
import { requireReleasePublication } from './release-authorization';

import { stringList } from './runtime';
import { captureReleaseSnapshot,readReleaseSnapshot,type ReleaseDependency } from './release-snapshot';
export interface ReleaseCheck { id:string;label:string;passed:boolean;detail:string;evidence?:string[] }
export interface ReleaseConfirmation { actorId:string;reason:string;confirmed:boolean }
/** Preview orchestration; stable routing changes only after every existing guard succeeds. */
export async function publishRelease(deployment:RecordModel,channel:RecordModel,input:ReleaseConfirmation,service:PlatformService=platform){
  const actor=await requireReleasePublication(input.actorId,service);
  await confirm(input,service);const current=await service.get('deployments',deployment.id);const entry=await service.get('channels',channel.id);
  if(current.revision!==deployment.revision||entry.revision!==channel.revision)throw new DataError('conflict','发布候选或渠道已变化，请重新预检');
  if(current.fields.environment!=='TEST'||current.status!=='运行中'||entry.status!=='enabled')throw new DataError('conflict','需要运行中的 TEST 候选与启用渠道');
  const preflight=await inspectReleasePreflight(current,service);const failed=preflight.checks.filter(check=>!check.passed);if(failed.length)throw new DataError('conflict','发布阻断：'+failed.map(check=>check.label).join('、'));
  const result=await recordConfirmedPublication(current,entry,input,service,[actor,current,entry,...preflight.reads]);
  return {deployment:result.deployment,channel:result.channel!,previousDeploymentId:String(entry.fields.deployment??'')};
}
/** One Mock transaction: immutable PROD copy, explicit confirmation receipt and stable route. */
async function recordConfirmedPublication(candidate:RecordModel,channel:RecordModel|undefined,input:ReleaseConfirmation,service:PlatformService,reads:RecordModel[]){
  if(['deployments','channels','audit'].some(module=>service.modeFor(module as 'deployments'|'channels'|'audit')==='api'))throw new DataError('unsupported','发布命令仅支持 Mock；预览确认记录不代替生产授权或外部审批');
  const existing=(await service.list('deployments')).find(row=>row.fields.promoted_from===candidate.id&&row.fields.version===candidate.fields.version&&row.fields.snapshot===candidate.fields.snapshot&&row.fields.environment==='PROD'&&row.status==='运行中'&&row.fields.health==='verified');
  const deploymentId=existing?.id??'promoted-'+candidate.id+'-r'+candidate.revision;
  const creates:Array<RepositoryMutation['creates'][number]>=[];
  if(!existing)creates.push({module:'deployments',id:deploymentId,input:{name:candidate.name.replace('TEST','PROD'),description:'从 TEST 晋级的同一不可变版本',status:'运行中',fields:{...candidate.fields,environment:'PROD',promoted_from:candidate.id},links:[candidate.id]}});
  creates.push({module:'audit',id:crypto.randomUUID(),input:{name:'release.confirmed',description:input.reason.trim(),status:'success',fields:{actor:input.actorId,candidate:candidate.id,candidate_revision:candidate.revision,channel:channel?.id??'',channel_revision:channel?.revision??0,previous_deployment:String(channel?.fields.deployment??''),target:deploymentId,version:candidate.fields.version,snapshot:candidate.fields.snapshot,explicit_confirmation:true,confirmed_at:new Date().toISOString(),evidence_kind:'synthetic-preview'},links:[candidate.id,deploymentId,...(channel?[channel.id]:[])]}});
  const updates=channel&&channel.fields.deployment!==deploymentId?[{...channel,fields:{...channel.fields,deployment:deploymentId}}]:[];
  const checks=[...reads,...(existing?[existing]:[])].map(row=>({module:row.module,id:row.id,revision:row.revision}));
  const result=await service.mock.commit({updates,creates,checks});
  return {deployment:existing??result.created.find(row=>row.id===deploymentId)!,channel:result.updated.find(row=>row.id===channel?.id)??channel};
}
export async function releasePreflight(deployment:RecordModel,service:PlatformService=platform):Promise<ReleaseCheck[]>{
  return (await inspectReleasePreflight(deployment,service)).checks;
}
async function inspectReleasePreflight(deployment:RecordModel,service:PlatformService){
  const agent=await service.get('agents',String(deployment.fields.agent));const tests=(await service.list('tests')).filter(row=>row.fields.agent===agent.id);const model=await service.get('models',String(agent.fields.model));
  const records=(await Promise.all((['businesses','capabilities','knowledge','business-roles','data-sources','models','policies'] as const).map(module=>service.list(module)))).flat();
  const snapshot=readReleaseSnapshot(deployment),current=captureReleaseSnapshot(agent,records);
  const exact=!!snapshot&&JSON.stringify(snapshot)===JSON.stringify(current);
  const describe=(row:ReleaseDependency)=>row.name+' · '+row.id+' / v'+(row.version||'—')+' / r'+row.revision+' · '+row.status;
  const dependencies=snapshot?.dependencies??[];
  const category=(id:string,label:string,categories:string[]):ReleaseCheck=>{const rows=dependencies.filter(row=>categories.includes(row.category));const passed=!!snapshot&&rows.every(row=>row.revision>0&&(['Business','Business Capability','Enterprise Capability','Knowledge'].includes(row.category)?row.status==='Published':row.status==='enabled')&&current.dependencies.some(live=>live.module===row.module&&live.id===row.id&&JSON.stringify(live)===JSON.stringify(row)));return {id,label,passed,detail:rows.length+' 项固定引用；'+(passed?'来源与当前安全状态一致':'缺失、撤销或修订不一致'),evidence:rows.map(describe)};};
  const checks:ReleaseCheck[]=[
    {id:'immutable',label:'不可变 Agent Version',passed:agent.status==='Published'&&agent.fields.version===deployment.fields.version&&snapshot?.agent.revision===agent.revision,detail:'Agent '+agent.id+' / v'+deployment.fields.version+' / r'+(snapshot?.agent.revision??'证据缺失')},
    category('business-capability','Business / Capability Version',['Business','Business Capability','Enterprise Capability']),
    category('roles','角色与权限引用',['Business Role']),
    category('knowledge','Knowledge Version / Index',['Knowledge']),
    category('providers','数据动作 / Provider / Callback 契约',['Provider']),
    {id:'snapshot',label:'依赖快照锁定',passed:exact,detail:!snapshot?'旧快照证据缺失；请重新创建 TEST 候选，不补造历史依赖':exact?'分类依赖、版本、修订与证据已锁定；PROD 不重新构建':'固定快照与当前依赖不一致；请重新创建并验证 TEST 候选',evidence:dependencies.map(describe)},
    {id:'regression',label:'同版本回归验证',passed:tests.length>0&&tests.every(test=>test.status==='通过'&&test.fields.version===deployment.fields.version),detail:tests.filter(test=>test.status==='通过'&&test.fields.version===deployment.fields.version).length+' / '+tests.length+' 条通过'},
    {id:'model',label:'模型能力与健康',passed:model.status==='enabled'&&model.fields.health==='healthy'&&stringList(model.fields.verified_capabilities).includes('Chat'),detail:'使用已验证的 Chat 能力和有效模型引用'},
    {id:'binding',label:'运行时绑定',passed:deployment.fields.runtime_binding==='verified',detail:'环境资源绑定需已验证'},
    {id:'health',label:'部署健康检查',passed:deployment.fields.health==='verified',detail:'恢复和晋级前复核运行健康'},
  ];
  return {checks,reads:[agent,model,...tests,...records]};
}
async function confirm(input:ReleaseConfirmation,service:PlatformService){
  if(!input.reason.trim())throw new DataError('validation','请填写变更原因');if(!input.confirmed)throw new DataError('validation','请确认变更影响');
  const actor=await service.get('users',input.actorId);if(actor.status!=='enabled'||actor.fields.principal_kind!=='human')throw new DataError('permission','当前主体不能提交预览变更');
  if(service.modeFor('deployments')==='api')throw new DataError('unsupported','发布与运行 API 尚未提供');
}
export async function confirmPromotion(deployment:RecordModel,input:ReleaseConfirmation,service:PlatformService=platform){
  const actor=await requireReleasePublication(input.actorId,service);
  await confirm(input,service);const current=await service.get('deployments',deployment.id);if(current.revision!==deployment.revision)throw new DataError('conflict','部署已变化，请重新执行发布前检查');
  const preflight=await inspectReleasePreflight(current,service);const failed=preflight.checks.filter(check=>!check.passed);if(failed.length)throw new DataError('conflict','发布阻断：'+failed.map(check=>check.label).join('、'));
  if(current.fields.environment!=='TEST'||current.status!=='运行中')throw new DataError('conflict','仅运行中的 TEST Deployment 可以晋级');
  return (await recordConfirmedPublication(current,undefined,input,service,[actor,current,...preflight.reads])).deployment;
}
export async function changeDeploymentState(deployment:RecordModel,status:'已暂停'|'运行中',input:ReleaseConfirmation,service:PlatformService=platform){
  await confirm(input,service);const current=await service.get('deployments',deployment.id);if(current.revision!==deployment.revision)throw new DataError('conflict','部署状态已变化，请刷新');
  if(status==='运行中'&&(current.fields.health!=='verified'||current.fields.runtime_binding!=='verified'))throw new DataError('conflict','恢复前健康与运行时绑定检查未通过');
  const result=await service.save({...current,status});await service.create('audit',{name:status==='已暂停'?'deployment.paused':'deployment.resumed',description:input.reason,status:'success',fields:{actor:input.actorId,target:current.id,version:current.fields.version},links:[current.id]});return result;
}
export async function switchChannelBinding(channel:RecordModel,deployment:RecordModel,input:ReleaseConfirmation,service:PlatformService=platform){
  await confirm(input,service);const current=await service.get('channels',channel.id);const target=await service.get('deployments',deployment.id);
  if(current.revision!==channel.revision||target.revision!==deployment.revision)throw new DataError('conflict','渠道或目标部署已变化，请刷新');
  if(target.status!=='运行中'||target.fields.health!=='verified'||!target.fields.snapshot)throw new DataError('conflict','目标不是健康的稳定部署');
  const result=await service.save({...current,fields:{...current.fields,deployment:target.id}});await service.create('audit',{name:'channel.binding.changed',description:input.reason,status:'success',fields:{actor:input.actorId,target:current.id,previous:String(current.fields.deployment),next:target.id,version:target.fields.version,existing_instances_unchanged:true},links:[current.id,target.id]});return result;
}
export function channelConfigurationChecks(channel:RecordModel,fields:Record<string,Scalar>):ReleaseCheck[]{
  const api=channel.fields.type==='API';const enterprise=channel.fields.type!=='Web';
  return [{id:'identity',label:api?'独立 Service Identity':'可信企业 / 应用标识',passed:!enterprise||(api?String(fields.service_identity??'').startsWith('service://'):!!fields.application_id),detail:api?'服务主体必须使用 service:// 引用，不能使用 Human User ID':'企业来源不按展示名称自动合并'},
    {id:'credential',label:'凭据引用',passed:!enterprise||String(fields.credential_ref??'').startsWith('credential://'),detail:'仅保存凭据引用，不接收真实密钥'},
    {id:'signature',label:'回调验证配置',passed:!enterprise||api||String(fields.verify_ref??'').startsWith('credential://')&&String(fields.encryption_ref??'').startsWith('credential://'),detail:'验签引用、加密引用与回调来源需匹配'},
    {id:'environment',label:'环境与范围',passed:['TEST','PROD'].includes(String(fields.environment??'TEST')),detail:'对话 API 渠道和 Business Capability API 暴露独立'}];
}
export async function saveChannelDraft(channel:RecordModel,fields:Record<string,Scalar>,service:PlatformService=platform){
  if(Object.keys(fields).some(key=>/secret|password|token$|api_key/i.test(key)))throw new DataError('validation','只允许凭据引用，不保存密钥');
  const current=await service.get('channels',channel.id);if(current.revision!==channel.revision)throw new DataError('conflict','渠道配置已变更');
  const checks=channelConfigurationChecks(channel,fields);return service.save({...current,fields:{...current.fields,config_draft:JSON.stringify(fields),draft_verification:checks.every(check=>check.passed)?'structure_verified':'incomplete'}});
}
export async function saveDeploymentPolicyDraft(deployment:RecordModel,budget:number,timeout:number,reason:string,service:PlatformService=platform){
  const policy=(await service.list('policies')).find(row=>row.fields.scope==='platform');if(!policy)throw new DataError('conflict','平台模型策略缺失');
  const maxBudget=policy.fields.max_budget,maxTimeout=policy.fields.max_timeout;
  if(typeof maxBudget!=='number'||!Number.isFinite(maxBudget)||maxBudget<0)throw new DataError('validation','货币预算 ceiling 未明确定义；不能把默认 budget 推断为上限，请使用有单位的 Token 策略草稿');
  if(typeof maxTimeout!=='number'||!Number.isFinite(maxTimeout)||!Number.isFinite(budget)||!Number.isFinite(timeout)||!reason.trim()||budget<0||timeout<1||budget>maxBudget||timeout>maxTimeout)throw new DataError('validation','Deployment 只能收紧明确额度和 max_timeout，且需要原因');
  const current=await service.get('deployments',deployment.id);if(current.revision!==deployment.revision)throw new DataError('conflict','部署已变化，请重新复核');
  return service.create('revisions',{name:deployment.name+' · 模型策略修订',description:reason,status:'Draft',fields:{kind:'deployment-policy',deployment:deployment.id,budget,timeout,parent_policy:policy.id},links:[deployment.id,policy.id]});
}
