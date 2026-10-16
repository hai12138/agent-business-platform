import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { DataError } from './contracts';
it('Agent assembly accepts only Published Business Capability, not Enterprise Capability',async()=>{
  const service=new PlatformService(new MockRepository(),new HttpRepository('/api'));
  const enterprise=await service.publish(await service.create('capabilities',{name:'企业查询',description:'Enterprise Capability',status:'Draft',fields:{scope:'enterprise',kind:'Query',version:'1.0.0',provider:'ds1',input:'id',output:'value'}}));
  const agent=await service.get('agents','agent2');
  const saved=await service.save({...agent,links:[enterprise.id]});
  await expect(service.publish(saved)).rejects.toThrow('只能装配已发布业务能力');
});
it('cannot publish a claimed Ready business without confirmed workflow and registered dependencies',async()=>{
  const service=new PlatformService(new MockRepository(),new HttpRepository('/api'));
  const draft=await service.create('businesses',{name:'空业务',description:'',status:'Draft',fields:{readiness:'Ready'},links:[]});
  await expect(service.publish(draft)).rejects.toThrow('依赖');
});
it.each([
  [[], 'model1', '请装配至少一个已发布业务能力'],
  [['cap3'], 'model1', '只能装配已发布业务能力'],
  [['cap1'], 'model2', '请绑定启用的对话模型'],
  [['cap1','knowledge2'], 'model1', '智能体存在缺失或未发布的依赖'],
] as const)('keeps Agent publication blocked for %j and %s with its original error category',async(links,model,message)=>{
  const service=new PlatformService(new MockRepository(),new HttpRepository('/api'));
  const draft=await service.get('agents','agent2');
  const saved=await service.save({...draft,links:[...links],fields:{...draft.fields,model}});
  const capabilities=await service.list('capabilities'),knowledge=await service.list('knowledge'),roles=await service.list('business-roles');
  const failure:unknown=await service.publish(saved).catch((error:unknown)=>error);
  expect(failure).toBeInstanceOf(DataError);
  expect(failure).toMatchObject({code:'conflict',message});
  expect(await service.get('agents',draft.id)).toEqual(saved);
  expect(saved).toMatchObject({status:'Draft',fields:{version:'0.2.0',model},links:[...links]});
  expect(await service.list('capabilities')).toEqual(capabilities);
  expect(await service.list('knowledge')).toEqual(knowledge);
  expect(await service.list('business-roles')).toEqual(roles);
});
