import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { initialRecords } from './fixtures';
import { enrichRuntimeFixtures } from './runtime-fixtures';
import { releasePreflight, changeDeploymentState, switchChannelBinding } from './release';
const setup=()=>new PlatformService(new MockRepository(undefined,enrichRuntimeFixtures(initialRecords())),new HttpRepository('/api'));
it('preflight exposes failed regression evidence instead of allowing production publication',async()=>{
  const service=setup();const checks=await releasePreflight(await service.get('deployments','deploy1'),service);
  expect(checks.find(check=>check.id==='regression')?.passed).toBe(false);
});
it('pause needs a reason and rollback preserves existing instance facts',async()=>{
  const service=setup();const deployment=await service.get('deployments','deploy2');const before=await service.get('instances','instance1');
  await expect(changeDeploymentState(deployment,'已暂停',{actorId:'u1',reason:'',confirmed:true},service)).rejects.toThrow('原因');
  const channel=await service.get('channels','channel1');
  await expect(switchChannelBinding(channel,deployment,{actorId:'u1',reason:'恢复稳定版本',confirmed:false},service)).rejects.toThrow('确认');
  await switchChannelBinding(channel,deployment,{actorId:'u1',reason:'恢复稳定版本',confirmed:true},service);
  expect(await service.get('instances','instance1')).toEqual(before);
});
