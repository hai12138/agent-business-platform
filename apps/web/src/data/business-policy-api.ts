import {platformId} from './access';
import {closed,decodePolicyDefinition,decodePolicyDetail,decodePolicyHead,decodePolicyImpact,decodePolicyItem,decodePolicyPage,decodePolicyReceipt,decodePolicyVersion,invalidPolicy,positive,type PolicyDefinition,type PolicyHead,type PolicyOperation,type PolicyPage} from './business-policy-contract';

interface Transport {request(path:string,method?:string,body?:unknown):Promise<unknown>}
export interface PolicyCommand {operation:PolicyOperation;key:string;actor:string;head?:PolicyHead;definition?:PolicyDefinition}
export class BusinessPolicyRepository {
 constructor(private transport:Transport,readonly business:string){platformId(business);}
 private path(suffix=''){return '/businesses/'+this.business+'/permission-policies'+suffix;}
 async list(query='',offset=0){if(query!==query.trim()||query.length>160)invalidPolicy();positive(offset,true);const r=closed(await this.transport.request(this.path('?limit=20&offset='+offset+'&query='+encodeURIComponent(query))),['items','limit','offset','next_offset']);return decodePolicyPage(r,offset,v=>decodePolicyItem(v,this.business));}
 async detail(id:string,version?:number){if(version!==undefined)positive(version);return decodePolicyDetail(await this.transport.request(this.path('/'+platformId(id)+(version===undefined?'':'/versions/'+version))),this.business,id,version);}
 async versions(id:string,offset=0){positive(offset,true);const r=closed(await this.transport.request(this.path('/'+platformId(id)+'/versions?limit=20&offset='+offset)),['items','limit','offset','next_offset']);const page=decodePolicyPage(r,offset,v=>decodePolicyVersion(v,this.business,id));if(page.items.some((v,i)=>i>0&&v.version>=page.items[i-1].version))invalidPolicy();return page;}
 async impact(id:string,offset=0){positive(offset,true);const r=closed(await this.transport.request(this.path('/'+platformId(id)+'/impact?limit=20&offset='+offset)),['head','items','limit','offset','next_offset']);return {...decodePolicyPage(r,offset,decodePolicyImpact),head:decodePolicyHead(r.head,this.business,id)};}
 async receipt(key:string){return decodePolicyReceipt(await this.transport.request(this.path('/commands/'+platformId(key))),this.business,key);}
 async command(command:PolicyCommand){
  const {operation,key,head,definition}=command;platformId(key);platformId(command.actor);
  if(operation==='create'?head!==undefined:!head||head.business_id!==this.business)invalidPolicy();
  const expected_etag=head?positive(head.etag):0;
  const body={expected_etag,idempotency_key:key,...(operation==='create'||operation==='revise'?{definition:decodePolicyDefinition(definition)}:{confirmed:true})};
  const suffix=operation==='create'?'':'/'+platformId(head!.id)+'/'+(operation==='revise'?'revisions':operation);
  const receipt=decodePolicyReceipt(await this.transport.request(this.path(suffix),'POST',body),this.business,key);
  this.verifyReceipt(receipt,command);return receipt;
 }
 verifyReceipt(receipt:Awaited<ReturnType<BusinessPolicyRepository['receipt']>>,command:PolicyCommand){
  const {operation,head,actor}=command;
  if(receipt.operation!==operation||receipt.actor_id!==actor||receipt.business_id!==this.business||receipt.idempotency_key!==command.key||head&&receipt.policy_id!==head.id||receipt.head_etag!==(head?head.etag+1:1)||receipt.definition_version!==(head?head.current_version+(operation==='revise'?1:0):1)||receipt.enabled!==(operation==='enable'||operation==='revise'&&head!.enabled))invalidPolicy();
 }
}
/** Follow only authorized offsets. Never invent hidden offsets or totals. */
export async function visiblePages<T>(read:(offset:number)=>Promise<PolicyPage<T>>):Promise<T[]>{
 const rows:T[]=[];let offset=0;
 for(;;){const page=await read(offset);rows.push(...page.items);if(page.next_offset===null)return rows;if(page.next_offset<=offset)invalidPolicy();offset=page.next_offset;}
}
