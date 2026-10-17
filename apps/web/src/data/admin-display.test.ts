import {describe,expect,it} from 'vitest';
import {adminDisplay,adminError,adminPrincipal,adminTone} from './admin-display';

describe('administration display boundaries',()=>{
 it('translates finite lifecycle and mapping facts without changing their original values',()=>{
  const rows=[['enabled','启用','green'],['disabled','停用','muted'],['archived','已归档','muted'],['active','有效','green'],['inactive','无效','muted'],['unbound','已解绑','blue'],['success','成功','green'],['failed','失败','red'],['Pending','待处理','amber'],['Conflict','冲突','red'],['pending','待处理','blue'],['unmapped','待映射','blue'],['conflict','冲突','blue']];
  const before=structuredClone(rows);
  for(const [raw,label,tone] of rows){expect(adminDisplay(raw)).toBe(label);expect(adminTone(raw)).toBe(tone);}
  expect(rows).toEqual(before);
 });
 it('keeps principal kinds separate from state and open business fields',()=>{
  expect(adminPrincipal('human')).toBe('人员');expect(adminPrincipal('service')).toBe('服务身份');
  expect(adminDisplay('human')).toBe('human');expect(adminPrincipal('enabled')).toBe('enabled');
  expect(adminDisplay('employee')).toBe('employee');expect(adminPrincipal('employee')).toBe('employee');
 });
 it.each(['constructor','__proto__','toString','FutureState','自定义值（虚构）'])('preserves unknown or prototype key %s',value=>{
  expect(adminDisplay(value)).toBe(value);expect(adminPrincipal(value)).toBe(value);
 });
 it('explains only complete error codes and keeps arbitrary diagnostics unchanged',()=>{
  for(const value of ['profile_denied','Error: profile_denied','DataError: profile_denied'])expect(adminError(value)).toBe('操作未完成，请核对当前状态（错误码：profile_denied）');
  expect(adminError('PROFILE.V1:denied-42')).toBe('操作未完成，请核对当前状态（错误码：PROFILE.V1:denied-42）');
  for(const value of ['Error: upstream response unavailable','DataError: 已有中文说明','TypeError: profile_denied','https://example.invalid/private','profile_denied extra',''])expect(adminError(value)).toBe(value);
 });
});
