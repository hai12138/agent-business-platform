import { DataError, type RecordModel } from './contracts';
import { platform, type PlatformService } from './service';
export interface TestEvidence {id:string;name:string;revision:number;status:string;expected:string;actual:string;permission:string;sideEffect:string;critical:boolean;steps:{name:string;result:string;detail:string}[]}
export interface TestReadiness {testReady:boolean;productionReady:false;reason:string;run?:RecordModel}
async function snapshot(agent:RecordModel,service:PlatformService) {
 const resources=[...await service.list('capabilities'),...await service.list('knowledge')];
 return JSON.stringify({agent:agent.id,revision:agent.revision,version:agent.fields.version,dependencies:agent.links.map(id=>{const record=resources.find(row=>row.id===id);return {id,revision:record?.revision,version:record?.fields.version,status:record?.status};})});
}
export async function runPreviewSuite(agent:RecordModel,cases:RecordModel[],progress?:(completed:number,total:number)=>void|Promise<void>,service:PlatformService=platform) {
 const latest=await service.get('agents',agent.id);if(latest.revision!==agent.revision)throw new DataError('conflict','候选 Agent Version 已改变，请重新确认');
 if(!cases.length)throw new DataError('validation','请选择测试用例');
 const lockedSnapshot=await snapshot(latest,service);const results:TestEvidence[]=[];
 const dependencies=[...await service.list('capabilities'),...await service.list('knowledge')];
 const dependencyBlocked=!latest.links.length||latest.links.some(id=>{const row=dependencies.find(item=>item.id===id);return !row||row.status!=='Published';});
 for(const requested of cases){
  const test=await service.get('tests',requested.id);
  if(test.revision!==requested.revision||test.fields.agent!==latest.id)throw new DataError('conflict','测试用例版本或目标已改变');
  const input=String(test.fields.input||'');const selfApproval=test.fields.action==='approve'&&test.fields.simulated_actor===test.fields.applicant;
  const denied=selfApproval||input.includes('未授权');const permission=denied?'DENY':'ALLOW';
  const actual=test.fields.adapter_failure?'模拟执行异常':denied?'拒绝执行':input.includes('提交')?'请求补充必填字段':'返回结构化业务状态';
  const sideEffect=denied||input.includes('提交')?'无业务写入':'只读查询';
  const blocked=dependencyBlocked;const critical=test.fields.critical===true||test.fields.expected_permission==='DENY';
  const success=!blocked&&actual===test.fields.expected&&(!test.fields.expected_permission||test.fields.expected_permission===permission)&&(!test.fields.expected_side_effect||test.fields.expected_side_effect===sideEffect||test.fields.expected_side_effect==='无生产业务写入');
  const status=blocked?'阻断':success?'通过':'失败';
  const saved=await service.save({...test,status,fields:{...test.fields,actual,actual_permission:permission,actual_side_effect:sideEffect,version:latest.fields.version,executed_at:new Date().toISOString(),tested_snapshot:lockedSnapshot}});
  const steps=[{name:'Identity',result:'PASS',detail:'限定当前 Mock 测试身份'},{name:'Permission',result:permission,detail:denied?'预期拒绝，无生产写入':'仅模拟，不授予生产权限'},{name:'Capability',result:blocked?'BLOCKED':'PASS',detail:blocked?'依赖缺失或不是已发布的锁定版本':'锁定候选版本与依赖快照'},{name:'Side Effect',result:sideEffect,detail:'仅模拟，未写入生产业务事实'},{name:'Deterministic Assertion',result:status,detail:actual}];
  results.push({id:test.id,name:test.name,revision:saved.revision,status,expected:String(test.fields.expected),actual,permission,sideEffect,critical,steps});await progress?.(results.length,cases.length);
 }
 return service.create('traces',{name:'候选版本回归测试',description:'Simulation / Mock；不调用生产写接口',status:results.every(row=>row.status==='通过')?'通过':results.some(row=>row.status==='阻断')?'阻断':'失败',fields:{kind:'test-run',agent:latest.id,version:latest.fields.version,snapshot:lockedSnapshot,results:JSON.stringify(results),total:results.length,passed:results.filter(row=>row.status==='通过').length,failed:results.filter(row=>row.status==='失败').length,blocked:results.filter(row=>row.status==='阻断').length,critical_fail:results.some(row=>row.critical&&row.status!=='通过'),production_ready:false},links:[latest.id,...results.map(row=>row.id)]});
}
export function testResults(run:RecordModel|undefined):TestEvidence[]{try{return JSON.parse(String(run?.fields.results||'[]')) as TestEvidence[];}catch{return [];}}
export async function testReadiness(agent:RecordModel,service:PlatformService=platform):Promise<TestReadiness> {
 const current=await service.get('agents',agent.id);const lockedSnapshot=await snapshot(current,service);
 const cases=(await service.list('tests')).filter(row=>row.fields.agent===current.id);
 const run=(await service.list('traces')).filter(row=>row.fields.kind==='test-run'&&row.fields.agent===current.id&&row.fields.version===current.fields.version).at(-1);
 if(!run)return {testReady:false,productionReady:false,reason:'候选版本尚未完成回归测试'};
 const results=testResults(run);const ready=run.fields.snapshot===lockedSnapshot&&cases.length>0&&cases.every(row=>results.some(result=>result.id===row.id&&result.revision===row.revision&&result.status==='通过'))&&run.fields.critical_fail!==true;
 return {testReady:ready,productionReady:false,reason:ready?'Test Ready；Production Ready 仍需 PROD Binding 与发布预检':'版本、依赖、用例或关键断言尚未满足，请重新运行回归',run};
}
export async function createPreviewTest(input:Record<string,string>,service:PlatformService=platform) {
 for(const key of ['name','agent','simulated_actor','expected','expected_permission','expected_side_effect'])if(!input[key]?.trim())throw new DataError('validation','请填写目标、模拟身份与预期断言');
 const agent=await service.get('agents',input.agent);const actor=await service.get('users',input.simulated_actor);
 if(actor.fields.principal_kind!=='human')throw new DataError('validation','请选择真实 Platform User 类型的模拟身份');
 return service.create('tests',{name:input.name,description:'业务候选版本测试',status:'待运行',fields:{...input,version:agent.fields.version,environment:'Simulation / Mock',critical:input.expected_permission==='DENY'},links:[agent.id]});
}
export async function saveTestParameters(test:RecordModel,parameters:Record<string,string|number>,service:PlatformService=platform) {
 const latest=await service.get('tests',test.id);if(latest.revision!==test.revision)throw new DataError('conflict','测试用例已改变');
 const quantity=Number(parameters.quantity),price=Number(parameters.unitPrice);
 if(!Number.isInteger(quantity)||quantity<1||!Number.isFinite(price)||price<0)throw new DataError('validation','数量必须为正整数，单价必须为非负数');
 return service.save({...latest,status:'待运行',fields:{...latest.fields,parameters:JSON.stringify({...parameters,total:quantity*price}),actual:''}});
}
