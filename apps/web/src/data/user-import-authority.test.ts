import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { previewUserImport,commitUserImport } from './admin';
it('applies only source-owned user fields at the previewed revision, preserving stable identity and existing memberships',async()=>{
 const service=new PlatformService(new MockRepository(),new HttpRepository());
 const csv='name,phone,department,source_system,external_id\n来源员工,13812345678,产品部,hr-demo,emp-1';
 await commitUserImport(await previewUserImport(csv,service),service);
 const user=(await service.list('users')).find(row=>row.fields.external_id==='emp-1')!;
 const memberships=await service.list('memberships');const bindings=await service.list('bindings');
 const plan=await previewUserImport(csv.replace('来源员工','来源新姓名'),service);
 const concurrent=await service.save({...user,description:'并发修改保留'});
 await commitUserImport(plan,service);expect(await service.get('users',user.id)).toEqual(concurrent);
 await commitUserImport(await previewUserImport(csv.replace('来源员工','来源新姓名'),service),service);
 const updated=await service.get('users',user.id);expect(updated.name).toBe('来源新姓名');expect(updated.id).toBe(user.id);
 await service.save({...updated,fields:{...updated.fields,authority_name:'platform'}});
 const blocked=await previewUserImport(csv,service);expect(blocked[0].error).toContain('字段权威');expect(blocked[0].error).toBe('字段权威不属于当前来源：姓名 → platform');expect(blocked[0].differences).toEqual([{field:'name',before:'来源新姓名',after:'来源员工',authority:'platform'}]);
 await commitUserImport(blocked,service);expect((await service.get('users',user.id)).name).toBe('来源新姓名');
 expect(await service.list('memberships')).toEqual(memberships);expect(await service.list('bindings')).toEqual(bindings);
});
it('matches a full organization path and disables an explicitly removed source user without erasing membership or identity facts',async()=>{
 const service=new PlatformService(new MockRepository(),new HttpRepository());
 const plan=await previewUserImport('name,phone,department,source_system,external_id\n来源路径员工,13887654321,示例企业/产品部,hr-demo,path-1',service);
 expect(plan[0].error).toBe('');expect(plan[0].unitId).toBe('unit2');await commitUserImport(plan,service);
 const user=(await service.list('users')).find(row=>row.fields.external_id==='path-1')!;const memberships=await service.list('memberships');const bindings=await service.list('bindings');
 const removed=await previewUserImport('name,phone,department,source_system,external_id,operation\n,,,hr-demo,path-1,deleted',service);expect(removed[0].error).toBe('');
 await commitUserImport(removed,service);expect(await service.get('users',user.id)).toMatchObject({id:user.id,status:'disabled',name:'来源路径员工'});expect(await service.list('memberships')).toEqual(memberships);expect(await service.list('bindings')).toEqual(bindings);
});
