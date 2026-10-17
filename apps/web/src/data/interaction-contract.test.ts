import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { interactionValues,saveInteractionDraft,sendUserMessage,submitInteraction,validateInteraction } from './conversation';
import type { InteractionSchema } from './contracts';
const setup=()=>new PlatformService(new MockRepository(),new HttpRepository());
it('edits a schema-driven confirmation without executing an Action and computes totals from valid fields only',async()=>{
  const service=setup();await sendUserMessage('agent1','我要申请采购','',service,'u1');const draft=(await service.list('interactions')).at(-1)!;
  const schema=JSON.parse(String(draft.fields.schema)) as InteractionSchema;const values=interactionValues(draft);const invalid=validateInteraction(schema,{...values,quantity:1.5});
  expect(invalid.errors.quantity).toBeTruthy();expect(invalid.values.amount).toBe('');
  const saved=await saveInteractionDraft(draft,{...values,quantity:3,unit_price:8000,amount:1},service,'u1');expect(interactionValues(saved).amount).toBe(24000);
  expect((await service.list('instances')).length).toBe(2);expect(saved.status).toBe('待确认');
  await expect(saveInteractionDraft(saved,interactionValues(saved),service,'u2')).rejects.toThrow('权限');
});
it('confirmation is actor-bound, fixes Business and Agent versions, and never repeats a business fact',async()=>{
  const service=setup();await sendUserMessage('agent1','发起采购申请','',service,'u1');const draft=(await service.list('interactions')).at(-1)!;
  const values=interactionValues(draft);const results=await Promise.allSettled([submitInteraction(draft,values,service,'u1'),submitInteraction(draft,values,service,'u1')]);
  expect(results.filter(result=>result.status==='fulfilled')).toHaveLength(1);const saved=await service.get('interactions',draft.id);const instance=await service.get('instances',String(saved.fields.instance));
  expect(instance.fields.applicant).toBe('u1');expect(instance.fields.business).toBe('biz1');expect(instance.fields.version).toBe('1.0.0');expect(instance.fields.agent_version).toBe('1.0.0');expect(instance.fields.workflow_state).toBe('WAITING_HUMAN');
  const task=(await service.list('work')).find(row=>row.fields.instance===instance.id);expect(task?.fields.assignee).toBe('u2');expect(task?.fields.task_version).toBe(instance.fields.version);
  await expect(submitInteraction(await service.get('interactions',draft.id),values,service,'u1')).rejects.toThrow();expect(await service.list('instances')).toHaveLength(3);
});
it('an atomic command rejects stale context before creating any records',async()=>{
  const repository=new MockRepository();const user=await repository.get('users','u1');await repository.update({...user,name:'保留当前版本'});
  await expect(repository.commit({updates:[user],creates:[{module:'agents',id:'new-agent',input:{name:'不应留下',description:'',fields:{}}}]})).rejects.toThrow('修订');
  expect((await repository.list('agents')).some(row=>row.id==='new-agent')).toBe(false);
});
it('keeps version mismatch rejection and original facts while localizing the diagnostic',async()=>{
 const service=setup();await sendUserMessage('agent1','采购申请（虚构）','',service,'u1');const draft=(await service.list('interactions')).at(-1)!;
 const agent=await service.get('agents','agent1');await service.mock.update({...agent,fields:{...agent.fields,version:'original-other-version'}});
 const before=await Promise.all([service.list('instances'),service.list('work'),service.get('interactions',draft.id)]);
 await expect(submitInteraction(draft,interactionValues(draft),service,'u1')).rejects.toMatchObject({code:'conflict',message:'固定业务或智能体版本已不可执行，请重新确认'});
 expect(await Promise.all([service.list('instances'),service.list('work'),service.get('interactions',draft.id)])).toEqual(before);
});
