import {access,accessToken,platformId,type AccessSession,type MemoryAccessToken} from '../data/access';
import {HttpResponseError} from '../data/contracts';
import {directoryCanContinue,securityDirectory,type HumanIdentityBinding,type HumanUser,type IdentityProvider,type SecurityDirectoryClient} from '../data/security-directory';

type StoragePort=Pick<Storage,'getItem'|'setItem'|'removeItem'>;
type DirectoryPort=Pick<SecurityDirectoryClient,'user'|'providers'|'bindings'|'bindIdentity'>;
interface AuthorityPort {session():Promise<AccessSession>;require():Promise<unknown>}
interface Pending {actor:string;user:string;provider:string;issuer:string;subject:string}
export interface ManualBindingState {
 phase:'loading'|'editing'|'sending'|'unknown'|'verifying'|'succeeded'|'verified'|'unavailable';
 provider?:(Pick<IdentityProvider,'id'|'issuer'> & Partial<IdentityProvider>);subject:string;confirmed:boolean;message:string;binding?:HumanIdentityBinding;
}
const start:ManualBindingState={phase:'loading',subject:'',confirmed:false,message:''};
const authority:AuthorityPort={session:()=>access.session(),require:()=>access.require({action:'create',resource_type:'identity_binding'})};
const pendingKey=(actor:string,user:string)=>'abp.identity-binding.pending.v1:'+actor+':'+user;
function browserStorage():StoragePort|undefined {try{return globalThis.localStorage;}catch{return undefined;}}
function readPending(value:string,actor:string,user:string):Pending {
 const row:unknown=JSON.parse(value);
 if(!row||typeof row!=='object'||Array.isArray(row))throw new Error('invalid');
 const result=row as Record<string,unknown>,keys=['actor','user','provider','issuer','subject'];
 if(Object.keys(result).length!==keys.length||keys.some(key=>!Object.hasOwn(result,key))||result.actor!==actor||result.user!==user||typeof result.issuer!=='string'||!result.issuer.trim()||typeof result.subject!=='string'||!result.subject.trim())throw new Error('invalid');
 platformId(result.actor);platformId(result.user);platformId(result.provider);return result as unknown as Pending;
}
/** Only an already-sent identity tuple is retained; no bearer, password or ordinary draft. */
export class ManualIdentityBindingController {
 private state:ManualBindingState=start;
 private listeners=new Set<()=>void>();
 private readonly generation:number;
 private actor='';private pending:Pending|undefined;private loading=false;
 constructor(readonly user:HumanUser,private directory:DirectoryPort=securityDirectory,private token:MemoryAccessToken=accessToken,private auth:AuthorityPort=authority,private storage:StoragePort|undefined=browserStorage()) {this.generation=token.sessionSnapshot();}
 snapshot=()=>this.state;
 subscribe=(fn:()=>void)=>{this.listeners.add(fn);return()=>{this.listeners.delete(fn);};};
 private current(){return this.generation===this.token.sessionSnapshot();}
 private available(){return this.current()&&this.token.checkAvailability()&&!!this.token.read();}
 private update(value:Partial<ManualBindingState>){if(this.current()){this.state={...this.state,...value};this.listeners.forEach(fn=>fn());}}
 private read():Pending|undefined {
  if(!this.storage)throw new Error('storage unavailable');
  const value=this.storage.getItem(pendingKey(this.actor,this.user.id));return value===null?undefined:readPending(value,this.actor,this.user.id);
 }
 private retain(value:Pending){
  if(!this.storage)throw new Error('storage unavailable');
  const key=pendingKey(this.actor,this.user.id),text=JSON.stringify(value);this.storage.setItem(key,text);
  if(this.storage.getItem(key)!==text)throw new Error('storage unavailable');this.pending=value;
 }
 private settle(){
  if(!this.storage)throw new Error('storage unavailable');
  const key=pendingKey(this.actor,this.user.id);this.storage.removeItem(key);
  if(this.storage.getItem(key)!==null)throw new Error('storage unavailable');this.pending=undefined;
 }
 private restore(value:Pending){
  this.pending=value;this.update({phase:'unknown',provider:{id:value.provider,issuer:value.issuer},subject:value.subject,confirmed:false,binding:undefined,message:'上次绑定结果待核实。保留原身份组合；只可读取核实，不可重复提交。'});
 }
 async load(){
  if(this.loading||!['loading','unavailable'].includes(this.state.phase)||!this.current())return;this.loading=true;
  try{
   if(!this.available())throw new Error('unavailable');
   const actor=await this.auth.session();if(!this.available())return;
   if(actor.subject_type!=='human')throw new Error('not human');this.actor=platformId(actor.subject_id);
   const pending=this.read();if(pending)this.restore(pending);else this.update({phase:'editing'});
  }catch{this.update({phase:'unavailable',message:'无法核实当前操作者或读取待核实记录；未开放绑定写入。请保留浏览器记录并重新登录后读取。'});}
  finally{this.loading=false;}
 }
 select(provider:IdentityProvider|undefined){if(this.state.phase!=='editing'||!this.available())return;this.update({provider,confirmed:false,message:'',binding:undefined});}
 subject(value:string){if(this.state.phase==='editing'&&this.available())this.update({subject:value,confirmed:false,message:'',binding:undefined});}
 confirm(value:boolean){if(this.state.phase==='editing'&&this.available())this.update({confirmed:value});}
 async submit(){
  const chosen=this.state.provider,subject=this.state.subject;
  if(this.state.phase!=='editing'||!this.state.confirmed||!chosen||!subject.trim()||!this.available())return;
  if(this.user.principal_kind!=='human'||chosen.status!=='enabled')return;
  this.update({phase:'sending',message:'',confirmed:false});let sent=false;
  try{
   const existing=this.read();if(existing){this.restore(existing);return;}
   await this.auth.require();if(!this.available())throw new Error('unavailable');
   const current=await this.directory.user(this.user.id);if(!this.available())throw new Error('unavailable');
   if(current.id!==this.user.id||current.principal_kind!=='human'||current.status!=='enabled')throw new Error('changed');
   let offset=0,source:IdentityProvider|undefined;
   for(;;){
    const page=await this.directory.providers({limit:100,offset});if(!this.available())throw new Error('unavailable');
    source=page.items.find(row=>row.id===chosen.id);if(source||!directoryCanContinue(page))break;offset=page.next_offset!;
   }
   if(!source||source.status!=='enabled'||source.issuer!==chosen.issuer)throw new Error('changed');
   if(this.read())throw new Error('pending');
   this.retain({actor:this.actor,user:this.user.id,provider:source.id,issuer:source.issuer,subject});
   sent=true;const binding=await this.directory.bindIdentity(current,source,subject);
   if(!this.available())throw new Error('unavailable');
   this.settle();this.update({phase:'succeeded',binding,message:'已收到匹配的绑定成功回执。'});
  }catch(reason){
   if(!this.current())return;
   const rejected=sent&&reason instanceof HttpResponseError&&[400,401,403,404,409,422].includes(reason.status);
   if(sent&&!rejected){this.update({phase:'unknown',message:'未取得可验证的成功回执，绑定结果待核实；仅可读取核实，勿重复提交。'});return;}
   try{if(rejected)this.settle();else if(this.read()){this.restore(this.read()!);return;}}
   catch{this.update({phase:'unavailable',message:'待核实记录无法安全读取或保存；保持写入锁，请保留浏览器记录。'});return;}
   this.update({phase:'editing',message:rejected&&reason.status===409?'绑定冲突，已有身份保持隔离。请核对当前记录，不会覆盖、解绑或合并。':rejected?'服务端拒绝绑定，请核对当前权限、人员状态与身份保护。':'提交前核对未通过，未发送绑定。请重新读取人员、身份源和当前权限。'});
  }
 }
 async verify(){
  if(this.state.phase!=='unknown'||!this.pending||!this.available())return;
  const pending=this.pending;this.update({phase:'verifying',message:''});
  try{
   let offset=0;const matches:HumanIdentityBinding[]=[],seen=new Set<string>();
   for(;;){
    const page=await this.directory.bindings(pending.user,{limit:100,offset});if(!this.available())throw new Error('unavailable');
    for(const row of page.items){
     if(seen.has(row.id))throw new Error('unstable window');seen.add(row.id);
     if(row.platform_user_id===pending.user&&row.identity_provider_id===pending.provider&&row.subject===pending.subject&&row.status==='enabled'&&row.unbound_at===null)matches.push(row);
    }
    if(page.next_offset===null)break;if(!directoryCanContinue(page))throw new Error('horizon');offset=page.next_offset!;
   }
   if(matches.length!==1)throw new Error('not unique');
   this.settle();this.update({phase:'verified',binding:matches[0],message:'已核实匹配绑定。此结论来自当前可读记录，不证明原提交请求的执行结果。'});
  }catch{this.update({phase:'unknown',message:'尚未核实唯一精确匹配。空记录、读取受限或读取失败均不代表未执行；继续保留写入锁。'});}
 }
}
const controllers=new Map<string,ManualIdentityBindingController>();let owner=-1;
export function manualIdentityBinding(user:HumanUser):ManualIdentityBindingController {
 const session=accessToken.sessionSnapshot();if(session!==owner){controllers.clear();owner=session;}
 let controller=controllers.get(user.id);if(!controller){controller=new ManualIdentityBindingController(user);controllers.set(user.id,controller);}return controller;
}
