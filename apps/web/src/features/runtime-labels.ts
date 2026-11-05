const labels:Readonly<Record<string,string>>={starting:'启动中',running:'运行中',completed:'已完成',cancelled:'已取消',intervention_required:'需要介入',pending:'等待处理',dispatching:'正在核实',succeeded:'已确认',failed:'失败',outcome_unknown:'结果待核实',unclaimed:'待认领',assigned:'已分配',in_progress:'处理中'};
const scopes:Readonly<Record<string,string>>={workflow_observation:'工作流状态观察',task_observation:'任务状态观察',timer_execution:'定时器执行'};
const recoveries:Readonly<Record<string,string>>={reread:'重新读取',correct_input:'修正输入',refresh_and_confirm:'刷新后重新确认',repair_required:'需要修复',reconcile:'核对已有执行结果'};
const nodes:Readonly<Record<string,string>>={start:'开始',end:'结束',human_task:'人工任务',capability:'企业能力',gateway:'网关',timer:'定时等待'};
const events:Readonly<Record<string,string>>={
 'capability.waiting':'外部能力已受理','capability.resume_requested':'外部结果已核实，正在继续流程','capability.resumed':'外部能力节点已完成','capability.resume_unknown':'流程继续结果待核实',
 'start.dispatching':'启动正在核实','start.failed':'启动未执行','start.outcome_unknown':'启动结果待核实','instance.start_requested':'已申请启动','instance.started':'实例已启动','task.created':'任务已建立','task.assigned':'任务已分配','task.candidates_resolved':'候选人已解析','task.action_requested':'动作已受理','task.action_executed':'动作已执行','task.completed':'任务已完成','task.cancelled':'任务已取消','task.action_failed':'动作未执行','task.claimed':'任务已认领','task.released':'任务已释放','timer.fired':'定时等待已结束','instance.completed':'流程已完成','instance.cancelled':'实例已取消','business.status_changed':'业务状态已变更','intervention.required':'需要人工介入','intervention.resolved':'介入问题已解决',
 'task.delegated':'任务已委派','task.transferred':'任务已转交','task.participant_added':'已增加任务参与人','task.delegation_resolved':'委派结果已返回原处理人',
};
function display(value:unknown,table:Readonly<Record<string,string>>):string{
 const key=String(value??'—');return Object.prototype.hasOwnProperty.call(table,key)?table[key]:key;
}
export const runtimeLabel=(value:string)=>display(value,labels);
export const runtimeScopeLabel=(value:unknown)=>display(value,scopes);
export const runtimeRecoveryLabel=(value:unknown)=>display(value,recoveries);
export const runtimeNodeLabel=(value:unknown)=>display(value,nodes);
/** Platform event identifiers only; business outcomes and user-defined labels stay unchanged. */
export const runtimeEventLabel=(value:unknown)=>display(value,events);
