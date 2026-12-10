import {accessToken,platformId,type AccessService,type MemoryAccessToken} from './access';
import {DataError,HttpResponseError} from './contracts';
import type {RuntimeCommand} from './workflow-runtime-contract';
import type {RuntimeRepository,WorkflowDeploymentRead,WorkflowExecutableCheck} from './workflow-runtime';
import { randomId } from './webcrypto';

export interface WorkflowDeploymentTarget {businessId:string;versionId:string;revision:number;integrityHash:string}
export interface WorkflowDeploymentIntent {actorId:string;businessId:string;versionId:string;key:string;commandId?:string;deploymentId?:string;legacy?:true}
type IntentScope=Pick<WorkflowDeploymentIntent,'actorId'|'businessId'|'versionId'>;
const invalid=()=>new DataError('conflict','部署恢复标识无法核实；请先核对原命令，不能重新发起。');

/** Retain only correlation IDs, never credentials, Blueprint content or trusted terminal state. */
export class WorkflowDeploymentStore {
 constructor(private storage:Pick<Storage,'getItem'|'setItem'|'removeItem'>){}
 private name(scope:IntentScope){return 'abp.workflow-deploy.v1:'+platformId(scope.actorId)+':'+platformId(scope.businessId)+':'+platformId(scope.versionId);}
 read(scope:IntentScope):WorkflowDeploymentIntent|undefined{
  try{
   const raw=this.storage.getItem(this.name(scope));
   if(!raw){const legacy=this.storage.getItem('abp.test-deploy.'+scope.versionId);if(legacy)return {...scope,key:platformId(legacy),legacy:true};return undefined;}
   const row:unknown=JSON.parse(raw);if(!row||typeof row!=='object'||Array.isArray(row))throw invalid();
   const value=row as Record<string,unknown>;
   if(value.actorId!==scope.actorId||value.businessId!==scope.businessId||value.versionId!==scope.versionId||Object.keys(value).some(key=>!['actorId','businessId','versionId','key','commandId','deploymentId'].includes(key))||('commandId' in value)!==('deploymentId' in value))throw invalid();
   return {...scope,key:platformId(value.key),...('commandId' in value?{commandId:platformId(value.commandId),deploymentId:platformId(value.deploymentId)}:{})};
  }catch{throw invalid();}
 }
 retain(scope:IntentScope,key:string):WorkflowDeploymentIntent{
  if(this.read(scope))throw invalid();
  const intent={...scope,key:platformId(key)};
  this.storage.setItem(this.name(scope),JSON.stringify(intent));
  return intent;
 }
 accepted(intent:WorkflowDeploymentIntent,receipt:RuntimeCommand){
  const current=this.read(intent);if(!current||current.legacy||current.key!==intent.key||current.commandId&&current.commandId!==receipt.id||current.deploymentId&&current.deploymentId!==receipt.target_id)throw invalid();
  const result={...current,commandId:receipt.id,deploymentId:receipt.target_id};
  this.storage.setItem(this.name(intent),JSON.stringify(result));return result;
 }
 rejected(intent:WorkflowDeploymentIntent){
  const current=this.read(intent);if(!current||current.legacy||current.key!==intent.key||current.commandId)throw invalid();
  this.storage.removeItem(this.name(intent));
 }
}

export interface WorkflowDeploymentState {
 busy:boolean;loaded:boolean;phase:'idle'|'submitting'|'pending'|'dispatching'|'unknown'|'succeeded'|'failed'|'blocked';
 actorId?:string;intent?:WorkflowDeploymentIntent;command?:RuntimeCommand;deployment?:WorkflowDeploymentRead;
 check?:WorkflowExecutableCheck;checkError:string;message:string;
}
type RuntimePort=Pick<RuntimeRepository,'deploy'|'receipt'|'deployment'|'executableCheck'>;
type AccessPort=Pick<AccessService,'require'>;
const pendingMessage='部署结果待核对；仅允许读取，不会再次发送原写请求。';
const missingReceipt='原请求未取得可验证的命令 ID；现有接口不能按请求标识自动核实。请保留原请求标识，由操作人员核对服务端记录；本页面不会重新发起。';

/** One exact Human/Frozen intent, retained before dispatch and recoverable only through GETs. */
export class WorkflowDeploymentController {
 private value:WorkflowDeploymentState={busy:false,loaded:false,phase:'idle',checkError:'',message:''};
 private listeners=new Set<()=>void>();private active=false;private run=0;private session:number;
 constructor(readonly target:WorkflowDeploymentTarget,private runtime:RuntimePort,private access:AccessPort,private store:WorkflowDeploymentStore|undefined,private token:MemoryAccessToken=accessToken,private key:()=>string=()=>randomId()) {this.session=token.sessionSnapshot();}
 snapshot=()=>this.value;
 subscribe=(listener:()=>void)=>{this.listeners.add(listener);return()=>{this.listeners.delete(listener);};};
 private update(patch:Partial<WorkflowDeploymentState>){this.value={...this.value,...patch};this.listeners.forEach(listener=>listener());}
 private identity(){return this.session===this.token.sessionSnapshot();}
 private current(run:number,epoch:number){return this.active&&run===this.run&&this.identity()&&epoch===this.token.availabilitySnapshot()&&this.token.isAvailable();}
 private available(){if(!this.active||!this.identity()||!this.token.checkAvailability()||!this.token.read())throw new DataError('permission','当前会话不可用；原请求标识保留，请恢复同一身份后只读核对。');}
 private async authorize(){
  this.available();const decision=await this.access.require({resource_type:'workflow_deployment',action:'deploy',resource_id:this.target.businessId});
  if(decision.subject_type!=='human'||this.value.actorId&&decision.subject_id!==this.value.actorId)throw new DataError('permission','部署需要当前已核实的同一人员。');
  return platformId(decision.subject_id);
 }
 private scope(actorId:string):IntentScope{return {actorId,businessId:this.target.businessId,versionId:this.target.versionId};}
 activate(){this.active=true;return this.open();}
 dispose(){this.active=false;this.run++;this.value={...this.value,busy:false};}
 async open(){
  if(!this.active||this.value.busy)return;
  const run=++this.run,epoch=this.token.availabilitySnapshot();this.update({busy:true,message:''});
  try{
   const actorId=await this.authorize();if(!this.current(run,epoch))return;
   if(!this.store)throw new DataError('conflict','浏览器无法保留部署恢复标识；未发送请求。');
   const intent=this.store.read(this.scope(actorId));
   this.update({actorId,intent,loaded:true,phase:intent?'unknown':'idle',command:undefined,deployment:undefined,message:intent?pendingMessage:''});
   await Promise.all([this.readCheck(run,epoch),intent?this.readback(intent,run,epoch):Promise.resolve()]);
  }catch(error){if(this.current(run,epoch))this.update({loaded:true,phase:'blocked',message:error instanceof Error?error.message:'无法核验部署权限及恢复标识。'});}
  finally{if(this.current(run,epoch))this.update({busy:false});}
 }
 private async readCheck(run:number,epoch:number){
  try{const check=await this.runtime.executableCheck(this.target.businessId);if(this.current(run,epoch))this.update({check,checkError:''});}
  catch{if(this.current(run,epoch))this.update({check:undefined,checkError:'当前草稿可执行性检查未取得；以该冻结版本部署时编译结果为准。'});}
 }
 private checked(receipt:RuntimeCommand,intent:WorkflowDeploymentIntent){
  if(receipt.kind!=='deploy'||receipt.actor_id!==intent.actorId||receipt.business_id!==intent.businessId||receipt.version_id!==intent.versionId||receipt.key!==intent.key||intent.commandId&&receipt.id!==intent.commandId||intent.deploymentId&&receipt.target_id!==intent.deploymentId)throw invalid();
  return receipt;
 }
 async submit(){
  if(this.value.busy||!this.value.loaded||this.value.phase!=='idle'||this.value.intent)return;
  const run=++this.run,epoch=this.token.availabilitySnapshot();this.update({busy:true,message:''});
  let intent:WorkflowDeploymentIntent|undefined,sent=false;
  try{
   const actorId=await this.authorize();if(!this.current(run,epoch))return;
   if(!this.store)throw invalid();
   const existing=this.store.read(this.scope(actorId));if(existing){this.update({intent:existing,phase:'unknown',message:pendingMessage});return;}
   intent=this.store.retain(this.scope(actorId),this.key());
   this.update({intent,phase:'submitting'});
   this.available();sent=true;
   const receipt=this.checked(await this.runtime.deploy(intent.businessId,intent.versionId,intent.key),intent);
   // Closing a dialog may hide the UI, but retain a valid same-session correlation for reopening.
   if(!this.identity()||epoch!==this.token.availabilitySnapshot())return;
   const retained=this.store.accepted(intent,receipt);
   if(this.current(run,epoch)){
    this.update({intent:retained,command:receipt,phase:receipt.state==='outcome_unknown'||receipt.state==='succeeded'?'unknown':receipt.state,message:pendingMessage});
    await this.readback(retained,run,epoch);
   }
  }catch(error){
   // A real HTTP 401 may invalidate availability before reaching here. It is still a
   // definite rejection of this same actor's request, unlike post-response session loss.
   if(this.identity()&&intent&&sent&&error instanceof HttpResponseError&&[400,401,403,404,409,422].includes(error.status)){
    try{this.store!.rejected(intent);if(this.current(run,epoch))this.update({intent:undefined,phase:'idle',message:'服务端拒绝了本次部署；请核对权限或输入后再明确提交。'});}
    catch{if(this.current(run,epoch))this.update({phase:'unknown',message:pendingMessage});}
   }else if(this.current(run,epoch))this.update({phase:sent?'unknown':intent?'unknown':'blocked',message:sent?missingReceipt:error instanceof Error?error.message:'部署未发出。'});
  }finally{if(this.current(run,epoch))this.update({busy:false});}
 }
 async refresh(){
  if(this.value.busy)return;
  const run=++this.run,epoch=this.token.availabilitySnapshot();this.update({busy:true,message:''});
  try{
   const actorId=await this.authorize();if(!this.current(run,epoch))return;
   if(!this.store)throw invalid();const intent=this.store.read(this.scope(actorId));
   if(!intent)throw invalid();this.update({intent});await this.readback(intent,run,epoch);
  }catch{if(this.current(run,epoch))this.update({phase:'unknown',command:undefined,deployment:undefined,message:'当前无法读取原命令；原请求标识和写锁保留，请恢复权限后再读取。'});}
  finally{if(this.current(run,epoch))this.update({busy:false});}
 }
 private async readback(intent:WorkflowDeploymentIntent,run:number,epoch:number){
  if(!intent.commandId){if(this.current(run,epoch))this.update({phase:'unknown',message:missingReceipt});return;}
  try{
   const receipt=this.checked(await this.runtime.receipt(intent.commandId),intent);
   if(!this.current(run,epoch))return;
   const deployment=await this.runtime.deployment(receipt.target_id);
   if(deployment.business_id!==intent.businessId||deployment.version_id!==intent.versionId||deployment.snapshot_hash!==this.target.integrityHash||receipt.state==='succeeded'&&(!deployment.engine_deployment_id||!deployment.definition_id))throw invalid();
   if(!this.current(run,epoch))return;
   this.update({command:receipt,deployment,phase:receipt.state==='outcome_unknown'?'unknown':receipt.state,message:receipt.state==='succeeded'?'已就绪':receipt.state==='failed'?'部署失败；已保留原命令和错误状态。':pendingMessage});
  }catch{if(this.current(run,epoch))this.update({phase:'unknown',command:undefined,deployment:undefined,message:'命令或部署回读暂不可用、已拒绝或不匹配；保留原请求标识，仅允许继续读取。'});}
 }
}
