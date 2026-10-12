import { expect,it } from 'vitest';
import { MockRepository,type StoragePort } from './mock';
import { HttpRepository } from './http';
import { PlatformService } from './service';
import { readImportTable } from './import-table';
import { previewMappedUsers } from './import-workspace';
import { commitUserImport } from './admin';
import { previewMappedOrganizations,commitOrganizationImport } from './organization-import';

const setup=(storage?:StoragePort)=>new PlatformService(new MockRepository(storage),new HttpRepository('/api'));

it('locates malformed and missing-parent organization rows, applies only valid rows, and replays by source ID',async()=>{
 const service=setup();
 const table=await readImportTable(new File(['code,name,parent_code,external_id\n\nroot,虚构总部,,r-1\nchild,虚构部门,root,c-1\nbad,坏行,,b-1,extra\norphan,孤儿,absent,o-1'],'synthetic.csv'));
 const mapping={code:'code',name:'name',parent_code:'parent_code',external_id:'external_id'};
 const rows=await previewMappedOrganizations(table,mapping,'org1','hr-synthetic',service);
 expect(rows.map(row=>row.line)).toEqual([3,4,5,6]);
 expect(rows.map(row=>row.error)).toEqual(['','','数据列超过表头','父级不在文件或平台组织中']);
 expect((await service.list('units')).some(row=>row.fields.external_id==='r-1')).toBe(false);
 expect(await commitOrganizationImport(rows,'org1','hr-synthetic',service)).toHaveLength(2);
 const imported=(await service.list('units')).filter(row=>row.fields.source_system==='hr-synthetic');
 expect(imported).toHaveLength(2);
 expect(imported.find(row=>row.fields.external_id==='c-1')?.fields.parent_id).toBe(imported.find(row=>row.fields.external_id==='r-1')?.id);
 const replay=await previewMappedOrganizations(table,mapping,'org1','hr-synthetic',service);
 expect(replay.slice(0,2).map(row=>row.action)).toEqual(['retain','retain']);
 await commitOrganizationImport(replay,'org1','hr-synthetic',service);
 expect((await service.list('units')).filter(row=>row.fields.source_system==='hr-synthetic')).toEqual(imported);
});

it('holds duplicate external identifiers, cycles and descendants of a malformed parent',async()=>{
 const service=setup();
 const table=await readImportTable(new File(['code,name,parent_code,external_id\nroot,根,,same\nother,重号,,same\ninvalid,多列,,e-3,extra\nchild,子级,invalid,e-4\na,循环一,b,e-5\nb,循环二,a,e-6'],'synthetic.csv'));
 const rows=await previewMappedOrganizations(table,{code:'code',name:'name',parent_code:'parent_code',external_id:'external_id'},'org1','hr-synthetic',service);
 expect(rows[1].error).toContain('稳定标识');
 expect(rows[2].error).toContain('数据列');
 expect(rows[3].error).toContain('父级记录有冲突');
 expect(rows.slice(4).some(row=>row.error.includes('循环'))).toBe(true);
 expect(rows.slice(4).every(row=>!!row.error)).toBe(true);
});

it('locates bad user rows and keeps source-qualified replay on one platform user and membership',async()=>{
 const service=setup();
 const table=await readImportTable(new File(['external_id,name,department,phone\n\nemp-1,虚构员工,产品部,13876543210\nemp-2,无效电话,产品部,nope\nemp-3,多列,产品部,13876543211,extra'],'synthetic.csv'));
 const mapping={external_id:'external_id',name:'name',department:'department',phone:'phone'};
 const rows=await previewMappedUsers(table,mapping,'hr-synthetic',service);
 expect(rows.map(row=>row.line)).toEqual([3,4,5]);
 expect(rows.map(row=>row.error)).toEqual(['','手机号格式无效','数据列超过表头']);
 const before=(await service.list('memberships')).length;
 expect(await commitUserImport(rows,service)).toHaveLength(1);
 const user=(await service.list('users')).find(row=>row.fields.external_id==='emp-1')!;
 expect(user.id).not.toBe('emp-1');
 expect((await service.list('memberships')).filter(row=>row.fields.platform_user_id===user.id)).toHaveLength(1);
 expect((await service.list('memberships')).length).toBe(before+1);
 const replay=await previewMappedUsers(table,mapping,'hr-synthetic',service);
 await commitUserImport(replay,service);
 expect((await service.list('users')).filter(row=>row.fields.external_id==='emp-1')).toHaveLength(1);
 expect((await service.list('memberships')).length).toBe(before+1);
});

it('reports the physical CSV row even when a quoted field spans lines',async()=>{
 const table=await readImportTable(new File(['external_id,name,department,phone\ne-1,"虚构\n员工",产品部,13876543213\ne-2,,产品部,13876543214'],'synthetic.csv'));
 const rows=await previewMappedUsers(table,{external_id:'external_id',name:'name',department:'department',phone:'phone'},'hr-synthetic',setup());
 expect(rows.map(row=>row.line)).toEqual([2,4]);
 expect(rows[1].error).toContain('名称为空');
});

it('leaves neither a user nor membership when the isolated commit fails',async()=>{
 let fail=true;
 const storage:StoragePort={getItem:()=>null,setItem:()=>{if(fail)throw new Error('synthetic storage failure');}};
 const service=setup(storage);
 const table=await readImportTable(new File(['external_id,name,department,phone\nemp-x,事务员工,产品部,13876543212'],'synthetic.csv'));
 const rows=await previewMappedUsers(table,{external_id:'external_id',name:'name',department:'department',phone:'phone'},'hr-synthetic',service);
 const usersBefore=await service.list('users'),membersBefore=await service.list('memberships');
 expect((await commitUserImport(rows,service))[0].status).toContain('synthetic storage failure');
 expect(await service.list('users')).toEqual(usersBefore);
 expect(await service.list('memberships')).toEqual(membersBefore);
 fail=false;
 expect((await commitUserImport(rows,service))[0].status).toBe('已导入');
});

it('leaves no organization unit when its isolated write fails',async()=>{
 let fail=true;
 const storage:StoragePort={getItem:()=>null,setItem:()=>{if(fail)throw new Error('synthetic storage failure');}};
 const service=setup(storage);
 const rows=await previewMappedOrganizations(await readImportTable(new File(['code,name,parent_code,external_id\nfailed,事务节点,,ext-f'],'synthetic.csv')),{code:'code',name:'name',parent_code:'parent_code',external_id:'external_id'},'org1','hr-synthetic',service);
 const before=await service.list('units');
 expect((await commitOrganizationImport(rows,'org1','hr-synthetic',service))[0].status).toContain('synthetic storage failure');
 expect(await service.list('units')).toEqual(before);
 fail=false;
 expect((await commitOrganizationImport(rows,'org1','hr-synthetic',service))[0].status).toContain('已导入');
});

it('does not use per-item APIs as an uncontracted import fallback',async()=>{
 const service=new PlatformService(new MockRepository(),new HttpRepository('/api'),'api');
 await expect(commitUserImport([],service)).rejects.toThrow('API 尚未提供');
 await expect(commitOrganizationImport([],'org1','hr-synthetic',service)).rejects.toThrow('API 尚未提供');
});
