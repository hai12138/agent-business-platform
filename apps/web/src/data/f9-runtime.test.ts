import { expect, it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { initialRecords } from './fixtures';
import { enrichRuntimeFixtures } from './runtime-fixtures';
import { decideWork, resubmitWork } from './operations';
import { applyVerifiedCallback, getRuntimeView } from './runtime';
const setup=()=>new PlatformService(new MockRepository(undefined,enrichRuntimeFixtures(initialRecords())),new HttpRepository('/api'));

it('fails closed for applicant self approval and keeps all runtime facts unchanged', async()=>{
  const service=setup();const work=await service.get('work','work1');const before=await service.get('instances','instance1');
  await expect(decideWork(work,'approved','自审批',service)).rejects.toThrow('权限');
  expect(await service.get('instances','instance1')).toEqual(before);
  expect(await service.get('work','work1')).toEqual(work);
});

it('rejects disabled, unassigned and stale actors without advancing facts',async()=>{
  const service=setup();const work=await service.get('work','work1');
  await expect(decideWork(work,'approved','核对',service,'u3')).rejects.toThrow('权限');
  await service.setStatus(await service.get('users','u2'),'disabled');
  await expect(decideWork(work,'approved','核对',service,'u2')).rejects.toThrow('权限');
  await service.save({...work,description:'并发变更'});
  await expect(decideWork(work,'approved','核对',service,'u2')).rejects.toThrow('修改');
  expect((await service.get('instances','instance1')).status).toBe('等待审批');
});

it('isolates untrusted callbacks then applies one verified result exactly once',async()=>{
  const service=setup();await decideWork(await service.get('work','work1'),'approved','核对通过',service,'u2');
  const before=await service.get('instances','instance1');
  const event={eventId:'event-001',source:String(before.fields.callback_source),requestId:String(before.fields.external_request_id),instanceId:before.id,version:String(before.fields.version),sequence:1,receivedAt:new Date().toISOString(),signatureVerified:false,result:'succeeded' as const};
  await expect(applyVerifiedCallback(event,service)).rejects.toThrow('签名');expect(await service.get('instances',before.id)).toEqual(before);
  await expect(applyVerifiedCallback({...event,signatureVerified:true,version:'other'},service)).rejects.toThrow('版本');
  const valid={...event,signatureVerified:true};const result=await applyVerifiedCallback(valid,service);expect(result.instance.status).toBe('已完成');
  const repeat=await applyVerifiedCallback(valid,service);expect(repeat.duplicate).toBe(true);expect(repeat.instance).toEqual(result.instance);
  expect((await getRuntimeView(before.id,'u1',service)).tasks.every(item=>!item.access.approve)).toBe(true);
});

it('authorized processing and supplement retain the same instance and frozen version',async()=>{
  const service=setup();const work=await service.get('work','work1');const before=await service.get('instances','instance1');
  const returned=await decideWork(work,'returned','补充用途说明',service,'u2');
  await resubmitWork(returned,'已补充用途说明',service,'u1');
  const after=await service.get('instances','instance1');
  expect(after.id).toBe(before.id);expect(after.fields.version).toBe(before.fields.version);
  expect(after.fields.workflow_snapshot).toBe(before.fields.workflow_snapshot);
  expect(after.fields.workflow_state).toBe('WAITING_HUMAN');
});
