import type { RecordModel } from './contracts';
/** A separate synthetic trace, not a migration or retrofit of legacy trace/instance facts. */
export function enrichRuntimeTraceFixtures(records:RecordModel[]):RecordModel[]{
  if(records.some(row=>row.id==='trace-synthetic-history'))return records;
  const instance=records.find(row=>row.id==='user-completed-example'&&row.module==='instances');
  if(!instance||instance.fields.synthetic!==true||instance.status!=='已完成'||instance.fields.workflow_state!=='COMPLETED'||instance.fields.integration_status!=='SUCCEEDED'||instance.fields.external_request_id!=='DEMO-H5-EXT-001'||instance.fields.external_result_id!=='DEMO-RESULT-001'||instance.fields.version!=='1.0.0'||instance.fields.external_sequence!==1)return records;
  const callback=records.find(row=>row.id==='user-example-callback'&&row.module==='traces'&&row.fields.instance===instance.id&&row.fields.verification==='verified'&&row.fields.version===instance.fields.version&&row.fields.request_id===instance.fields.external_request_id&&row.fields.sequence===instance.fields.external_sequence);
  if(!callback||typeof callback.fields.callback_event_id!=='string')return records;
  const stages=[
    {id:'identity',label:'身份解析',detail:'Platform User / 合成授权上下文',outcome:'passed'},
    {id:'capability',label:'意图与能力',detail:'独立合成 Capability 调用',outcome:'passed'},
    {id:'permission',label:'权限决策',detail:'角色、范围、已审批条件（合成示例）',outcome:'allowed'},
    {id:'knowledge',label:'知识检索',detail:'合成知识版本快照 / 非真实检索遥测',outcome:'passed'},
    {id:'validation',label:'输入校验',detail:'金额 24000.00 与合成审批记录一致',outcome:'passed'},
    {id:'model',label:'模型调用',detail:'合成模型调用 / policy_demo_r1',outcome:'passed'},
    {id:'external',label:'ERP动作调用',detail:'首次请求超时，结果未知',outcome:'pending'},
    {id:'recovery',label:'外部事件恢复',detail:'合成验签、去重与实例关联',outcome:'passed'},
    {id:'record',label:'业务记录',detail:'保存 DEMO-RESULT-001，合成实例完成',outcome:'passed'}
  ];
  return [...records,{id:'trace-synthetic-history',module:'traces',name:'独立合成历史执行链',description:'独立构造的合成阶段与幂等证据；关联既有完成示例，不是真实执行遥测，不补写原实例。',status:'success',revision:1,updatedAt:instance.updatedAt,source:'mock',fields:{instance:instance.id,trace_id:'tr-synthetic-history-001',evidence_kind:'synthetic-preview',evidence_source:'independent-synthetic-trace-fixture',version:instance.fields.version,stage_evidence:JSON.stringify(stages),call_evidence:JSON.stringify({requestId:'DEMO-H5-EXT-001',amount:24000,itemsCount:2,idempotencyKey:'DEMO-H5-EXT-001:create',credentialRef:'credential://synthetic/erp'}),recovery_evidence:JSON.stringify({eventId:callback.fields.callback_event_id,requestId:'DEMO-H5-EXT-001',result:'DEMO-RESULT-001 已记录',duplicate:'合成重复事件已去重',compensation:'无需重复写入'}),model_usage_evidence:JSON.stringify({tokens:128,cost:0,latencyMs:240,modelRef:'synthetic-model',policyRevision:'policy_demo_r1'}),duration:'240ms'},links:[instance.id]}];
}
