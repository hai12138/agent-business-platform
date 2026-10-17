import { expect, it } from 'vitest';
import { runtimeEventLabel, runtimeLabel, runtimeNodeLabel, runtimeRecoveryLabel, runtimeScopeLabel } from './runtime-labels';

it('preserves all existing runtime labels without replacing their context with generic statuses',()=>{
 const pairs=[['starting','启动中'],['running','运行中'],['completed','已完成'],['cancelled','已取消'],['intervention_required','需要介入'],['pending','等待处理'],['dispatching','正在核实'],['succeeded','已确认'],['failed','失败'],['outcome_unknown','结果待核实'],['unclaimed','待认领'],['assigned','已分配'],['in_progress','处理中']];
 const before=structuredClone(pairs);expect(pairs.map(([raw])=>runtimeLabel(raw))).toEqual(pairs.map(([,label])=>label));expect(pairs).toEqual(before);
});

it('separates diagnostic scopes, read-only recovery and node kinds from runtime states',()=>{
 expect(['workflow_observation','task_observation','timer_execution'].map(runtimeScopeLabel)).toEqual(['工作流状态观察','任务状态观察','定时器执行']);
 expect(['reread','correct_input','refresh_and_confirm','repair_required','reconcile'].map(runtimeRecoveryLabel)).toEqual(['重新读取','修正输入','刷新后重新确认','需要修复','核对已有执行结果']);
 expect(['start','end','human_task','capability','gateway','timer'].map(runtimeNodeLabel)).toEqual(['开始','结束','人工任务','企业能力','网关','定时等待']);
 expect(runtimeLabel('reread')).toBe('reread');expect(runtimeRecoveryLabel('completed')).toBe('completed');expect(runtimeNodeLabel('running')).toBe('running');
});

it('preserves the existing platform event labels and explains delegation without claiming completion',()=>{
 const pairs=[['start.dispatching','启动正在核实'],['start.failed','启动未执行'],['start.outcome_unknown','启动结果待核实'],['instance.start_requested','已申请启动'],['instance.started','实例已启动'],['task.created','任务已建立'],['task.assigned','任务已分配'],['task.candidates_resolved','候选人已解析'],['task.action_requested','动作已受理'],['task.action_executed','动作已执行'],['task.completed','任务已完成'],['task.cancelled','任务已取消'],['task.action_failed','动作未执行'],['task.claimed','任务已认领'],['task.released','任务已释放'],['timer.fired','定时等待已结束'],['instance.completed','流程已完成'],['instance.cancelled','实例已取消'],['business.status_changed','业务状态已变更'],['intervention.required','需要人工介入'],['intervention.resolved','介入问题已解决']];
 expect(pairs.map(([raw])=>runtimeEventLabel(raw))).toEqual(pairs.map(([,label])=>label));
 expect(['task.delegated','task.transferred','task.participant_added','task.delegation_resolved'].map(runtimeEventLabel)).toEqual(['任务已委派','任务已转交','已增加任务参与人','委派结果已返回原处理人']);
 expect(runtimeEventLabel('workflow.completed')).toBe('workflow.completed');
});

it('uses own-property lookup and preserves unknown or custom values without mutating them',()=>{
 const values=['future.state','constructor','__proto__','toString','Agent 用户名称（虚构）','approve','succeeded'];
 const before=[...values];
 for(const label of [runtimeLabel,runtimeScopeLabel,runtimeRecoveryLabel,runtimeNodeLabel,runtimeEventLabel]){
  for(const raw of values.slice(0,5))expect(label(raw)).toBe(raw);
 }
 for(const label of [runtimeScopeLabel,runtimeRecoveryLabel,runtimeNodeLabel,runtimeEventLabel])expect(values.slice(5).map(label)).toEqual(['approve','succeeded']);
 expect(values).toEqual(before);
});
