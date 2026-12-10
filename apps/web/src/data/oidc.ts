import { access,AccessHttpError,type AccessService,type AccessSession } from './access';
import { DataError } from './contracts';
import { OidcRenewal } from './oidc-renewal';
import { isProductRoute } from '../ui/product-routes';
import { subtleDigest } from './webcrypto';
export interface OidcConfiguration {issuer:string;clientId:string;redirectUri:string;allowInsecureLoopback?:boolean;allowSameOriginHttp?:boolean}
interface LoginStorage {getItem(key:string):string|null;setItem(key:string,value:string):void;removeItem(key:string):void}
const KEY='abp.oidc.pkce.pending';
const LOGOUT_KEY='abp.oidc.logout.pending';
// Tab-local authentication intent only; never contains identity, codes or tokens.
const FORCE_LOGIN_KEY='abp.oidc.login.force';
export const LOGOUT_EPOCH='abp.oidc.logout.epoch';
const LOGOUT_PAUSED='abp.oidc.logout.paused';
export type LoginFailureReason='callback_expired'|'provider_rejected'|'provider_unreachable'|'exchange_rejected'|'identity_provider_unavailable'|'account_not_provisioned'|'not_human'|'platform_unavailable'|'session_rejected'|'unknown';
export class LoginError extends DataError{constructor(public readonly reason:LoginFailureReason){super('permission','企业认证校验失败，请重新登录');this.name='LoginError';}}
function failure(reason:LoginFailureReason='unknown'){return new LoginError(reason);}
/** Session verification failures keep only their safe status/code classification. */
function sessionFailure(error:unknown):LoginError{
  if(error instanceof AccessHttpError){
    if(error.status===401)return error.reason==='account_not_provisioned'?failure('account_not_provisioned'):failure('session_rejected');
    if(error.status===503)return error.reason==='identity_provider_unavailable'?failure('identity_provider_unavailable'):failure('platform_unavailable');
    if(error.status>=500)return failure('platform_unavailable');
    return failure('unknown');
  }
  if(error instanceof DataError)return error.code==='network'?failure('platform_unavailable'):error.code==='permission'?failure('session_rejected'):failure('unknown');
  return failure('unknown');
}
const RETRY_DELAYS_MS=[1000,2000,4000,8000] as const;
const retryListeners=new Set<(waiting:boolean)=>void>();
/** Login UI hook: true while a transient platform/provider failure is being retried. */
export function onLoginRetry(listener:(waiting:boolean)=>void){retryListeners.add(listener);return()=>{retryListeners.delete(listener);};}
const announce=(waiting:boolean)=>{for(const listener of retryListeners)listener(waiting);};
const sleep=(ms:number)=>new Promise<void>(resolve=>setTimeout(resolve,ms));
/** Retries only failures that happened before any answer: network errors and 502/503/504. */
export function transientSessionFailure(error:unknown){
  if(error instanceof AccessHttpError)return error.status===502||error.status===503||error.status===504;
  return error instanceof DataError&&error.code==='network';
}
export async function retryTransient<T>(run:()=>Promise<T>,transient:(error:unknown)=>boolean,delays:readonly number[]=RETRY_DELAYS_MS,wait:(ms:number)=>Promise<void>=sleep):Promise<T>{
  for(let attempt=0;;attempt++){
    try{const value=await run();if(attempt>0)announce(false);return value;}
    catch(error){
      if(attempt>=delays.length||!transient(error)){if(attempt>0)announce(false);throw error;}
      announce(true);await wait(delays[attempt]);
    }
  }
}
function base64url(bytes:Uint8Array){return btoa(String.fromCharCode(...bytes)).replaceAll('+','-').replaceAll('/','_').replaceAll('=','');}
function returnPath(value:string){if(!value.startsWith('/')||value.startsWith('//'))return '/dashboard';const parsed=new URL(value,'https://platform.invalid');return parsed.origin==='https://platform.invalid'&&parsed.pathname!=='/login'&&isProductRoute(parsed.pathname)?parsed.pathname+parsed.search:'/dashboard';}

/** Keycloak public-client Authorization Code + PKCE; no private SDK or token decoding. */
export class OidcLogin {
  private attempt=0;
  private starting:Promise<string>|undefined;
  private startingForced=false;
  #logoutHint:{value:string;generation:number;issuer:string;clientId:string;redirectUri:string;epoch:string;expiresAt:number}|undefined;
  #hintTimer:ReturnType<typeof setTimeout>|undefined;
  #unsubscribeHint:(()=>void)|undefined;
  #renewal:OidcRenewal|undefined;
  constructor(private config:OidcConfiguration,private storage:LoginStorage,private access:AccessService,private transport:typeof fetch=(input,init)=>fetch(input,init),private now:()=>number=Date.now,private shared?:LoginStorage){}
  /** End the exchange/session; account-switch intent survives cancellation and retry. */
  cancel(){
    this.#clearHint();const attempt=++this.attempt,generation=this.access.token.sessionSnapshot();this.starting=undefined;
    this.#clearRenewal();
    if(attempt!==this.attempt||generation!==this.access.token.sessionSnapshot())return false;
    this.access.token.clear();
    if(attempt!==this.attempt||generation+1!==this.access.token.sessionSnapshot())return false;
    this.storage.removeItem(KEY);return attempt===this.attempt&&generation+1===this.access.token.sessionSnapshot();
  }
  #clearRenewal(){const renewal=this.#renewal;this.#renewal=undefined;renewal?.cancel();}
  /** Lifecycle wakeup exposes no credential and never starts a login redirect. */
  wake(){return this.#renewal?.wake()??Promise.resolve(undefined);}
  #clearHint(){this.#logoutHint=undefined;clearTimeout(this.#hintTimer);this.#hintTimer=undefined;this.#unsubscribeHint?.();this.#unsubscribeHint=undefined;}
  #rememberHint(value:unknown,generation:number,epoch:string,expiresAt:number){
    this.#clearHint();
    // Opaque logout proof only. Identity is established by the platform's introspection/binding.
    if(typeof value!=='string'||!value||value.length>32768||/\s/.test(value)||expiresAt<=this.now()||!this.access.token.read())return;
    this.#logoutHint={value,generation,epoch,expiresAt,issuer:this.config.issuer,clientId:this.config.clientId,redirectUri:this.config.redirectUri};
    this.#unsubscribeHint=this.access.token.subscribe(()=>{if(generation!==this.access.token.sessionSnapshot()||!this.access.token.read())this.#clearHint();});
    // The hint lives as long as this token generation; sign-out, a 401 or a new login clears it.
  }
  private endpoints(){
    const issuer=new URL(this.config.issuer);const redirect=new URL(this.config.redirectUri);
    for(const url of [issuer,redirect])if(url.username||url.password||url.hash||url.search||url.protocol!=='https:'&&!(this.config.allowInsecureLoopback&&url.protocol==='http:'&&['127.0.0.1','localhost','[::1]'].includes(url.hostname))&&!sameOriginHttp(this.config,url))throw failure();
    if(!this.config.clientId||redirect.pathname!=='/login'||this.config.issuer.endsWith('/'))throw failure();
    return {authorization:this.config.issuer+'/protocol/openid-connect/auth',token:this.config.issuer+'/protocol/openid-connect/token',logout:this.config.issuer+'/protocol/openid-connect/logout'};
  }
  private epoch(){return this.shared?.getItem(LOGOUT_EPOCH)??'';}
  forceLoginPending(){return this.storage.getItem(FORCE_LOGIN_KEY)==='true';}
  loginPaused(){
    const epoch=this.epoch(),marker=this.shared?.getItem(LOGOUT_PAUSED);
    // A late successful callback can acknowledge only its own epoch, never a newer logout.
    return epoch!==this.epoch()||!!marker&&marker!=='resumed:'+epoch;
  }
  /** Native RP logout confirmation owns the cookie and CSRF check; no bearer/ID/refresh token in URLs. */
  beginLogout(){
    if(!this.cancel())throw failure();
    const epoch=base64url(crypto.getRandomValues(new Uint8Array(32)));
    this.shared?.setItem(LOGOUT_PAUSED,'true');this.shared?.setItem(LOGOUT_EPOCH,epoch);
    const endpoints=this.endpoints();const state=base64url(crypto.getRandomValues(new Uint8Array(32)));
    this.storage.setItem(LOGOUT_KEY,JSON.stringify({state,issuer:this.config.issuer,clientId:this.config.clientId,redirectUri:this.config.redirectUri,createdAt:this.now()}));
    const url=new URL(endpoints.logout);url.search=new URLSearchParams({client_id:this.config.clientId,post_logout_redirect_uri:this.config.redirectUri,state}).toString();return url.href;
  }
  /** Consume the private hint directly into a transient native POST; never return it to callers. */
  redirectLogout(){
    let hint='';
    try{
      const row=this.#logoutHint;
      if(row&&row.generation===this.access.token.sessionSnapshot()&&row.epoch===this.epoch()&&row.expiresAt>this.now()&&this.access.token.read()&&row.issuer===this.config.issuer&&row.clientId===this.config.clientId&&row.redirectUri===this.config.redirectUri)hint=row.value;
    }catch{this.cancel();throw failure();}
    const target=new URL(this.beginLogout()); // Clears memory and broadcasts logout before navigation.
    if(!hint){window.location.replace(target.href);return;}
    const fields=new URLSearchParams(target.search);target.search='';
    const form=document.createElement('form');const inputs:HTMLInputElement[]=[];
    try{
      form.method='post';form.action=target.href;form.target='_self';form.enctype='application/x-www-form-urlencoded';form.hidden=true;
      fields.set('id_token_hint',hint);
      for(const [name,value] of fields){const input=document.createElement('input');input.type='hidden';input.name=name;input.value=value;inputs.push(input);form.append(input);}
      document.body.append(form);HTMLFormElement.prototype.submit.call(form);
    }finally{fields.delete('id_token_hint');for(const input of inputs)input.value='';form.remove();}
  }
  completeLogout(callbackUrl:string){
    const saved=this.storage.getItem(LOGOUT_KEY);this.storage.removeItem(LOGOUT_KEY);if(!this.cancel())throw failure();
    try{
      this.endpoints();const callback=new URL(callbackUrl),expected=new URL(this.config.redirectUri);
      if(!saved||callback.origin!==expected.origin||callback.pathname!==expected.pathname||callback.hash||callback.searchParams.getAll('state').length!==1||[...callback.searchParams.keys()].some(key=>key!=='state'))throw failure();
      const row=JSON.parse(saved) as Record<string,unknown>;
      if(!row||typeof row.state!=='string'||! /^[A-Za-z0-9_-]{43}$/.test(row.state)||row.state!==callback.searchParams.get('state')||row.issuer!==this.config.issuer||row.clientId!==this.config.clientId||row.redirectUri!==this.config.redirectUri||typeof row.createdAt!=='number'||this.now()-row.createdAt>600000||row.createdAt>this.now())throw failure();
    }catch{throw failure();}
  }
  begin(returnTo:string,forceAuthentication=false):Promise<string>{
    const epoch=this.epoch();
    const force=forceAuthentication||this.forceLoginPending()||this.loginPaused();
    if(this.starting&&(!force||this.startingForced))return this.starting;
    // The callback is a fresh document. Another tab resuming SSO must not weaken this
    // tab's explicit account switch after an error callback, reload or failed exchange.
    if(force)this.storage.setItem(FORCE_LOGIN_KEY,'true');
    if(!this.cancel())return Promise.reject(failure());
    const attempt=this.attempt,generation=this.access.token.sessionSnapshot();this.storage.removeItem(LOGOUT_KEY);
    if(attempt!==this.attempt||generation!==this.access.token.sessionSnapshot())return Promise.reject(failure());
    const start=this.prepare(returnTo,attempt,generation,epoch,force);
    this.startingForced=force;
    this.starting=start;
    void start.finally(()=>{if(this.starting===start)this.starting=undefined;}).catch(()=>{});
    return start;
  }
  private async prepare(returnTo:string,attempt:number,generation:number,epoch:string,forceAuthentication:boolean){
    const endpoints=this.endpoints();
    const verifier=base64url(crypto.getRandomValues(new Uint8Array(32)));const state=base64url(crypto.getRandomValues(new Uint8Array(32)));
    const challenge=base64url(new Uint8Array(await subtleDigest('SHA-256',new TextEncoder().encode(verifier))));
    if(attempt!==this.attempt||generation!==this.access.token.sessionSnapshot()||epoch!==this.epoch())throw failure();
    this.storage.setItem(KEY,JSON.stringify({verifier,state,epoch,forceAuthentication,issuer:this.config.issuer,clientId:this.config.clientId,redirectUri:this.config.redirectUri,createdAt:this.now(),returnTo:returnPath(returnTo)}));
    // Reload/new-tab bootstrap may reuse the existing IdP SSO session. Explicit logout
    // re-entry must still ask for credentials, even if another tab cleared the pause.
    const url=new URL(endpoints.authorization);url.search=new URLSearchParams({client_id:this.config.clientId,redirect_uri:this.config.redirectUri,response_type:'code',scope:'openid',response_mode:'query',...(forceAuthentication?{prompt:'login'}:{}),state,code_challenge:challenge,code_challenge_method:'S256'}).toString();return url.href;
  }
  async complete(callbackUrl:string){
    const forceIntent=this.forceLoginPending();
    let releasedForce=false,renewal:OidcRenewal|undefined;
    this.#clearHint();const saved=this.storage.getItem(KEY);this.storage.removeItem(KEY);
    const attempt=++this.attempt;let generation=this.access.token.sessionSnapshot();
    this.#clearRenewal();if(attempt!==this.attempt||generation!==this.access.token.sessionSnapshot())throw failure('callback_expired');
    this.access.token.clear();generation++;
    const epoch=this.epoch(),bound={...this.config};
    const current=()=>{
      const matches=epoch===this.epoch()&&epoch===this.epoch()&&bound.issuer===this.config.issuer&&bound.clientId===this.config.clientId&&
        bound.redirectUri===this.config.redirectUri&&bound.allowInsecureLoopback===this.config.allowInsecureLoopback&&bound.allowSameOriginHttp===this.config.allowSameOriginHttp;
      return matches&&attempt===this.attempt&&generation===this.access.token.sessionSnapshot();
    };
    try{
      if(!current())throw failure('callback_expired');
      const endpoints=this.endpoints();let callback:URL;try{callback=new URL(callbackUrl);}catch{throw failure('callback_expired');}const expected=new URL(this.config.redirectUri);
      if(callback.origin!==expected.origin||callback.pathname!==expected.pathname||callback.hash)throw failure('callback_expired');
      if(callback.searchParams.has('error'))throw failure('provider_rejected');
      if(!saved)throw failure('callback_expired');
      let pending:unknown;try{pending=JSON.parse(saved);}catch{throw failure('callback_expired');}if(!pending||typeof pending!=='object')throw failure('callback_expired');const row=pending as Record<string,unknown>;
      if(row.epoch!==epoch||typeof row.verifier!=='string'||! /^[A-Za-z0-9_-]{43}$/.test(row.verifier)||typeof row.createdAt!=='number'||this.now()-row.createdAt>600000||row.createdAt>this.now()||row.state!==callback.searchParams.get('state')||row.issuer!==this.config.issuer||row.clientId!==this.config.clientId||row.redirectUri!==this.config.redirectUri||callback.searchParams.get('iss')!==this.config.issuer||callback.searchParams.getAll('state').length!==1||callback.searchParams.getAll('code').length!==1||callback.searchParams.getAll('iss').length!==1)throw failure('callback_expired');
      const code=callback.searchParams.get('code');if(!code)throw failure('callback_expired');
      let response:Response;try{response=await retryTransient(()=>this.transport(endpoints.token,{method:'POST',credentials:'omit',redirect:'error',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:new URLSearchParams({grant_type:'authorization_code',client_id:this.config.clientId,code,redirect_uri:this.config.redirectUri,code_verifier:String(row.verifier)}),signal:AbortSignal.timeout(15000)}),error=>error instanceof TypeError);}catch{throw failure('provider_unreachable');}
      const receivedAt=this.now();
      if(!current())throw failure('callback_expired');
      if(!response.ok)throw failure('exchange_rejected');let result:unknown;try{result=await response.json();}catch{throw failure('exchange_rejected');}if(!result||typeof result!=='object')throw failure('exchange_rejected');const tokens=result as Record<string,unknown>;
      if(typeof tokens.access_token!=='string'||/\s/.test(tokens.access_token)||typeof tokens.expires_in!=='number'||typeof tokens.token_type!=='string'||tokens.token_type.toLowerCase()!=='bearer')throw failure('exchange_rejected');
      const expiresAt=receivedAt+tokens.expires_in*1000,hintExpiresAt=Number.MAX_SAFE_INTEGER;
      if(!Number.isFinite(expiresAt)||expiresAt<=this.now())throw failure('exchange_rejected');
      if(!current())throw failure('callback_expired');
      this.access.token.accept(tokens.access_token,(expiresAt-this.now())/1000);generation++;
      if(!current())throw failure('callback_expired');
      let session:AccessSession;try{session=await retryTransient(()=>this.access.session(),transientSessionFailure);}catch(error){throw sessionFailure(error);}
      if(!current())throw failure('callback_expired');
      if(session.subject_type!=='human')throw failure('not_human');
      this.shared?.setItem(LOGOUT_PAUSED,'resumed:'+epoch);
      if(!current())throw failure('callback_expired');
      if(row.forceAuthentication===true){releasedForce=true;this.storage.removeItem(FORCE_LOGIN_KEY);}
      if(!current()||!this.access.token.read())throw failure('callback_expired');
      renewal=new OidcRenewal({...bound,current},this.access,this.transport,this.now);this.#renewal=renewal;
      renewal.start(session,tokens.refresh_token,expiresAt); // Missing refresh still maintains the original expiry watchdog.
      if(!current()||!this.access.token.read())throw failure('callback_expired');
      this.#rememberHint(tokens.id_token,generation,epoch,hintExpiresAt);
      return {session,returnTo:returnPath(typeof row.returnTo==='string'?row.returnTo:'/dashboard')};
    }catch(error){
      // A logout may race the marker removal. Failed verification must never lower
      // this tab's requirement, even if another tab has already resumed the new epoch.
      if(renewal){if(this.#renewal===renewal)this.#renewal=undefined;renewal.cancel();}
      if(forceIntent&&releasedForce){try{this.storage.setItem(FORCE_LOGIN_KEY,'true');}catch{/* Login cannot proceed without usable PKCE storage. */}}
      if(attempt===this.attempt&&generation===this.access.token.sessionSnapshot())this.access.token.clear();throw error instanceof LoginError?error:failure();
    }
  }
}
export const realAccessEnabled=(typeof window!=='undefined'&&window.__ABP_CONFIG__?.dataMode==='api')||import.meta.env.VITE_DATA_MODE==='api'||Object.entries(import.meta.env).some(([key,value])=>key.startsWith('VITE_MODE_')&&value==='api');
export interface AbpConfig{issuer?:string;clientId?:string;dataMode?:string;transport?:'http'}
/** A plain-HTTP installation (config.js says so) accepts only its own origin over http. */
export const sameOriginHttp=(config:{allowSameOriginHttp?:boolean},url:URL,origin:string=typeof window!=='undefined'?window.location.origin:'')=>config.allowSameOriginHttp===true&&url.protocol==='http:'&&url.origin===origin;
declare global{interface Window{__ABP_CONFIG__?:AbpConfig}}
/** Deployment config written by the edge at start (window.__ABP_CONFIG__) wins; the build-time values remain the fallback. */
export const runtimeConfig=(config:AbpConfig|undefined,env:Record<string,string|undefined>)=>({issuer:config?.issuer||env.VITE_OIDC_ISSUER,clientId:config?.clientId||env.VITE_OIDC_CLIENT_ID});
const {issuer,clientId}=runtimeConfig(typeof window!=='undefined'?window.__ABP_CONFIG__:undefined,import.meta.env as Record<string,string|undefined>);
export const oidcLogin=typeof window!=='undefined'&&issuer&&clientId?new OidcLogin({issuer,clientId,redirectUri:window.location.origin+'/login',allowInsecureLoopback:import.meta.env.VITE_OIDC_ALLOW_LOOPBACK==='true',allowSameOriginHttp:window.__ABP_CONFIG__?.transport==='http'},window.sessionStorage,access,undefined,undefined,window.localStorage):undefined;
let completion:Promise<{session:Awaited<ReturnType<AccessService['session']>>;returnTo:string}>|undefined;
let completionUrl:string|undefined;
let logoutCompleted=false;
export function beginLoginRedirect(returnTo:string,forceAuthentication=false){
  logoutCompleted=false;
  completion=undefined;completionUrl=undefined;
  if(!oidcLogin)return Promise.reject(failure());
  return oidcLogin.begin(returnTo,forceAuthentication);
}
export function loginPausedAfterLogout(){try{return !!oidcLogin&&(oidcLogin.loginPaused()||oidcLogin.forceLoginPending());}catch{return true;}}
export function beginLogoutRedirect(){
  completion=undefined;completionUrl=undefined;logoutCompleted=false;
  if(!oidcLogin){access.token.clear();throw failure();}
  oidcLogin.redirectLogout();
}
export function completeLogoutRedirect(){
  const url=window.location.href;
  if(logoutCompleted&&!new URL(url).searchParams.has('state'))return;
  window.history.replaceState(null,'','/login?reason=logout');
  if(!oidcLogin)throw failure();
  oidcLogin.completeLogout(url);logoutCompleted=true;
}
// Same-origin signal carries no identity or credentials. New epochs invalidate all in-flight callbacks.
if(typeof window!=='undefined'&&window.addEventListener)window.addEventListener('storage',event=>{
  if(event.storageArea===window.localStorage&&event.key===LOGOUT_EPOCH&&event.newValue!==event.oldValue)endPlatformSession();
});
// Waking a suspended tab checks the real deadline and joins the existing exchange.
if(typeof window!=='undefined'&&window.addEventListener)window.addEventListener('focus',()=>{void oidcLogin?.wake();});
if(typeof document!=='undefined'&&document.addEventListener)document.addEventListener('visibilitychange',()=>{
  if(document.visibilityState==='visible')void oidcLogin?.wake();
});
export function endPlatformSession(){
  completion=undefined;completionUrl=undefined;
  if(oidcLogin)oidcLogin.cancel();else access.token.clear();
}
/** One exchange even under React StrictMode; callback credentials leave the URL immediately. */
export function completeLoginRedirect(){
  const url=window.location.href;const query=new URL(url).searchParams;
  const hasCallback=query.has('code')||query.has('error');
  if(hasCallback||!completion)window.history.replaceState(null,'','/login');
  if(completion&&(!hasCallback||url===completionUrl))return completion;
  if(!oidcLogin)return Promise.reject(failure());
  completionUrl=url;completion=oidcLogin.complete(url);return completion;
}
