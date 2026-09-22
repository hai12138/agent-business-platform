import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { completeMessage,interactionValues,retryMessage,sendConversation,sendUserMessage,submitInteraction } from './conversation';
const setup=()=>new PlatformService(new MockRepository(),new HttpRepository('/api'));
it('message completion and retry recheck the persisted owner and never accept actor or Agent substitution',async()=>{
 const service=setup();const failed=await sendConversation('agent1','合成失败消息','error','',service,'u1');
 await expect(retryMessage(failed,service,'u2')).rejects.toThrow('权限');
 await expect(completeMessage({...failed,fields:{...failed.fields,actor:'u2',agent:'agent2'}},service,'u2')).rejects.toThrow('权限');
 expect(await service.get('messages',failed.id)).toEqual(failed);
 const retried=await retryMessage(failed,service,'u1');expect(retried.fields.conversation).toBe(failed.fields.conversation);
 const actor=await service.get('users','u1');await service.save({...actor,status:'disabled'});
 await expect(completeMessage(retried,service,'u1')).rejects.toThrow('权限');
 expect(await service.get('messages',failed.id)).toEqual(retried);
});
it('persists one stable conversation for explicit continuation, while a missing ID starts a separate actor-scoped conversation',async()=>{
 const service=setup();const before=await service.list('instances');
 const first=await sendUserMessage('agent1','我要申请采购','',service,'u1');const id=String(first.fields.conversation??'');expect(id).not.toBe('');
 const second=await sendUserMessage('agent1','补充说明','',service,'u1',id);expect(second.fields.conversation).toBe(id);
 const separate=await sendUserMessage('agent1','其他问题','',service,'u1');expect(separate.fields.conversation).not.toBe(id);
 expect((await service.list('messages')).filter(row=>row.fields.conversation===id)).toHaveLength(4);
 const draft=(await service.list('interactions')).find(row=>row.fields.message===first.id);expect(draft?.fields.conversation).toBe(id);
 const messages=await service.list('messages'),interactions=await service.list('interactions');
 await expect(sendUserMessage('agent1','冒用历史','',service,'u2',id)).rejects.toThrow('会话');
 await expect(sendUserMessage('agent2','其他 Agent','',service,'u1',id)).rejects.toThrow('会话');
 await expect(sendUserMessage('agent1','不存在的会话','',service,'u1','missing')).rejects.toThrow('会话');
 expect(await service.list('messages')).toEqual(messages);expect(await service.list('interactions')).toEqual(interactions);expect(await service.list('instances')).toEqual(before);
});
it('supports ordinary chat without an action adapter and rejects explicit actions before writing messages',async()=>{
  const s=setup();const beforeMessages=await s.list('messages'),beforeInteractions=await s.list('interactions');const draft=await s.revise(await s.get('agents','agent1'));const fields={...draft.fields};delete fields.preview_default_capability;
  const source=await s.publish(await s.save({...draft,fields}));
  const response=await sendUserMessage(source.id,'你好','',s,'u1');expect(response.status).toBe('streaming');
  const messages=await s.list('messages');expect(messages).toHaveLength(beforeMessages.length+2);expect(messages.slice(0,beforeMessages.length)).toEqual(beforeMessages);expect(await s.list('interactions')).toEqual(beforeInteractions);
  await expect(sendConversation(source.id,'办理申请','action','',s,'u1')).rejects.toThrow('未配置');
  expect(await s.list('messages')).toEqual(messages);
});
it('persists streaming, tool, attachment, error and retry states without executing an action',async()=>{
  const s=setup();const response=await sendConversation('agent1','查看进度','normal','demo.txt',s);
  expect(response.status).toBe('streaming');expect((await completeMessage(response,s)).status).toBe('complete');
  expect((await s.list('messages')).find(row=>row.fields.conversation===response.fields.conversation&&row.fields.role==='user')?.fields.attachment).toBe('demo.txt');
  const failed=await sendConversation('agent1','再试一次','error','',s);expect(failed.status).toBe('failed');
  expect((await retryMessage(failed,s)).status).toBe('streaming');
  expect(await s.list('instances')).toHaveLength(2); // Both independent historical fixtures remain unchanged.
});
it('validates dynamic fields, preserves readonly values, and accepts confirmation once',async()=>{
  const s=setup();const response=await sendConversation('agent1','发起业务申请','action','',s);
  const interaction=(await s.list('interactions')).find(row=>row.fields.message===response.id)!;
  await expect(submitInteraction(interaction,{},s)).rejects.toThrow('请填写');
  const values={...interactionValues(interaction),subject:'通用协作事项',quantity:2,amount:1,applicant:'tampered'};
  const results=await Promise.allSettled([submitInteraction(interaction,values,s),submitInteraction(interaction,values,s)]);
  expect(results.filter(r=>r.status==='fulfilled')).toHaveLength(1);
  const created=(await s.list('instances')).find(r=>r.name==='通用协作事项');
  expect(created?.fields.applicant).toBe('u1');expect(created?.fields.amount).toBe(16000);expect(await s.list('instances')).toHaveLength(3);
});
