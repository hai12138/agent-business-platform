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
export class CallbackIsolationError extends DataError {
  constructor(public readonly evidence:RecordModel){super('validation',evidence.description);this.name='CallbackIsolationError';}
}
/** Replays only an already recorded synthetic adapter event, never a production callback. */
export async function replayStoredCallback(evidenceId:string,service:PlatformService=platform){
  if(service.modeFor('traces')==='api')throw new DataError('unsupported','回调校验 API 尚未提供');
  const evidence=await service.get('traces',evidenceId);let value:unknown;
  try{value=JSON.parse(String(evidence.fields.callback_digest));}catch{throw new DataError('validation','缺少可重放的已验证合成事件');}
  if(evidence.fields.verification!=='verified'||evidence.fields.evidence_kind!=='synthetic-preview'||!value||typeof value!=='object')throw new DataError('validation','缺少可重放的已验证合成事件');
  const event=value as Record<string,unknown>;
  if(['eventId','source','requestId','instanceId','version','receivedAt'].some(key=>typeof event[key]!=='string')||typeof event.sequence!=='number'||event.signatureVerified!==true||!['succeeded','failed'].includes(String(event.result))||event.eventId!==evidence.fields.callback_event_id||event.instanceId!==evidence.fields.instance)throw new DataError('validation','已存事件证据不完整');
  return applyVerifiedCallback(event as unknown as PreviewCallback,service);
}
async function callbackReceipt(input:PreviewCallback,instance:RecordModel,reasons:{code:string;detail:string}[],duplicate:boolean,service:PlatformService){
  const id=crypto.randomUUID(),status=duplicate?'ignored':'isolated',description=reasons.map(row=>row.detail).join('；');
  const result=await service.mock.commit({updates:[],creates:[
    {module:'traces',id,input:{name:duplicate?'重复回调已忽略':'外部回调已隔离',description,status,fields:{instance:instance.id,event_id:input.eventId,source:input.source,request_id:input.requestId,version:input.version,sequence:input.sequence,received_at:input.receivedAt,verification:duplicate?'duplicate':'rejected',reason_codes:JSON.stringify(reasons.map(row=>row.code)),business_state_unchanged:true,business_status:instance.status,workflow_state:instance.fields.workflow_state,integration_status:instance.fields.integration_status,evidence_kind:'synthetic-preview'},links:[instance.id]}},
    {module:'audit',id:crypto.randomUUID(),input:{name:duplicate?'callback.ignored':'callback.isolated',description,status,fields:{target:instance.id,evidence:id,event_id:input.eventId,actor:'synthetic-callback-adapter',evidence_kind:'synthetic-preview'},links:[instance.id,id]}}
  ]});return result.created[0];
}
/** Verification inputs are synthetic adapter evidence, not caller proof for a real API. */
export async function applyVerifiedCallback(input:PreviewCallback,service:PlatformService=platform){
  if(['instances','traces','audit'].some(module=>service.modeFor(module as 'instances'|'traces'|'audit')==='api'))throw new DataError('unsupported','回调校验 API 尚未提供');
  const instance=await service.get('instances',input.instanceId);const events=await service.list('traces');
  const prior=events.find(row=>row.fields.callback_event_id===input.eventId);
  if(prior){if(prior.fields.callback_digest!==JSON.stringify(input))throw new CallbackIsolationError(await callbackReceipt(input,instance,[{code:'duplicate_payload',detail:'重复事件载荷不一致，已隔离'}],false,service));return {duplicate:true,instance,evidence:await callbackReceipt(input,instance,[{code:'duplicate',detail:'事件已处理，忽略重复回传'}],true,service)};}
  const age=Math.abs(Date.now()-Date.parse(input.receivedAt));
  const reasons=[
    {code:'signature',detail:'签名未验证',failed:!input.signatureVerified},
    {code:'source',detail:'来源不匹配',failed:input.source!==instance.fields.callback_source},
    {code:'correlation',detail:'业务关联不匹配',failed:input.requestId!==instance.fields.external_request_id},
    {code:'version',detail:'固定版本不匹配',failed:input.version!==instance.fields.version},
    {code:'time',detail:'回调时间已过期',failed:!Number.isFinite(age)||age>300000},
    {code:'event_id',detail:'缺少事件 ID',failed:!input.eventId.trim()},
    {code:'sequence',detail:'回调顺序不匹配',failed:!Number.isSafeInteger(input.sequence)||input.sequence!==Number(instance.fields.external_sequence??0)+1},
    {code:'state',detail:'当前状态不接受回调',failed:instance.fields.workflow_state!=='WAITING_EXTERNAL'}
  ].filter(row=>row.failed);
  if(reasons.length)throw new CallbackIsolationError(await callbackReceipt(input,instance,reasons,false,service));
  const updated:RecordModel={...instance,status:input.result==='succeeded'?'已完成':'外部执行失败',fields:{...instance.fields,workflow_state:input.result==='succeeded'?'COMPLETED':'WAITING_RECONCILIATION',integration_status:input.result==='succeeded'?'SUCCEEDED':'FAILED',external_sequence:input.sequence}};
  const evidenceId=crypto.randomUUID();
  const committed=await service.mock.commit({updates:[updated],creates:[{module:'traces',id:evidenceId,input:{name:'外部回调校验完成',description:'来源 → 签名 → 时效 → 业务关联 → 固定版本 → 顺序 → 状态 → 恢复',status:'success',fields:{instance:instance.id,callback_event_id:input.eventId,callback_digest:JSON.stringify(input),source:input.source,verification:'verified',evidence_kind:'synthetic-preview',stage_evidence:JSON.stringify(['来源','签名','时效','业务关联','固定版本','顺序','状态'].map((label,index)=>({id:'callback-check-'+index,label,detail:'本次合成 Adapter 证据校验已记录',outcome:'passed'}))),recovery_evidence:JSON.stringify({eventId:input.eventId,requestId:input.requestId,result:input.result})},links:[instance.id]}},{module:'audit',id:crypto.randomUUID(),input:{name:'callback.applied',description:'合成回调验证与同实例恢复原子保存',status:'success',fields:{target:instance.id,evidence:evidenceId,actor:'synthetic-callback-adapter',event_id:input.eventId},links:[instance.id,evidenceId]}}]});
  return {duplicate:false,instance:committed.updated[0],evidence:committed.created[0]};
}
export async function remindTask(instance:RecordModel,actorId='u1',service:PlatformService=platform){
  const actor=await service.get('users',actorId);
  if(actor.status!=='enabled'||actor.id!==instance.fields.applicant||instance.fields.workflow_state!=='WAITING_HUMAN')throw new DataError('permission','当前实例不可催办');
  const events=await service.list('audit');const recent=events.some(event=>event.name==='task.reminded'&&event.fields.target===instance.id&&Date.now()-Date.parse(event.updatedAt)<60000);
  if(recent)throw new DataError('conflict','已发送催办，请勿重复提交');
  return service.create('audit',{name:'task.reminded',description:'申请人催办当前任务',status:'success',fields:{actor:actor.id,target:instance.id},links:[instance.id]});
}
