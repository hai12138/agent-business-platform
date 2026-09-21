import { expect,it } from 'vitest';
import { previewUserImport,commitUserImport } from './admin';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
it('previews invalid import rows without writing, then imports only confirmed valid users without granting roles',async()=>{
  const service=new PlatformService(new MockRepository(),new HttpRepository('/api'));
  const plan=await previewUserImport('name,phone,department\n新用户,13812345678,产品部\n错误用户,abc,未知部门',service);
  expect(plan.filter(row=>row.error)).toHaveLength(1);expect(await service.list('users')).toHaveLength(4);
  await commitUserImport(plan,service);expect(await service.list('users')).toHaveLength(5);
  expect((await service.get('business-roles','br1')).fields.members).toBe('李四');
});
