import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { completeMessage,retryMessage,sendConversation,submitInteraction } from './conversation';
const setup=()=>new PlatformService(new MockRepository(),new HttpRepository('/api'));
it('persists streaming, tool, attachment, error and retry states without executing an action',async()=>{
  const s=setup();const response=await sendConversation('agent1','查看进度','normal','demo.txt',s);
  expect(response.status).toBe('streaming');expect((await completeMessage(response,s)).status).toBe('complete');
  expect((await s.list('messages'))[0].fields.attachment).toBe('demo.txt');
  const failed=await sendConversation('agent1','再试一次','error','',s);expect(failed.status).toBe('failed');
  expect((await retryMessage(failed,s)).status).toBe('streaming');
  expect(await s.list('instances')).toHaveLength(1);
});
it('validates dynamic fields, preserves readonly values, and accepts confirmation once',async()=>{
  const s=setup();await sendConversation('agent1','发起业务申请','action','',s);
  const interaction=(await s.list('interactions'))[0];
  await expect(submitInteraction(interaction,{},s)).rejects.toThrow('请填写');
  const values={subject:'通用协作事项',quantity:2,category:'协作请求',date:'2026-09-25',applicant:'tampered'};
  const results=await Promise.allSettled([submitInteraction(interaction,values,s),submitInteraction(interaction,values,s)]);
  expect(results.filter(r=>r.status==='fulfilled')).toHaveLength(1);
  const created=(await s.list('instances')).find(r=>r.name==='通用协作事项');
  expect(created?.fields.applicant).toBe('当前预览用户');expect(await s.list('instances')).toHaveLength(2);
});
