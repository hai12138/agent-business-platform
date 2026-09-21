import { DataError, type RecordModel } from './contracts';
import { platform, type PlatformService } from './service';
/** Deterministic preview adapter, not a model evaluation or authorization engine. */
export async function runTest(test: RecordModel, fail = false, service: PlatformService = platform) {
  const agent = await service.get('agents', String(test.fields.agent));
  if (agent.status !== 'Published') throw new DataError('conflict','测试需要已发布 Agent Version');
  const input = String(test.fields.input ?? '');
  const actual = fail ? '模拟执行异常' : input.includes('未授权') ? '拒绝执行' : input.includes('提交') ? '请求补充必填字段' : '返回结构化业务状态';
  const result = await service.save({...test,status:actual === test.fields.expected ? '通过' : '失败',fields:{...test.fields,actual,executed_at:new Date().toISOString(),version:agent.fields.version}});
  await service.create('traces',{name:test.name,description:actual,status:result.status==='通过'?'success':'failed',fields:{trace_id:crypto.randomUUID(),instance:'',steps:'输入校验 → Mock Adapter → 结果断言',duration:'preview',test:test.id},links:[test.id]});
  return result;
}
export async function deployAgent(agentId: string, service: PlatformService = platform) {
  const agent = await service.get('agents',agentId);
  if (agent.status!=='Published') throw new DataError('conflict','只能部署不可变已发布版本');
  return service.create('deployments',{name:agent.name+' · TEST',description:'Agent Version 部署快照',status:'运行中',fields:{agent:agent.id,version:agent.fields.version,environment:'TEST',snapshot:JSON.stringify({agent:agent.id,revision:agent.revision,dependencies:agent.links})},links:[agent.id]});
}
export async function promoteDeployment(record: RecordModel, service: PlatformService = platform) {
  if (record.fields.environment!=='TEST' || record.status!=='运行中') throw new DataError('conflict','仅运行中的 TEST Deployment 可以晋级');
  const tests=await service.list('tests');
  if (!tests.some(test=>test.fields.agent===record.fields.agent && test.status==='通过' && test.fields.version===record.fields.version) || tests.some(test=>test.fields.agent===record.fields.agent && (test.status!=='通过'||test.fields.version!==record.fields.version))) throw new DataError('conflict','请先完成该 Agent 当前版本的全部回归测试');
  return service.create('deployments',{name:record.name.replace('TEST','PROD'),description:'从 TEST 晋级的同一不可变版本',status:'运行中',fields:{...record.fields,environment:'PROD',promoted_from:record.id},links:[record.id]});
}
export async function bindChannel(channel: RecordModel, deployment: RecordModel, service: PlatformService = platform) {
  if(deployment.status!=='运行中') throw new DataError('conflict','渠道只能绑定运行中的部署');
  return service.save({...channel,fields:{...channel.fields,deployment:deployment.id}});
}
export async function decideWork(work: RecordModel, decision: 'approved'|'rejected'|'returned', comment: string, service: PlatformService = platform) {
  if(work.status!=='待处理') throw new DataError('conflict','任务已处理，请刷新');
  if(!comment.trim()) throw new DataError('validation','请填写处理意见');
  const result=await service.save({...work,status:decision==='approved'?'已完成':decision==='returned'?'待补录':'已拒绝',fields:{...work.fields,decision,comment,decided_at:new Date().toISOString()}});
  const instance=await service.get('instances',String(work.fields.instance));
  await service.save({...instance,status:decision==='approved'?'等待外部结果':decision==='returned'?'待补录':'已驳回'});
  await service.audit('work.'+decision,work.id);
  return result;
}
export async function resubmitWork(work:RecordModel,supplement:string,service:PlatformService=platform){
  if(work.status!=='待补录')throw new DataError('conflict','当前任务不在补录阶段');
  if(!supplement.trim())throw new DataError('validation','请填写补充资料');
  const result=await service.save({...work,status:'待处理',fields:{...work.fields,supplement,resubmitted_at:new Date().toISOString()}});
  const instance=await service.get('instances',String(work.fields.instance));
  await service.save({...instance,status:'等待审批'});
  await service.audit('work.resubmitted',work.id);
  return result;
}
