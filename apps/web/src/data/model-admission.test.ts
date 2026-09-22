import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { sendUserMessage } from './conversation';
const setup=()=>new PlatformService(new MockRepository(),new HttpRepository());
it('a queued model call cannot create a message, confirmation or Business Action, and only a later explicit retry proceeds',async()=>{
  const service=setup();const before=await service.list('instances');
  const telemetry=await service.create('traces',{name:'Synthetic pool snapshot',description:'Fixture only',status:'queue_timeout',fields:{kind:'model-admission',agent:'agent1',execution:'not_started',capacity:8,active:8,queue_seconds:31,queue_timeout:30,policy_source:'agent1@1.0.0',synthetic:true}});
  await expect(sendUserMessage('agent1','申请采购','',service,'u1')).rejects.toThrow('排队');
  expect(await service.list('messages')).toHaveLength(0);expect(await service.list('interactions')).toHaveLength(0);expect(await service.list('instances')).toEqual(before);
  await service.save({...telemetry,status:'available',fields:{...telemetry.fields,active:0,queue_seconds:0}});
  expect(await service.list('messages')).toHaveLength(0);
  await sendUserMessage('agent1','申请采购','',service,'u1');expect(await service.list('interactions')).toHaveLength(1);expect(await service.list('instances')).toEqual(before);
});
it('unknown execution and hard budget denials never fall back into an Action',async()=>{
  for(const [status,execution] of [['unknown','unknown'],['budget_exceeded','not_started']]){
    const service=setup();await service.create('traces',{name:'Synthetic rejection',description:'Fixture only',status,fields:{kind:'model-admission',agent:'agent1',execution,synthetic:true,policy_source:'agent1@1.0.0'}});
    await expect(sendUserMessage('agent1','申请采购','',service,'u1')).rejects.toThrow();expect(await service.list('interactions')).toHaveLength(0);expect(await service.list('instances')).toHaveLength(2);
  }
});
