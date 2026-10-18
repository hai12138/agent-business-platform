import {previewUserImport,commitUserImport} from './admin';
import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { initialRecords } from './fixtures';
import { enrichRuntimeFixtures } from './runtime-fixtures';
import { saveUserProfile } from './user-profile';
import { commitOrganizationImport,previewOrganizationImport } from './organization-import';
const setup=()=>new PlatformService(new MockRepository(undefined,enrichRuntimeFixtures(initialRecords())),new HttpRepository('/api'));
it('creates a platform user and membership without implicit role or identity binding',async()=>{
  const service=setup();const result=await saveUserProfile({name:'新增演示用户',username:'new_demo',phone:'13812345678',email:'new@example.test',unitId:'unit2',status:'enabled',roleIds:[]},undefined,service);
  expect(result.user.fields.principal_kind).toBe('human');expect(result.user.id).not.toBe('new_demo');
  expect((await service.list('memberships')).some(row=>row.fields.platform_user_id===result.user.id)).toBe(true);
  expect((await service.list('bindings')).some(row=>row.fields.platform_user_id===result.user.id)).toBe(false);
  expect((await service.get('business-roles','br1')).fields.member_ids).toBe('["u2"]');
});
it('explains the service-identity boundary in Chinese without changing identity, membership, role, or audit facts',async()=>{
  const service=setup(),user=await service.get('users','u1');
  const existing=await service.save({...user,fields:{...user.fields,principal_kind:'service'}});
  const modules=['users','memberships','bindings','business-roles','platform-roles','audit'] as const;
  const before=await Promise.all(modules.map(module=>service.list(module)));
  // All profile inputs below are fictional; the attempted conversion must have no effects.
  const input={name:'服务身份转换（虚构）',username:'synthetic_no_conversion',phone:'13812345678',email:'synthetic@example.test',unitId:'unit2',status:'enabled',roleIds:[]};
  const original=structuredClone({existing,input});
  await expect(saveUserProfile(input,existing,service)).rejects.toMatchObject({code:'permission',message:'服务身份不能转换为人员'});
  expect(await Promise.all(modules.map(module=>service.list(module)))).toEqual(before);
  expect({existing,input}).toEqual(original);
});
it('previews source-specific organization hierarchy and rejects self-parent and cycles',async()=>{
  const service=setup();const before=(await service.list('units')).length;
  const rows=await previewOrganizationImport('code,name,parent_code,external_id\nnew-root,新根,,hr001\nnew-child,新子节点,new-root,hr002\nbad,错误,bad,hr003','org1','hr-preview',service);
  expect(rows[2].error).toContain('自身');expect(await service.list('units')).toHaveLength(before);
  const result=await commitOrganizationImport(rows,'org1','hr-preview',service);expect(result).toHaveLength(2);
  const created=(await service.list('units')).find(row=>row.fields.external_id==='hr002');expect(created?.id).not.toBe('hr002');expect(created?.fields.parent_id).toBeTruthy();
  const cycle=await previewOrganizationImport('code,name,parent_code,external_id\na,A,b,e1\nb,B,a,e2','org1','hr-preview',service);expect(cycle.every(row=>!!row.error)).toBe(true);
});

it('rejects service identity import in Chinese without modifying any directory facts',async()=>{
 const service=setup(),user=await service.get('users','u1');
 await service.save({...user,fields:{...user.fields,principal_kind:'service',source_system:'TEST',external_id:'service-import-fiction',authority_status:'TEST'}});
 const modules=['users','memberships','bindings','business-roles','platform-roles'] as const,before=await Promise.all(modules.map(module=>service.list(module)));
 const plan=await previewUserImport('name,phone,department,source_system,external_id,operation\n,,,TEST,service-import-fiction,deleted',service);
 expect(plan[0]).toMatchObject({source:'TEST',externalId:'service-import-fiction',existingId:'u1',operation:'deleted',error:'服务身份不能导入为人员'});
 expect(await commitUserImport(plan,service)).toEqual([]);expect(await Promise.all(modules.map(module=>service.list(module)))).toEqual(before);
});
