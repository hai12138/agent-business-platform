import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { previewRoleImport,commitRoleImport } from './role-import';
it('imports declared role lifecycle without granting members and preserves an existing stable role definition',async()=>{
 const service=new PlatformService(new MockRepository(),new HttpRepository());const roles=await service.list('business-roles');
 const plan=await previewRoleImport('name,code,description,status\n外部职责,external_reviewer,合成导入职责,disabled\n重复职责,'+roles[0].fields.code+',不可覆盖,enabled\n错误职责,bad_status,错误状态,Published',service);
 expect(plan[2].error).toContain('状态');await commitRoleImport(plan,service);
 const created=(await service.list('business-roles')).find(row=>row.fields.code==='external_reviewer');
 expect(created?.status).toBe('disabled');expect(created?.fields.member_ids).toBe('[]');expect(await service.get('business-roles',roles[0].id)).toEqual(roles[0]);
});
