import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
it('keeps published records immutable through lifecycle and validates model policy references',async()=>{
  const service=new PlatformService(new MockRepository(),new HttpRepository('/api'));
  await expect(service.setStatus(await service.get('agents','agent1'),'disabled')).rejects.toThrow('不可修改');
  const policy=await service.get('policies','policy1');
  await expect(service.save({...policy,fields:{...policy.fields,chat:'model2'}})).rejects.toThrow('对应类型');
  await expect(service.save({...policy,fields:{...policy.fields,timeout:0}})).rejects.toThrow('超时');
  await expect(service.save({...policy,fields:{...policy.fields,timeout:60}})).resolves.toMatchObject({fields:{timeout:60}});
});
