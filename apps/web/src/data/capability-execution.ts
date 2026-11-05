import {platformId} from './access';
export type CapabilityExecution={id:string;revision:number;node_id:string;capability_id:string;capability_version:number;state:string;continuation:string;output:Record<string,unknown>;updated_at:string;can_reconcile:boolean};
export type ReconcileIntent={actor:string;instance:string;invocation:string;revision:number;request:string};
export type CapabilityOperation={id:string;request_id:string;invocation_id:string;expected_revision:number;kind:'reconcile';actor:{id:string;kind:string};state:string;result_state:string|null};
export function executionRows(value:unknown):CapabilityExecution[]{
 if(!Array.isArray(value))throw Error('能力执行记录无效');
 const seen=new Set<string>();return value.map(item=>{const r=item as CapabilityExecution;
  if(!r||typeof r!=='object')throw Error('能力执行记录无效');platformId(r.id);platformId(r.capability_id);
  if(seen.has(r.id)||!Number.isSafeInteger(r.revision)||r.revision<1||!Number.isSafeInteger(r.capability_version)||r.capability_version<1||typeof r.node_id!=='string'||!r.node_id||!['queued','dispatching','awaiting_event','verified','result_unknown','failed','rejected'].includes(r.state)||!['waiting','resuming','unknown','resumed'].includes(r.continuation)||typeof r.can_reconcile!=='boolean'||!r.output||typeof r.output!=='object'||Array.isArray(r.output)||!Number.isFinite(Date.parse(r.updated_at)))throw Error('能力执行记录无效');seen.add(r.id);return r;
 });
}
export function reconcileIntent(value:unknown,instance:string):ReconcileIntent{
 const v=value as ReconcileIntent;if(!v||typeof v!=='object'||v.instance!==instance||!Number.isSafeInteger(v.revision)||v.revision<1)throw Error('原核对请求无效');
 [v.actor,v.instance,v.invocation,v.request].forEach(platformId);return v;
}
export function operationReceipt(value:unknown,intent:ReconcileIntent):CapabilityOperation{
 const v=value as CapabilityOperation;if(!v||v.kind!=='reconcile'||v.request_id!==intent.request||v.invocation_id!==intent.invocation||v.expected_revision!==intent.revision||v.actor?.id!==intent.actor||v.actor.kind!=='human'||!['queued','running','completed','unknown','rejected'].includes(v.state))throw Error('回执与原核对请求不匹配');platformId(v.id);return v;
}
const states:Record<string,string>={queued:'等待执行',dispatching:'执行中',awaiting_event:'等待外部结果',verified:'已核实',result_unknown:'结果待核实',failed:'执行失败',rejected:'已拒绝',waiting:'等待流程继续',resuming:'流程继续中',unknown:'待核实',resumed:'流程已继续',running:'正在核对',completed:'核对已完成'};
export const executionLabel=(value:string)=>Object.prototype.hasOwnProperty.call(states,value)?states[value]:value;
