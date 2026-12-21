import {hasMessageText,hasValidationText,readMessageText,readValidationText} from './validation-text';
import { dispositionFileName } from '../features/attachment-files';
import { tenantSelection } from './tenant-selection';
import { BusinessModelingRepository } from './business-api';
import { IntegrationRepository } from './integration-api';
import { DataError, HttpResponseError, inProgressCodes, knowledgeSetupCodes, modelDeleteCodes, releaseConflictCodes, runtimeReasonCodes, type HttpReasonCode, type Module, type RecordInput, type RecordModel, type Repository } from './contracts';
import { accessToken,platformId,type MemoryAccessToken } from './access';
type FetchPort = typeof fetch;
/** A refusal reason is optional evidence, not unbounded server text. */
export const BUSY_TEXT = '平台服务暂时无法连接（可能正忙），请稍后重试';
async function denialReason(response:Response,path:string):Promise<{reason?:HttpReasonCode;openTasks?:number}>{
  const accountRoute=path==='/people'||/^\/platform-users\/[^/]+\/account(?:-type)?(?:\/|$)/.test(path);
  const invokeRoute=/^\/model-registry\/[^/]+\/connection-tests\/invoke$/.test(path);
  const peopleRoute=/^\/platform-users\/[^/]+(?:\/account(?:-type|\/status)?)?$/.test(path);
  const tenantCodes:readonly string[]=response.status===403?['tenant_not_allowed']:response.status===409?['tenant_selection_required','cross_tenant_reference']:[];
  const allowedByRoute:readonly string[]=response.status===403?['analyst_scope_denied','access_denied',...(peopleRoute?['super_admin_required','administrator_required']:[]),...(invokeRoute?['provider_egress_denied']:[])]:response.status===404?accountRoute?['account_not_found']:[]:response.status===409?(path==='/knowledge-setup'?knowledgeSetupCodes:/^\/businesses\/[^/]+\/data-access$/.test(path)?['data_access_requires_frozen_version']:path.startsWith('/release-center/')?releaseConflictCodes:accountRoute?['account_username_exists','account_binding_unconfirmed','last_administrator','account_role_unavailable','super_admin_protected','cannot_operate_on_self']:/^\/organization-memberships\/[^/]+\/(?:end|transfer|primary)$/.test(path)?['membership_not_active','primary_membership_changed']:/^\/organization(?:s|-units)\/[^/]+\/remove$/.test(path)?['unit_has_children','unit_has_active_members','organization_has_units']:/^\/platform-users\/[^/]+$/.test(path)?['cannot_delete_self','last_installation_admin','person_has_open_tasks','person_already_deleted','super_admin_protected','cannot_operate_on_self']:path.startsWith('/platform-users/')?['last_administrator']:/^\/model-registry\/[^/]+\/delete$/.test(path)?modelDeleteCodes:path.startsWith('/model-registry/')?['connection_test_busy']:path.startsWith('/business-capability-publications')?['authoritative_dependencies_required']:/^\/business-instances\/[^/]+\/(?:terminate|attachments)/.test(path)?runtimeReasonCodes:/(?:\/routing-evaluations|\/routing-case-generations|\/repairs)(?:\/|$)/.test(path)?inProgressCodes:[]):response.status===422&&(path.startsWith('/human-tasks/')||path.startsWith('/business-capability-publications')||path==='/business-instances')?runtimeReasonCodes:response.status===503?[...(accountRoute?['identity_admin_unavailable']:[]),'identity_provider_unavailable']:[];
  const allowed:readonly string[]=[...tenantCodes,...allowedByRoute];
  const none={};
  if(!allowed.length||response.headers.get('Content-Type')?.split(';')[0].trim().toLowerCase()!=='application/json'||!response.body)return none;
  const length=response.headers.get('Content-Length');if(length!==null&&(!/^\d+$/.test(length)||Number(length)>1024))return none;
  const reader=response.body.getReader();let timer:ReturnType<typeof setTimeout>|undefined;
  const read=async():Promise<{reason?:HttpReasonCode;openTasks?:number}>=>{
    try{let text='',bytes=0;const decoder=new TextDecoder('utf-8',{fatal:true});
      for(;;){const next=await reader.read();if(next.done)break;bytes+=next.value.byteLength;if(bytes>1024)return none;text+=decoder.decode(next.value,{stream:true});}
      text+=decoder.decode();const value:unknown=JSON.parse(text);
      if(!value||typeof value!=='object'||Array.isArray(value)||!Object.hasOwn(value,'code'))return none;
      const row=value as Record<string,unknown>,code=row.code;
      if(typeof code==='string'&&allowed.includes(code)){const tasks=row.open_tasks;return {reason:code as HttpReasonCode,openTasks:code==='person_has_open_tasks'&&typeof tasks==='number'&&Number.isSafeInteger(tasks)&&tasks>0?tasks:undefined};}
      const detail=row.detail;return typeof detail==='string'&&allowed.includes(detail)?{reason:detail as HttpReasonCode}:none;
    }catch{return none;}
  };
  try{return await Promise.race([read(),new Promise<{reason?:HttpReasonCode;openTasks?:number}>(resolve=>{timer=setTimeout(()=>resolve(none),200);})]);}
  finally{if(timer)clearTimeout(timer);void reader.cancel().catch(()=>undefined);}
}
/** A caller's own abort rejects only that caller; the shared request continues. */
function raceCallerAbort<T>(pending:Promise<T>,signal:AbortSignal|undefined):Promise<T>{
  if(signal===undefined)return pending;
  if(signal.aborted)return Promise.reject(new DataError('network','连接失败，请检查服务后重试'));
  return new Promise<T>((resolve,reject)=>{
    const onAbort=()=>reject(new DataError('network','连接失败，请检查服务后重试'));
    signal.addEventListener('abort',onAbort,{once:true});
    void pending.then(value=>{signal.removeEventListener('abort',onAbort);resolve(value);},reason=>{signal.removeEventListener('abort',onAbort);reject(reason);});
  });
}
export interface RequestOptions {timeoutMs?:number;onSlow?:()=>void}
/** Interactive actions wait 60 s; background polling passes a longer budget and a soft slow-response hook. */
export const TENANT_REQUIRED_TEXT='请先在右上角“租户”中选择一个具体组织，再执行此操作。',CROSS_TENANT_TEXT='引用的资源属于其他组织，请切换到对应组织后再操作。';
export const INTERACTIVE_TIMEOUT_MS=60000,BACKGROUND_TIMEOUT_MS=120000,SLOW_NOTICE_MS=15000;
export type RoleModule='platform-roles'|'business-roles';
export interface RoleAssignmentDto {id:string;role_kind:'platform'|'business';platform_user_id:string;role_id:string;status:'active'|'disabled';created_at:string;updated_at:string;revoked_at:string|null}
/** The only fetch boundary. It sends only fields accepted by existing S1 contracts. */
function namedBlob(blob: Blob, disposition: string | null): Blob {
  const name = dispositionFileName(disposition);
  return name ? new File([blob], name, { type: blob.type }) : blob;
}

export class HttpRepository implements Repository {
  readonly businesses=new BusinessModelingRepository(this);
  readonly integrations=new IntegrationRepository(this);
  constructor(private base = '/api', private transport: FetchPort = (input,init)=>fetch(input,init),private token:MemoryAccessToken=accessToken) {}
  private inFlightGets=new Map<string,Promise<unknown>>();
  async request(path: string, method = 'GET', body?: unknown, responseType: 'json'|'blob' = 'json', signal?: AbortSignal, options?: RequestOptions): Promise<unknown> {
    const slow=options?.onSlow?setTimeout(options.onSlow,SLOW_NOTICE_MS):undefined;
    try{return await this.exchange(path,method,body===undefined?undefined:JSON.stringify(body),responseType,signal,undefined,options?.timeoutMs??INTERACTIVE_TIMEOUT_MS);}
    finally{if(slow!==undefined)clearTimeout(slow);}
  }
  async sendEventSpecimen(runId:string,body:string,timestamp:string,signature:string):Promise<unknown>{
    platformId(runId);
    if(!body||new TextEncoder().encode(body).length>1048576||!/^\d{10,12}$/.test(timestamp)||!/^[a-f0-9]{64}$/.test(signature))throw new DataError('validation','签名样本格式无效');
    return this.exchange('/capability-tests/'+runId+'/event','POST',body,'json',undefined,{'X-Event-Timestamp':timestamp,'X-Event-Signature':signature});
  }
  private async exchange(path:string,method:string,body:string|undefined,responseType:'json'|'blob',signal?:AbortSignal,eventHeaders?:{'X-Event-Timestamp':string;'X-Event-Signature':string},timeoutMs=INTERACTIVE_TIMEOUT_MS):Promise<unknown>{
    if(!this.token.checkAvailability())throw new DataError('permission','会话已过期，请重新登录');
    const bearer=this.token.read(),credential=this.token.credentialSnapshot(),epoch=this.token.availabilitySnapshot();
    if(!bearer&&!this.token.checkAvailability())throw new DataError('permission','会话已过期，请重新登录');
    const dedupable=method==='GET'&&body===undefined&&responseType==='json'&&eventHeaders===undefined;
    let result:unknown;
    if(dedupable){
      const key=JSON.stringify([method,this.base+'/v1'+path,credential,epoch,this.token.sessionSnapshot(),tenantSelection.header()??null]);
      let shared=this.inFlightGets.get(key);
      if(shared===undefined){
        shared=this.perform(path,method,body,responseType,AbortSignal.timeout(timeoutMs),eventHeaders,bearer,credential);
        this.inFlightGets.set(key,shared);
        const clear=()=>{if(this.inFlightGets.get(key)===shared)this.inFlightGets.delete(key);};
        void shared.then(clear,clear);
      }
      result=await raceCallerAbort(shared,signal);
    }else{
      result=await this.perform(path,method,body,responseType,signal?AbortSignal.any([signal,AbortSignal.timeout(timeoutMs)]):AbortSignal.timeout(timeoutMs),eventHeaders,bearer,credential);
    }
    if(!this.token.checkAvailability()||epoch!==this.token.availabilitySnapshot())throw new DataError('permission','会话已过期，请重新登录');
    return dedupable?structuredClone(result):result;
  }
  private async perform(path:string,method:string,body:string|undefined,responseType:'json'|'blob',signal:AbortSignal,eventHeaders:undefined|{'X-Event-Timestamp':string;'X-Event-Signature':string},bearer:string,credential:number):Promise<unknown>{
    let response: Response;
    const tenant=tenantSelection.header();
    try { response = await this.transport(this.base + '/v1' + path, { method, credentials: 'omit', redirect:'error', headers: { 'Content-Type': 'application/json',...eventHeaders,...(bearer?{Authorization:'Bearer '+bearer}:{}),...(tenant?{'X-Tenant-Id':tenant}:{}) }, ...(body === undefined ? {} : { body }), signal }); }
    catch (error) { throw new DataError('network', error instanceof Error && error.name === 'TimeoutError' ? '请求超时，平台服务可能正忙，请稍后重试' : '连接失败，请检查服务后重试'); }
    if (response.status === 502 || response.status === 504) throw new DataError('network', BUSY_TEXT);
    if (!response.ok) {if(response.status===401&&bearer&&credential===this.token.credentialSnapshot())this.token.invalidate();const detail=(response.status===422&&hasValidationText(path))||hasMessageText(path,response.status)?response.clone():response;const {reason,openTasks}=await denialReason(response,path);if(response.status===503&&reason==='identity_provider_unavailable')throw new DataError('network','平台暂时无法连接企业身份服务，请稍后重试或联系管理员');if(reason==='tenant_not_allowed')tenantSelection.reset();const detailText=response.status===422&&hasValidationText(path)?await readValidationText(detail):hasMessageText(path,response.status)?await readMessageText(detail):undefined;throw new HttpResponseError(response.status,response.status === 409 ? 'conflict' : response.status === 403 || response.status === 401 ? 'permission' : response.status === 404 ? 'not_found' : 'validation', reason==='tenant_selection_required'?TENANT_REQUIRED_TEXT:reason==='cross_tenant_reference'?CROSS_TENANT_TEXT:detailText??'服务请求失败（' + response.status + '）',reason,openTasks);}
    return response.status === 204 ? undefined : responseType === 'blob' ? namedBlob(await response.blob(), response.headers.get('Content-Disposition')) : await response.json();
  }
  async download(path:string):Promise<Blob>{return await this.request(path,'GET',undefined,'blob') as Blob;}
  async list(module: Module): Promise<RecordModel[]> { if(module==='data-sources'||module==='capabilities')return this.integrations.list(module); if(module==='businesses')return this.businesses.list(); if(module==='users'){const rows=await this.request('/platform-users');if(!Array.isArray(rows))throw new DataError('validation','用户目录响应无效');return rows.map(adaptUser);}if(module==='platform-roles'||module==='business-roles'){const rows=await this.request('/'+module);if(!Array.isArray(rows))throw new DataError('validation','角色目录响应无效');return rows.map(row=>adaptRole(module,row));}throw new DataError('unsupported', '此页面尚未接入真实数据，请使用已开放的业务或资源入口。'); }
  async get(module: Module, id: string): Promise<RecordModel> { if(module==='data-sources'||module==='capabilities')return this.integrations.get(module,id); if(module==='businesses')return this.businesses.get(id); if(module==='platform-roles'||module==='business-roles')return adaptRole(module,await this.request('/'+module+'/'+platformId(id)));if(module==='users')return adaptUser(await this.request('/platform-users/'+platformId(id)));throw new DataError('unsupported', '此详情页面尚未接入真实数据，请从所属业务或资源入口查看。'); }
  async create(module: Module, input: RecordInput): Promise<RecordModel> {
    if(module==='businesses')return this.businesses.create(input);
    const f = input.fields; let path: string; let body: unknown;
    if(module==='platform-roles'||module==='business-roles')return adaptRole(module,await this.request('/'+module,'POST',{name:input.name,code:f.code,description:input.description}));
    switch (module) {
      case 'users': if (input.name || input.description || Object.keys(f).length) throw new DataError('unsupported', '用户资料编辑尚未开放'); path = '/platform-users'; break;
      case 'providers': path = '/identity-providers'; body = { name: input.name, issuer: f.issuer }; break;
      case 'organizations': path = '/organizations'; body = { name: input.name, code: f.code }; break;
      case 'units': path = '/organizations/' + encodeURIComponent(String(f.organization_id)) + '/units'; body = { name: input.name, code: f.code, parent_id: f.parent_id || null, sort_order: Number(f.sort_order ?? 0) }; break;
      case 'bindings': path = '/platform-users/' + encodeURIComponent(String(f.platform_user_id)) + '/identity-bindings'; body = { issuer: f.issuer, subject: f.subject }; break;
      case 'memberships': path = '/organization-memberships'; body = { platform_user_id: f.platform_user_id, organization_unit_id: f.organization_unit_id, membership_type: f.membership_type, is_primary: Boolean(f.is_primary) }; break;
      default: throw new DataError('unsupported', '此操作尚未开放');
    }
    return adapt(module, await this.request(path, 'POST', body));
  }
  async update(record: RecordModel): Promise<RecordModel> { if(record.module==='businesses')return this.businesses.update(record);throw new DataError('unsupported', '此编辑方式尚未开放，请使用页面提供的具体操作。'); }
  async updateMany(records: readonly RecordModel[]): Promise<RecordModel[]> { throw new DataError('unsupported',records.length+' 项资源的联合发布尚未开放'); }
  async commit():Promise<{updated:RecordModel[];created:RecordModel[]}>{throw new DataError('unsupported','联合业务提交尚未开放');}
  async lifecycle(module: 'users' | 'organizations' | 'units', id: string, status: string) {
    const path = module === 'users' ? '/platform-users/' : module === 'organizations' ? '/organizations/' : '/organization-units/';
    return adapt(module, await this.request(path + encodeURIComponent(id) + (module === 'units' ? '/lifecycle' : ''), 'PATCH', { status }));
  }
  async moveUnit(id: string, parentId: string | null) { return adapt('units', await this.request('/organization-units/' + encodeURIComponent(id) + '/parent', 'PATCH', { parent_id: parentId })); }
  async memberships(userId: string) { const result = await this.request('/platform-users/' + encodeURIComponent(userId) + '/organization-memberships'); if (!Array.isArray(result)) throw new DataError('validation', '服务返回的成员关系格式无效'); return result.map(row => adapt('memberships', row)); }
  async hierarchy(id: string, query: 'path' | 'ancestors' | 'descendants') { const result = await this.request('/organization-units/' + encodeURIComponent(id) + '/' + query); if (!Array.isArray(result)) throw new DataError('validation', '组织路径格式无效'); return result.map(row => adapt('units', row)); }
  async resolve(issuer: string, subject: string) { return this.request('/identity-resolutions', 'POST', { iss: issuer, sub: subject }); }
  async externalBinding(source:string,externalId:string,targetId:string,unit:boolean){return this.request('/external-organization-bindings','POST',{source,external_id:externalId,...(unit?{organization_unit_id:targetId}:{organization_id:targetId})});}
  async removeById(module:'bindings'|'units',id:string){await this.request((module==='bindings'?'/identity-bindings/':'/organization-units/')+encodeURIComponent(id),'DELETE');}
  async remove(record: RecordModel) { if (record.module !== 'bindings' && record.module !== 'units') throw new DataError('unsupported', '该资源不支持物理删除'); await this.removeById(record.module,record.id); }
  async roleLifecycle(module:RoleModule,id:string,status:string){if(status!=='enabled'&&status!=='disabled')throw new DataError('validation','角色生命周期无效');return adaptRole(module,await this.request('/'+module+'/'+platformId(id)+'/lifecycle','PATCH',{status:status==='enabled'?'active':'disabled'}));}
  async roleAssignments(module:RoleModule,id:string):Promise<RoleAssignmentDto[]>{const rows=await this.request('/'+module+'/'+platformId(id)+'/assignments');if(!Array.isArray(rows))throw new DataError('validation','角色成员响应无效');return rows.map(row=>assignment(module,id,row));}
  async assignRole(module:RoleModule,id:string,userId:string){return assignment(module,id,await this.request('/'+module+'/'+platformId(id)+'/assignments','POST',{platform_user_id:platformId(userId)}));}
  async revokeRole(module:RoleModule,id:string,assignmentId:string){return assignment(module,id,await this.request('/'+module+'/'+platformId(id)+'/assignments/'+platformId(assignmentId),'DELETE'));}
}
function adaptUser(value:unknown):RecordModel{const result=adapt('users',value);platformId(result.id);if(result.fields.principal_kind!=='human'||!['enabled','disabled'].includes(result.status))throw new DataError('validation','人员响应无效');return result;}
function adaptRole(module:RoleModule,value:unknown):RecordModel{
  const result=adapt(module,value);const kind=module==='platform-roles'?'platform':'business';platformId(result.id);
  if(result.fields.role_kind!==kind||!['active','disabled'].includes(result.status)||typeof result.fields.name!=='string'||typeof result.fields.code!=='string'||typeof result.fields.description!=='string')throw new DataError('validation','角色目录类型或响应无效');
  return {...result,status:result.status==='active'?'enabled':'disabled',description:result.fields.description};
}
function assignment(module:RoleModule,roleId:string,value:unknown):RoleAssignmentDto{
  if(!value||typeof value!=='object')throw new DataError('validation','角色成员响应无效');
  const row=value as Record<string,unknown>;if(row.role_kind!==(module==='platform-roles'?'platform':'business')||row.role_id!==roleId||row.status!=='active'&&row.status!=='disabled'||typeof row.created_at!=='string'||typeof row.updated_at!=='string'||row.revoked_at!==null&&typeof row.revoked_at!=='string')throw new DataError('validation','角色成员响应无效');
  return {id:platformId(row.id),role_kind:module==='platform-roles'?'platform':'business',platform_user_id:platformId(row.platform_user_id),role_id:platformId(row.role_id),status:row.status,created_at:row.created_at,updated_at:row.updated_at,revoked_at:row.revoked_at};
}
function adapt(module: Module, value: unknown): RecordModel {
  if (!value || typeof value !== 'object' || !('id' in value) || typeof value.id !== 'string' || !('status' in value) || typeof value.status !== 'string') throw new DataError('validation', '服务返回的数据格式无效');
  const fields: RecordModel['fields'] = {};
  for (const [key, field] of Object.entries(value)) if (typeof field === 'string' || typeof field === 'number' || typeof field === 'boolean') fields[key] = field;
  return { id: value.id, module, name: typeof fields.name === 'string' ? fields.name : value.id, status: value.status, description: '', revision: 0, updatedAt: String(fields.updated_at ?? fields.created_at ?? ''), source: 'api', fields, links: [] };
}
