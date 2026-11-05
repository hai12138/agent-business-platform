import {accessToken,platformId,type MemoryAccessToken} from './access';
import {DataError,HttpResponseError} from './contracts';
import {decodePluginRuntime,type PluginRuntimeConfiguration} from './plugin-runtime-contract';
interface Transport{request(path:string,method?:string,body?:unknown):Promise<unknown>}
interface Storage{getItem(key:string):string|null;setItem(key:string,value:string):void}
export interface NotificationItem{intent:{id:string;recipient_id:string;instance_id:string;task_id:string;created_at:string;state:'queued'};occurrence:{id:string;source_event_id:string;version_id:string;terminal_revision:number};business_name:string;node_name:string;outcome:string|null;read:{id:string;actor_id:string;intent_id:string;idempotency_key:string}|null;transport:'platform_inbox';external_delivery:false}
export interface NotificationControl{id:string;activation_id:string;revision:number;enabled:boolean;actor_id:string;idempotency_key:string}
export interface NotificationRuntime{activation:{id:string;business_id:string;deployment_id:string;version_id:string;snapshot_hash:string;configuration_digest:string;actor_id:string;idempotency_key:string};control:NotificationControl}
export interface DeploymentNotifications{deployment_id:string;business_id:string;version_id:string;snapshot_hash:string;configuration:PluginRuntimeConfiguration|null;configuration_digest:string|null;runtime:NotificationRuntime|null;recent:{id:string;task_id:string;instance_id:string;source_event_id:string;created_at:string}[]}
type Kind='activate'|'suspend'|'resume'|'read'|'create-plugin'|'create-channel'|'publish-plugin'|'publish-channel';
interface Pending{actor:string;kind:Kind;key:string;target:string;deployment?:string;revision?:number;digest?:string;business?:string;version?:string;snapshot?:string}
const KEY='abp.local-notification.pending.v1';
const fail=()=>new DataError('validation','通知回执无法核实，请读取原请求');
const obj=(v:unknown):Record<string,unknown>=>{if(!v||typeof v!=='object'||Array.isArray(v))throw fail();return v as Record<string,unknown>;};
const str=(v:unknown)=>{if(typeof v!=='string'||v.length>4000)throw fail();return v;};
const num=(v:unknown)=>{if(typeof v!=='number'||!Number.isSafeInteger(v)||v<1)throw fail();return v;};
function item(value:unknown):NotificationItem{const r=obj(value),i=obj(r.intent),o=obj(r.occurrence);for(const k of ['id','recipient_id','instance_id','task_id'])platformId(i[k]);for(const k of ['id','source_event_id','version_id'])platformId(o[k]);num(o.terminal_revision);str(r.business_name);str(r.node_name);if(!Number.isFinite(Date.parse(str(i.created_at)))||i.state!=='queued'||r.transport!=='platform_inbox'||r.external_delivery!==false)throw fail();if(r.read!==null){const a=obj(r.read);platformId(a.id);platformId(a.idempotency_key);if(a.actor_id!==i.recipient_id||a.intent_id!==i.id)throw fail();}return r as unknown as NotificationItem;}
function runtime(value:unknown):NotificationRuntime{const r=obj(value),a=obj(r.activation),c=obj(r.control);for(const k of ['id','business_id','deployment_id','version_id','actor_id','idempotency_key'])platformId(a[k]);for(const k of ['id','activation_id','actor_id','idempotency_key'])platformId(c[k]);num(c.revision);if(typeof c.enabled!=='boolean'||c.activation_id!==a.id)throw fail();return r as unknown as NotificationRuntime;}
export class LocalNotificationClient{
 private flight=false;
 private listeners=new Set<()=>void>();
 subscribe=(listener:()=>void)=>{this.listeners.add(listener);return ()=>{this.listeners.delete(listener);};};
 pendingSnapshot=()=>{try{return this.storage?.getItem(KEY)??'';}catch{return 'unreadable';}};
 constructor(private transport:Transport,private token:MemoryAccessToken=accessToken,private storage?:Storage){}
 private stamp(){if(!this.token.checkAvailability())throw new DataError('permission','请重新登录');return this.token.snapshot()+':'+this.token.availabilitySnapshot();}
 async request(path:string,method='GET',body?:unknown){const stamp=this.stamp(),r=await this.transport.request(path,method,body);if(this.stamp()!==stamp)throw new DataError('permission','会话已变化');return r;}
 private async actor(){const a=obj(await this.request('/access/session'));if(a.subject_type!=='human')throw new DataError('permission','需要当前人员');return platformId(a.subject_id);}
 pending():Pending|null{const raw=this.storage?.getItem(KEY);if(!raw)return null;const p=obj(JSON.parse(raw));platformId(p.actor);platformId(p.key);platformId(p.target);if(!['activate','suspend','resume','read','create-plugin','create-channel','publish-plugin','publish-channel'].includes(String(p.kind)))throw fail();return p as unknown as Pending;}
 private save(p:Pending|null){if(p&&this.pending())throw new DataError('conflict','请先核实原通知请求');if(!this.storage)throw new DataError('validation','无法保存请求标识，尚未提交');const text=p?JSON.stringify(p):'';this.storage.setItem(KEY,text);if(this.storage.getItem(KEY)!==text)throw fail();for(const listener of this.listeners)listener();}
 private settle(p:Pending){if(JSON.stringify(this.pending())!==JSON.stringify(p))throw fail();this.save(null);}
 async inbox(after?:string){const r=obj(await this.request('/notification-inbox?limit=20'+(after?'&after_id='+platformId(after):'')));if(!Array.isArray(r.items)||r.items.length>20)throw fail();return {items:r.items.map(item),next_id:r.next_id===null?null:platformId(r.next_id)};}
 async deployment(id:string):Promise<DeploymentNotifications>{const r=obj(await this.request('/workflow-deployments/'+platformId(id)+'/notifications'));if(r.deployment_id!==id)throw fail();platformId(r.business_id);platformId(r.version_id);if(r.configuration!==null)decodePluginRuntime(r.configuration);if(r.runtime!==null&&runtime(r.runtime).activation.deployment_id!==id)throw fail();if(!Array.isArray(r.recent)||r.recent.length>50)throw fail();for(const e of r.recent){const v=obj(e);for(const k of ['id','task_id','instance_id','source_event_id'])platformId(v[k]);}return r as unknown as DeploymentNotifications;}
 private accept(value:unknown,p:Pending):unknown{const r=obj(value);
  if(p.kind==='read'){if(r.intent_id!==p.target||r.actor_id!==p.actor)throw fail();platformId(r.id);return r;}
  if(p.kind==='activate'){const a=obj(r.activation??r);if(a.actor_id!==p.actor||a.idempotency_key!==p.key||a.deployment_id!==p.deployment||a.business_id!==p.business||a.version_id!==p.version||a.configuration_digest!==p.digest||a.snapshot_hash!==p.snapshot)throw fail();platformId(a.id);return a;}
  if(p.kind==='suspend'||p.kind==='resume'){const c=obj(r.control??r);if(c.actor_id!==p.actor||c.idempotency_key!==p.key||c.activation_id!==p.target||c.revision!==p.revision!+1||c.enabled!==(p.kind==='resume'))throw fail();platformId(c.id);return c;}
  const type=p.kind.endsWith('plugin')?'manifest_id':'channel_id';platformId(r[type]);platformId(r.event_id);if(r.idempotency_key!==p.key||r.operation!==(p.kind.startsWith('create')?'create':'publish')||p.kind.startsWith('publish')&&(r[type]!==p.target||r.accepted_revision!==p.revision!+1||r.version!==r.accepted_revision))throw fail();num(r.accepted_revision);return r;
 }
 private async command(p:Omit<Pending,'actor'|'key'>,path:string,body:Record<string,unknown>){if(this.flight||this.pending())throw new DataError('conflict','请先核实原通知请求');const stamp=this.stamp();this.flight=true;let pending:Pending|undefined,sent=false;try{pending={...p,actor:await this.actor(),key:crypto.randomUUID()};this.save(pending);sent=true;const result=this.accept(await this.request(path,'POST',{...body,idempotency_key:pending.key}),pending);if(this.stamp()!==stamp)throw fail();this.settle(pending);return result;}catch(error){if(pending&&sent&&this.stamp()===stamp&&error instanceof HttpResponseError&&[400,401,403,409,422].includes(error.status))this.settle(pending);throw error;}finally{this.flight=false;}}
 activate(d:DeploymentNotifications){if(!d.configuration_digest||d.runtime)throw fail();return this.command({kind:'activate',target:d.business_id,business:d.business_id,version:d.version_id,deployment:d.deployment_id,digest:d.configuration_digest,snapshot:d.snapshot_hash},'/businesses/'+platformId(d.business_id)+'/notification-activations',{version_id:d.version_id,deployment_id:d.deployment_id,snapshot_hash:d.snapshot_hash,configuration_digest:d.configuration_digest,reason:'启用此版本的站内通知'});}
 control(d:DeploymentNotifications,enabled:boolean){if(!d.runtime)throw fail();const target=d.runtime.activation.id;return this.command({kind:enabled?'resume':'suspend',target,revision:d.runtime.control.revision},'/notification-activations/'+platformId(target)+'/control',{enabled,expected_revision:d.runtime.control.revision,reason:enabled?'恢复站内通知':'暂停站内通知'});}
 markRead(i:NotificationItem){return this.command({kind:'read',target:i.intent.id},'/notification-inbox/'+platformId(i.intent.id)+'/read',{});}
 createResource(type:'plugin'|'channel',name:string,sla?:'elapsed'|'working_time'){if(!name.trim()||name.length>160)throw new DataError('validation','请填写名称');const configuration=type==='channel'?{name,environment:'TEST',mode:'local_intent_only'}:{name,environment:'TEST',mechanism:sla?'sla':'notification',timer_semantics:sla??'none',parameters:[sla?{name:'deadline_minutes',kind:'integer',minimum:1,maximum:525600}:{name:'event',kind:'text',max_length:100},{name:'recipient',kind:'text',max_length:100}]};return this.command({kind:type==='plugin'?'create-plugin':'create-channel',target:'00000000-0000-0000-0000-000000000000'},type==='plugin'?'/plugin-manifests':'/notification-channels',{configuration,reason:'配置任务完成后的站内通知'});}
 publishResource(type:'plugin'|'channel',id:string,revision:number){return this.command({kind:type==='plugin'?'publish-plugin':'publish-channel',target:platformId(id),revision:num(revision)},(type==='plugin'?'/plugin-manifests/':'/notification-channels/')+id+'/versions',{expected_revision:revision,reason:'发布站内通知配置'});}

 /** Explicit local-DB replay uses the original key/body. It never repeats an engine request. */
 async resumeActivation(){
  const p=this.pending();if(!p||p.kind!=='activate'||this.flight)throw fail();
  const stamp=this.stamp();this.flight=true;
  try{
   if(await this.actor()!==p.actor)throw new DataError('permission','请由原操作人员恢复');
   const d=await this.deployment(p.deployment!);
   if(d.business_id!==p.business||d.version_id!==p.version||d.snapshot_hash!==p.snapshot||d.configuration_digest!==p.digest)throw fail();
   const result=this.accept(await this.request('/businesses/'+platformId(p.business)+'/notification-activations','POST',{version_id:p.version,deployment_id:p.deployment,snapshot_hash:p.snapshot,configuration_digest:p.digest,reason:'启用此版本的站内通知',idempotency_key:p.key}),p);
   if(stamp!==this.stamp())throw fail();this.settle(p);return result;
  }finally{this.flight=false;}
 }
 async recover(){const p=this.pending();if(!p)return null;if(this.flight)throw new DataError('conflict','正在核实');this.flight=true;try{if(await this.actor()!==p.actor)throw new DataError('permission','请由原操作人员核实');let result:unknown;if(p.kind==='read'){const value=item(await this.request('/notification-inbox/'+p.target));if(!value.read)throw new DataError('conflict','原已读结果尚未确认');result=value.read;}else{const path=p.kind==='activate'?'/notification-activation-receipts/'+p.key:p.kind==='suspend'||p.kind==='resume'?'/notification-control-receipts/'+p.key:p.kind.startsWith('create')?'/'+(p.kind.endsWith('plugin')?'plugin-manifest':'notification-channel')+'-creation-receipts/'+p.key:'/'+(p.kind.endsWith('plugin')?'plugin-manifests':'notification-channels')+'/'+p.target+'/receipts/publish/'+p.key;result=await this.request(path);}const accepted=this.accept(result,p);this.settle(p);return accepted;}finally{this.flight=false;}}
}
