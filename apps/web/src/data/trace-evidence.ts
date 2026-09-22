import type { RecordModel,Scalar } from './contracts';
export type TraceOutcome='passed'|'allowed'|'pending'|'failed'|'unknown';
export interface TraceStage {id:string;label:string;detail:string;outcome:TraceOutcome}
function object(value:unknown):Record<string,unknown>{try{const parsed:unknown=JSON.parse(String(value??'{}'));return parsed&&typeof parsed==='object'&&!Array.isArray(parsed)?parsed as Record<string,unknown>:{};}catch{return {};}}
function fields(value:unknown,keys:string[]):Record<string,Scalar>{
  const parsed=object(value);return Object.fromEntries(keys.filter(key=>typeof parsed[key]==='string'||typeof parsed[key]==='number'&&Number.isFinite(parsed[key])||typeof parsed[key]==='boolean').filter(key=>key!=='credentialRef'||String(parsed[key]).startsWith('credential://')).map(key=>[key,parsed[key] as Scalar]));
}
/** Read-only allowlisted projection. Overall success and a stage name do not prove stage success. */
export function projectTraceEvidence(trace:RecordModel){
  let stages:TraceStage[]=[];
  try{const parsed:unknown=JSON.parse(String(trace.fields.stage_evidence??'[]'));if(Array.isArray(parsed))stages=parsed.filter((row):row is TraceStage=>!!row&&typeof row==='object'&&typeof row.id==='string'&&typeof row.label==='string'&&typeof row.detail==='string'&&['passed','allowed','pending','failed','unknown'].includes(row.outcome)).map(row=>({id:row.id,label:row.label,detail:row.detail,outcome:row.outcome}));}catch{/* Missing evidence remains unknown. */}
  if(!stages.length)stages=String(trace.fields.steps??'').split('→').map(value=>value.trim()).filter(Boolean).map((label,index)=>({id:'legacy-'+index,label,detail:'独立阶段证据未记录',outcome:'unknown'}));
  return {traceId:String(trace.fields.trace_id??trace.id),synthetic:trace.fields.evidence_kind==='synthetic-preview',stages,
    call:fields(trace.fields.call_evidence,['requestId','amount','itemsCount','idempotencyKey','credentialRef']),
    recovery:fields(trace.fields.recovery_evidence,['eventId','requestId','result','duplicate','compensation']),
    metrics:fields(trace.fields.model_usage_evidence,['tokens','cost','latencyMs','modelRef','policyRevision'])};
}
