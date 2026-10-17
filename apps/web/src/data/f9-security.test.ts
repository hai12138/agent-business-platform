import { expect, it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { assignPreviewRole, assignPreviewRoles, bindVerifiedIdentity, disablePreviewRole, previewUserImport, auditExport } from './admin';
import { initialRecords } from './fixtures';
import { enrichRuntimeFixtures } from './runtime-fixtures';
import { createPreviewRole, saveRoleConfiguration } from './security-config';

it('adds role bindings idempotently without removing existing members', async () => {
  const service = new PlatformService(new MockRepository(undefined, enrichRuntimeFixtures(initialRecords())), new HttpRepository('/api'));
  const first = await assignPreviewRole(await service.get('business-roles', 'br1'), ['u1'], service);
  expect(first.fields.members).toContain('李四');
  expect(first.fields.members).toContain('张三');
  const repeated = await assignPreviewRole(first, ['u1'], service);
  expect(JSON.parse(String(repeated.fields.member_ids))).toEqual(['u2', 'u1']);
});

it('does not propagate parent visibility into publication and requires explicit high-risk confirmation',async()=>{
  const service=new PlatformService(new MockRepository(undefined,enrichRuntimeFixtures(initialRecords())),new HttpRepository('/api'));const role=await service.get('platform-roles','pr1');
  const viewOnly=await saveRoleConfiguration(role,{'businesses.view':true},'仅开启菜单',service);
  expect(JSON.parse(String(viewOnly.fields.menu_permissions))['businesses.versions.publish']).toBeUndefined();
  await expect(saveRoleConfiguration(viewOnly,{'businesses.versions.view':true,'businesses.versions.publish':true},'发布能力',service)).rejects.toThrow('单独确认');
  const confirmed=await saveRoleConfiguration(viewOnly,{'businesses.versions.view':true,'businesses.versions.publish':true},'已复核受影响用户',service,true);
  expect(JSON.parse(String(confirmed.fields.menu_permissions))['businesses.versions.publish']).toBe(true);
});

it('requires unique trusted human evidence and preserves identity conflicts',async()=>{
  const service=new PlatformService(new MockRepository(undefined,enrichRuntimeFixtures(initialRecords())),new HttpRepository('/api'));
  const binding=await service.get('bindings','binding1');
  const ambiguous=await service.save({...binding,fields:{...binding.fields,candidate_ids:'["u1","u2"]'}});
  await expect(bindVerifiedIdentity(ambiguous,'u1',service)).rejects.toThrow('证据');
  const serviceIdentity=await service.save({...ambiguous,fields:{...ambiguous.fields,candidate_ids:'["u1"]',principal_kind:'service'}});
  const before=await service.list('bindings');
  await expect(bindVerifiedIdentity(serviceIdentity,'u1',service)).rejects.toThrow('只能映射启用的人员平台用户');
  expect(await service.list('bindings')).toEqual(before);
  expect(serviceIdentity.fields.principal_kind).toBe('service');
  expect(serviceIdentity.fields.candidate_ids).toBe('["u1"]');
});

it('reports each additive role item and prevents disabling a pending-task role',async()=>{
  const service=new PlatformService(new MockRepository(undefined,enrichRuntimeFixtures(initialRecords())),new HttpRepository('/api'));
  const results=await assignPreviewRoles(['br1','br2'],['u1','u4'],service);expect(results).toHaveLength(4);
  expect(results.filter(result=>result.status==='已追加')).toHaveLength(2);
  expect((await service.get('business-roles','br1')).fields.member_ids).toContain('u2');
  await expect(disablePreviewRole(await service.get('business-roles','br2'),service)).rejects.toThrow('待处理');
});

it('never merges users by a matching phone number',async()=>{
  const service=new PlatformService(new MockRepository(undefined,enrichRuntimeFixtures(initialRecords())),new HttpRepository('/api'));
  const user=await service.get('users','u1');
  const rows=await previewUserImport('name,phone,department\n同号不同人,'+String(user.fields.phone)+',产品部',service);
  expect(rows[0].existingId).toBeUndefined();expect(rows[0].error).toContain('稳定');
});

it('default preview user cannot export all audit records',async()=>{
  const service=new PlatformService(new MockRepository(undefined,enrichRuntimeFixtures(initialRecords())),new HttpRepository('/api'));
  await expect(auditExport(service)).rejects.toThrow('权限');
});

it('requires independent control-plane role.manage evidence, not a Business Role or name',async()=>{
  const service=new PlatformService(new MockRepository(undefined,initialRecords()),new HttpRepository('/api'));
  const before=await service.get('platform-roles','pr1');
  await expect(saveRoleConfiguration(before,{'businesses.view':true},'拒绝样例',service,false,'u2')).rejects.toThrow('role.manage');
  await expect(assignPreviewRole(await service.get('business-roles','br1'),['u3'],service,'u2')).rejects.toThrow('role.manage');
  await expect(createPreviewRole(true,'越权角色','denied_role','不应创建',service,'u2')).rejects.toThrow('role.manage');
  expect(await service.get('platform-roles','pr1')).toEqual(before);
  expect((await service.get('business-roles','br1')).fields.member_ids).toBe('["u2"]');
});

it('rechecks disabled management actors and stale role revisions before mutation',async()=>{
  const service=new PlatformService(new MockRepository(undefined,initialRecords()),new HttpRepository('/api'));
  const role=await service.get('platform-roles','pr1');
  const changed=await saveRoleConfiguration(role,{'businesses.view':true},'授权修改',service,false,'u1');
  await expect(saveRoleConfiguration(role,{'businesses.view':false},'过期修订',service,false,'u1')).rejects.toThrow('变更');
  await service.setStatus(await service.get('users','u1'),'disabled');
  await expect(saveRoleConfiguration(changed,{},'停用主体',service,false,'u1')).rejects.toThrow('role.manage');
  expect(await service.get('platform-roles','pr1')).toEqual(changed);
});
