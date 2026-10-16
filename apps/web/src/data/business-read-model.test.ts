import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { BusinessReadModel } from './business-read-model';
it('projects Business list integration counts from distinct referenced Enterprise providers, not the whole resource catalog',async()=>{
 const service=new PlatformService(new MockRepository(),new HttpRepository()),read=new BusinessReadModel(service),business=await service.get('businesses','biz1');
 expect(await read.summary(business)).toMatchObject({capabilityCount:3,knowledgeCount:1,integrationCount:1});
 const unused=await service.create('capabilities',{name:'Unreferenced integration',description:'Not part of this Business',status:'Draft',fields:{scope:'enterprise',provider:'another-source',kind:'Query'}});
 expect((await read.summary(business)).integrationCount).toBe(1);
 const draft=await service.revise(business),linked=await service.save({...draft,links:[...draft.links,unused.id]});
 expect((await read.summary(linked)).integrationCount).toBe(2);
});
it('reads the selected immutable Business Capability contract, typed inputs, execution binding and actual usage without borrowing unrelated Business resources',async()=>{
 const service=new PlatformService(new MockRepository(),new HttpRepository()),read=new BusinessReadModel(service);
 const detail=await read.capability('biz1','cap-purchase-order');
 expect(detail.inputs).toEqual([
  {code:'requestId',type:'string',required:true,meaning:'审批完成的申请编号'},
  {code:'supplierId',type:'string',required:true,meaning:'已通过准入校验的供应商'},
  {code:'items',type:'array',required:true,meaning:'采购物品、数量、单价'},
  {code:'amount',type:'number',required:true,meaning:'采购总金额，不能由模型任意改写'},
 ]);
 expect(detail.bindings.map(row=>row.id)).toEqual(['cap3']);expect(detail.roles.map(row=>row.name)).toEqual(['采购专员']);
 expect(detail.runtimeEntry).toBe('采购审批完成后的创建订单节点');expect(detail.successCondition).toBe('企业资源计划系统确认创建且返回可追踪订单编号');
 expect(detail.events).toEqual(['PurchaseOrderCreated','CreateFailed']);expect(detail.agentCount).toBeGreaterThan(0);
 expect(detail.evidenceSource).toBe('formal-f9-c01-synthetic-contract');
 await expect(read.capability('biz2','cap-purchase-order')).rejects.toThrow('所属业务');
});
