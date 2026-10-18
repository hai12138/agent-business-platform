import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { initialRecords } from './fixtures';
import { enrichRuntimeFixtures } from './runtime-fixtures';
import { releasePreflight, changeDeploymentState, switchChannelBinding,channelConfigurationChecks } from './release';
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

it('explains fixed release checks while retaining categories, raw evidence identities and channel input',async()=>{
 const service=setup(),deployment=await service.get('deployments','deploy1');const before=structuredClone(deployment),checks=await releasePreflight(deployment,service);
 expect(checks.find(row=>row.id==='immutable')?.label).toBe('不可变智能体版本');expect(checks.find(row=>row.id==='business-capability')?.label).toBe('业务 / 能力版本');expect(checks.find(row=>row.id==='model')?.detail).toBe('使用已验证的对话能力和有效模型引用');expect(checks.find(row=>row.id==='snapshot')?.evidence?.some(value=>value.includes('cap1')&&value.includes('已发布'))).toBe(true);expect(deployment).toEqual(before);
 const channel=await service.get('channels','channel1'),fields={environment:'TEST',service_identity:'service://synthetic',credential_ref:'credential://synthetic'};const original=structuredClone(fields);const result=channelConfigurationChecks({...channel,fields:{...channel.fields,type:'API'}},fields);expect(result[0]).toMatchObject({label:'独立服务身份',passed:true});expect(result[0].detail).toContain('service://');expect(fields).toEqual(original);
});
