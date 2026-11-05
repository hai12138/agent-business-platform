import {accessToken,platformId,type MemoryAccessToken} from './access';
import {canonicalCapabilityValue} from './business-capability-authoring';
import {DataError,HttpResponseError} from './contracts';
import type {IdentityProvider} from './security-directory';
interface Transport{request(path:string,method?:string,body?:unknown):Promise<unknown>}
interface Store{getItem(key:string):string|null;setItem(key:string,value:string):void}
export interface ServiceLoginBinding{id:string;service_identity_id:string;identity_provider_id:string;subject:string;status:'enabled'|'unbound';created_at:string;unbound_at:string|null}
export interface ServiceLoginIntent{actor:string;service:string;provider:string;issuer:string;subject:string}
const bad=()=>new DataError('validation','服务登录身份无法核实');
const same=(a:unknown,b:unknown)=>canonicalCapabilityValue(a)===canonicalCapabilityValue(b);
export class ServiceAuthenticationClient{
 private flight=false;
 constructor(private http:Transport,private store:Store,private token:MemoryAccessToken=accessToken){}
 private key(service:string){return 'abp.service-login.v1:'+platformId(service);}
 pending(service:string):ServiceLoginIntent|null{const raw=this.store.getItem(this.key(service));if(!raw)return null;const p=JSON.parse(raw) as ServiceLoginIntent;[p.actor,p.service,p.provider].forEach(platformId);if(p.service!==service||!p.issuer||!p.subject)throw bad();return p;}
 private save(service:string,value:ServiceLoginIntent|null){const raw=value?JSON.stringify(value):'';this.store.setItem(this.key(service),raw);if(this.store.getItem(this.key(service))!==raw)throw bad();}
 private async request(path:string,method='GET',body?:unknown){if(!this.token.checkAvailability())throw bad();const stamp=this.token.sessionSnapshot()+':'+this.token.availabilitySnapshot(),result=await this.http.request(path,method,body);if(!this.token.checkAvailability()||stamp!==this.token.sessionSnapshot()+':'+this.token.availabilitySnapshot())throw bad();return result;}
 private parse(value:unknown,service:string):ServiceLoginBinding{const v=value as ServiceLoginBinding;if(!v||typeof v!=='object'||v.service_identity_id!==service||!['enabled','unbound'].includes(v.status)||!v.subject)throw bad();platformId(v.id);platformId(v.identity_provider_id);return v;}
 async rows(service:string){const values=await this.request('/service-identities/'+platformId(service)+'/identity-bindings');if(!Array.isArray(values))throw bad();return values.map(v=>this.parse(v,service));}
 private async actor(){const a=await this.request('/access/session') as {subject_id:string;subject_type:string};if(a.subject_type!=='human')throw bad();return platformId(a.subject_id);}
 async bind(service:string,provider:IdentityProvider,subject:string){
  if(this.flight||this.pending(service))throw bad();subject=subject.trim();if(!subject||subject.length>4096||subject.includes('\0')||provider.status!=='enabled'||typeof provider.issuer!=='string')throw bad();
  this.flight=true;let p:ServiceLoginIntent|undefined;
  try{p={actor:await this.actor(),service:platformId(service),provider:platformId(provider.id),issuer:provider.issuer,subject};this.save(service,p);
   const result=this.parse(await this.request('/service-identities/'+service+'/identity-bindings','POST',{issuer:p.issuer,subject}),service);
   if(result.identity_provider_id!==p.provider||result.subject!==p.subject||result.status!=='enabled'||!same(this.pending(service),p))throw bad();this.save(service,null);return result;
  }catch(e){if(p&&e instanceof HttpResponseError&&[400,401,403,404,409,422].includes(e.status)&&same(this.pending(service),p))this.save(service,null);throw e;}finally{this.flight=false;}
 }
 async recover(service:string){if(this.flight)throw bad();this.flight=true;try{const p=this.pending(service);if(!p||p.actor!==await this.actor())throw bad();const rows=await this.rows(service),matches=rows.filter(r=>r.identity_provider_id===p.provider&&r.subject===p.subject&&r.status==='enabled');if(matches.length!==1||!same(this.pending(service),p))throw bad();this.save(service,null);return matches[0];}finally{this.flight=false;}}
}
