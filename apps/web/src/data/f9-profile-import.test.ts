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
it('previews source-specific organization hierarchy and rejects self-parent and cycles',async()=>{
  const service=setup();const before=(await service.list('units')).length;
  const rows=await previewOrganizationImport('code,name,parent_code,external_id\nnew-root,新根,,hr001\nnew-child,新子节点,new-root,hr002\nbad,错误,bad,hr003','org1','hr-preview',service);
  expect(rows[2].error).toContain('自身');expect(await service.list('units')).toHaveLength(before);
  const result=await commitOrganizationImport(rows,'org1','hr-preview',service);expect(result).toHaveLength(2);
  const created=(await service.list('units')).find(row=>row.fields.external_id==='hr002');expect(created?.id).not.toBe('hr002');expect(created?.fields.parent_id).toBeTruthy();
  const cycle=await previewOrganizationImport('code,name,parent_code,external_id\na,A,b,e1\nb,B,a,e2','org1','hr-preview',service);expect(cycle.every(row=>!!row.error)).toBe(true);
});
