import { expect,it } from 'vitest';
import { DashboardService } from './dashboard';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
it('derives dashboard facts from current repository records and never invents completion percentages',async()=>{
  const service=new PlatformService(new MockRepository(),new HttpRepository());const dashboard=new DashboardService(service);const before=await dashboard.load('u1');
  expect(before.metrics).toHaveLength(5);expect(before.businesses.every(row=>['Production Ready','Test Ready','Design Ready','Needs Confirmation'].includes(row.readiness))).toBe(true);
  const business=await service.create('businesses',{name:'新草稿',description:'',status:'Draft',fields:{}});const after=await dashboard.load('u1');expect(after.metrics[0].value).toBe(before.metrics[0].value+1);expect(after.businesses.some(row=>row.record.id===business.id)).toBe(true);
});
