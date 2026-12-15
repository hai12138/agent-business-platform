import {DataError,HttpResponseError} from './contracts';

export interface CredentialTarget {id:string;revision:number;selected_revision:number;disabled:boolean;configuration:{environment:'TEST'}}
export interface CredentialState {
  registry_id:string;registry_revision:number;credential_reference:string|null;generation:string|null;owner_id:string|null;
  status:'missing'|'available'|'expired'|'revoked'|'unavailable';expires_at:string|null;
  storage:'process_memory'|'encrypted_postgres';test_admission:'unconfigured'|'synthetic'|'provider';
}
export interface ConnectionTest {
  id:string;registry_id:string;registry_revision:number;credential_generation:string;
  status:'accepted'|'passed'|'failed'|'unknown'|'blocked';evidence_kind:null|'synthetic_transport'|'real_provider';provider_completion_id?:string;failure_code?:string;failure_detail?:string;measured_dimensions?:number;code:'connection_test_denied'|'connection_test_failed'|'connection_test_unknown'|null;
  attempt_count:0|1;created_at:string;completed_at:string|null;
}
interface Transport {request(path:string,method?:string,body?:unknown):Promise<unknown>}
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const invalid=()=>new DataError('validation','凭据服务响应无效；未采用该结果');
const validId=(v:unknown):v is string=>typeof v==='string'&&uuid.test(v);
const timestamp=(v:unknown):v is string=>typeof v==='string'&&/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:\d\d)$/.test(v)&&Number.isFinite(Date.parse(v));
function object(value:unknown,keys:readonly string[]):Record<string,unknown>{
  if(!value||typeof value!=='object'||Array.isArray(value))throw invalid();
  const row=value as Record<string,unknown>;
  if(Object.keys(row).length!==keys.length||keys.some(key=>!Object.hasOwn(row,key))||Object.keys(row).some(key=>!keys.includes(key)))throw invalid();
  return row;
}
export function credentialTargetAllows(row:CredentialTarget,operation:'read'|'revoke'|'provision'|'test'):boolean{
  return validId(row.id)&&Number.isSafeInteger(row.revision)&&row.revision>=1&&row.selected_revision===row.revision&&typeof row.disabled==='boolean'&&row.configuration.environment==='TEST'&&(!row.disabled||operation==='read'||operation==='revoke');
}
function target(row:CredentialTarget,operation:'read'|'revoke'|'provision'|'test'='read'){
  if(!credentialTargetAllows(row,operation))throw new DataError('validation','请选择当前模型修订；停用模型仅可读取或撤销凭据');
  return '/model-registry/'+row.id;
}
export function readCredentialState(value:unknown,id:string,revision:number):CredentialState{
  const row=object(value,['registry_id','registry_revision','credential_reference','generation','owner_id','status','expires_at','storage','test_admission']);
  if(!validId(id)||row.registry_id!==id||!Number.isSafeInteger(revision)||revision<1||row.registry_revision!==revision||typeof row.storage!=='string'||!['process_memory','encrypted_postgres'].includes(row.storage)||(typeof row.test_admission!=='string'||!['unconfigured','synthetic','provider'].includes(row.test_admission))||(typeof row.status!=='string'||!['missing','available','expired','revoked','unavailable'].includes(row.status)))throw invalid();
  if(row.status==='missing'){
    if(row.generation!==null||row.credential_reference!==null||row.owner_id!==null||row.expires_at!==null)throw invalid();
  }else{
    if(!validId(row.generation)||!validId(row.owner_id)||(row.storage==='encrypted_postgres'?row.expires_at!==null:!timestamp(row.expires_at))||typeof row.credential_reference!=='string')throw invalid();
    const pieces=row.credential_reference.split('/');
    if(pieces.length!==5||pieces[0]!=='credential:'||pieces[1]!==''||pieces[2]!== (row.storage==='encrypted_postgres'?'encrypted':'test-memory')||!validId(pieces[3])||pieces[4]!==row.generation)throw invalid();
  }
  return {...row} as unknown as CredentialState;
}
export function readConnectionTest(value:unknown,id:string,revision:number,generation:string,testId?:string):ConnectionTest{
  const provider=typeof value==='object'&&value!==null&&Object.hasOwn(value,'provider_completion_id');
  const failure=typeof value==='object'&&value!==null&&Object.hasOwn(value,'failure_code');
  const detail=typeof value==='object'&&value!==null&&Object.hasOwn(value,'failure_detail');
  const measured=typeof value==='object'&&value!==null&&Object.hasOwn(value,'measured_dimensions');
  const row=object(value,['id','registry_id','registry_revision','credential_generation','status','evidence_kind','code','attempt_count','created_at','completed_at',...(provider?['provider_completion_id']:[]),...(failure?['failure_code']:[]),...(detail?['failure_detail']:[]),...(measured?['measured_dimensions']:[])]);
  if(measured&&(!Number.isInteger(row.measured_dimensions)||Number(row.measured_dimensions)<1||Number(row.measured_dimensions)>65536||row.status!=='passed'))throw invalid();
  if(detail&&(!failure||typeof row.failure_detail!=='string'||row.failure_detail.length>300))throw invalid();
  if(failure&&(typeof row.failure_code!=='string'||!/^[a-z][a-z0-9_]{2,79}$/.test(row.failure_code)||!['blocked','failed','unknown'].includes(String(row.status))))throw invalid();
  if(!validId(row.id)||testId!==undefined&&row.id!==testId||!validId(id)||row.registry_id!==id||row.registry_revision!==revision||!Number.isSafeInteger(revision)||revision<1||!validId(generation)||row.credential_generation!==generation||(typeof row.status!=='string'||!['accepted','passed','failed','unknown','blocked'].includes(row.status))||row.evidence_kind!==null&&row.evidence_kind!=='synthetic_transport'&&row.evidence_kind!=='real_provider'||row.code!==null&&(typeof row.code!=='string'||!['connection_test_denied','connection_test_failed','connection_test_unknown'].includes(row.code))||row.attempt_count!==0&&row.attempt_count!==1||!timestamp(row.created_at)||row.completed_at!==null&&!timestamp(row.completed_at))throw invalid();
  if(row.status==='accepted'&&row.completed_at!==null||!['accepted','unknown'].includes(String(row.status))&&row.completed_at===null||row.status==='passed'&&(!['synthetic_transport','real_provider'].includes(String(row.evidence_kind))||row.attempt_count!==1))throw invalid();
  if(provider&&(!validId(row.provider_completion_id)||row.provider_completion_id!==row.id||row.status!=='passed'||row.code!==null)||row.evidence_kind==='real_provider'&&!provider)throw invalid();
  return {...row} as unknown as ConnectionTest;
}
/** Only bounded messages cross the credential UI boundary, including malformed JSON and transport errors. */
export function credentialError(error:unknown):DataError{
  if(error instanceof HttpResponseError&&error.status===503)return new HttpResponseError(503,'unsupported','凭据服务尚未启用或暂不可用；输入已清空，未确认保存或连接');
  if(error instanceof HttpResponseError&&error.reasonCode==='connection_test_busy')return new DataError('conflict','已有测试正在进行，请稍后再试');
  if(error instanceof DataError){
    if(error.code==='permission')return new DataError('permission','当前会话或凭据权限不足；输入已清空，请重新确认权限');
    if(error.code==='conflict')return new DataError('conflict','模型或凭据修订已变化；输入已清空，请读取当前状态后再操作');
    if(error.code==='not_found')return new DataError('not_found','当前凭据或测试记录不可用；请读取当前状态');
    if(error.code==='network')return new DataError('network','请求结果未知；输入已清空，请先读取当前状态，不要重复提交');
  }
  return new DataError('validation','凭据请求未完成或响应无效；输入已清空，请先读取当前状态');
}
function mutationKey(value:string){if(!validId(value))throw invalid();return value;}
function mutationReason(value:string){if(typeof value!=='string'||!value.trim()||value.length>500)throw new DataError('validation','请填写不超过 500 字的说明');return value;}
function currentCredential(row:CredentialTarget,state:CredentialState){
  target(row);readCredentialState(state,row.id,row.revision);
  if(!state.generation||state.status==='missing')throw invalid();
  return state.generation;
}
/** No storage, caching, secret readback, provider URL, retries or implicit POST recovery. */
export class ModelCredentialsClient {
  constructor(private transport:Transport){}
  async state(row:CredentialTarget):Promise<CredentialState>{
    try{
      const result=readCredentialState(await this.transport.request(target(row)+'/credential'),row.id,row.revision);
      if(row.disabled&&result.status==='available')throw invalid();
      return result;
    }catch(error){throw credentialError(error);}
  }
  async provision(row:CredentialTarget,secret:string,reason:string,idempotencyKey:string):Promise<CredentialState>{
    let body:{expected_revision:number;secret:string;reason:string;idempotency_key:string}|undefined;
    try{
      const path=target(row,'provision');
      if(typeof secret!=='string'||!secret||secret.length>4096||/[^!-~]/.test(secret)||reason.includes(secret))throw invalid();
      body={expected_revision:row.revision,secret,reason:mutationReason(reason),idempotency_key:mutationKey(idempotencyKey)};
      const result=readCredentialState(await this.transport.request(path+'/credential','POST',body),row.id,row.revision+1);
      if(!['available','expired','unavailable'].includes(result.status))throw invalid();
      return result;
    }catch(error){throw credentialError(error);}finally{if(body)body.secret='';}
  }
  async revoke(row:CredentialTarget,state:CredentialState,reason:string,idempotencyKey:string):Promise<CredentialState>{
    try{
      const generation=currentCredential(row,state);
      const result=readCredentialState(await this.transport.request(target(row,'revoke')+'/credential/revoke','POST',{expected_revision:row.revision,generation,reason:mutationReason(reason),idempotency_key:mutationKey(idempotencyKey)}),row.id,row.revision+1);
      if(result.status!=='revoked'||result.generation!==generation||result.credential_reference!==state.credential_reference)throw invalid();
      return result;
    }catch(error){throw credentialError(error);}
  }
  async startTest(row:CredentialTarget,state:CredentialState,idempotencyKey:string):Promise<ConnectionTest>{
    try{
      const generation=currentCredential(row,state);target(row,'test');
      if(state.status!=='available'||!['synthetic','provider'].includes(state.test_admission))throw invalid();
      return readConnectionTest(await this.transport.request(target(row)+'/connection-tests','POST',{expected_revision:row.revision,credential_generation:generation,idempotency_key:mutationKey(idempotencyKey)}),row.id,row.revision,generation);
    }catch(error){throw credentialError(error);}
  }
  async test(row:CredentialTarget,state:CredentialState,testId:string):Promise<ConnectionTest>{
    try{
      const generation=currentCredential(row,state);if(!validId(testId))throw invalid();
      return readConnectionTest(await this.transport.request(target(row)+'/connection-tests/'+testId),row.id,row.revision,generation,testId);
    }catch(error){throw credentialError(error);}
  }
}
