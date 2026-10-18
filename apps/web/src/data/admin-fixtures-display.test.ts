import {expect,it} from 'vitest';
import {initialRecords} from './fixtures';
import {enrichRuntimeTraceFixtures} from './runtime-trace-fixtures';
it('localizes only fixed synthetic labels while preserving identity, grants, contracts and evidence facts',()=>{
 const records=initialRecords(),get=(id:string)=>records.find(row=>row.id===id)!;
 expect(get('pr2').name).toBe('智能体管理员');expect(get('audit1').description).toBe('平台用户与外部身份建立映射');expect(get('channel1').name).toBe('网页用户门户');expect(get('channel-api').name).toBe('对话 API');expect(get('model-admission-queued').name).toBe('合成运行资源池回执');
 expect(get('trace1').fields.steps).toBe('身份解析 → 权限复核 → 能力路由 → 适配器');expect(get('event1').fields.timeout).toBe('进入待验证状态');
 expect(get('pr2').fields.code).toBe('agent_manager');expect(get('u1').fields.control_plane_permissions).toBe('["role.manage","release.publish"]');expect(get('channel1').fields.type).toBe('Web');expect(get('channel-api').fields.type).toBe('API');expect(get('channel-api').status).toBe('disabled');expect(get('cap1').fields.input).toBe('subject, amount, attachments');expect(get('plugin1').fields.contract).toBe('platform.capability.v1');
 const trace=get('trace-synthetic-history');const stages=JSON.parse(String(trace.fields.stage_evidence));expect(stages[0].detail).toBe('平台用户 / 合成授权上下文');expect(stages[1].detail).toBe('独立合成能力调用');expect(stages[6].outcome).toBe('pending');expect(JSON.parse(String(trace.fields.call_evidence)).credentialRef).toBe('credential://synthetic/erp');expect(JSON.parse(String(trace.fields.model_usage_evidence)).tokens).toBe(128);
 // Existing stored trace facts are never rewritten as a localization migration.
 const prior={...trace,name:'Original saved Agent（虚构）'};const stored=[prior];expect(enrichRuntimeTraceFixtures(stored)).toBe(stored);expect(stored[0].name).toBe('Original saved Agent（虚构）');
});
