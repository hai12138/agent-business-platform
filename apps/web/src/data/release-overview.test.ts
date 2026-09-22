import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { getReleaseOverview,summarizeReleaseReads } from './release-overview';
it('treats any participating repository loading or failure as unknown rather than complete zero facts',()=>{
 expect(summarizeReleaseReads([{loading:false,error:''},{loading:true,error:''}])).toEqual({loading:true,error:''});
 expect(summarizeReleaseReads([{loading:false,error:''},{loading:false,error:'渠道读取失败'}])).toEqual({loading:false,error:'渠道读取失败'});
 expect(summarizeReleaseReads([{loading:false,error:''},{loading:false,error:''}])).toEqual({loading:false,error:''});
});
it('projects stored business and workflow facts while isolated or ignored traces never become business success or inferred percentages',async()=>{
 const service=new PlatformService(new MockRepository(),new HttpRepository('/api'));
 for(const status of ['isolated','ignored'])await service.create('traces',{name:'独立回调证据 '+status,description:'synthetic-preview',status,fields:{},links:[]});
 const view=await getReleaseOverview(service);
 expect(view.metrics.map(row=>row.label)).toEqual(['部署总数','运行中','渠道','Business Instance','Incident / 异常']);
 expect(view.metrics.map(row=>row.value)).toEqual([2,2,4,2,1]);
 expect(view.operations.rate).toBeNull();expect(view.operations.window).toBeNull();
 expect(view.operations.businessStates).toEqual([{status:'等待审批',count:1},{status:'已完成',count:1}]);
 expect(view.operations.workflowStates).toContainEqual({status:'WAITING_HUMAN',count:1});
 expect(view.channelRequests.every(row=>row.count===null)).toBe(true);
 expect(view.deployments.find(row=>row.record.id==='deploy2')?.channels).toEqual(['Web 用户门户','企业微信','飞书']);
 expect(view.instances.find(row=>row.record.id==='instance1')?.currentNode).toBe('部门经理审批');
});
