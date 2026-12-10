import {accessToken,platformId,type AccessService,type MemoryAccessToken} from '../data/access';
import {decodeBlueprint,proposalDefinition,realBlueprint,type BusinessModelingRepository} from '../data/business-api';
import {canonicalCapabilityValue} from '../data/business-capability-authoring';
import {changedRuntimeRoles,usableRuntimeRoles,proposalRoleInput,runtimeRoleInterview,sameRuntimeValue,verifyRuntimeRoleInterview,type RuntimeRoleInput} from '../data/runtime-role-authoring';
import type {Interview} from '../data/business-modeling-contract';
import {DataError,HttpResponseError,type RecordModel} from '../data/contracts';
import { randomId, subtleDigest } from '../data/webcrypto';

type StoragePort=Pick<Storage,'getItem'|'setItem'|'removeItem'>;
type ModelPort=Pick<BusinessModelingRepository,'get'|'resources'|'proposals'|'history'|'propose'|'confirm'|'reject'>;
interface Pending {actor:string;business:string;node:string;kind:'propose'|'confirm'|'reject';baseRevision:number;baseDigest:string;interviewDigest:string;proposalId:string|null;requestId:string}
export interface RuntimeRoleState {business:RecordModel;busy:boolean;ready:boolean;message:string;roles:RecordModel[];proposals:RecordModel[];proposal?:RecordModel;pending?:Pending;conflict:boolean;saved?:RecordModel;rights?:{actor:string;propose:boolean;confirm:boolean}}
const knownFailure=(error:unknown)=>error instanceof HttpResponseError&&[400,401,403,404,409,422].includes(error.status);
const key=(actor:string,business:string)=>'abp.runtime-role.pending.v1:'+actor+':'+business;
function browserStorage():StoragePort|undefined{try{return globalThis.localStorage;}catch{return undefined;}}
function requestId(interview:Interview):string|undefined{
 const matches=[...interview.statement.matchAll(/(?:^|\n)请求标识：([0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12})(?=\n|$)/g)];
 return matches.length===1&&interview.statement.endsWith('请求标识：'+matches[0][1])?matches[0][1]:undefined;
}
async function digest(value:unknown){return Array.from(new Uint8Array(await subtleDigest('SHA-256',new TextEncoder().encode(canonicalCapabilityValue(value)))),byte=>byte.toString(16).padStart(2,'0')).join('');}
/** Only request identity/digests are retained. Credentials and full Business definitions are never persisted here. */
export class RuntimeRoleAuthoringController {
 private state:RuntimeRoleState;private listeners=new Set<()=>void>();private closed=false;private generation:number;private actor='';private history:RecordModel[]=[];
 constructor(record:RecordModel,readonly nodeId:string,private model:ModelPort,private access:Pick<AccessService,'decide'>,private token:MemoryAccessToken=accessToken,private storage:StoragePort|undefined=browserStorage()){this.generation=token.sessionSnapshot();this.state={business:record,busy:false,ready:false,message:'',roles:[],proposals:[],conflict:false};}
 snapshot=()=>this.state;
 subscribe=(listener:()=>void)=>{this.listeners.add(listener);return()=>{this.listeners.delete(listener);};};
 activate(){this.closed=false;}
 dispose(){this.closed=true;this.listeners.clear();}
 private owns(){return !this.closed&&this.generation===this.token.sessionSnapshot();}
 private available(){return this.owns()&&this.token.checkAvailability();}
 private publish(update:Partial<RuntimeRoleState>){if(this.owns()){this.state={...this.state,...update};this.listeners.forEach(listener=>listener());}}
 private async permissions(){
  const decisions=await Promise.all(['read','propose','confirm'].map(action=>this.access.decide({resource_type:'business_definition',resource_id:this.state.business.id,action})));
  if(decisions.some(value=>value.subject_type!=='human'||value.subject_id!==decisions[0].subject_id)||decisions[0].decision!=='allow'||this.actor&&this.actor!==decisions[0].subject_id)throw new DataError('permission','当前操作者或业务读取权限已变化');
  this.actor=platformId(decisions[0].subject_id);return {actor:this.actor,propose:decisions[1].decision==='allow',confirm:decisions[2].decision==='allow'};
 }
 private pending():Pending|undefined{
  if(!this.storage||!this.actor)throw new DataError('validation','无法读取待核实记录，保持写入关闭');
  const value=this.storage.getItem(key(this.actor,this.state.business.id));if(value===null)return undefined;
  const row=JSON.parse(value) as Pending;
  if(!row||Object.keys(row).sort().join(',')!=='actor,baseDigest,baseRevision,business,interviewDigest,kind,node,proposalId,requestId'||row.actor!==this.actor||row.business!==this.state.business.id||typeof row.node!=='string'||!row.node||!['propose','confirm','reject'].includes(row.kind)||!Number.isSafeInteger(row.baseRevision)||row.baseRevision<1||! /^[0-9a-f]{64}$/.test(row.baseDigest)||! /^[0-9a-f]{64}$/.test(row.interviewDigest)||(row.kind==='propose'?row.proposalId!==null:typeof row.proposalId!=='string'))throw new DataError('validation','待核实记录无法完整验证，保持写入关闭');
  platformId(row.requestId);if(row.proposalId)platformId(row.proposalId);return row;
 }
 private retain(pending:Pending){
  const previous=this.pending();if(previous){this.publish({pending:previous,message:'原请求结果待核实，只可读取。'});return false;}
  const value=JSON.stringify(pending);this.storage!.setItem(key(this.actor,pending.business),value);if(this.storage!.getItem(key(this.actor,pending.business))!==value)throw new DataError('validation','无法保存待核实记录，未发送请求');this.publish({pending});return true;
 }
 private settle(expected:Pending):boolean{
  const current=this.pending();
  if(!sameRuntimeValue(current,expected)){this.publish({pending:current,message:current?'待核实记录已由后续请求更新；保留当前写锁，只可读取核实。':'原请求已由另一读取核实；迟到回执不改写当前状态。'});return false;}
  this.storage!.removeItem(key(this.actor,this.state.business.id));if(this.storage!.getItem(key(this.actor,this.state.business.id))!==null)throw new DataError('validation','无法清除已核实记录');this.publish({pending:undefined});return true;
 }
 private async run(job:()=>Promise<void>){if(!this.available()||this.state.busy)return;this.publish({busy:true,message:''});try{await job();}catch(error){this.failure(error,false);}finally{this.publish({busy:false});}}
 private failure(error:unknown,sent:boolean,expected?:Pending){
  if(!this.owns())return;const unknown=sent&&!knownFailure(error),denied=error instanceof DataError&&error.code==='permission';
  if(sent){try{
   if(!expected)throw new DataError('validation','缺少原请求身份');
   if(!unknown){if(!this.settle(expected))return;}
   else this.publish({pending:this.pending()});
  }catch{this.publish({ready:false,message:'待核实记录无法安全更新，保持写锁。'});return;}}
  this.publish({...(denied?{rights:undefined,roles:[],proposals:[],proposal:undefined,ready:false}:{}),conflict:error instanceof HttpResponseError&&error.status===409,message:unknown?'请求结果待核实。已保留请求标识；只可读取原提案，不能再次提交。':error instanceof Error?error.message:'当前操作不可用'});
 }
 private base(revision:number):RecordModel{
  const matches=this.history.filter(row=>row.source==='api'&&row.module==='revisions'&&row.fields.target===this.state.business.id&&row.revision===revision);
  if(matches.length!==1)throw new DataError('validation','原业务修订无法唯一核实');
  return {...this.state.business,revision,status:'Draft',fields:{...this.state.business.fields,s2_blueprint:String(matches[0].fields.s2_blueprint)}};
 }
 private verify(proposal:RecordModel,base:RecordModel,interview:Interview,node=this.nodeId){
  const definition=proposalDefinition(proposal);
  if(!requestId(definition.interview))throw new DataError('validation','提案缺少可核实的独立请求标识');
  if(definition.actor_id!==this.actor||definition.business_id!==base.id||definition.base_revision!==base.revision||!sameRuntimeValue(definition.interview,interview))throw new DataError('validation','原提案身份或基础修订不匹配');
  verifyRuntimeRoleInterview(base,node,interview,definition.proposed);
  const previous=realBlueprint(base),sections=definition.diff.map(part=>part.section);
  if(sections.length!==2||new Set(sections).size!==2||!sections.includes('runtime_definition')||!sections.includes('workflow')||definition.diff.some(part=>!sameRuntimeValue(JSON.parse(part.before),Reflect.get(previous,part.section))||!sameRuntimeValue(JSON.parse(part.after),Reflect.get(definition.proposed,part.section))))throw new DataError('validation','服务端完整差异与原定义或提案不匹配');
  const rows=this.history.filter(row=>row.revision<=base.revision),before=realBlueprint(base),workflow=definition.proposed.workflow;
  if(rows.length!==base.revision||new Set(rows.map(row=>row.revision)).size!==base.revision||rows.some(row=>!Number.isSafeInteger(row.revision)||row.revision<1))throw new DataError('validation','原修订历史不完整');
  const revisions=rows.map(row=>decodeBlueprint(JSON.parse(String(row.fields.s2_blueprint)))).filter(blueprint=>blueprint.workflow?.id===before.workflow?.id).map(blueprint=>blueprint.workflow!.revision);
  if(!workflow||revisions.some(value=>!Number.isSafeInteger(value)||value<1)||workflow.revision!==Math.max(...revisions)+1)throw new DataError('validation','流程工件修订与完整历史不匹配');
 }
 read(){return this.run(async()=>{
  this.publish({ready:false});
  const rights=await this.permissions();if(!this.available())return;
  const pending=this.pending();this.publish({rights,pending,ready:false});
  const [business,roles,proposals,history]=await Promise.all([this.model.get(this.state.business.id),this.model.resources(this.state.business.id,'business_role'),this.model.proposals(this.state.business.id),this.model.history(this.state.business.id)]);if(!this.available())return;
  this.history=history;this.publish({business,roles:usableRuntimeRoles(roles),proposals:proposals.filter(proposal=>{const value=proposalDefinition(proposal);return value.actor_id===this.actor&&value.interview.operations.some(operation=>operation.kind==='set_runtime_definition');}),conflict:false,ready:true});
  if(!pending)return;
  const base=this.base(pending.baseRevision);if(await digest(realBlueprint(base))!==pending.baseDigest)throw new DataError('validation','原修订摘要不匹配，保留写锁');
  const matches:RecordModel[]=[];
  for(const proposal of proposals){const definition=proposalDefinition(proposal);if(requestId(definition.interview)===pending.requestId&&definition.actor_id===pending.actor&&proposal.revision===pending.baseRevision&&(!pending.proposalId||proposal.id===pending.proposalId)&&await digest(definition.interview)===pending.interviewDigest)matches.push(proposal);}
  if(!this.available())return;
  if(matches.length!==1){this.publish({message:'尚未读取到唯一原提案。空记录或读取失败不能证明未执行，继续保留写锁。'});return;}
  const original=matches[0];this.verify(original,base,proposalDefinition(original).interview,pending.node);
  if(pending.kind==='propose'){
   if(!this.settle(pending))return;this.publish({proposal:pending.node===this.nodeId?original:undefined,message:'已核实原提案记录；未重复提交。'+(pending.node!==this.nodeId?'请打开原节点 '+pending.node+' 审阅。':'请审阅后独立确认。')});return;
  }
  if(original.status!==(pending.kind==='confirm'?'Confirmed':'Rejected')){this.publish({message:'原提案尚无匹配的终态，继续保留写锁。'});return;}
  if(pending.kind==='confirm'&&!sameRuntimeValue(realBlueprint(this.base(pending.baseRevision+1)),proposalDefinition(original).proposed))throw new DataError('validation','原确认修订尚未完整匹配，保留写锁');
  if(!this.settle(pending))return;this.publish({proposal:undefined,...(pending.kind==='confirm'?{saved:business}:{}),message:'已读取并核实原提案'+(pending.kind==='confirm'?'确认':'拒绝')+'结果；当前业务修订 '+business.revision+'。'});
 });}
 select(proposal:RecordModel){if(!this.available()||!this.state.ready||this.state.busy||this.state.pending||!this.state.proposals.some(row=>row.id===proposal.id))return;try{this.verify(proposal,this.base(proposal.revision),proposalDefinition(proposal).interview);this.publish({proposal,message:''});}catch(error){this.failure(error,false);}}
 propose(input:RuntimeRoleInput){return this.run(async()=>{
  if(!this.state.ready||this.state.pending||this.state.conflict||this.state.proposal?.status==='Needs Confirmation'||input.nodeId!==this.nodeId)return;let sent=false,intent:Pending|undefined;
  try{
   const rights=await this.permissions();if(!this.available())return;this.publish({rights});if(!rights.propose)throw new DataError('permission','当前人员缺少生成业务提案权限');
   const pending=this.pending();if(pending){this.publish({pending});return;}
   const [current,roles,history]=await Promise.all([this.model.get(this.state.business.id),this.model.resources(this.state.business.id,'business_role'),this.model.history(this.state.business.id)]);if(!this.available())return;
   if(current.revision!==this.state.business.revision||!sameRuntimeValue(realBlueprint(current),realBlueprint(this.state.business)))throw new HttpResponseError(409,'conflict','业务已变化；请读取后重新核对角色选择');
   this.history=history;this.publish({roles:usableRuntimeRoles(roles)});const base=this.state.business,prepared=runtimeRoleInterview(base,input,roles,history),identity=randomId(),interview={...prepared,statement:prepared.statement+'\n请求标识：'+identity};
   intent={actor:this.actor,business:base.id,node:this.nodeId,kind:'propose',baseRevision:base.revision,baseDigest:await digest(realBlueprint(base)),interviewDigest:await digest(interview),proposalId:null,requestId:identity};if(!this.available()||!this.retain(intent))return;
   sent=true;const proposal=await this.model.propose(base,interview);if(!this.available())return;this.verify(proposal,base,interview);if(!this.settle(intent))return;this.publish({proposal,saved:undefined,message:'运行角色提案已保存。请审阅完整差异，再独立确认。'});
  }catch(error){this.failure(error,sent,intent);}
 });}
 finish(confirm:boolean){return this.run(async()=>{
  const proposal=this.state.proposal;if(!this.state.ready||this.state.pending||!proposal||proposal.status!=='Needs Confirmation')return;let sent=false,intent:Pending|undefined;
  try{
   const rights=await this.permissions();if(!this.available())return;this.publish({rights});if(!rights.confirm)throw new DataError('permission','当前人员缺少确认业务提案权限');const pending=this.pending();if(pending){this.publish({pending});return;}
   const [current,roles,history]=await Promise.all([this.model.get(this.state.business.id),this.model.resources(this.state.business.id,'business_role'),this.model.history(this.state.business.id)]);if(!this.available())return;
   this.history=history;const base=this.base(proposal.revision),definition=proposalDefinition(proposal);this.verify(proposal,base,definition.interview);
   if(confirm){if(current.revision!==proposal.revision||!sameRuntimeValue(realBlueprint(current),realBlueprint(base)))throw new HttpResponseError(409,'conflict','业务已变化，不能确认旧提案');changedRuntimeRoles(base,proposalRoleInput(definition.proposed,this.nodeId),roles);}
   this.publish({roles:usableRuntimeRoles(roles)});intent={actor:this.actor,business:base.id,node:this.nodeId,kind:confirm?'confirm':'reject',baseRevision:base.revision,baseDigest:await digest(realBlueprint(base)),interviewDigest:await digest(definition.interview),proposalId:proposal.id,requestId:requestId(definition.interview)!};if(!this.available()||!this.retain(intent))return;
   sent=true;const result=confirm?await this.model.confirm(base,proposal):await this.model.reject(current,proposal);if(!this.available())return;
   if(confirm){if(result.id!==base.id||result.revision!==base.revision+1||!sameRuntimeValue(realBlueprint(result),definition.proposed))throw new DataError('validation','确认回执与完整提案不匹配');}
   else if(result.id!==proposal.id||result.status!=='Rejected'||proposalDefinition(result).status!=='rejected')throw new DataError('validation','拒绝回执不匹配');
   if(!this.settle(intent))return;this.publish({proposal:undefined,...(confirm?{business:result,saved:result}:{}),message:confirm?'运行角色变更已确认 · 业务修订 '+result.revision:'提案已拒绝，原草稿保持不变。'});
  }catch(error){this.failure(error,sent,intent);}
 });}
}
