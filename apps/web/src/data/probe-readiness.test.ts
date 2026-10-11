import {describe,expect,it} from 'vitest';
import {readProbeReadiness,readProbeSetupPreview,readinessKeys} from './probe-readiness';
const id='aa000000-0000-4000-8000-000000000001';
const report={schema_version:'model-probe-readiness/1',registry_id:id,registry_revision:2,credential_status:'missing',credential_expires_at:null,ready:false,checks:readinessKeys.map(key=>({key,status:'blocked',code:key==='budget'?'budget_not_configured':'probe_runtime_not_loaded'}))};
describe('closed readiness receipt',()=>{
 it('distinguishes missing budget from exhausted capacity',()=>{expect(readProbeReadiness(report,id,2).checks.find(c=>c.key==='budget')?.code).toBe('budget_not_configured');});
 it.each([{registry_revision:3},{registry_id:'other'},{ready:true},{checks:report.checks.slice(1)},{checks:report.checks.map(c=>({...c,code:'raw supplier secret'}))},{secret:'unexpected'}])('rejects stale, incomplete, unsafe response %o',patch=>{expect(()=>readProbeReadiness({...report,...patch},id,2)).toThrow();});
 it('rejects duplicate checks',()=>{expect(()=>readProbeReadiness({...report,checks:report.checks.map(()=>report.checks[0])},id,2)).toThrow();});
});
const input={expected_revision:2,currency:'USD',per_call_minor_units:1,total_minor_units:2,attempt_limit:2,expires_at:'2027-01-01T00:00:00.000Z'};
const preview={schema_version:'model-probe-setup-preview/1',status:'draft_not_applied',registry_id:id,registry_revision:2,credential_generation:null,endpoint:'https://api.deepseek.com/chat/completions',protocol:'deepseek-chat/1',model_id:'deepseek-flash',proposed:{...input,expires_at:'2027-01-01T00:00:00Z'},required_operator_inputs:['qualified_model_and_current_tariff'],writes_model_policy:false,grants_egress:false,dispatches:false};
describe('probe-only preview',()=>{
 it('accepts exact derived draft with equivalent ISO timestamp',()=>{expect(readProbeSetupPreview(preview,id,input).status).toBe('draft_not_applied');});
 it.each([{dispatches:true},{grants_egress:true},{writes_model_policy:true},{registry_revision:3},{endpoint:'https://unapproved.invalid'},{proposed:{...input,attempt_limit:20}}])('rejects broadened or stale preview %o',patch=>{expect(()=>readProbeSetupPreview({...preview,...patch},id,input)).toThrow();});
});
