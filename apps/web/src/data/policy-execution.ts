import { platformId } from './access';
import { DataError } from './contracts';
import { policyLimitIssues, type PolicyLimits } from './model-governance';
import type { AgentResourceReference } from './agent-assembly';

export interface ModelExecutionRoute {
  task: string; model: AgentResourceReference; model_name: string|null; limits: PolicyLimits|null;
  state: 'configured'|'runtime_bound'|'unavailable'; reason: string|null;
}
export interface ModelCall {
  id: string; policy_revision: number; model: AgentResourceReference; created_at: string;
  state: 'pending'|'passed'|'unknown'|'blocked'; evidence_kind: 'real_provider'|'synthetic_transport'|null;
  currency: string; reserved_minor_units: number; cost_minor_units: number|null;
  input_tokens: number|null; output_tokens: number|null; trace_id: string;
}
export interface ModelExecution {
  policy: AgentResourceReference; routes: ModelExecutionRoute[]; calls: ModelCall[]; call_limit: 25;
  usage: {active:number;minute_requests:number;minute_tokens:number;daily_tokens:number;daily_minor_units:number;monthly_minor_units:number;currencies:string[]};
  accounting_timezone:'UTC';token_reservation:'full_model_context_plus_output';
}
const invalid=()=>new DataError('validation','模型执行记录格式无效');
function object(value:unknown):Record<string,unknown>{if(!value||typeof value!=='object'||Array.isArray(value))throw invalid();return value as Record<string,unknown>;}
function text(value:unknown):string{if(typeof value!=='string')throw invalid();return value;}
function count(value:unknown):number{if(typeof value!=='number'||!Number.isSafeInteger(value)||value<0)throw invalid();return value;}
function reference(value:unknown):AgentResourceReference{const row=object(value);if(!/^[1-9][0-9]*$/.test(text(row.version)))throw invalid();return {resource_id:platformId(row.resource_id),version:row.version as string};}
export function modelExecution(value:unknown,expected:AgentResourceReference):ModelExecution{
  const row=object(value),policy=reference(row.policy),usage=object(row.usage);
  if(policy.resource_id!==expected.resource_id||policy.version!==expected.version||row.call_limit!==25||row.accounting_timezone!=='UTC'||row.token_reservation!=='full_model_context_plus_output'||!Array.isArray(row.routes)||!Array.isArray(row.calls)||row.calls.length>25)throw invalid();
  for(const key of ['active','minute_requests','minute_tokens','daily_tokens','daily_minor_units','monthly_minor_units'])count(usage[key]);
  if(!Array.isArray(usage.currencies)||usage.currencies.some(x=>typeof x!=='string'||!/^[A-Z]{3}$/.test(x)))throw invalid();
  for(const value of row.routes){const route=object(value);text(route.task);reference(route.model);if(route.model_name!==null)text(route.model_name);if(route.reason!==null)text(route.reason);if(!['configured','runtime_bound','unavailable'].includes(text(route.state))||route.limits!==null&&policyLimitIssues(object(route.limits)).length)throw invalid();}
  for(const value of row.calls){const call=object(value);platformId(call.id);platformId(call.trace_id);reference(call.model);if(count(call.policy_revision)<1||!Number.isFinite(Date.parse(text(call.created_at)))||!['pending','passed','unknown','blocked'].includes(text(call.state))||!['real_provider','synthetic_transport',null].includes(call.evidence_kind as string|null)||!/^[A-Z]{3}$/.test(text(call.currency)))throw invalid();count(call.reserved_minor_units);for(const key of ['cost_minor_units','input_tokens','output_tokens'])if(call[key]!==null)count(call[key]);if(call.state==='passed'&&['cost_minor_units','input_tokens','output_tokens','evidence_kind'].some(key=>call[key]===null))throw invalid();}
  return row as unknown as ModelExecution;
}
export async function readModelExecution(transport:{request(path:string):Promise<unknown>},reference:AgentResourceReference):Promise<ModelExecution>{
  if(!/^[1-9][0-9]*$/.test(reference.version))throw invalid();
  return modelExecution(await transport.request('/model-policies/'+platformId(reference.resource_id)+'/revisions/'+reference.version+'/execution'),reference);
}
