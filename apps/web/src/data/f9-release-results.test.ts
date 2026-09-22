import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { initialRecords } from './fixtures';
import { publishRelease } from './release';
import { disablePreviewRole } from './admin';
const setup=()=>new PlatformService(new MockRepository(undefined,initialRecords()),new HttpRepository('/api'));
it('publishes the same verified TEST snapshot through a stable entry and retries without duplicate PROD',async()=>{
  const service=setup();const test=await service.get('deployments','deploy1');for(const row of await service.list('tests'))if(row.fields.agent===test.fields.agent)await service.save({...row,status:'通过',fields:{...row.fields,version:test.fields.version}});
  const before=await service.get('instances','instance1');const input={actorId:'u1',reason:'已复核发布范围',confirmed:true};
  const result=await publishRelease(test,await service.get('channels','channel1'),input,service);
  expect(result.deployment.fields.version).toBe(test.fields.version);expect(result.deployment.fields.snapshot).toBe(test.fields.snapshot);expect(result.channel.fields.deployment).toBe(result.deployment.id);
  const repeated=await publishRelease(test,result.channel,input,service);expect(repeated.deployment.id).toBe(result.deployment.id);expect(await service.get('instances','instance1')).toEqual(before);
});
it('does not switch the stable entry when preflight or channel revision is invalid',async()=>{
  const service=setup();const channel=await service.get('channels','channel1');const before=await service.list('deployments');
  await expect(publishRelease(await service.get('deployments','deploy1'),channel,{actorId:'u1',reason:'复核',confirmed:true},service)).rejects.toThrow('阻断');
  expect(await service.get('channels',channel.id)).toEqual(channel);expect(await service.list('deployments')).toEqual(before);
});
it('does not disable a global role still referenced by a business even without pending tasks',async()=>{
  const service=setup();const role=await service.get('business-roles','br1');await service.create('businesses',{name:'引用该角色的业务',description:'合成测试业务',status:'Draft',fields:{role_ref:role.id},links:[role.id]});
  await expect(disablePreviewRole(role,service)).rejects.toThrow('业务引用');expect((await service.get(role.module,role.id)).status).toBe('enabled');
});
