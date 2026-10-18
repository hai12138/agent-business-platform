import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { initialRecords } from './fixtures';
import { enrichRuntimeFixtures } from './runtime-fixtures';
import { saveModelDraft,disableModel,saveGovernanceDraft } from './system-admin';
const setup=()=>new PlatformService(new MockRepository(undefined,enrichRuntimeFixtures(initialRecords())),new HttpRepository('/api'));
it('model edits create an unverified revision without mutating the referenced version',async()=>{
  const service=setup();const original=await service.get('models','model1');const revision=await saveModelDraft({name:original.name,fields:{...original.fields,endpoint:'https://new.example.test/v1'}},original,service);
  expect(revision.id).not.toBe(original.id);expect(revision.fields.verified_capabilities).toBe('[]');expect(revision.status).toBe('Draft');expect(await service.get('models','model1')).toEqual(original);
  await expect(disableModel(original,service)).rejects.toThrow('引用');
});
it('governance rejects lower-level weakening and stores a new preview revision',async()=>{
  const service=setup();const policy=await service.get('policies','governance1');
  await expect(saveGovernanceDraft(policy,{...policy.fields,anonymous_access:'允许'},'调整',service)).rejects.toThrow('边界');
  const draft=await saveGovernanceDraft(policy,{...policy.fields,runtime_concurrency:1},'调整并发',service);
  expect(draft.status).toBe('Draft');expect(draft.fields.channel_fallback).toBe('认证 H5');expect(draft.description).toBe('调整并发');expect((await service.list('audit')).find(row=>row.fields.target===draft.id)).toMatchObject({name:'policy.revision.created',status:'success',fields:{effective_changed:false}});expect(await service.get('policies','governance1')).toEqual(policy);
});
