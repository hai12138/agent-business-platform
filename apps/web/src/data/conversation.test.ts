import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { completeMessage,interactionValues,retryMessage,sendConversation,sendUserMessage,submitInteraction } from './conversation';
const setup=()=>new PlatformService(new MockRepository(),new HttpRepository('/api'));
it('supports ordinary chat without an action adapter and rejects explicit actions before writing messages',async()=>{
  const s=setup();const draft=await s.revise(await s.get('agents','agent1'));const fields={...draft.fields};delete fields.preview_default_capability;
  const source=await s.publish(await s.save({...draft,fields}));
  const response=await sendUserMessage(source.id,'你好','',s,'u1');expect(response.status).toBe('streaming');
  const messages=await s.list('messages');expect(messages).toHaveLength(2);expect(await s.list('interactions')).toHaveLength(0);
  await expect(sendConversation(source.id,'办理申请','action','',s,'u1')).rejects.toThrow('未配置');
  expect(await s.list('messages')).toHaveLength(messages.length);
});
it('persists streaming, tool, attachment, error and retry states without executing an action',async()=>{
  const s=setup();const response=await sendConversation('agent1','查看进度','normal','demo.txt',s);
  expect(response.status).toBe('streaming');expect((await completeMessage(response,s)).status).toBe('complete');
  expect((await s.list('messages'))[0].fields.attachment).toBe('demo.txt');
  const failed=await sendConversation('agent1','再试一次','error','',s);expect(failed.status).toBe('failed');
  expect((await retryMessage(failed,s)).status).toBe('streaming');
  expect(await s.list('instances')).toHaveLength(2); // Both independent historical fixtures remain unchanged.
});
it('validates dynamic fields, preserves readonly values, and accepts confirmation once',async()=>{
  const s=setup();await sendConversation('agent1','发起业务申请','action','',s);
  const interaction=(await s.list('interactions'))[0];
  await expect(submitInteraction(interaction,{},s)).rejects.toThrow('请填写');
  const values={...interactionValues(interaction),subject:'通用协作事项',quantity:2,amount:1,applicant:'tampered'};
  const results=await Promise.allSettled([submitInteraction(interaction,values,s),submitInteraction(interaction,values,s)]);
  expect(results.filter(r=>r.status==='fulfilled')).toHaveLength(1);
  const created=(await s.list('instances')).find(r=>r.name==='通用协作事项');
  expect(created?.fields.applicant).toBe('u1');expect(created?.fields.amount).toBe(16000);expect(await s.list('instances')).toHaveLength(3);
});
