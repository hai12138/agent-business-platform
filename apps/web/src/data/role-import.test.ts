import { expect,it,vi } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { previewRoleImport,commitRoleImport } from './role-import';
import { createPreviewRole } from './security-config';
it('imports declared role lifecycle without granting members and preserves an existing stable role definition',async()=>{
 const service=new PlatformService(new MockRepository(),new HttpRepository());const roles=await service.list('business-roles');
 const plan=await previewRoleImport('name,code,description,status\n外部职责,external_reviewer,合成导入职责,disabled\n重复职责,'+roles[0].fields.code+',不可覆盖,enabled\n错误职责,bad_status,错误状态,Published',service);
 expect(plan[2].error).toContain('状态');await commitRoleImport(plan,service);
 const created=(await service.list('business-roles')).find(row=>row.fields.code==='external_reviewer');
 expect(created?.status).toBe('disabled');expect(created?.fields.member_ids).toBe('[]');expect(await service.get('business-roles',roles[0].id)).toEqual(roles[0]);
});

it.each(['Draft','Published','启用','停用','ENABLED','Disabled','constructor'])('explains invalid imported lifecycle %s without translating or importing that value',async status=>{
 const service=new PlatformService(new MockRepository(),new HttpRepository());
 const roles=await service.list('business-roles'),users=await service.list('users');
 const create=vi.spyOn(service,'create');
 const text='name,code,description,status\n虚构导入角色,invalid_status,TEST platform disabled 是原职责文字（虚构）,'+status;
 const plan=await previewRoleImport(text,service);
 expect(plan).toEqual([{name:'虚构导入角色',code:'invalid_status',description:'TEST platform disabled 是原职责文字（虚构）',status,error:'状态必须为启用（enabled）或停用（disabled）'}]);
 const before=structuredClone(plan);
 expect(await commitRoleImport(plan,service)).toEqual([]);
 expect(create).not.toHaveBeenCalled();expect(plan).toEqual(before);
 expect(await service.list('business-roles')).toEqual(roles);expect(await service.list('users')).toEqual(users);
});

it.each(['Draft','Published','启用','停用'])('rechecks raw invalid lifecycle %s at role creation even if a preview error is cleared',async status=>{
 const service=new PlatformService(new MockRepository(),new HttpRepository());
 const before=await Promise.all([service.list('business-roles'),service.list('platform-roles'),service.list('users')]);
 const create=vi.spyOn(service,'create');
 for(const business of [true,false])await expect(createPreviewRole(business,'虚构非法角色','invalid_direct','虚构职责说明',service,'u1',status)).rejects.toMatchObject({code:'validation',message:'角色导入状态必须为启用（enabled）或停用（disabled）'});
 const rows=[{name:'虚构非法角色',code:'invalid_direct',description:'虚构职责说明',status,error:''}];
 const original=structuredClone(rows);
 expect(await commitRoleImport(rows,service)).toEqual([{code:'invalid_direct',status:'DataError: 角色导入状态必须为启用（enabled）或停用（disabled）'}]);
 expect(rows).toEqual(original);expect(create).not.toHaveBeenCalled();
 expect(await Promise.all([service.list('business-roles'),service.list('platform-roles'),service.list('users')])).toEqual(before);
});

it('keeps valid CSV lifecycle, quoted metadata, creation payloads and result codes without granting memberships or menus',async()=>{
 const service=new PlatformService(new MockRepository(),new HttpRepository());
 const originalRoles=await service.list('business-roles');
 const protectedRecords=await Promise.all([service.list('platform-roles'),service.list('users'),service.list('bindings')]);
 const create=vi.spyOn(service,'create');
 const plan=await previewRoleImport('name,code,description,status\n"Draft,虚构名称",synthetic_enabled,"TEST,platform,disabled 原职责（虚构）",enabled\nPublished 虚构名称,synthetic_disabled,enabled 原职责（虚构）,disabled\n虚构缺省状态,synthetic_default,原样职责（虚构）,',service);
 expect(plan).toEqual([
  {name:'Draft,虚构名称',code:'synthetic_enabled',description:'TEST,platform,disabled 原职责（虚构）',status:'enabled',error:''},
  {name:'Published 虚构名称',code:'synthetic_disabled',description:'enabled 原职责（虚构）',status:'disabled',error:''},
  {name:'虚构缺省状态',code:'synthetic_default',description:'原样职责（虚构）',status:'enabled',error:''},
 ]);
 expect(create).not.toHaveBeenCalled();const before=structuredClone(plan);
 expect(await commitRoleImport(plan,service)).toEqual(plan.map(row=>({code:row.code,status:'已创建，未分配成员'})));
 expect(create.mock.calls).toEqual(plan.map(row=>['business-roles',{name:row.name,description:row.description,status:row.status,fields:{code:row.code,member_ids:'[]',members:'',scope:'enterprise',menu_permissions:'{}'}}]));
 expect(plan).toEqual(before);
 const allRoles=await service.list('business-roles');
 expect(allRoles.filter(row=>originalRoles.some(original=>original.id===row.id))).toEqual(originalRoles);
 for(const row of plan)expect(allRoles.find(role=>role.fields.code===row.code)).toMatchObject({name:row.name,description:row.description,status:row.status,fields:{code:row.code,member_ids:'[]',members:'',scope:'enterprise',menu_permissions:'{}'}});
 expect(await Promise.all([service.list('platform-roles'),service.list('users'),service.list('bindings')])).toEqual(protectedRecords);
});

it('preserves platform draft creation and independent role management checks',async()=>{
 const service=new PlatformService(new MockRepository(),new HttpRepository());
 const before=await Promise.all([service.list('platform-roles'),service.list('business-roles'),service.list('users')]);
 const create=vi.spyOn(service,'create');
 await expect(createPreviewRole(true,'虚构越权角色','synthetic_denied','虚构职责',service,'u2','disabled')).rejects.toMatchObject({code:'permission'});
 await expect(commitRoleImport([{name:'虚构越权角色',code:'synthetic_denied',description:'虚构职责',status:'enabled',error:''}],service,'u2')).rejects.toMatchObject({code:'permission'});
 expect(create).not.toHaveBeenCalled();expect(await Promise.all([service.list('platform-roles'),service.list('business-roles'),service.list('users')])).toEqual(before);
 const role=await createPreviewRole(false,'虚构平台角色','synthetic_platform','虚构原职责',service,'u1','disabled');
 expect(create).toHaveBeenCalledExactlyOnceWith('platform-roles',{name:'虚构平台角色',description:'虚构原职责',status:'Draft',fields:{code:'synthetic_platform',member_ids:'[]',members:'',scope:'platform',menu_permissions:'{}'}});
 expect(role.status).toBe('Draft');expect(role.fields.member_ids).toBe('[]');expect(role.fields.menu_permissions).toBe('{}');
});
