import { expect, it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { runPreviewSuite, testReadiness,createPreviewTest,testResults } from './testing-workspace';
it('scopes Test Ready to exact candidate and case revisions without declaring Production Ready',async()=>{
 const service=new PlatformService(new MockRepository(),new HttpRepository());
 const agent=await service.get('agents','agent1');
 const cases=(await service.list('tests')).filter(row=>row.fields.agent===agent.id);
 const originalInstances=await service.list('instances');
 const run=await runPreviewSuite(agent,cases,undefined,service);
 expect(run.status).toBe('通过');
 const ready=await testReadiness(agent,service);
 expect(ready.testReady).toBe(true);
 expect(ready.productionReady).toBe(false);expect(ready.reason).toBe('测试就绪；生产就绪仍需生产环境绑定与发布预检');expect(testResults(run)[0].steps.map(step=>step.name)).toEqual(['Identity','Permission','Capability','Side Effect','Deterministic Assertion']);expect(testResults(run)[0].steps[0].result).toBe('PASS');
 const changed=await service.get('tests',cases[0].id);
 await service.save({...changed,fields:{...changed.fields,expected:'不同的预期'}});
 expect((await testReadiness(agent,service)).testReady).toBe(false);
 expect(await service.list('instances')).toEqual(originalInstances);
});
it('awaits visible progress acknowledgement before evaluating the next case or reporting completion',async()=>{
 const service=new PlatformService(new MockRepository(),new HttpRepository());
 const agent=await service.get('agents','agent1');const cases=(await service.list('tests')).filter(row=>row.fields.agent===agent.id);
 let release:()=>void=()=>{};const gate=new Promise<void>(resolve=>{release=resolve;});let announce:()=>void=()=>{};const first=new Promise<void>(resolve=>{announce=resolve;});const progress:number[]=[];
 let finished=false;const running=runPreviewSuite(agent,cases,async completed=>{progress.push(completed);if(completed===1){announce();await gate;}},service).then(()=>{finished=true;});
 await first;await new Promise(resolve=>setTimeout(resolve,0));expect(progress).toEqual([1]);expect(finished).toBe(false);
 release();await running;expect(progress).toEqual(cases.map((_,index)=>index+1));expect(finished).toBe(true);
});
it('fails a mismatched side-effect assertion and blocks missing version dependencies',async()=>{
 const service=new PlatformService(new MockRepository(),new HttpRepository());
 const agent=await service.get('agents','agent1');
 const test=await service.get('tests','test1');
 const changed=await service.save({...test,fields:{...test.fields,expected_side_effect:'更新业务事实'}});
 const failed=await runPreviewSuite(agent,[changed],undefined,service);
 expect(failed.status).toBe('失败');
 const draft=await service.create('agents',{name:'缺失依赖候选',description:'',status:'Draft',fields:{version:'0.1.0-draft'},links:['missing-capability']});
 const pending=await service.create('tests',{name:'依赖断言',description:'',fields:{agent:draft.id,input:'查询状态',expected:'返回结构化业务状态',expected_permission:'ALLOW'}});
 const blocked=await runPreviewSuite(draft,[pending],undefined,service);
 expect(blocked.status).toBe('阻断');
 expect((await testReadiness(draft,service)).testReady).toBe(false);
});

it('retains original test input enums and rejects service identities with a Chinese diagnostic',async()=>{
 const service=new PlatformService(new MockRepository(),new HttpRepository()),input={name:'ALLOW TEST（虚构）',agent:'agent1',simulated_actor:'u1',input:'原始输入（虚构）',expected:'原始预期（虚构）',expected_permission:'DENY',expected_side_effect:'无生产业务写入'};
 const row=await createPreviewTest(input,service);expect(row.fields).toMatchObject({...input,environment:'Simulation / Mock',critical:true});expect(row.name).toBe(input.name);
 const actor=await service.get('users','u1');await service.save({...actor,fields:{...actor.fields,principal_kind:'service'}});const before=await service.list('tests');await expect(createPreviewTest(input,service)).rejects.toMatchObject({code:'validation',message:'请选择平台人员类型的模拟身份'});expect(await service.list('tests')).toEqual(before);
});
