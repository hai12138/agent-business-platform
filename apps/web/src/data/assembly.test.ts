import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
it('Agent assembly accepts only Published Business Capability, not Enterprise Capability',async()=>{
  const service=new PlatformService(new MockRepository(),new HttpRepository('/api'));
  const enterprise=await service.publish(await service.create('capabilities',{name:'企业查询',description:'Enterprise Capability',status:'Draft',fields:{scope:'enterprise',kind:'Query',version:'1.0.0',provider:'ds1',input:'id',output:'value'}}));
  const agent=await service.get('agents','agent2');
  const saved=await service.save({...agent,links:[enterprise.id]});
  await expect(service.publish(saved)).rejects.toThrow('Business Capability');
});
it('cannot publish a claimed Ready business without confirmed workflow and registered dependencies',async()=>{
  const service=new PlatformService(new MockRepository(),new HttpRepository('/api'));
  const draft=await service.create('businesses',{name:'空业务',description:'',status:'Draft',fields:{readiness:'Ready'},links:[]});
  await expect(service.publish(draft)).rejects.toThrow('依赖');
});
