import {describe,expect,it} from 'vitest';
import type {ModelConfiguration} from './model-governance';
import {readProbeReadiness,readProbeSetupPreview,readinessKeys,readinessLabels,readinessMessages} from './probe-readiness';
const id='aa000000-0000-4000-8000-000000000001';
const report={schema_version:'model-probe-readiness/1',registry_id:id,registry_revision:2,credential_status:'missing',credential_expires_at:null,ready:false,checks:readinessKeys.map(key=>({key,status:'blocked',code:'probe_runtime_not_loaded'}))};
describe('closed readiness receipt',()=>{
 it('localizes credential guidance without changing readiness keys or admitting unknown codes',()=>{
  expect(readinessKeys).toEqual(['model','credential','permission','runtime','profile','binding','egress']);
  expect(readinessLabels.credential).toBe('API 密钥');
  expect(['credential_missing','credential_expired','credential_revoked','credential_unavailable','permission_requires_credential'].map(code=>readinessMessages[code])).toEqual(['尚未录入密钥','密钥已到期；先完成测试配置，再录入新密钥','密钥已撤销','当前密钥在本服务中不可用','保存本人密钥后确认测试权限']);
  expect(Object.keys(readinessMessages)).toEqual(['ready','binding_created_on_confirmation','allowed','model_disabled','provider_profile_unsupported','credential_missing','credential_expired','credential_revoked','credential_unavailable','permission_requires_credential','connection_test_denied','probe_runtime_not_loaded','probe_profile_missing_or_expired','endpoint_http_requires_private','endpoint_mixed_addresses','endpoint_unresolvable','endpoint_not_allowed','model_id_unsupported','model_configuration_unsupported','probe_profile_target_mismatch','model_policy_binding_missing','model_policy_ambiguous','provider_policy_unqualified','missing_mandatory_policy','destination_requires_probe_profile','connection_test_busy','explicit_deny','policy_disabled','egress_restricted','invalid_egress_facts','ambiguous_egress_policy']);
  for(const code of ['constructor','__proto__','future_code'])expect(()=>readProbeReadiness({...report,checks:report.checks.map(check=>({...check,code}))},id,2)).toThrow('连接测试就绪信息无效');
  expect(readProbeReadiness(report,id,2)).toBe(report);
 });
 it('maps the busy slot to its own message without a cumulative cap code',()=>{
  expect(readinessMessages.connection_test_busy).toBe('已有测试正在进行，请稍后再试');
  expect(readinessMessages).not.toHaveProperty('budget_not_configured');
  expect(readinessMessages).not.toHaveProperty('connection_test_capacity_exceeded');
  expect(readProbeReadiness({...report,checks:report.checks.map(check=>({...check,code:'connection_test_busy'}))},id,2).checks[0].code).toBe('connection_test_busy');
 });
 it.each([{registry_revision:3},{registry_id:'other'},{ready:true},{checks:report.checks.slice(1)},{checks:report.checks.map(c=>({...c,code:'raw supplier secret'}))},{secret:'unexpected'}])('rejects stale, incomplete, unsafe response %o',patch=>{expect(()=>readProbeReadiness({...report,...patch},id,2)).toThrow();});
 it('rejects duplicate checks',()=>{expect(()=>readProbeReadiness({...report,checks:report.checks.map(()=>report.checks[0])},id,2)).toThrow();});
});
const input={expected_revision:2,currency:'USD',per_call_minor_units:1,total_minor_units:2,attempt_limit:2,expires_at:'2027-01-01T00:00:00.000Z'};
const deepseekConfig:ModelConfiguration={name:'d',provider:'DeepSeek',model_id:'deepseek-flash',endpoint:'https://api.deepseek.com/chat/completions',type:'Chat',location:'cloud',environment:'TEST',credential_reference:null};
const openaiConfig:ModelConfiguration={name:'o',provider:'OpenAI-compatible',model_id:'my-chat-model',endpoint:'https://api.example.com/v1',type:'Chat',location:'cloud',environment:'TEST',credential_reference:null};
const preview={schema_version:'model-probe-setup-preview/1',status:'draft_not_applied',registry_id:id,registry_revision:2,credential_generation:null,endpoint:'https://api.deepseek.com/chat/completions',protocol:'deepseek-chat/1',model_id:'deepseek-flash',proposed:{...input,expires_at:'2027-01-01T00:00:00Z'},required_operator_inputs:['qualified_model_and_current_tariff'],writes_model_policy:false,grants_egress:false,dispatches:false};
describe('probe-only preview',()=>{
 it('accepts exact derived draft with equivalent ISO timestamp',()=>{expect(readProbeSetupPreview(preview,id,input,deepseekConfig).status).toBe('draft_not_applied');});
 it('accepts an openai-compatible draft bound to the row endpoint and model',()=>{
  const openai={...preview,endpoint:openaiConfig.endpoint,protocol:'openai-compatible/1',model_id:openaiConfig.model_id};
  expect(readProbeSetupPreview(openai,id,input,openaiConfig).status).toBe('draft_not_applied');
 });
 it('rejects a preview whose endpoint, protocol or model does not match the row',()=>{
  const openai={...preview,endpoint:openaiConfig.endpoint,protocol:'openai-compatible/1',model_id:openaiConfig.model_id};
  for(const patch of [{endpoint:'https://api.example.com/v2'},{protocol:'deepseek-chat/1'},{model_id:'other-model'}])expect(()=>readProbeSetupPreview({...openai,...patch},id,input,openaiConfig)).toThrow();
 });
 it.each([{dispatches:true},{grants_egress:true},{writes_model_policy:true},{registry_revision:3},{endpoint:'https://unapproved.invalid'},{proposed:{...input,attempt_limit:20}}])('rejects broadened or stale preview %o',patch=>{expect(()=>readProbeSetupPreview({...preview,...patch},id,input,deepseekConfig)).toThrow();});
});
