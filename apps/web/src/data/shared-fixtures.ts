import type { RecordModel } from './contracts';
/** Formal G03 queue-timeout example, isolated from the normal preview Agent and real capacity. */
export function enrichSharedFixtures(records:RecordModel[]):RecordModel[]{
  const source=records.find(row=>row.module==='agents'&&row.id==='agent1');if(!source)return records;
  const agent:RecordModel={...structuredClone(source),id:'agent-queued',name:'企业服务 Agent · 排队超时示例',description:'独立合成运行状态，用于验证模型未执行时不会产生业务动作',fields:{...source.fields,synthetic:true,preview_example:'G03'}};
  const trace:RecordModel={module:'traces',id:'model-admission-queued',name:'合成 Runtime Pool 回执',description:'Synthetic fixture：并非真实资源池测量',status:'queue_timeout',revision:1,updatedAt:'2026-09-22T00:00:00Z',source:'mock',links:[agent.id],fields:{kind:'model-admission',agent:agent.id,execution:'not_started',capacity:8,active:8,queue_seconds:31,queue_timeout:30,synthetic:true,policy_source:agent.id+'@'+String(agent.fields.version)}};
  const credentials:RecordModel[]=[
    ['credential-chat','企业对话模型凭据','credential://demo/chat','PROD','available'],
    ['credential-embedding','企业向量模型凭据','credential://demo/embedding','PROD','available'],
    ['credential-local-test','model-local-test-key','credential://demo/model-local-test-key','TEST','available'],
    ['credential-local-prod','model-local-prod-key','credential://demo/model-local-prod-key','PROD','available'],
    ['credential-retired','model-retired-key','credential://demo/model-retired-key','TEST','revoked'],
  ].map(([id,name,reference,environment,status])=>({module:'revisions',id,name,description:'独立合成凭据元数据；不包含密钥，使用资格不由模型状态或管理员名称推导',status,revision:1,updatedAt:'2026-09-22T00:00:00Z',source:'mock',links:[],fields:{kind:'credential-reference',provider:'OpenAI-compatible',environment,credential_ref:reference,allowed_user_ids:'["u1"]',synthetic:true}}));
  return [...records,agent,trace,...credentials.filter(row=>!records.some(existing=>existing.id===row.id))];
}
