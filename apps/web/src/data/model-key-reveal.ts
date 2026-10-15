import {DataError} from './contracts';
import {credentialError,credentialTargetAllows,type CredentialTarget} from './model-credentials';
interface Transport{request(path:string,method?:string,body?:unknown,responseType?:'json'|'blob',signal?:AbortSignal):Promise<unknown>}
export interface KeyRevealStatus{registry_id:string;registry_revision:number;generation:string|null;status:'missing'|'stored'|'revoked'|'expired'|'unavailable';feature_enabled:boolean;reveal_allowed:boolean}
const id=(v:unknown):v is string=>typeof v==='string'&&/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(v);
const invalid=()=>new DataError('validation','无法核对此配置的已保存 Key；请重新打开配置。');
function object(value:unknown,keys:string[]){if(!value||typeof value!=='object'||Array.isArray(value))throw invalid();const row=value as Record<string,unknown>;if(Object.keys(row).length!==keys.length||keys.some(k=>!Object.hasOwn(row,k)))throw invalid();return row;}
function path(row:CredentialTarget){if(!credentialTargetAllows(row,'read'))throw invalid();return '/model-registry/'+row.id+'/credential';}
/** Only explicit reveal returns a transient value. No storage, logging, retry or save coupling. */
export class ModelKeyRevealClient{
 constructor(private transport:Transport){}
 async status(row:CredentialTarget,signal?:AbortSignal):Promise<KeyRevealStatus>{
  try{const v=object(await this.transport.request(path(row)+'/reveal-status','GET',undefined,'json',signal),['registry_id','registry_revision','generation','status','feature_enabled','reveal_allowed']);
   if(v.registry_id!==row.id||v.registry_revision!==row.revision||typeof v.feature_enabled!=='boolean'||typeof v.reveal_allowed!=='boolean'||!['missing','stored','revoked','expired','unavailable'].includes(String(v.status))||(v.generation!==null&&!id(v.generation))||(v.status==='missing')!==(v.generation===null)||v.reveal_allowed&&(!v.feature_enabled||v.status!=='stored'||row.disabled))throw invalid();
   return v as unknown as KeyRevealStatus;
  }catch(e){throw credentialError(e);}
 }
 async reveal(row:CredentialTarget,status:KeyRevealStatus,signal:AbortSignal):Promise<string>{
  try{if(!credentialTargetAllows(row,'provision')||!status.reveal_allowed||status.registry_id!==row.id||status.registry_revision!==row.revision||!id(status.generation)||signal.aborted)throw invalid();
   const v=object(await this.transport.request(path(row)+'/reveal','POST',{expected_revision:row.revision,generation:status.generation,confirmed:true},'json',signal),['registry_id','registry_revision','generation','secret']);
   if(signal.aborted||v.registry_id!==row.id||v.registry_revision!==row.revision||v.generation!==status.generation||typeof v.secret!=='string'||!v.secret.length||v.secret.length>4096||/[^!-~]/.test(v.secret))throw invalid();
   return v.secret;
  }catch(e){throw credentialError(e);}
 }
}
