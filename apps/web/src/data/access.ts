import { tenantSelection, type TenantInfo } from './tenant-selection';
import { DataError } from './contracts';

export interface AccessSession { subject_id:string;subject_type:'human'|'service';policy_version:number;tenants?:TenantInfo[];all_tenants?:boolean;selected_tenant_id?:string|null }
export interface AccessRequest {action:string;resource_type:string;resource_id?:string}
export interface AccessDecision extends AccessSession {action:string;resource_type:string;resource_id:string|null;decision:'allow'|'deny';decision_code:string;reason:string;trace_id:string;timestamp:string}
export interface AccessAction {action:string;resource_type:string;domain:'platform'|'business'}
export type DataScope='all'|'organization'|'organization_unit'|'organization_subtree'|'self_owned'|'explicit_resources';
export interface PolicyInput {action:string;resource_type:string;effect:'allow'|'deny';scope:DataScope;resource_ids:string[];environment:string;business_id:string|null;business_version_id:string|null}
export interface AccessPolicy extends PolicyInput {id:string;role_id:string;domain:'platform'|'business'}
export interface RolePolicies {policy_version:number;policies:AccessPolicy[]}
export type RoleKind='platform'|'business';

/** Bearers live only in memory; never in a record, URL, browser storage or preview actor. */
export class MemoryAccessToken {
  private token='';private expiresAt=0;private generation=0;private sessionGeneration=0;private credentialGeneration=0;private listeners=new Set<()=>void>();
  private availabilityEpoch=0;private expiredNotified=false;private unavailable=false;
  constructor(private now:()=>number=Date.now){}
  read=()=>!this.expiredNotified&&this.expiresAt>this.now()?this.token:'';
  snapshot=()=>this.generation;
  sessionSnapshot=()=>this.sessionGeneration;
  credentialSnapshot=()=>this.credentialGeneration;
  availabilitySnapshot=()=>this.availabilityEpoch;
  unavailableSnapshot=()=>this.unavailable;
  isAvailable=()=>!this.unavailable&&!this.expiredNotified&&(!this.token||this.expiresAt>this.now());
  subscribe=(listener:()=>void)=>{this.listeners.add(listener);return()=>{this.listeners.delete(listener);};};
  /** Only an untouched empty instance retains the legacy anonymous HTTP test seam. */
  checkAvailability():boolean{
    if(this.token&&!this.expiredNotified&&this.expiresAt<=this.now()){
      this.expiredNotified=true;this.availabilityChanged();
    }
    return this.isAvailable();
  }
  /** Final authentication failure clears credentials while ordinary drafts retain their identity. */
  invalidate(){
    if(this.unavailable)return;
    this.token='';this.expiresAt=0;this.unavailable=true;this.credentialGeneration++;this.availabilityChanged();
  }
  accept(token:string,expiresIn:number){
    if(!token||/\s/.test(token)||!Number.isFinite(expiresIn)||expiresIn<=0)throw new DataError('permission','认证响应无效，请重新登录');
    this.token=token;this.expiresAt=this.now()+expiresIn*1000;this.expiredNotified=false;this.unavailable=false;this.availabilityEpoch++;this.credentialGeneration++;this.sessionGeneration++;this.changed();
  }
  /** Only a caller that verified the same Human may rotate, including after natural bearer expiry. */
  rotate(token:string,expiresIn:number,expectedCredential:number):boolean{
    if(expectedCredential!==this.credentialGeneration||!this.token)return false;
    if(!token||/\s/.test(token)||!Number.isFinite(expiresIn)||expiresIn<=0)throw new DataError('permission','认证响应无效，请重新登录');
    const recovering=this.expiredNotified||this.expiresAt<=this.now();
    this.token=token;this.expiresAt=this.now()+expiresIn*1000;this.expiredNotified=false;this.credentialGeneration++;
    if(recovering)this.availabilityChanged();return true;
  }
  clear(){this.token='';this.expiresAt=0;this.expiredNotified=false;this.unavailable=true;this.availabilityEpoch++;this.credentialGeneration++;this.sessionGeneration++;this.changed();}
  recheck(){this.changed();}
  private availabilityChanged(){this.availabilityEpoch++;this.notify();}
  private changed(){this.generation++;this.notify();}
  private notify(){this.listeners.forEach(listener=>listener());}
}
export const accessToken=new MemoryAccessToken();
function object(value:unknown):Record<string,unknown>{if(!value||typeof value!=='object'||Array.isArray(value))throw new DataError('validation','权限服务响应无效');return value as Record<string,unknown>;}
function text(value:unknown):string{if(typeof value!=='string')throw new DataError('validation','权限服务响应无效');return value;}
function version(value:unknown):number{if(typeof value!=='number'||!Number.isSafeInteger(value)||value<0)throw new DataError('validation','策略版本无效');return value;}
export function platformId(value:unknown):string{if(typeof value!=='string'||!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value))throw new DataError('validation','需要稳定平台 ID，不能使用预览或外部身份');return value;}
export const accessErrorCodes=['account_not_provisioned','identity_provider_unavailable'] as const;
export type AccessErrorReason=typeof accessErrorCodes[number];
/** Bounded status/reason metadata; never propagates raw server bodies. */
export class AccessHttpError extends DataError{
  constructor(public readonly status:number,code:DataError['code'],message:string,public readonly reason?:AccessErrorReason){super(code,message);this.name='AccessHttpError';}
}
/** A refusal reason is optional evidence, not unbounded server text. */
async function accessErrorCode(response:Response):Promise<AccessErrorReason|undefined>{
  if(response.headers.get('Content-Type')?.split(';')[0].trim().toLowerCase()!=='application/json'||!response.body)return undefined;
  const length=response.headers.get('Content-Length');if(length!==null&&(!/^\d+$/.test(length)||Number(length)>1024))return undefined;
  const reader=response.body.getReader();let timer:ReturnType<typeof setTimeout>|undefined;
  const read=async():Promise<AccessErrorReason|undefined>=>{
    try{let text='',bytes=0;const decoder=new TextDecoder('utf-8',{fatal:true});
      for(;;){const next=await reader.read();if(next.done)break;bytes+=next.value.byteLength;if(bytes>1024)return undefined;text+=decoder.decode(next.value,{stream:true});}
      text+=decoder.decode();const value:unknown=JSON.parse(text);
      if(!value||typeof value!=='object'||Array.isArray(value)||!Object.hasOwn(value,'code'))return undefined;
      const code=(value as Record<string,unknown>).code;return typeof code==='string'&&(accessErrorCodes as readonly string[]).includes(code)?code as AccessErrorReason:undefined;
    }catch{return undefined;}
  };
  try{return await Promise.race([read(),new Promise<undefined>(resolve=>{timer=setTimeout(()=>resolve(undefined),200);})]);}
  finally{if(timer)clearTimeout(timer);void reader.cancel().catch(()=>undefined);}
}
function session(value:unknown):AccessSession{const row=object(value);if(row.subject_type!=='human'&&row.subject_type!=='service')throw new DataError('validation','主体类型无效');return {subject_id:platformId(row.subject_id),subject_type:row.subject_type,policy_version:version(row.policy_version),...tenantFields(row)};}
function tenantFields(row:Record<string,unknown>):Pick<AccessSession,'tenants'|'all_tenants'|'selected_tenant_id'>{
  if(!Array.isArray(row.tenants))return {};
  const tenants=row.tenants.map(item=>{const entry=object(item);if(typeof entry.name!=='string')throw new DataError('validation','租户信息无效');return {id:platformId(entry.id),name:entry.name};});
  return {tenants,all_tenants:row.all_tenants===true,selected_tenant_id:typeof row.selected_tenant_id==='string'?platformId(row.selected_tenant_id):null};
}
function policyInput(value:unknown):PolicyInput{const row=object(value);if(row.effect!=='allow'&&row.effect!=='deny'||!['all','organization','organization_unit','organization_subtree','self_owned','explicit_resources'].includes(String(row.scope))||!Array.isArray(row.resource_ids))throw new DataError('validation','权限策略响应无效');return {action:text(row.action),resource_type:text(row.resource_type),effect:row.effect,scope:row.scope as DataScope,resource_ids:row.resource_ids.map(platformId),environment:text(row.environment),business_id:row.business_id===null?null:platformId(row.business_id),business_version_id:row.business_version_id===null?null:platformId(row.business_version_id)};}
function policies(value:unknown,kind:RoleKind,roleId:string):RolePolicies{const row=object(value);if(!Array.isArray(row.policies))throw new DataError('validation','权限策略响应无效');return {policy_version:version(row.policy_version),policies:row.policies.map(value=>{const rule=object(value);if(rule.domain!==kind||rule.role_id!==roleId)throw new DataError('validation','策略目录不匹配');return {...policyInput(rule),id:platformId(rule.id),role_id:roleId,domain:kind};})};}

/** Typed public HTTP seam. A denied or expired real request can never become Mock success. */
export class AccessService {
  constructor(private base='/api',private transport:typeof fetch=(input,init)=>fetch(input,init),readonly token:MemoryAccessToken=accessToken){}
  private inFlightRequests=new Map<string,Promise<unknown>>();
  async request(path:string,method='GET',body?:unknown):Promise<unknown>{
    const available=this.token.checkAvailability(),bearer=this.token.read(),credential=this.token.credentialSnapshot(),epoch=this.token.availabilitySnapshot();
    if(!available||!bearer)throw new DataError('permission','会话已过期，请重新登录');
    const dedupable=method==='GET'&&body===undefined;
    let result:unknown;
    if(dedupable){
      const key=JSON.stringify([method,this.base+'/v1/access'+path,credential,epoch,this.token.sessionSnapshot(),tenantSelection.header()??null]);
      let shared=this.inFlightRequests.get(key);
      if(shared===undefined){
        shared=this.perform(path,method,undefined,bearer,credential);
        this.inFlightRequests.set(key,shared);
        const clear=()=>{if(this.inFlightRequests.get(key)===shared)this.inFlightRequests.delete(key);};
        void shared.then(clear,clear);
      }
      result=await shared;
    }else{
      result=await this.perform(path,method,body,bearer,credential);
    }
    if(!this.token.checkAvailability()||epoch!==this.token.availabilitySnapshot())throw new DataError('permission','会话已过期，请重新登录');
    return dedupable?structuredClone(result):result;
  }
  private async perform(path:string,method:string,body:unknown,bearer:string,credential:number):Promise<unknown>{
    let response:Response;
    try{response=await this.transport(this.base+'/v1/access'+path,{method,credentials:'omit',redirect:'error',headers:{'Content-Type':'application/json',Authorization:'Bearer '+bearer,...(tenantSelection.header()?{'X-Tenant-Id':tenantSelection.header() as string}:{})},...(body===undefined?{}:{body:JSON.stringify(body)}),signal:AbortSignal.timeout(15000)});}catch{throw new DataError('network','权限服务连接失败，请稍后重试');}
    if(!response.ok){if(response.status===401&&credential===this.token.credentialSnapshot())this.token.invalidate();const reason=(response.status===401||response.status===503)?await accessErrorCode(response):undefined;throw new AccessHttpError(response.status,response.status===401||response.status===403?'permission':response.status===409?'conflict':response.status===404?'not_found':response.status===503&&reason==='identity_provider_unavailable'?'network':'validation',response.status===401&&reason==='account_not_provisioned'?'该账号尚未在平台开通或已停用':response.status===503&&reason==='identity_provider_unavailable'?'平台暂时无法连接企业身份服务':response.status===401?'会话已过期，请重新登录':response.status===403?'当前主体无权执行此操作':'权限服务请求失败（'+response.status+'）',reason);}
    try{return response.status===204?undefined:await response.json();}catch{throw new DataError('validation','权限服务响应无效');}
  }
  async session():Promise<AccessSession>{const value=session(await this.request('/session'));if(this.token===accessToken&&value.subject_type==='human'&&value.tenants!==undefined)tenantSelection.sync(value);return value;}
  /** Candidate verification never publishes a credential or changes the current session. */
  async verifyCandidate(bearer:string,expiresIn:number,signal?:AbortSignal,now:()=>number=Date.now,timeoutMs=15000):Promise<AccessSession>{
    const cancelled=()=>new DataError('permission','会话核验已取消，请重新登录');
    const timedOut=()=>new DataError('network','会话核验超时，请重新登录');
    if(signal?.aborted)throw cancelled();
    const temporary=new MemoryAccessToken(now),controller=new AbortController(),deadline=now()+timeoutMs;
    let timer:ReturnType<typeof setTimeout>|undefined,onAbort:(()=>void)|undefined;
    try{
      temporary.accept(bearer,expiresIn);
      const stopped=new Promise<never>((_,reject)=>{
        onAbort=()=>{reject(cancelled());controller.abort();};
        signal?.addEventListener('abort',onAbort,{once:true});
        timer=setTimeout(()=>{reject(timedOut());controller.abort();},Math.max(0,deadline-now()));
      });
      const isolated=new AccessService(this.base,(input,init)=>this.transport(input,{...init,signal:controller.signal}),temporary);
      const verified=await Promise.race([isolated.session(),stopped]);
      if(signal?.aborted)throw cancelled();
      if(now()>=deadline)throw timedOut();
      if(!temporary.checkAvailability())throw new DataError('permission','会话已过期，请重新登录');
      return verified;
    }finally{
      if(timer!==undefined)clearTimeout(timer);
      if(onAbort)signal?.removeEventListener('abort',onAbort);
      controller.abort();temporary.clear();
    }
  }
  async decide(input:AccessRequest):Promise<AccessDecision>{
    if(input.resource_id)platformId(input.resource_id);
    const row=object(await this.request('/decisions','POST',input));
    if(row.decision!=='allow'&&row.decision!=='deny'||row.action!==input.action||row.resource_type!==input.resource_type||(row.resource_id??null)!==(input.resource_id??null))throw new DataError('validation','权限判定响应不匹配');
    return {...session(row),action:input.action,resource_type:input.resource_type,resource_id:row.resource_id===null?null:platformId(row.resource_id),decision:row.decision,decision_code:text(row.decision_code),reason:text(row.reason),trace_id:text(row.trace_id),timestamp:text(row.timestamp)};
  }
  async require(input:AccessRequest):Promise<AccessDecision>{const decision=await this.decide(input);if(decision.decision!=='allow')throw new DataError('permission','当前主体无权执行此操作');return decision;}
  async catalog():Promise<AccessAction[]>{const row=object(await this.request('/catalog'));if(!Array.isArray(row.actions))throw new DataError('validation','权限动作目录无效');return row.actions.map(value=>{const action=object(value);if(action.domain!=='platform'&&action.domain!=='business')throw new DataError('validation','权限域无效');return {domain:action.domain,action:text(action.action),resource_type:text(action.resource_type)};});}
  async rolePolicies(kind:RoleKind,roleId:string):Promise<RolePolicies>{return policies(await this.request('/role-policies/'+kind+'/'+platformId(roleId)),kind,roleId);}
  async replaceRolePolicies(kind:RoleKind,roleId:string,expectedVersion:number,rules:PolicyInput[]):Promise<RolePolicies>{return policies(await this.request('/role-policies/'+kind+'/'+platformId(roleId),'PUT',{expected_version:version(expectedVersion),policies:rules.map(policyInput)}),kind,roleId);}
}
export const access=new AccessService(import.meta.env.VITE_API_BASE_URL??'/api');
