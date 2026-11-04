import {accessToken,platformId,type MemoryAccessToken} from './access';
import {DataError,HttpResponseError} from './contracts';
import {directoryQuery} from './security-directory';
interface Transport{request(path:string,method?:string,body?:unknown):Promise<unknown>}
interface Storage{getItem(key:string):string|null;setItem(key:string,value:string):void}
export interface ServiceIdentity{id:string;name:string;principal_kind:'service';status:'enabled'|'disabled';created_at:string;updated_at:string}
export interface ServiceAssignment{id:string;service_identity_id:string;role_id:string;status:'active'|'disabled';created_at:string;revoked_at:string|null}
type Intent={kind:'create';name:string}|{kind:'status';target:string;status:'enabled'|'disabled'}|{kind:'assign';target:string;role:string}|{kind:'revoke';target:string;assignment:string};
type Pending=Intent&{actor:string};
const KEY='abp.service-identity.pending.v1',bad=()=>new DataError('validation','服务身份响应无法核实');
const object=(v:unknown):Record<string,unknown>=>{if(!v||typeof v!=='object'||Array.isArray(v))throw bad();return v as Record<string,unknown>;};
function identity(v:unknown):ServiceIdentity{const r=object(v);platformId(r.id);if(r.principal_kind!=='service'||typeof r.name!=='string'||!['enabled','disabled'].includes(String(r.status))||!Number.isFinite(Date.parse(String(r.created_at)))||!Number.isFinite(Date.parse(String(r.updated_at))))throw bad();return r as unknown as ServiceIdentity;}
function assignment(v:unknown,service:string):ServiceAssignment{const r=object(v);platformId(r.id);platformId(r.role_id);if(r.service_identity_id!==service||!['active','disabled'].includes(String(r.status))||typeof r.created_at!=='string'||r.revoked_at!==null&&typeof r.revoked_at!=='string')throw bad();return r as unknown as ServiceAssignment;}
export class ServiceIdentityClient{
 private flight=false;
 constructor(private http:Transport,private store:Storage,private token:MemoryAccessToken=accessToken){}
 private stamp(){if(!this.token.checkAvailability())throw new DataError('permission','请重新登录');return this.token.sessionSnapshot()+':'+this.token.availabilitySnapshot();}
 private async request(path:string,method='GET',body?:unknown){const stamp=this.stamp(),r=await this.http.request(path,method,body);if(stamp!==this.stamp())throw new DataError('permission','会话已变化');return r;}
 async actor(){const a=object(await this.request('/access/session'));if(a.subject_type!=='human')throw bad();return platformId(a.subject_id);}
 pending():Pending|null{const raw=this.store.getItem(KEY);if(!raw)return null;const p=object(JSON.parse(raw));platformId(p.actor);if(!['create','status','assign','revoke'].includes(String(p.kind)))throw bad();if(p.kind==='create'){if(typeof p.name!=='string'||!p.name.trim())throw bad();}else{platformId(p.target);if(p.kind==='assign')platformId(p.role);if(p.kind==='revoke')platformId(p.assignment);if(p.kind==='status'&&!['enabled','disabled'].includes(String(p.status)))throw bad();}return p as Pending;}
 private save(p:Pending|null){const value=p?JSON.stringify(p):'';this.store.setItem(KEY,value);if(this.store.getItem(KEY)!==value)throw bad();}
 async page(offset=0){const r=object(await this.request('/service-identities'+directoryQuery({limit:50,offset})));if(!Array.isArray(r.items)||r.items.length>50||r.next_offset!==null&&r.next_offset!==offset+50)throw bad();const items=r.items.map(identity);if(new Set(items.map(x=>x.id)).size!==items.length)throw bad();return {items,next_offset:r.next_offset as number|null};}
 async assignments(service:string){const r=await this.request('/service-identities/'+platformId(service)+'/business-role-assignments');if(!Array.isArray(r))throw bad();return r.map(x=>assignment(x,service));}
 private async mutate(intent:Intent,path:string,method:string,body:unknown,parse:(r:unknown)=>unknown){if(this.flight||this.pending())throw new DataError('conflict','请先核实上次服务身份操作');this.flight=true;let p:Pending|undefined;try{p={...intent,actor:await this.actor()};if(this.pending())throw bad();this.save(p);const r=parse(await this.request(path,method,body));if(JSON.stringify(this.pending())!==JSON.stringify(p))throw bad();this.save(null);return r;}catch(e){if(p&&e instanceof HttpResponseError&&[400,401,403,404,409,422].includes(e.status)&&JSON.stringify(this.pending())===JSON.stringify(p))this.save(null);throw e;}finally{this.flight=false;}}
 create(name:string){name=name.trim();if(!name||name.length>160)throw new DataError('validation','请填写服务名称');return this.mutate({kind:'create',name},'/service-identities','POST',{name},v=>{const r=identity(v);if(r.name!==name||r.status!=='enabled')throw bad();return r;});}
 status(service:ServiceIdentity,status:ServiceIdentity['status']){return this.mutate({kind:'status',target:service.id,status},'/service-identities/'+platformId(service.id),'PATCH',{status},v=>{const r=identity(v);if(r.id!==service.id||r.status!==status)throw bad();return r;});}
 assign(service:string,role:string){return this.mutate({kind:'assign',target:platformId(service),role:platformId(role)},'/service-identities/'+service+'/business-role-assignments','POST',{role_id:role},v=>{const r=assignment(v,service);if(r.role_id!==role||r.status!=='active')throw bad();return r;});}
 revoke(row:ServiceAssignment){return this.mutate({kind:'revoke',target:platformId(row.service_identity_id),assignment:platformId(row.id)},'/service-identities/'+row.service_identity_id+'/business-role-assignments/'+row.id,'DELETE',undefined,v=>{const r=assignment(v,row.service_identity_id);if(r.id!==row.id||r.status!=='disabled')throw bad();return r;});}
 /** Existing identity writes lack command receipts. Explicit adoption verifies current facts only. */
 async adoptCurrent(service:ServiceIdentity){const p=this.pending();if(!p||await this.actor()!==p.actor)throw new DataError('permission','请由原操作人员核实');if(p.kind==='create'&&service.name!==p.name||p.kind!=='create'&&service.id!==p.target)throw bad();
  if(p.kind==='create'||p.kind==='status'){let offset=0,found:ServiceIdentity|undefined;for(;;){const page=await this.page(offset);found=page.items.find(x=>x.id===service.id);if(found||page.next_offset===null||page.next_offset>10000)break;offset=page.next_offset;}if(!found||p.kind==='create'&&found.name!==p.name||p.kind==='status'&&found.status!==p.status)throw new DataError('conflict','当前结果尚未符合目标，请保留原操作');}
  else{const rows=await this.assignments(service.id);if(p.kind==='assign'?!rows.some(x=>x.role_id===p.role&&x.status==='active'):!rows.some(x=>x.id===p.assignment&&x.status==='disabled'))throw new DataError('conflict','当前角色关系尚未符合目标');}
  if(JSON.stringify(this.pending())!==JSON.stringify(p))throw bad();this.save(null);
 }
}
