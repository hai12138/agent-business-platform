import {createElement} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {expect,it} from 'vitest';
import {Status} from '../ui/components';
import {userAuditEventDisplay,userCommandDisplay,userDisplay,userError,userStepDisplay,userTone,userVerificationDisplay} from './user-display';

it('separates command receipts from workflow completion and preserves unknown receipt labels',()=>{
 expect(['pending','dispatching','succeeded','failed','outcome_unknown'].map(userCommandDisplay)).toEqual(['等待处理','正在核实','已确认','失败','结果待核实']);
 for(const raw of ['constructor','__proto__','new_state','Business finished（虚构）'])expect(userCommandDisplay(raw)).toBe(raw);
 expect(userStepDisplay('pending')).toBe('等待办理');expect(userDisplay('pending')).toBe('待处理');
});

it('translates finite user facts while preserving unknown values and prototype names',()=>{
 for(const [raw,label] of [['WAITING_HUMAN','等待人员办理'],['WAITING_EXTERNAL','等待外部结果'],['WAITING_SUPPLEMENT','等待补录'],['REJECTED','已驳回'],['COMPLETED','已完成'],['WAITING_RECONCILIATION','待核实'],['NOT_STARTED','未开始'],['SUCCEEDED','已成功'],['FAILED','已失败'],['pending','待处理'],['complete','已完成'],['streaming','生成中'],['attached','已附加'],['Draft','草稿'],['Published','已发布']] as const)expect(userDisplay(raw)).toBe(label);
 for(const raw of ['Custom state（虚构）','constructor','__proto__','toString','waiting_human'])expect(userDisplay(raw)).toBe(raw);
 expect(userDisplay(null)).toBe('—');expect(userDisplay(false)).toBe('false');expect(userDisplay(0)).toBe('0');
});
it('keeps workflow steps and verification in their own display contexts',()=>{
 expect(['completed','active','pending'].map(userStepDisplay)).toEqual(['已完成','当前步骤','等待办理']);
 expect(['verified','duplicate','rejected'].map(userVerificationDisplay)).toEqual(['已验证','重复回调','已拒绝']);
 expect(userDisplay('active')).toBe('有效');
 for(const display of [userStepDisplay,userVerificationDisplay])for(const raw of ['constructor','__proto__','Original label（虚构）'])expect(display(raw)).toBe(raw);
});
it('maps only the exact known audit identifiers and retains custom event names',()=>{
 expect(['work.approved','work.rejected','work.returned','work.resubmitted','callback.applied','callback.ignored','callback.isolated','task.reminded'].map(userAuditEventDisplay)).toEqual(['审批通过','申请驳回','退回补录','补录重提','回调已应用','重复回调已忽略','回调已隔离','任务已提醒']);
 for(const raw of ['work.approved.custom（虚构）','Work.approved','constructor','__proto__'])expect(userAuditEventDisplay(raw)).toBe(raw);
});
it('retains the shared Status tone for every supported raw state',()=>{
 for(const raw of ['Ready','Confirmed','Published','enabled','active','success','通过','已发布','运行中','已完成','启用','Conflict','Error','failed','上传失败','异常','MissingDependency','NeedsConfirmation','Draft','Pending','待确认','草稿','disabled','archived','inactive','停用','pending','complete','COMPLETED','WAITING_HUMAN','passed','Custom state（虚构）']){
  const html=renderToStaticMarkup(createElement(Status,{value:raw}));expect(userTone(raw)).toBe(html.match(/tone-(\w+)/)?.[1]);
 }
});
it('adds Chinese context only to complete error codes without interpreting arbitrary diagnostics',()=>{
 for(const code of ['USER_RESULT_UNKNOWN','validation','request.denied:409'])expect(userError(code)).toBe('操作未完成，请核对当前状态（错误码：'+code+'）');
 for(const text of ['当前状态待核实','服务请求失败（403）','Original diagnostic sentence（虚构）','Error: USER_RESULT_UNKNOWN','{"secret":"synthetic-only"}'])expect(userError(text)).toBe(text);
});
