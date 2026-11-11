import {accessToken,type AccessService,type MemoryAccessToken} from '../data/access';
import {BusinessModelingRepository,decodeBlueprint,proposalDefinition,realBlueprint} from '../data/business-api';
import {capabilityInterview,canonicalCapabilityValue,usableCapabilityRoles,type CapabilityDraftInput} from '../data/business-capability-authoring';
import type {CapabilityDeclaration,CapabilityDeclarationV4,DataField,Interview} from '../data/business-modeling-contract';
import {DataError,HttpResponseError,type RecordModel} from '../data/contracts';

export type AuthoringScope='capabilities'|'egress';
type Pending={kind:'propose';base:RecordModel;interview:Interview}|{kind:'confirm'|'reject';base:RecordModel;proposal:RecordModel};
export interface CapabilityAuthoringState {busy:boolean;message:string;business:RecordModel;roles:RecordModel[];proposals:RecordModel[];proposal?:RecordModel;pending?:Pending;conflict:boolean;saved?:RecordModel;rights?:{actor:string;propose:boolean;confirm:boolean}}
const unresolved=new WeakMap<MemoryAccessToken,{identity:number;requests:Map<string,Pending>}>();
const knownFailure=(error:unknown)=>error instanceof HttpResponseError&&[400,401,403,404,409,422].includes(error.status);
const revoked=(error:unknown):Partial<CapabilityAuthoringState>=>error instanceof DataError&&error.code==='permission'?{rights:undefined,roles:[],proposals:[],proposal:undefined}:{};
const equal=(a:unknown,b:unknown)=>canonicalCapabilityValue(a)===canonicalCapabilityValue(b);
export class CapabilityAuthoringController {
 private state:CapabilityAuthoringState;private listeners=new Set<()=>void>();private closed=false;private identity:number;private owner:string;private retained:Map<string,Pending>;
 constructor(record:RecordModel,readonly model:BusinessModelingRepository,private access:AccessService,private token:MemoryAccessToken=accessToken,private scope:AuthoringScope='capabilities'){this.identity=token.sessionSnapshot();this.owner=scope==='egress'?record.id+':egress':record.id;const previous=unresolved.get(token);this.retained=previous?.identity===this.identity?previous.requests:new Map();unresolved.set(token,{identity:this.identity,requests:this.retained});this.state={business:record,busy:false,message:'',roles:[],proposals:[],conflict:false,pending:this.retained.get(this.owner)};}
 snapshot=()=>this.state;
 subscribe=(listener:()=>void)=>{this.listeners.add(listener);return()=>{this.listeners.delete(listener);};};
 private owns(){return !this.closed&&this.identity===this.token.sessionSnapshot();}
 private publish(update:Partial<CapabilityAuthoringState>){if(!this.owns())return;const previous=this.state.pending;this.state={...this.state,...update};if(Object.hasOwn(update,'pending')){if(this.state.pending)this.retained.set(this.owner,this.state.pending);else if(this.retained.get(this.owner)===previous)this.retained.delete(this.owner);}this.listeners.forEach(f=>f());}
 private retain(pending:Pending){const previous=this.retained.get(this.owner);if(previous){this.publish({pending:previous,message:'原请求结果待核查；保留写锁，只可读取。'});return false;}this.publish({pending});return true;}
 activate(){this.closed=false;}
 dispose(){this.closed=true;this.listeners.clear();}
 private async permissions(){
  const decisions=await Promise.all(['read','propose','confirm'].map(action=>this.access.decide({resource_type:'business_definition',resource_id:this.state.business.id,action})));
  if(decisions.some(d=>d.subject_type!=='human'||d.subject_id!==decisions[0].subject_id)||decisions[0].decision!=='allow')throw new DataError('permission','当前人员无权读取此业务');
  return {actor:decisions[0].subject_id,propose:decisions[1].decision==='allow',confirm:decisions[2].decision==='allow'};
 }
 private async run(job:()=>Promise<void>){if(!this.owns()||this.state.busy||!this.token.checkAvailability())return;this.publish({busy:true,message:'',...(this.retained.has(this.owner)?{pending:this.retained.get(this.owner)}:{})});try{await job();}catch(error){if(this.owns())this.publish({...revoked(error),message:error instanceof Error?error.message:'读取失败，请重新核查'});}finally{this.publish({busy:false});}}
 read(){return this.run(async()=>{
  const rights=await this.permissions();if(!this.owns())return;
  const [business,roles,proposals]=await Promise.all([this.model.get(this.state.business.id),this.model.resources(this.state.business.id,'business_role'),this.model.proposals(this.state.business.id)]);
  if(!this.owns())return;
  this.publish({rights,business,roles:usableCapabilityRoles(roles),proposals:proposals.filter(p=>{const operations=proposalDefinition(p).interview.operations;return operations.length===1&&operations[0].kind===this.operationKind();}),conflict:false});
  const pending=this.state.pending;if(!pending)return;
  if(pending.kind==='propose'){
   const matches=proposals.filter(p=>p.revision===pending.base.revision&&equal(proposalDefinition(p).interview,pending.interview));
   if(matches.length===1){this.verifyProposal(matches[0],pending.base,pending.interview);this.publish({pending:undefined,proposal:matches[0],message:'已读取原提案；尚未确认，不会重复生成。'});return;}
  }else{
   const original=proposals.find(p=>p.id===pending.proposal.id);
   if(original?.status===(pending.kind==='confirm'?'Confirmed':'Rejected')){this.verifyProposal(original,pending.base,proposalDefinition(pending.proposal).interview);this.publish({pending:undefined,proposal:undefined,saved:pending.kind==='confirm'?business:undefined,message:pending.kind==='confirm'?'原提案已确认，当前业务修订 '+business.revision+'。':'原提案已拒绝。'});return;}
  }
  this.publish({message:'尚不能证明原请求结果，继续保留写锁；仅可读取，不能重新提交。'});
 });}
 select(proposal:RecordModel){if(!this.owns()||this.state.busy||this.state.pending||!this.state.proposals.some(p=>p.id===proposal.id))return;try{this.verifyProposal(proposal,this.state.business,proposalDefinition(proposal).interview);this.publish({proposal,message:''});}catch(error){this.publish({message:error instanceof Error?error.message:'提案无法完整核查'});}}
 private operationKind(){return this.scope==='egress'?'set_data_schema':'set_capabilities';}
 private verifyProposal(proposal:RecordModel,base:RecordModel,interview:Interview){
  const definition=proposalDefinition(proposal),before=realBlueprint(base),operation=interview.operations[0];
  const expected=operation.kind==='set_capabilities'?{...before,capabilities:operation.value}:operation.kind==='set_data_schema'?{...before,fields:operation.fields,ui_fields:operation.ui_fields}:undefined;
  if(interview.operations.length!==1||operation.kind!==this.operationKind()||definition.business_id!==base.id||definition.base_revision!==base.revision||!equal(definition.interview,interview)||!equal(definition.proposed,expected))throw new DataError('validation','提案回执不匹配，必须读取原提案核查');
 }
 propose(input:CapabilityDraftInput){return this.run(async()=>{
  if(this.state.pending||this.state.conflict||this.state.proposal?.status==='Needs Confirmation')return;
  let sent=false;
  try{
   const rights=await this.permissions();if(!this.owns())return;this.publish({rights});if(!rights.propose)throw new DataError('permission','当前人员缺少生成业务提案权限');
   const roles=usableCapabilityRoles(await this.model.resources(this.state.business.id,'business_role'));if(!this.owns())return;this.publish({roles});
   const base=this.state.business,interview=capabilityInterview(base,input,roles);if(!this.retain({kind:'propose',base,interview}))return;sent=true;
   const proposal=await this.model.propose(base,interview);if(!this.owns())return;this.verifyProposal(proposal,base,interview);
   this.publish({pending:undefined,proposal,saved:undefined,message:'能力草稿提案已保存，尚未写入业务；请审阅后独立确认。'});
  }catch(error){this.failed(error,sent);}
 });}
 proposeCapabilities(capabilities:(CapabilityDeclaration|CapabilityDeclarationV4)[],statement:string){return this.run(async()=>{
  if(this.state.pending||this.state.conflict||this.state.proposal?.status==='Needs Confirmation')return;
  let sent=false;
  try{
   const rights=await this.permissions();if(!this.owns())return;this.publish({rights});if(!rights.propose)throw new DataError('permission','当前人员缺少生成业务提案权限');
   const roles=usableCapabilityRoles(await this.model.resources(this.state.business.id,'business_role'));if(!this.owns())return;this.publish({roles});
   const base=this.state.business,before=realBlueprint(base);
   try{decodeBlueprint({...before,capabilities});}catch(error){this.publish({message:'能力定义未通过校验：'+(error instanceof Error?error.message:'请检查字段')});return;}
   const interview:Interview={statement:statement.trim()||'调整业务能力声明列表。',operations:[{kind:'set_capabilities',value:capabilities}]};
   if(!this.retain({kind:'propose',base,interview}))return;sent=true;
   const proposal=await this.model.propose(base,interview);if(!this.owns())return;this.verifyProposal(proposal,base,interview);
   this.publish({pending:undefined,proposal,saved:undefined,message:'能力草稿提案已保存，尚未写入业务；请审阅后独立确认。'});
  }catch(error){this.failed(error,sent);}
 });}
 proposeFieldEgress(fields:DataField[],statement:string){return this.run(async()=>{
  if(this.scope!=='egress'||this.state.pending||this.state.conflict||this.state.proposal?.status==='Needs Confirmation')return;
  let sent=false;
  try{
   const rights=await this.permissions();if(!this.owns())return;this.publish({rights});if(!rights.propose)throw new DataError('permission','当前人员缺少生成业务提案权限');
   const base=this.state.business,before=realBlueprint(base);
   try{decodeBlueprint({...before,fields});}catch(error){this.publish({message:'字段定义未通过校验：'+(error instanceof Error?error.message:'请检查字段')});return;}
   const interview:Interview={statement:statement.trim()||'为敏感字段指定外发规则。',operations:[{kind:'set_data_schema',fields,ui_fields:before.ui_fields}]};
   if(!this.retain({kind:'propose',base,interview}))return;sent=true;
   const proposal=await this.model.propose(base,interview);if(!this.owns())return;this.verifyProposal(proposal,base,interview);
   this.publish({pending:undefined,proposal,saved:undefined,message:'外发规则变更已保存，尚未写入业务；请核对后确认写入。'});
  }catch(error){this.failed(error,sent);}
 });}
 finish(confirm:boolean){return this.run(async()=>{
  const proposal=this.state.proposal;if(this.state.pending||!proposal||proposal.status!=='Needs Confirmation'||confirm&&proposal.revision!==this.state.business.revision)return;
  let sent=false;
  try{
   const rights=await this.permissions();if(!this.owns())return;this.publish({rights});if(!rights.confirm)throw new DataError('permission','当前人员缺少确认业务提案权限');
   const base=this.state.business;if(confirm)this.verifyProposal(proposal,base,proposalDefinition(proposal).interview);if(!this.retain({kind:confirm?'confirm':'reject',base,proposal}))return;sent=true;
   const result=confirm?await this.model.confirm(base,proposal):await this.model.reject(base,proposal);if(!this.owns())return;
   const proposed=proposalDefinition(proposal).proposed;if(confirm&&(result.id!==base.id||result.revision!==base.revision+1||!equal(this.scope==='egress'?realBlueprint(result).fields:realBlueprint(result).capabilities,this.scope==='egress'?proposed.fields:proposed.capabilities)))throw new DataError('validation','业务确认回执不匹配，请读取核查');
   this.publish({pending:undefined,proposal:undefined,...(confirm?{business:result,saved:result}:{}),message:confirm?(this.scope==='egress'?'外发规则已写入 · 业务修订 '+result.revision+'。':'能力声明已确认 · 业务修订 '+result.revision+'；可返回设计器冻结新版本。'):'提案已拒绝，原草稿未改变。'});
  }catch(error){this.failed(error,sent);}
 });}
 private failed(error:unknown,sent:boolean){if(!this.owns())return;const unknown=sent&&!knownFailure(error);this.publish({...revoked(error),pending:unknown?this.state.pending:undefined,conflict:error instanceof HttpResponseError&&error.status===409,message:unknown?'请求结果待核查，已保留原请求；只可读取业务和提案，不能再次提交。':error instanceof Error?error.message:'操作失败'});}
}
