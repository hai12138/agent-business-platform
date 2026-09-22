import { DataError, type RecordModel } from './contracts';
import { platform, type PlatformService } from './service';

export function stringList(value: unknown): string[] {
  try { const parsed:unknown=JSON.parse(String(value??'[]')); return Array.isArray(parsed)?parsed.filter((item):item is string=>typeof item==='string'):[]; } catch { return []; }
}
/** Mock preview guard only: production authorization remains a backend contract gap. */
export function taskAccess(work:RecordModel,instance:RecordModel,actor:RecordModel|undefined,roles:RecordModel[]) {
  if(!actor||actor.module!=='users'||actor.status!=='enabled'||actor.fields.principal_kind!=='human')return {approve:false,supplement:false,reason:'当前主体没有办理权限'};
  const applicant=instance.fields.applicant===actor.id;
  const assigned=work.fields.assignee===actor.id;
  const role=roles.find(row=>row.id===work.fields.role_ref&&row.status==='enabled');
  const member=!!role&&stringList(role.fields.member_ids).includes(actor.id);
  const scoped=work.fields.action_scope===instance.fields.business&&work.fields.task_version===instance.fields.version;
  const approve=work.status==='待处理'&&instance.fields.workflow_state==='WAITING_HUMAN'&&assigned&&!applicant&&member&&scoped;
  const supplement=work.status==='待补录'&&instance.fields.workflow_state==='WAITING_SUPPLEMENT'&&applicant;
  return {approve,supplement,reason:approve||supplement?'':applicant?'申请人不能审批自己的申请':!assigned?'任务不属于当前处理人':!member?'缺少业务角色办理权限':!scoped?'任务范围或固定版本不匹配':'当前任务已不可办理'};
}
export async function checkedTask(work:RecordModel,actorId:string,action:'approve'|'supplement',service:PlatformService=platform){
  if(service.modeFor('work')==='api')throw new DataError('unsupported','任务办理 API 尚未提供');
  const current=await service.get('work',work.id);const instance=await service.get('instances',String(current.fields.instance));
  if(current.revision!==work.revision)throw new DataError('conflict','任务已修改，请刷新并重新确认');
  const actor=await service.get('users',actorId);const roles=await service.list('business-roles');
  const access=taskAccess(current,instance,actor,roles);
  if(!access[action])throw new DataError('permission','办理权限校验未通过：'+access.reason);
  return {current,instance,actor};
}
export interface RuntimeStep { id:string;name:string;state:string }
export function frozenRuntimeSteps(instance:RecordModel):RuntimeStep[]{
  try {const rows:unknown=JSON.parse(String(instance.fields.workflow_snapshot??'[]'));return Array.isArray(rows)?rows.filter((row):row is RuntimeStep=>!!row&&typeof row==='object'&&'id' in row&&typeof row.id==='string'&&'name' in row&&typeof row.name==='string'&&'state' in row&&typeof row.state==='string'):[];}catch{return [];}
}
export async function getRuntimeView(id:string,actorId='u1',service:PlatformService=platform){
  const instance=await service.get('instances',id);const tasks=(await service.list('work')).filter(row=>row.fields.instance===id);
  const actor=await service.get('users',actorId);const roles=await service.list('business-roles');
  return {instance,tasks:tasks.map(task=>({task,access:taskAccess(task,instance,actor,roles)})),steps:frozenRuntimeSteps(instance),traces:(await service.list('traces')).filter(row=>row.fields.instance===id)};
}
export interface PreviewCallback { eventId:string;source:string;requestId:string;instanceId:string;version:string;sequence:number;receivedAt:string;signatureVerified:boolean;result:'succeeded'|'failed' }
/** Verification inputs are synthetic adapter evidence, not caller proof for a real API. */
export async function applyVerifiedCallback(input:PreviewCallback,service:PlatformService=platform){
  if(service.modeFor('instances')==='api')throw new DataError('unsupported','回调校验 API 尚未提供');
  const instance=await service.get('instances',input.instanceId);const events=await service.list('traces');
  const prior=events.find(row=>row.fields.callback_event_id===input.eventId);
  if(prior){if(prior.fields.callback_digest!==JSON.stringify(input))throw new DataError('conflict','重复事件载荷不一致，已隔离');return {duplicate:true,instance};}
  const age=Math.abs(Date.now()-Date.parse(input.receivedAt));
  const reasons=[!input.signatureVerified?'签名未验证':'',input.source!==instance.fields.callback_source?'来源不匹配':'',input.requestId!==instance.fields.external_request_id?'业务关联不匹配':'',input.version!==instance.fields.version?'固定版本不匹配':'',!Number.isFinite(age)||age>300000?'回调时间已过期':'',!input.eventId?'缺少事件 ID':'',input.sequence!==Number(instance.fields.external_sequence??0)+1?'回调顺序不匹配':'',instance.fields.workflow_state!=='WAITING_EXTERNAL'?'当前状态不接受回调':''].filter(Boolean);
  if(reasons.length){await service.create('traces',{name:'外部回调已隔离',description:reasons.join('；'),status:'isolated',fields:{instance:instance.id,event_id:input.eventId,source:input.source,verification:'rejected'},links:[instance.id]});throw new DataError('validation',reasons.join('；'));}
  const updated=await service.save({...instance,status:input.result==='succeeded'?'已完成':'外部执行失败',fields:{...instance.fields,workflow_state:input.result==='succeeded'?'COMPLETED':'WAITING_RECONCILIATION',integration_status:input.result==='succeeded'?'SUCCEEDED':'FAILED',external_sequence:input.sequence}});
  await service.create('traces',{name:'外部回调校验完成',description:'来源 → 签名 → 时效 → 业务关联 → 固定版本 → 顺序 → 状态 → 恢复',status:'success',fields:{instance:instance.id,callback_event_id:input.eventId,callback_digest:JSON.stringify(input),source:input.source,verification:'verified'},links:[instance.id]});
  return {duplicate:false,instance:updated};
}
export async function remindTask(instance:RecordModel,actorId='u1',service:PlatformService=platform){
  const actor=await service.get('users',actorId);
  if(actor.status!=='enabled'||actor.id!==instance.fields.applicant||instance.fields.workflow_state!=='WAITING_HUMAN')throw new DataError('permission','当前实例不可催办');
  const events=await service.list('audit');const recent=events.some(event=>event.name==='task.reminded'&&event.fields.target===instance.id&&Date.now()-Date.parse(event.updatedAt)<60000);
  if(recent)throw new DataError('conflict','已发送催办，请勿重复提交');
  return service.create('audit',{name:'task.reminded',description:'申请人催办当前任务',status:'success',fields:{actor:actor.id,target:instance.id},links:[instance.id]});
}
