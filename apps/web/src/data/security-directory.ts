import {accessToken,platformId,type MemoryAccessToken} from './access';
import {DataError} from './contracts';
import {HttpRepository} from './http';

export type OrganizationStatus='enabled'|'disabled'|'archived';
export interface DirectoryPage<T>{items:T[];next_offset:number|null}
export interface DirectoryWindow{limit:number;offset:number}
export interface HumanUser {id:string;status:'enabled'|'disabled'|'deleted';principal_kind:'human';created_at:string;updated_at:string}
export interface IdentityProvider {id:string;name:string;issuer:string;status:'enabled'|'disabled';created_at:string;updated_at:string}
export interface HumanIdentityBinding {id:string;platform_user_id:string;identity_provider_id:string;subject:string;status:'enabled'|'unbound';created_at:string;unbound_at:string|null}
export interface Organization {id:string;name:string;code:string;status:OrganizationStatus;created_at:string;updated_at:string}
export interface OrganizationUnit extends Organization {organization_id:string;parent_id:string|null;sort_order:number;leader_user_id?:string|null}
export interface HumanMembership {id:string;platform_user_id:string;organization_unit_id:string;membership_type:string;status:'active'|'inactive';is_primary:boolean;effective_from:string;effective_to:string|null;created_at:string;updated_at:string}
export interface PlatformAccount {platform_user_id:string;username:string|null;enabled:boolean|null;binding_id:string|null;managed:boolean;available:boolean}
export interface CreatedAccount {platform_user_id:string;username:string;binding_id:string}
export interface PersonDeleteResult {status:'deleted';keycloak_synced:boolean;ended_memberships:number;revoked_business_roles:number;revoked_platform_roles:number}
export interface RemovalOutcome {outcome:'deleted'|'archived'}
export interface AccountStatusResult {status:'enabled'|'disabled';keycloak_synced:boolean}
export interface PersonCreateInput {name:string;username:string;phone:string;email:string|null;password?:string;existing_username?:string}
export interface PersonOrganization {organization_unit_id:string;unit_name:string;organization_name:string;is_primary:boolean}
export interface PersonItem {platform_user_id:string;name:string|null;username:string|null;phone:string|null;email:string|null;status:'enabled'|'disabled'|'deleted';created_at:string;organizations:PersonOrganization[];account_type?:AccountType}
export type AccountType='super_admin'|'admin'|'member';
export const accountTypeLabels:Record<AccountType,string>={super_admin:'超级管理员',admin:'管理员',member:'普通用户'};
export interface PeoplePage {items:PersonItem[];total:number;limit:number;offset:number}
export interface PeopleQuery {query?:string;status?:'enabled'|'disabled'|'deleted';limit:number;offset:number;unit_id?:string;include_descendants?:boolean;unassigned?:boolean;organization_id?:string}
export const directoryOffsetLimit=10000;
export const initialDirectoryWindow:DirectoryWindow={limit:50,offset:0};
const invalid=()=>new DataError('validation','目录响应不符合公开合同，请重新读取');
function withOptional(value:unknown,keys:string[],optional:string[]):string[]{return value&&typeof value==='object'&&!Array.isArray(value)?[...keys,...optional.filter(key=>Object.hasOwn(value as object,key))]:keys;}
function closed(value:unknown,keys:string[]):Record<string,unknown>{
 if(!value||typeof value!=='object'||Array.isArray(value))throw invalid();
 const row=value as Record<string,unknown>;
 if(Object.keys(row).length!==keys.length||keys.some(key=>!Object.hasOwn(row,key)))throw invalid();
 return row;
}
function text(value:unknown):string{if(typeof value!=='string')throw invalid();return value;}
function time(value:unknown):string{const result=text(value);if(!Number.isFinite(Date.parse(result)))throw invalid();return result;}
function nullableTime(value:unknown):string|null{return value===null?null:time(value);}
function status<T extends string>(value:unknown,allowed:readonly T[]):T{if(!allowed.includes(value as T))throw invalid();return value as T;}
const organizationKeys=['id','name','code','status','created_at','updated_at'];
function organizationFields(row:Record<string,unknown>):Organization{return {id:platformId(row.id),name:text(row.name),code:text(row.code),status:status(row.status,['enabled','disabled','archived']),created_at:time(row.created_at),updated_at:time(row.updated_at)};}
function organization(value:unknown):Organization{return organizationFields(closed(value,organizationKeys));}
function unit(value:unknown,organizationId:string):OrganizationUnit{
 const row=closed(value,withOptional(value,[...organizationKeys,'organization_id','parent_id','sort_order'],['leader_user_id']));
 if(row.organization_id!==organizationId||typeof row.sort_order!=='number'||!Number.isSafeInteger(row.sort_order))throw invalid();
 return {...organizationFields(row),organization_id:platformId(row.organization_id),parent_id:row.parent_id===null?null:platformId(row.parent_id),sort_order:row.sort_order,...(Object.hasOwn(row,'leader_user_id')?{leader_user_id:typeof row.leader_user_id==='string'?platformId(row.leader_user_id):null}:{})};
}
function human(value:unknown):HumanUser{const row=closed(value,['id','status','principal_kind','created_at','updated_at']);if(row.principal_kind!=='human')throw invalid();return {id:platformId(row.id),status:status(row.status,['enabled','disabled','deleted']),principal_kind:'human',created_at:time(row.created_at),updated_at:time(row.updated_at)};}
function provider(value:unknown):IdentityProvider{const row=closed(value,['id','name','issuer','status','created_at','updated_at']);return {id:platformId(row.id),name:text(row.name),issuer:text(row.issuer),status:status(row.status,['enabled','disabled']),created_at:time(row.created_at),updated_at:time(row.updated_at)};}
function binding(value:unknown,userId:string):HumanIdentityBinding{
 const row=closed(value,['id','platform_user_id','identity_provider_id','subject','status','created_at','unbound_at']);if(row.platform_user_id!==userId)throw invalid();
 return {id:platformId(row.id),platform_user_id:platformId(row.platform_user_id),identity_provider_id:platformId(row.identity_provider_id),subject:text(row.subject),status:status(row.status,['enabled','unbound']),created_at:time(row.created_at),unbound_at:nullableTime(row.unbound_at)};
}
function membership(value:unknown,userId:string):HumanMembership{
 const row=closed(value,['id','platform_user_id','organization_unit_id','membership_type','status','is_primary','effective_from','effective_to','created_at','updated_at']);
 if(row.platform_user_id!==userId||typeof row.is_primary!=='boolean')throw invalid();
 return {id:platformId(row.id),platform_user_id:platformId(row.platform_user_id),organization_unit_id:platformId(row.organization_unit_id),membership_type:text(row.membership_type),status:status(row.status,['active','inactive']),is_primary:row.is_primary,effective_from:time(row.effective_from),effective_to:nullableTime(row.effective_to),created_at:time(row.created_at),updated_at:time(row.updated_at)};
}
function account(value:unknown,userId:string):PlatformAccount{
 const row=closed(value,['platform_user_id','username','enabled','binding_id','managed','available']);
 if(row.platform_user_id!==userId||typeof row.managed!=='boolean'||typeof row.available!=='boolean'||(row.enabled!==null&&typeof row.enabled!=='boolean'))throw invalid();
 const username=row.username===null?null:text(row.username),bindingId=row.binding_id===null?null:platformId(row.binding_id),available=row.available as boolean,managed=row.managed as boolean,enabled=row.enabled as boolean|null;
 if(available&&(username===null||enabled===null||bindingId===null))throw invalid();
 if(!available&&(username!==null||enabled!==null||managed))throw invalid();
 return {platform_user_id:userId,username,enabled,binding_id:bindingId,managed,available};
}
function createdAccount(value:unknown):CreatedAccount{
 const row=closed(value,['platform_user_id','username','binding_id']);
 if(typeof row.username!=='string'||!row.username.trim())throw invalid();
 return {platform_user_id:platformId(row.platform_user_id),username:row.username,binding_id:platformId(row.binding_id)};
}
function nullableText(value:unknown):string|null{return value===null?null:text(value);}
function personOrganization(value:unknown):PersonOrganization{
 const row=closed(value,['organization_unit_id','unit_name','organization_name','is_primary']);
 if(typeof row.is_primary!=='boolean')throw invalid();
 return {organization_unit_id:platformId(row.organization_unit_id),unit_name:text(row.unit_name),organization_name:text(row.organization_name),is_primary:row.is_primary};
}
function personItem(value:unknown):PersonItem{
 const row=closed(value,withOptional(value,['platform_user_id','name','username','phone','email','status','created_at','organizations'],['account_type']));
 if(!Array.isArray(row.organizations))throw invalid();
 return {platform_user_id:platformId(row.platform_user_id),name:nullableText(row.name),username:nullableText(row.username),phone:nullableText(row.phone),email:nullableText(row.email),status:status(row.status,['enabled','disabled','deleted']),created_at:time(row.created_at),organizations:row.organizations.map(personOrganization),...(Object.hasOwn(row,'account_type')?{account_type:status(row.account_type,['super_admin','admin','member']) as AccountType}:{})};
}
function peoplePage(value:unknown,limit:number,offset:number):PeoplePage{
 const row=closed(value,['items','total','limit','offset']);
 if(row.limit!==limit||row.offset!==offset||typeof row.total!=='number'||!Number.isSafeInteger(row.total)||row.total<0||!Array.isArray(row.items))throw invalid();
 const items=row.items.map(personItem);
 if(items.length>limit||new Set(items.map(item=>item.platform_user_id)).size!==items.length)throw invalid();
 const expected=offset<row.total?Math.min(limit,row.total-offset):0;
 if(items.length!==expected)throw invalid();
 return {items,total:row.total,limit,offset};
}
const accountUsernamePattern=/^[a-z0-9][a-z0-9._@-]{0,254}$/;
export function validAccountUsername(value:string):boolean{return accountUsernamePattern.test(value.trim())&&value.trim()!=='admin';}
export function validLoginUsername(value:string):boolean{return accountUsernamePattern.test(value.trim());}
export function validAccountPassword(value:string):boolean{return typeof value==='string'&&value.length>=8&&value.length<=128&&!Array.from(value).some(char=>{const code=char.codePointAt(0)??0;return code<32||code===127;});}
export function validAccountPhone(value:string):boolean{return /^\+?[0-9]{7,15}$/.test(value.trim());}
function accountUsername(value:string):string{const result=value.trim();if(!validAccountUsername(result))throw new DataError('validation','登录账号无效');return result;}
function loginUsername(value:string):string{const result=value.trim();if(!validLoginUsername(result))throw new DataError('validation','登录账号无效');return result;}
function accountPassword(value:string):string{if(!validAccountPassword(value))throw new DataError('validation','密码须为 8–128 位且不含控制字符');return value;}
function accountPhone(value:string):string{const result=value.trim();if(!validAccountPhone(result))throw new DataError('validation','手机号须为 7–15 位数字');return result;}
function rows<T extends {id:string}>(value:unknown,parse:(value:unknown)=>T):T[]{
 if(!Array.isArray(value))throw invalid();const result=value.map(parse);if(new Set(result.map(row=>row.id)).size!==result.length)throw invalid();return result;
}
export function directoryQuery(window:DirectoryWindow=initialDirectoryWindow):string{
 if(!Number.isSafeInteger(window.limit)||window.limit<1||window.limit>100||!Number.isSafeInteger(window.offset)||window.offset<0||window.offset>directoryOffsetLimit)throw new DataError('validation','目录窗口超出允许范围，请从首页重新读取');
 return '?limit='+window.limit+'&offset='+window.offset;
}
export function directoryCanContinue(page:DirectoryPage<unknown>):boolean{return page.next_offset!==null&&page.next_offset<=directoryOffsetLimit;}
function page<T extends {id:string}>(value:unknown,window:DirectoryWindow,parse:(value:unknown)=>T):DirectoryPage<T>{
 const result=closed(value,['items','next_offset']),next=result.next_offset;
 if(next!==null&&(typeof next!=='number'||!Number.isSafeInteger(next)||next!==window.offset+window.limit))throw invalid();
 const items=rows(result.items,parse);if(items.length>window.limit||next!==null&&items.length!==window.limit)throw invalid();
 return {items,next_offset:next as number|null};
}
function required(value:string):string{if(!value.trim())throw new DataError('validation','名称和编码不能为空');return value.trim();}

/** Public platform DTOs only. No provider lookup, inferred profile, grants or preview fallback. */
export class SecurityDirectoryClient {
 constructor(private http:Pick<HttpRepository,'request'>=new HttpRepository(import.meta.env.VITE_API_BASE_URL??'/api'),private token:MemoryAccessToken=accessToken){}
 private async request(path:string,method='GET',body?:unknown):Promise<unknown>{
  const generation=this.token.sessionSnapshot();if(!this.token.read())throw new DataError('permission','会话已过期，请重新登录');
  const result=await this.http.request(path,method,body);
  if(generation!==this.token.sessionSnapshot()||!this.token.read())throw new DataError('permission','会话已变化，请重新读取');
  return result;
 }
 private changed<T>(value:T):T{this.token.recheck();return value;}
 async users():Promise<HumanUser[]>{return rows(await this.request('/platform-users'),human);}
 async user(id:string):Promise<HumanUser>{const result=human(await this.request('/platform-users/'+platformId(id)));if(result.id!==id)throw invalid();return result;}
 async createUser():Promise<HumanUser>{const result=human(await this.request('/platform-users','POST'));if(result.status!=='enabled')throw invalid();return this.changed(result);}
 async createPerson(input:PersonCreateInput):Promise<CreatedAccount>{
  const base={name:required(input.name),phone:accountPhone(input.phone),email:input.email===null||!input.email.trim()?null:required(input.email)};
  const hasPassword=input.password!==undefined&&input.password!==null,hasExisting=input.existing_username!==undefined&&input.existing_username!==null;
  if(hasPassword===hasExisting)throw new DataError('validation','请填写初始密码或已有登录账号其中之一');
  let body:Record<string,unknown>,expected:string;
  if(hasPassword){
   const username=accountUsername(input.username);
   body={...base,username,password:accountPassword(input.password??'')};expected=username;
  }else{
   const username=loginUsername(input.username),login=loginUsername(input.existing_username??'');
   body={...base,username,existing_username:login};expected=login;
  }
  const result=createdAccount(await this.request('/people','POST',body));
  if(result.username!==expected)throw invalid();
  return this.changed(result);
 }
 async people(query:PeopleQuery):Promise<PeoplePage>{
  if(!Number.isSafeInteger(query.limit)||query.limit<1||query.limit>100||!Number.isSafeInteger(query.offset)||query.offset<0||query.offset>directoryOffsetLimit)throw new DataError('validation','目录窗口超出允许范围，请从首页重新读取');
  if(query.status!==undefined&&query.status!=='enabled'&&query.status!=='disabled'&&query.status!=='deleted')throw new DataError('validation','人员状态筛选无效');
  const needle=(query.query??'').trim();
  if(needle.length>256)throw new DataError('validation','搜索内容过长');
  let path='/people?limit='+query.limit+'&offset='+query.offset;
  if(needle)path+='&query='+encodeURIComponent(needle);
  if(query.status!==undefined)path+='&status='+query.status;
  if([query.unassigned===true,query.unit_id!==undefined,query.organization_id!==undefined].filter(Boolean).length>1)throw new DataError('validation','部门筛选无效');
  if(query.unit_id!==undefined)path+='&unit_id='+platformId(query.unit_id)+'&include_descendants='+(query.include_descendants===false?'false':'true');
  if(query.organization_id!==undefined)path+='&organization_id='+platformId(query.organization_id);
  if(query.unassigned)path+='&unassigned=true';
  return peoplePage(await this.request(path),query.limit,query.offset);
 }
 async accountType(userId:string):Promise<AccountType>{const row=closed(await this.request('/platform-users/'+platformId(userId)+'/account-type'),['account_type']);return status(row.account_type,['super_admin','admin','member']) as AccountType;}
 async setAccountType(userId:string,type:'admin'|'member'):Promise<AccountType>{const row=closed(await this.request('/platform-users/'+platformId(userId)+'/account-type','PUT',{account_type:type}),['account_type']);const result=status(row.account_type,['super_admin','admin','member']) as AccountType;if(result!==type)throw invalid();return result;}
 async account(userId:string):Promise<PlatformAccount>{return this.request('/platform-users/'+platformId(userId)+'/account').then(value=>account(value,userId));}
 async resetPassword(userId:string,password:string):Promise<void>{await this.request('/platform-users/'+platformId(userId)+'/account/password','PUT',{password:accountPassword(password)});this.changed(undefined);}
 async setAccountStatus(userId:string,enabled:boolean):Promise<AccountStatusResult>{
  if(typeof enabled!=='boolean')throw new DataError('validation','账号状态无效');
  const result=closed(await this.request('/platform-users/'+platformId(userId)+'/account/status','PUT',{enabled}),['status','keycloak_synced']);
  if(typeof result.keycloak_synced!=='boolean')throw invalid();
  const value={status:status(result.status,['enabled','disabled']),keycloak_synced:result.keycloak_synced};
  if(value.status!==(enabled?'enabled':'disabled'))throw invalid();
  return this.changed(value);
 }
 async deletePerson(userId:string):Promise<PersonDeleteResult>{
  const result=closed(await this.request('/platform-users/'+platformId(userId),'DELETE'),['status','keycloak_synced','ended_memberships','revoked_business_roles','revoked_platform_roles']);
  const count=(value:unknown)=>{if(typeof value!=='number'||!Number.isSafeInteger(value)||value<0)throw invalid();return value;};
  if(result.status!=='deleted'||typeof result.keycloak_synced!=='boolean')throw invalid();
  return this.changed({status:'deleted' as const,keycloak_synced:result.keycloak_synced,ended_memberships:count(result.ended_memberships),revoked_business_roles:count(result.revoked_business_roles),revoked_platform_roles:count(result.revoked_platform_roles)});
 }
 async removeUnit(unitId:string):Promise<RemovalOutcome>{return this.removal('/organization-units/'+platformId(unitId)+'/remove');}
 async removeOrganization(organizationId:string):Promise<RemovalOutcome>{return this.removal('/organizations/'+platformId(organizationId)+'/remove');}
 private async removal(path:string):Promise<RemovalOutcome>{const result=closed(await this.request(path,'POST',{}),['outcome']);return this.changed({outcome:status(result.outcome,['deleted','archived'])});}
 async linkAccount(userId:string,username:string):Promise<HumanIdentityBinding>{
  const result=binding(await this.request('/platform-users/'+platformId(userId)+'/account/link','POST',{username:loginUsername(username)}),platformId(userId));
  if(result.status!=='enabled'||result.unbound_at!==null)throw invalid();
  return this.changed(result);
 }
 async setUserStatus(id:string,value:HumanUser['status']):Promise<HumanUser>{const result=human(await this.request('/platform-users/'+platformId(id),'PATCH',{status:status(value,['enabled','disabled'])}));if(result.id!==id||result.status!==value)throw invalid();return this.changed(result);}
 async providers(window:DirectoryWindow=initialDirectoryWindow):Promise<DirectoryPage<IdentityProvider>>{return page(await this.request('/identity-providers'+directoryQuery(window)),window,provider);}
 async bindings(userId:string,window:DirectoryWindow=initialDirectoryWindow):Promise<DirectoryPage<HumanIdentityBinding>>{return page(await this.request('/platform-users/'+platformId(userId)+'/identity-bindings'+directoryQuery(window)),window,value=>binding(value,userId));}
 async bindIdentity(user:HumanUser,source:IdentityProvider,subject:string):Promise<HumanIdentityBinding>{
  const target=human(user),origin=provider(source);
  if(target.status!=='enabled'||origin.status!=='enabled'||!origin.issuer.trim()||typeof subject!=='string'||!subject.trim())throw new DataError('validation','请选择启用人员、启用身份源并填写已核实的来源内主体标识');
  const result=binding(await this.request('/platform-users/'+target.id+'/identity-bindings','POST',{issuer:origin.issuer,subject}),target.id);
  if(result.identity_provider_id!==origin.id||result.subject!==subject||result.status!=='enabled'||result.unbound_at!==null)throw invalid();
  return this.changed(result);
 }
 async organizations(window:DirectoryWindow=initialDirectoryWindow):Promise<DirectoryPage<Organization>>{return page(await this.request('/organizations'+directoryQuery(window)),window,organization);}
 async roots(organizationId:string,window:DirectoryWindow=initialDirectoryWindow):Promise<DirectoryPage<OrganizationUnit>>{
  return page(await this.request('/organizations/'+platformId(organizationId)+'/units'+directoryQuery(window)),window,value=>{const result=unit(value,organizationId);if(result.parent_id!==null)throw invalid();return result;});
 }
 async descendants(organizationId:string,unitId:string):Promise<OrganizationUnit[]>{platformId(organizationId);return rows(await this.request('/organization-units/'+platformId(unitId)+'/descendants'),value=>{const result=unit(value,platformId(organizationId));if(result.id===unitId)throw invalid();return result;});}
 async memberships(userId:string):Promise<HumanMembership[]>{return rows(await this.request('/platform-users/'+platformId(userId)+'/organization-memberships'),value=>membership(value,userId));}
 async createOrganization(name:string,code:string):Promise<Organization>{const body={name:required(name),code:required(code)};const result=organization(await this.request('/organizations','POST',body));if(result.name!==body.name||result.code!==body.code||result.status!=='enabled')throw invalid();return this.changed(result);}
 async setOrganizationStatus(id:string,value:OrganizationStatus):Promise<Organization>{const result=organization(await this.request('/organizations/'+platformId(id),'PATCH',{status:status(value,['enabled','disabled','archived'])}));if(result.id!==id||result.status!==value)throw invalid();return this.changed(result);}
 async createUnit(organizationId:string,name:string,code:string,parentId:string|null,sortOrder:number):Promise<OrganizationUnit>{
  if(!Number.isSafeInteger(sortOrder))throw new DataError('validation','排序值必须是整数');
  const body={name:required(name),code:required(code),parent_id:parentId===null?null:platformId(parentId),sort_order:sortOrder};
  const result=unit(await this.request('/organizations/'+platformId(organizationId)+'/units','POST',body),organizationId);
  if(result.parent_id!==parentId||result.name!==body.name||result.code!==body.code||result.sort_order!==sortOrder||result.status!=='enabled')throw invalid();return this.changed(result);
 }
 async setUnitLeader(row:OrganizationUnit,userId:string|null):Promise<OrganizationUnit>{platformId(row.organization_id);const result=unit(await this.request('/organization-units/'+platformId(row.id)+'/leader','PUT',{user_id:userId===null?null:platformId(userId)}),row.organization_id);if(result.id!==row.id||(result.leader_user_id??null)!==userId)throw invalid();return this.changed(result);}
 async setUnitStatus(row:OrganizationUnit,value:OrganizationStatus):Promise<OrganizationUnit>{platformId(row.organization_id);const result=unit(await this.request('/organization-units/'+platformId(row.id)+'/lifecycle','PATCH',{status:status(value,['enabled','disabled','archived'])}),row.organization_id);if(result.id!==row.id||result.status!==value)throw invalid();return this.changed(result);}
 async moveUnit(row:OrganizationUnit,parentId:string|null):Promise<OrganizationUnit>{
  platformId(row.organization_id);if(parentId===row.id)throw new DataError('validation','组织单元不能移动到自身');
  const result=unit(await this.request('/organization-units/'+platformId(row.id)+'/parent','PATCH',{parent_id:parentId===null?null:platformId(parentId)}),row.organization_id);
  if(result.id!==row.id||result.parent_id!==parentId)throw invalid();return this.changed(result);
 }
}
export const securityDirectory=new SecurityDirectoryClient();
