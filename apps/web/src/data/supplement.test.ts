import { expect,it } from 'vitest';
import { decideWork,resubmitWork } from './operations';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
it('returns a task for supplement and resubmits without replacing the business instance',async()=>{
  const service=new PlatformService(new MockRepository(),new HttpRepository('/api'));
  const work=await service.get('work','work1');
  const returned=await decideWork(work,'returned','请补充说明',service,'u2');
  expect(returned.status).toBe('待补录');
  await expect(resubmitWork(returned,'',service)).rejects.toThrow('补充');
  const pending=await resubmitWork(returned,'已补充说明材料',service);
  expect(pending.status).toBe('待处理');expect(pending.fields.instance).toBe('instance1');
  expect((await service.get('instances','instance1')).status).toBe('等待审批');
});
