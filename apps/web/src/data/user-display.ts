/** Display labels only; original values continue to drive filtering, authority and commands. */
const labels:Readonly<Record<string,string>>={
 Draft:'草稿',Frozen:'已冻结',Published:'已发布',Ready:'就绪',Confirmed:'已确认',Conflict:'冲突',
 'Needs Confirmation':'待确认',NeedsConfirmation:'待确认','Missing Dependency':'缺少依赖',MissingDependency:'缺少依赖',
 'Not Applicable':'不适用',NotApplicable:'不适用','Design Ready':'设计就绪','Test Ready':'测试就绪','Production Ready':'生产就绪',
 enabled:'启用',disabled:'停用',archived:'已归档',active:'有效',inactive:'无效',unbound:'已解绑',success:'成功',failed:'失败',Error:'错误',Pending:'待处理',
 pending:'待处理',complete:'已完成',streaming:'生成中',attached:'已附加',
 WAITING_HUMAN:'等待人员办理',WAITING_EXTERNAL:'等待外部结果',WAITING_SUPPLEMENT:'等待补录',REJECTED:'已驳回',COMPLETED:'已完成',WAITING_RECONCILIATION:'待核实',
 NOT_STARTED:'未开始',SUCCEEDED:'已成功',FAILED:'已失败',
};
const commands:Readonly<Record<string,string>>={pending:'等待处理',dispatching:'正在核实',succeeded:'已确认',failed:'失败',outcome_unknown:'结果待核实'};
const steps:Readonly<Record<string,string>>={completed:'已完成',active:'当前步骤',pending:'等待办理'};
const verification:Readonly<Record<string,string>>={verified:'已验证',duplicate:'重复回调',rejected:'已拒绝'};
const auditEvents:Readonly<Record<string,string>>={
 'work.approved':'审批通过','work.rejected':'申请驳回','work.returned':'退回补录','work.resubmitted':'补录重提',
 'callback.applied':'回调已应用','callback.ignored':'重复回调已忽略','callback.isolated':'回调已隔离','task.reminded':'任务已提醒',
};
function display(value:unknown,table:Readonly<Record<string,string>>):string{
 const key=String(value??'—');return Object.prototype.hasOwnProperty.call(table,key)?table[key]:key;
}
export function userDisplay(value:unknown):string{return display(value,labels);}
export function userCommandDisplay(value:unknown):string{return display(value,commands);}
export function userStepDisplay(value:unknown):string{return display(value,steps);}
export function userVerificationDisplay(value:unknown):string{return display(value,verification);}
/** Apply only to audit-module event identifiers, never arbitrary record names. */
export function userAuditEventDisplay(value:unknown):string{return display(value,auditEvents);}
/** Preserve Status colors using the original value, before translating its label. */
export function userTone(value:string){
 return /^(Ready|Confirmed|Published|enabled|active|success|通过|已发布|运行中|已完成|启用)$/.test(value)?'green':/Conflict|Error|failed|失败|异常/.test(value)?'red':/Missing|Needs|Draft|Pending|待|草稿/.test(value)?'amber':/disabled|archived|inactive|停用/.test(value)?'muted':'blue';
}
export function userError(value:string):string{
 return /^[A-Za-z_][A-Za-z0-9_.:-]*$/.test(value)?'操作未完成，请核对当前状态（错误码：'+value+'）':value;
}
