import { access,type AccessService } from './access';
import { DataError } from './contracts';
import { isProductRoute } from '../ui/product-routes';
export interface OidcConfiguration {issuer:string;clientId:string;redirectUri:string;allowInsecureLoopback?:boolean}
interface LoginStorage {getItem(key:string):string|null;setItem(key:string,value:string):void;removeItem(key:string):void}
const KEY='abp.oidc.pkce.pending';
function failure(){return new DataError('permission','企业认证校验失败，请重新登录');}
function base64url(bytes:Uint8Array){return btoa(String.fromCharCode(...bytes)).replaceAll('+','-').replaceAll('/','_').replaceAll('=','');}
function returnPath(value:string){if(!value.startsWith('/')||value.startsWith('//'))return '/dashboard';const parsed=new URL(value,'https://platform.invalid');return parsed.origin==='https://platform.invalid'&&parsed.pathname!=='/login'&&isProductRoute(parsed.pathname)?parsed.pathname+parsed.search:'/dashboard';}

/** Keycloak public-client Authorization Code + PKCE; no private SDK or token decoding. */
export class OidcLogin {
  private attempt=0;
  private starting:Promise<string>|undefined;
  constructor(private config:OidcConfiguration,private storage:LoginStorage,private access:AccessService,private transport:typeof fetch=(input,init)=>fetch(input,init),private now:()=>number=Date.now){}
  /** End only this platform login/session, without claiming to end the provider's SSO session. */
  cancel(){this.attempt++;this.starting=undefined;this.storage.removeItem(KEY);this.access.token.clear();}
  private endpoints(){
    const issuer=new URL(this.config.issuer);const redirect=new URL(this.config.redirectUri);
    for(const url of [issuer,redirect])if(url.username||url.password||url.hash||url.search||url.protocol!=='https:'&&!(this.config.allowInsecureLoopback&&url.protocol==='http:'&&['127.0.0.1','localhost','[::1]'].includes(url.hostname)))throw failure();
    if(!this.config.clientId||redirect.pathname!=='/login'||this.config.issuer.endsWith('/'))throw failure();
    return {authorization:this.config.issuer+'/protocol/openid-connect/auth',token:this.config.issuer+'/protocol/openid-connect/token'};
  }
  begin(returnTo:string):Promise<string>{
    if(this.starting)return this.starting;
    this.cancel();const attempt=this.attempt;const generation=this.access.token.sessionSnapshot();
    const start=this.prepare(returnTo,attempt,generation);
    this.starting=start;
    void start.finally(()=>{if(this.starting===start)this.starting=undefined;}).catch(()=>{});
    return start;
  }
  private async prepare(returnTo:string,attempt:number,generation:number){
    const endpoints=this.endpoints();
    const verifier=base64url(crypto.getRandomValues(new Uint8Array(32)));const state=base64url(crypto.getRandomValues(new Uint8Array(32)));
    const challenge=base64url(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(verifier))));
    if(attempt!==this.attempt||generation!==this.access.token.sessionSnapshot())throw failure();
    this.storage.setItem(KEY,JSON.stringify({verifier,state,issuer:this.config.issuer,clientId:this.config.clientId,redirectUri:this.config.redirectUri,createdAt:this.now(),returnTo:returnPath(returnTo)}));
    const url=new URL(endpoints.authorization);url.search=new URLSearchParams({client_id:this.config.clientId,redirect_uri:this.config.redirectUri,response_type:'code',scope:'openid',response_mode:'query',state,code_challenge:challenge,code_challenge_method:'S256'}).toString();return url.href;
  }
  async complete(callbackUrl:string){
    const saved=this.storage.getItem(KEY);this.storage.removeItem(KEY);this.access.token.clear();
    const attempt=++this.attempt;let generation=this.access.token.sessionSnapshot();
    const current=()=>attempt===this.attempt&&generation===this.access.token.sessionSnapshot();
    try{
      const endpoints=this.endpoints();const callback=new URL(callbackUrl);const expected=new URL(this.config.redirectUri);
      if(!saved||callback.origin!==expected.origin||callback.pathname!==expected.pathname||callback.hash||callback.searchParams.has('error'))throw failure();
      const pending:unknown=JSON.parse(saved);if(!pending||typeof pending!=='object')throw failure();const row=pending as Record<string,unknown>;
      if(typeof row.verifier!=='string'||! /^[A-Za-z0-9_-]{43}$/.test(row.verifier)||typeof row.createdAt!=='number'||this.now()-row.createdAt>600000||row.createdAt>this.now()||row.state!==callback.searchParams.get('state')||row.issuer!==this.config.issuer||row.clientId!==this.config.clientId||row.redirectUri!==this.config.redirectUri||callback.searchParams.get('iss')!==this.config.issuer||callback.searchParams.getAll('state').length!==1||callback.searchParams.getAll('code').length!==1||callback.searchParams.getAll('iss').length!==1)throw failure();
      const code=callback.searchParams.get('code');if(!code)throw failure();
      const response=await this.transport(endpoints.token,{method:'POST',credentials:'omit',redirect:'error',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:new URLSearchParams({grant_type:'authorization_code',client_id:this.config.clientId,code,redirect_uri:this.config.redirectUri,code_verifier:row.verifier}),signal:AbortSignal.timeout(15000)});
      if(!response.ok)throw failure();const result:unknown=await response.json();if(!result||typeof result!=='object')throw failure();const tokens=result as Record<string,unknown>;
      if(typeof tokens.access_token!=='string'||typeof tokens.expires_in!=='number'||typeof tokens.token_type!=='string'||tokens.token_type.toLowerCase()!=='bearer')throw failure();
      if(!current())throw failure();
      this.access.token.accept(tokens.access_token,tokens.expires_in);
      generation=this.access.token.sessionSnapshot();
      const session=await this.access.session();if(!current()||session.subject_type!=='human')throw failure();
      return {session,returnTo:returnPath(typeof row.returnTo==='string'?row.returnTo:'/dashboard')};
    }catch{if(current())this.access.token.clear();throw failure();}
  }
}
export const realAccessEnabled=import.meta.env.VITE_DATA_MODE==='api'||Object.entries(import.meta.env).some(([key,value])=>key.startsWith('VITE_MODE_')&&value==='api');
const issuer=import.meta.env.VITE_OIDC_ISSUER;const clientId=import.meta.env.VITE_OIDC_CLIENT_ID;
export const oidcLogin=typeof window!=='undefined'&&issuer&&clientId?new OidcLogin({issuer,clientId,redirectUri:window.location.origin+'/login',allowInsecureLoopback:import.meta.env.VITE_OIDC_ALLOW_LOOPBACK==='true'},window.sessionStorage,access):undefined;
let completion:Promise<{session:Awaited<ReturnType<AccessService['session']>>;returnTo:string}>|undefined;
let completionUrl:string|undefined;
export function beginLoginRedirect(returnTo:string){
  completion=undefined;completionUrl=undefined;
  if(!oidcLogin)return Promise.reject(failure());
  return oidcLogin.begin(returnTo);
}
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
