import { expect,it } from 'vitest';
import { DashboardService } from './dashboard';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
it('counts distinct recorded role and Agent associations without interpreting fields as datasets',async()=>{
  const service=new PlatformService(new MockRepository(),new HttpRepository());
  const business=await service.create('businesses',{name:'关联计数样例',description:'',status:'Draft',fields:{blueprint:JSON.stringify({nodes:[{id:'one',kind:'human',roleRef:'br1'},{id:'two',kind:'human',roleRef:'br1'},{id:'three',kind:'human',roleRef:'br2'}],fields:[{id:'field-one',name:'金额'}],requiredKnowledge:[],extraDependencies:[],permission:'',rules:'',sla:''})}});
  await service.create('agents',{name:'直接引用',description:'',fields:{business_ids:JSON.stringify([business.id,business.id])}});
  const capability=await service.create('capabilities',{name:'业务能力',description:'',fields:{scope:'business',business:business.id}});
  await service.create('agents',{name:'能力引用',description:'',fields:{},links:[capability.id]});
  const result=(await new DashboardService(service).load('u1')).businesses.find(row=>row.record.id===business.id);
  expect(result?.associations).toEqual({roles:2,datasets:null,agents:2});
});
it('derives dashboard facts from current repository records and never invents completion percentages',async()=>{
  const service=new PlatformService(new MockRepository(),new HttpRepository());const dashboard=new DashboardService(service);const before=await dashboard.load('u1');
  expect(before.metrics).toHaveLength(5);expect(before.metrics[2]).toMatchObject({label:'待测试智能体',path:'/testing'});expect(before.businesses.every(row=>['Production Ready','Test Ready','Design Ready','Needs Confirmation'].includes(row.readiness))).toBe(true);
  const business=await service.create('businesses',{name:'新草稿',description:'',status:'Draft',fields:{}});const after=await dashboard.load('u1');expect(after.metrics[0].value).toBe(before.metrics[0].value+1);expect(after.businesses.some(row=>row.record.id===business.id)).toBe(true);
});
