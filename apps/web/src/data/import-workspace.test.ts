import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { readImportTable } from './import-table';
import { previewMappedUsers } from './import-workspace';
it('previews chosen user columns under an explicit source without importing or matching identity by name',async()=>{
 const service=new PlatformService(new MockRepository(),new HttpRepository());
 const table=await readImportTable(new File(['员工编号,员工姓名,部门,电话\nhr-01,映射用户,产品部,13812345678'],'demo.csv'));
 const plan=await previewMappedUsers(table,{external_id:'员工编号',name:'员工姓名',department:'部门',phone:'电话'},'hr-preview',service);
 expect(plan[0]).toMatchObject({name:'映射用户',source:'hr-preview',externalId:'hr-01',unitId:'unit2',error:''});
 expect(await service.list('users')).toHaveLength(4);
 await expect(previewMappedUsers(table,{name:'员工姓名'},'',service)).rejects.toThrow('来源');
});
