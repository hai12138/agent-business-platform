import {accessToken,type AccessService,type MemoryAccessToken} from '../data/access';
import {BusinessPolicyRepository,visiblePages,type PolicyCommand} from '../data/business-policy-api';
import {decodePolicyDefinition,type PolicyDetail,type PolicyImpact,type PolicyItem,type PolicyVersion} from '../data/business-policy-contract';
import {DataError,HttpResponseError,type RecordModel} from '../data/contracts';
import type {BusinessModelingRepository} from '../data/business-api';
import { randomId } from '../data/webcrypto';

export interface PolicyRights {actor:string;create:boolean;revise:boolean;enable:boolean;disable:boolean;propose:boolean;confirm:boolean;bind:boolean}
export interface PolicyState {busy:boolean;message:string;conflict:boolean;rights?:PolicyRights;items:PolicyItem[];detail?:PolicyDetail;history:PolicyVersion[];impact?:{head:PolicyDetail['head'];items:PolicyImpact[]};roles:RecordModel[];candidates:RecordModel[];pending?:PolicyCommand|'model';modelProposal?:RecordModel;business?:RecordModel}
const initial=():PolicyState=>({busy:false,message:'',conflict:false,items:[],history:[],roles:[],candidates:[]});
const knownFailure=(error:unknown)=>error instanceof HttpResponseError&&[400,401,403,404,409,422].includes(error.status);
const revokedState=(error:unknown):Partial<PolicyState>=>
 (error instanceof DataError&&error.code==='permission')||(error instanceof HttpResponseError&&[401,403].includes(error.status))
 ?{rights:undefined,items:[],detail:undefined,history:[],impact:undefined,roles:[],candidates:[],business:undefined}:{};
// A same-business read reload may remount its panel. Retain only an unresolved command,
// never server lists, credentials or form drafts; a different identity/business drops it.
let unresolved:{token:MemoryAccessToken;owner:string;pending:PolicyCommand|'model';proposal?:RecordModel}|undefined;
/** One business/identity owner, one synchronous write lock, no persisted credentials or drafts. */
export class BusinessPolicyController {
 private state=initial();private listeners=new Set<()=>void>();private generation=0;private closed=false;
 private readonly identity:number;private readonly owner:string;
 constructor(readonly repository:BusinessPolicyRepository,readonly model:BusinessModelingRepository,private access:AccessService,private token:MemoryAccessToken=accessToken){this.identity=token.sessionSnapshot();this.owner=repository.business+':'+this.identity;if(unresolved?.token===token&&unresolved.owner===this.owner)this.state={...this.state,pending:unresolved.pending,modelProposal:unresolved.proposal};else unresolved=undefined;}
 snapshot=()=>this.state;
 subscribe=(listener:()=>void)=>{this.listeners.add(listener);return()=>{this.listeners.delete(listener);};};
 private owns(){return !this.closed&&this.identity===this.token.sessionSnapshot();}
 private publish(update:Partial<PolicyState>){if(this.owns()){this.state={...this.state,...update};if(Object.hasOwn(update,'pending')){if(this.state.pending)unresolved={token:this.token,owner:this.owner,pending:this.state.pending,proposal:this.state.modelProposal};else if(unresolved?.token===this.token&&unresolved.owner===this.owner)unresolved=undefined;}this.listeners.forEach(f=>f());}}
 activate(){
  this.closed=false;
  if(this.owns()&&unresolved?.token===this.token&&unresolved.owner===this.owner)
   this.publish({pending:unresolved.pending,modelProposal:unresolved.proposal});
 }
 dispose(){this.closed=true;this.generation++;this.listeners.clear();this.state=initial();}
 private async permissions():Promise<PolicyRights>{
  const business=this.repository.business;
  const decision=async(resource_type:string,action:string)=>this.access.decide({resource_type,action,resource_id:business});
  const [read,parent,...others]=await Promise.all([decision('business_policy_management','read'),decision('business_definition','read'),...['create','update','enable','disable'].map(a=>decision('business_policy_management',a)),...['update','propose','confirm','bind'].map(a=>decision('business_definition',a))]);
  const all=[read,parent,...others];
  if(all.some(r=>r.subject_type!=='human'||r.subject_id!==read.subject_id)||read.decision!=='allow'||parent.decision!=='allow')throw new DataError('permission','当前身份无权管理本业务策略');
  const ok=(n:number)=>others[n].decision==='allow',write=ok(4);
  return {actor:read.subject_id,create:write&&ok(0),revise:write&&ok(1),enable:write&&ok(2),disable:write&&ok(3),propose:ok(5),confirm:ok(6),bind:ok(7)};
 }
 async read(job:()=>Promise<Partial<PolicyState>>){
  if(!this.owns()||this.state.busy||!this.token.checkAvailability())return;
  const generation=++this.generation;this.publish({busy:true,message:''});
  try {const update=await job();if(generation===this.generation)this.publish(update);}
  catch(error){if(generation===this.generation)this.publish({...revokedState(error),message:error instanceof Error?error.message:'读取失败，请稍后重读'});}
  finally{if(generation===this.generation)this.publish({busy:false});}
 }
 open(query=''){return this.read(async()=>{const rights=await this.permissions();const items=await visiblePages(offset=>this.repository.list(query.trim(),offset));return {rights,items};});}
 select(id:string,version?:number){return this.read(async()=>({detail:await this.repository.detail(id,version),history:await visiblePages(offset=>this.repository.versions(id,offset)),impact:undefined}));}
 refreshBusiness(){return this.read(async()=>({business:await this.model.get(this.repository.business),conflict:false}));}
 refreshCreation(){return this.read(async()=>({rights:await this.permissions(),roles:(await this.model.resources(this.repository.business,'business_role')).filter(r=>r.source==='api'&&r.fields.evidence_origin==='authoritative'&&(r.status==='enabled'||r.status==='Published')),conflict:false,message:'已重新读取；输入保留，请核对后明确提交。'}));}
 refreshHead(){const id=this.state.detail?.head.id;if(!id)return Promise.resolve();return this.read(async()=>({detail:await this.repository.detail(id),conflict:false,message:'已读取当前版本。输入仍保留，请检查后再次明确提交。'}));}
 loadRoles(){return this.read(async()=>({roles:(await this.model.resources(this.repository.business,'business_role')).filter(r=>r.source==='api'&&r.fields.evidence_origin==='authoritative'&&(r.status==='enabled'||r.status==='Published'))}));}
 loadCandidates(){return this.read(async()=>({candidates:(await this.model.resources(this.repository.business,'business_permission_policy')).filter(r=>r.source==='api'&&r.fields.evidence_origin==='authoritative'&&r.status==='enabled')}));}
 loadImpact(){const id=this.state.detail?.head.id;if(!id)return Promise.resolve();return this.read(async()=>{let head:PolicyDetail['head']|undefined;const items=await visiblePages(async offset=>{const p=await this.repository.impact(id,offset);if(head&&head.etag!==p.head.etag)throw new DataError('conflict','影响读取期间状态已变化，请重新读取');head=p.head;return p;});return {impact:{head:head!,items}};});}
 async mutate(input:Omit<PolicyCommand,'key'|'actor'>){
  if(!this.owns()||this.state.busy||this.state.pending||this.state.conflict||!this.token.checkAvailability())return;
  this.publish({busy:true,message:''});let command:PolicyCommand|undefined;let committed=false;
  try {
   const rights=await this.permissions();if(!this.owns())return;this.publish({rights});
   if(!rights[input.operation])throw new DataError('permission','当前身份缺少此操作权限');
   command={...input,key:randomId(),actor:rights.actor};this.publish({pending:command});
   const receipt=await this.repository.command(command);if(!this.owns())return;
   committed=true;
   const detail=await this.repository.detail(receipt.policy_id),items=await visiblePages(offset=>this.repository.list('',offset));
   this.publish({pending:undefined,message:'操作已提交成功。',detail,items,history:[],impact:undefined});
  }catch(error){
   if(!this.owns())return;
   this.publish(revokedState(error));
   if(committed)this.publish({message:'操作已提交，当前状态读取失败。请读取原请求回执，不要重复提交。'});
   else if(command&&this.state.pending&&!knownFailure(error))this.publish({message:'结果待核查，原请求编号已保留。请只读取回执，不要重复提交。'});
   else this.publish({pending:undefined,conflict:error instanceof HttpResponseError&&error.status===409,message:error instanceof Error?error.message:'操作失败'});
  }finally{this.publish({busy:false});}
 }
 readReceipt(){const pending=this.state.pending;if(!pending||pending==='model')return Promise.resolve();return this.read(async()=>{
  const receipt=await this.repository.receipt(pending.key);this.repository.verifyReceipt(receipt,pending);
  const exact=await this.repository.detail(receipt.policy_id,receipt.definition_version);
  if(pending.definition&&JSON.stringify(exact.selected.definition)!==JSON.stringify(decodePolicyDefinition(pending.definition)))throw new DataError('validation','回执定义不匹配，请保留原请求等待核查');
  return {pending:undefined,detail:exact,conflict:false,message:'已核对原请求回执；不会重复提交。'};
 });}
 /** Modeling has its existing proposal protocol, never a fabricated management receipt. */
 async modeling(right:'propose'|'confirm'|'bind',job:()=>Promise<RecordModel>,proposal?:RecordModel):Promise<RecordModel|undefined>{
  if(!this.owns()||this.state.busy||this.state.pending||!this.token.checkAvailability())return;
  this.publish({busy:true,message:''});let sent=false;
  try {const rights=await this.permissions();if(!this.owns())return;if(!rights[right])throw new DataError('permission','当前身份缺少建模操作权限');this.publish({rights,pending:'model',modelProposal:proposal});sent=true;const result=await job();if(!this.owns())return;this.publish({pending:undefined,modelProposal:undefined,message:'业务操作已完成。'});return result;}
  catch(error){if(this.owns())this.publish({...revokedState(error),pending:sent&&!knownFailure(error)?'model':undefined,conflict:error instanceof HttpResponseError&&error.status===409,message:sent&&!knownFailure(error)?'业务操作结果待核查。仅可读取当前业务和已存提案，禁止再次提交。':error instanceof Error?error.message:'业务操作失败'});}
  finally{this.publish({busy:false});}
 }
 readModel(){return this.read(async()=>{const records=await this.model.proposals(this.repository.business),current=await this.model.get(this.repository.business),known=this.state.modelProposal;const result=known&&records.find(p=>p.id===known.id);const resolved=result&&['Confirmed','Rejected'].includes(result.status);return {pending:resolved?undefined:this.state.pending,modelProposal:resolved?undefined:known,message:'已读取业务修订 '+current.revision+'；'+(resolved?'原提案已结束，可重新读取页面。':'未知操作仍保留写锁，请由获授权人员核查。')};});}
}
