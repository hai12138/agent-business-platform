import {platformId} from './access';
import {DataError} from './contracts';

export type ApprovalPurpose='connection_test'|'business_analysis'|'agent';
export type ApprovalStatus='none'|'active'|'expired'|'revoked'|'stale'|'reapproval_required';
export interface ApprovalPriceReference{resource_id:string;version:string}
export interface ModelApproval{
  registry_id:string;registry_revision:number;revision:number;status:ApprovalStatus;
  protocol:string|null;endpoint:string|null;allowed_addresses:string[];resolved_addresses:string[];
  currency:string|null;input_minor_units_per_million:number|null;output_minor_units_per_million:number|null;
  price_reference:ApprovalPriceReference|null;valid_until:string|null;purposes:ApprovalPurpose[];
  destination_id:string|null;approved_by:string|null;approved_at:string|null;reason:string|null;revoked:boolean;
  blocked_reason?:string|null;blocked_detail?:string|null;
}
export interface ApprovalInput{
  expected_revision:number|null;allowed_addresses:string[];currency:string;
  input_minor_units_per_million:number;output_minor_units_per_million:number|null;
  price_reference:ApprovalPriceReference;valid_until:string;purposes:ApprovalPurpose[];reason:string;
}

interface Transport{request(path:string,method?:string,body?:unknown):Promise<unknown>}
const invalid=():never=>{throw new DataError('validation','使用批准响应无效；未采用返回数据');};
const object=(v:unknown):Record<string,unknown>=>{if(!v||typeof v!=='object'||Array.isArray(v))throw invalid();return v as Record<string,unknown>;};
const statuses=new Set<string>(['none','active','expired','revoked','stale','reapproval_required']);
const purposes=new Set<string>(['connection_test','business_analysis','agent']);
const strings=(v:unknown):string[]=>{if(!Array.isArray(v)||v.some(item=>typeof item!=='string'))throw invalid();return v as string[];};
const nullableString=(v:unknown)=>v===null?null:typeof v==='string'?v:invalid();
const nullableInt=(v:unknown)=>v===null?null:Number.isSafeInteger(v)?Number(v):invalid();

const blockedReason=(v:unknown)=>v===undefined||v===null?null:typeof v==='string'&&/^[a-z_]{1,64}$/.test(v)?v:invalid();
const blockedDetail=(v:unknown)=>v===undefined||v===null?null:typeof v==='string'&&v.length<=120?v:invalid();

export function readModelApproval(value:unknown):ModelApproval{
  const row=object(value);
  if(typeof row.registry_id!=='string'||!Number.isSafeInteger(row.registry_revision)||!Number.isSafeInteger(row.revision)||typeof row.status!=='string'||!statuses.has(row.status)||typeof row.revoked!=='boolean')throw invalid();
  const price=row.price_reference===null?null:object(row.price_reference);
  if(price!==null&&(typeof price.resource_id!=='string'||typeof price.version!=='string'))throw invalid();
  if(!Array.isArray(row.purposes)||row.purposes.some(p=>typeof p!=='string'||!purposes.has(p)))throw invalid();
  return {
    registry_id:platformId(row.registry_id),registry_revision:Number(row.registry_revision),revision:Number(row.revision),
    status:row.status as ApprovalStatus,
    protocol:nullableString(row.protocol),endpoint:nullableString(row.endpoint),
    allowed_addresses:strings(row.allowed_addresses),resolved_addresses:strings(row.resolved_addresses),
    currency:nullableString(row.currency),input_minor_units_per_million:nullableInt(row.input_minor_units_per_million),
    output_minor_units_per_million:nullableInt(row.output_minor_units_per_million),
    price_reference:price===null?null:{resource_id:price.resource_id as string,version:price.version as string},
    valid_until:nullableString(row.valid_until),purposes:row.purposes as ApprovalPurpose[],
    destination_id:row.destination_id===null?null:platformId(row.destination_id as string),
    approved_by:nullableString(row.approved_by),approved_at:nullableString(row.approved_at),
    reason:nullableString(row.reason),revoked:row.revoked,
    blocked_reason:blockedReason(row.blocked_reason),blocked_detail:blockedDetail(row.blocked_detail),
  };
}

export function readResolvedAddresses(value:unknown):string[]{
  const row=object(value);
  if(Object.keys(row).join()!=='resolved_addresses')throw invalid();
  return strings(row.resolved_addresses);
}

export class ModelApprovalsClient{
  constructor(private transport:Transport){}
  async get(registryId:string):Promise<ModelApproval>{
    return readModelApproval(await this.transport.request('/model-registry/'+registryId+'/approval'));
  }
  async resolve(registryId:string):Promise<string[]>{
    return readResolvedAddresses(await this.transport.request('/model-registry/'+registryId+'/approval/resolve','POST',{}));
  }
  async save(registryId:string,input:ApprovalInput):Promise<ModelApproval>{
    return readModelApproval(await this.transport.request('/model-registry/'+registryId+'/approval','PUT',input));
  }
  async revoke(registryId:string,expectedRevision:number,reason:string):Promise<ModelApproval>{
    return readModelApproval(await this.transport.request('/model-registry/'+registryId+'/approval/revoke','POST',{expected_revision:expectedRevision,reason}));
  }
}

export const approvalStatusLabels:Record<ApprovalStatus,string>={
  none:'未批准',active:'已批准',expired:'已过期',revoked:'已撤销',stale:'模型已修改，需重新批准',
  reapproval_required:'批准人已停用或失去权限，需重新批准'};
export const approvalPurposeLabels:Record<ApprovalPurpose,string>={
  connection_test:'连接测试',business_analysis:'业务分析',agent:'智能体'};
