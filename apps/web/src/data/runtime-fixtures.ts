import type { RecordModel, Scalar } from './contracts';
import { captureReleaseSnapshot } from './release-snapshot';
/** Synthetic stable-ID facts. Never infer identity or authorization from a name. */
export function enrichRuntimeFixtures(records: RecordModel[]): RecordModel[] {
  const evidence: Record<string, Record<string, Scalar>> = {
    u1: { username: 'zhangsan', email: 'zhangsan@example.test', external_id: 'EMP-001', source_system: 'demo-directory', audit_export: false, control_plane_permissions: '["role.manage","release.publish"]' },
    u2: { username: 'lisi', email: 'lisi@example.test', external_id: 'EMP-002', source_system: 'demo-directory', audit_export: true, control_plane_permissions: '[]' },
    u3: { username: 'wangwu', external_id: 'EMP-003', source_system: 'demo-directory' },
    pr1: { code: 'business_designer', member_ids: '["u1"]', menu_permissions: '{"businesses.view":true,"businesses.edit":true,"businesses.designer.view":true,"businesses.designer.edit":true,"businesses.designer.nodes.view":true,"businesses.designer.nodes.edit":true,"businesses.designer.roles.view":true,"businesses.designer.roles.edit":true,"businesses.versions.view":true,"businesses.versions.edit":true,"businesses.versions.publish":false}' },
    pr2: { code: 'agent_manager', member_ids: '["u1"]', menu_permissions: '{}' },
    br1: { code: 'procurement_specialist', member_ids: '["u2"]', category: '执行类' },
    br2: { code: 'department_manager', member_ids: '["u2"]', members: '李四', category: '管理类' },
    instance1: { workflow_state: 'WAITING_HUMAN', integration_status: 'NOT_STARTED', external_request_id: 'ERP-REQ-DEMO-001', external_sequence: 0, callback_source: 'ds1', workflow_snapshot: JSON.stringify([{ id:'submitted',name:'申请已提交',state:'completed' },{ id:'validated',name:'资料已校验',state:'completed' },{ id:'approval',name:'部门经理审批',state:'active' },{ id:'integration',name:'企业能力执行',state:'pending' },{ id:'complete',name:'完成通知',state:'pending' }]) },
    work1: { assignee:'u2',role_ref:'br2',action_scope:'biz1',required_supplement:'用途说明、有效资质',task_version:'1.0.0' },
    deploy1: { health:'verified',runtime_binding:'verified',model_policy_verified:true,release_approval:true },
    deploy2: { health:'verified',runtime_binding:'verified',model_policy_verified:true,release_approval:true },
    model1: { provider:'OpenAI-compatible',environment:'PROD',location:'local',health:'healthy',verified_capabilities:'["Chat","Reasoning","Streaming","ToolCalling","StructuredOutput"]',model_revision:1,evidence_kind:'synthetic-preview' },
    model2: { provider:'OpenAI-compatible',environment:'PROD',location:'local',health:'healthy',verified_capabilities:'["Embedding"]',model_revision:1 },
    policy1: { business_modeling:'model1',structured_extraction:'model1',workflow_analysis:'model1',document_vision:'model-vision',test_generation:'model1',background_evaluation:'model1',modeling_concurrency:3,evaluation_concurrency:1,task_timeout:120,daily_budget:10000,evaluation_priority:'低',quota_exhaustion:'排队并提示' },
    channel2: { enterprise_id:'corp_demo',application_id:'agent_demo',verify_ref:'credential://demo/wecom-verify',encryption_ref:'credential://demo/wecom-encryption',verification:'unverified' },
    channel3: { application_id:'cli_demo',verify_ref:'credential://demo/feishu-verify',encryption_ref:'credential://demo/feishu-encryption',verification:'unverified' },
    binding1: { verification:'verified',enterprise_verified:true,identity_verified:true,candidate_ids:'["u1"]',principal_kind:'human' },
  };
  const result=records.map(record=>({...record,fields:{...record.fields,...evidence[record.id]}}));
  if(!result.some(record=>record.id==='channel-api'))result.push({id:'channel-api',module:'channels',name:'Conversation API',description:'面向服务调用方的对话渠道；与 Capability API 暴露分离',status:'disabled',revision:1,updatedAt:'2026-09-21T08:00:00Z',source:'mock',fields:{type:'API',environment:'TEST',service_identity:'service://preview/conversation-api',credential_ref:'credential://demo/conversation-api',application_id:'conversation_demo',allowed_capabilities:'cap1',rate_limit:60},links:[]});
  for(const deployment of result.filter(row=>row.module==='deployments'&&['deploy1','deploy2'].includes(row.id))){const agent=result.find(row=>row.module==='agents'&&row.id===deployment.fields.agent);if(agent&&deployment.fields.snapshot==='snapshot-demo-100')deployment.fields.snapshot=JSON.stringify(captureReleaseSnapshot(agent,result));}
  return result;
}
