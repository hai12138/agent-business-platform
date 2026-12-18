import { AccessHttpError,platformId,type AccessService,type AccessSession } from './access';
import { DataError } from './contracts';

export interface RenewalBinding {issuer:string;clientId:string;allowInsecureLoopback?:boolean;allowSameOriginHttp?:boolean;current:()=>boolean}
export type RenewalResult={kind:'renewed';expiresAt:number;renewable:boolean}|{kind:'ended';expiresAt:number}|{kind:'cancelled'};
interface Chain {human:string;generation:number;credential:number;expiresAt:number;renewAt:number;refresh:string;failures:number;firstFailureAt?:number;retryAt?:number}
const invalid=()=>new DataError('permission','认证续期失败，请重新登录');
/** Policy (deliberate): a transient refresh failure (transport error, the 15 s exchange timeout, a body read error,
 * HTTP 5xx or 429) keeps the refresh token and is retried 2 s, 5 s, 10 s, then every 15 s from each failure, even after
 * the access token has expired, until it succeeds or 30 minutes after the first failure. A definitive answer (HTTP
 * 400/401/403, an unusable response, a rejected verification, a different identity) ends the session at once. Verifying
 * the NEW token has its own 60 s per attempt and is retried on the same schedule until that token expires. */
const VERIFY_MS=60000,VERIFY_BACKOFF=[2000,5000,10000],VERIFY_REPEAT=15000,RETRY_LIMIT_MS=30*60000;
function opaque(value:unknown):value is string{return typeof value==='string'&&value.length>0&&value.length<=32768&&!/\s/.test(value);}
async function boundedBody(response:Response,signal:AbortSignal,deadline:number,now:()=>number):Promise<unknown>{
  if(!response.body)throw invalid();
  const reader=response.body.getReader(),decoder=new TextDecoder('utf-8',{fatal:true});let size=0,text='';
  const cancel=()=>{void reader.cancel().catch(()=>{});};signal.addEventListener('abort',cancel,{once:true});
  try{
    for(;;){
      if(signal.aborted)throw invalid();if(now()>=deadline)throw new DataError('network','认证续期超时');let row:ReadableStreamReadResult<Uint8Array>;
      try{row=await reader.read();}catch{throw new DataError('network','认证续期连接中断');}
      if(now()>=deadline)throw new DataError('network','认证续期超时');if(row.done)break;size+=row.value.byteLength;if(size>65536)throw invalid();
      try{text+=decoder.decode(row.value,{stream:true});}catch{throw invalid();}
    }
    try{text+=decoder.decode();return JSON.parse(text) as unknown;}catch{throw invalid();}
  }finally{signal.removeEventListener('abort',cancel);cancel();}
}

/** Volatile same-Human renewal only; no credential is exposed by serialization or a getter. */
export class OidcRenewal {
  #access:AccessService;#transport:typeof fetch;#now:()=>number;#current:()=>boolean;
  #endpoint:string;#clientId:string;#chain:Chain|undefined;#controller:AbortController|undefined;#unsubscribe:(()=>void)|undefined;
  #timer:ReturnType<typeof setTimeout>|undefined;#pending:Promise<RenewalResult>|undefined;#lifecycle=0;#verifier:AbortController|undefined;
  constructor(binding:RenewalBinding,access:AccessService,transport:typeof fetch=(input,init)=>fetch(input,init),now:()=>number=Date.now){
    const issuer=new URL(binding.issuer);
    if(issuer.username||issuer.password||issuer.hash||issuer.search||binding.issuer.endsWith('/')||!binding.clientId||
      issuer.protocol!=='https:'&&!(binding.allowInsecureLoopback&&issuer.protocol==='http:'&&['127.0.0.1','localhost','[::1]'].includes(issuer.hostname))&&!(binding.allowSameOriginHttp&&issuer.protocol==='http:'&&typeof window!=='undefined'&&issuer.origin===window.location.origin))throw invalid();
    this.#endpoint=binding.issuer+'/protocol/openid-connect/token';this.#clientId=binding.clientId;
    this.#access=access;this.#transport=transport;this.#now=now;this.#current=binding.current;
  }
  start(human:AccessSession,refresh:unknown,expiresAt:number):boolean{
    const token=this.#access.token,generation=token.sessionSnapshot(),credential=token.credentialSnapshot(),lifecycle=this.#lifecycle+1;
    this.cancel();
    // Abort listeners may synchronously replace identity or install a newer chain.
    if(lifecycle!==this.#lifecycle||generation!==token.sessionSnapshot()||credential!==token.credentialSnapshot())return false;
    if(human.subject_type!=='human'||!Number.isFinite(expiresAt)||expiresAt<=this.#now()||!token.read())return false;
    const row:Chain={human:platformId(human.subject_id),generation:token.sessionSnapshot(),credential:token.credentialSnapshot(),expiresAt,renewAt:this.#renewAt(expiresAt),refresh:opaque(refresh)?refresh:'',failures:0};
    this.#chain=row;if(!this.#guard(row))return false;
    this.#unsubscribe=token.subscribe(()=>{if(row.generation!==token.sessionSnapshot()||token.unavailableSnapshot())this.cancel();});
    this.#arm(row);
    return !!row.refresh;
  }
  cancel(){
    this.#lifecycle++;
    const controller=this.#controller;this.#controller=undefined;this.#pending=undefined;
    const verifier=this.#verifier;this.#verifier=undefined;verifier?.abort();
    clearTimeout(this.#timer);this.#timer=undefined;
    if(this.#chain)this.#chain.refresh='';this.#chain=undefined;
    this.#unsubscribe?.();this.#unsubscribe=undefined;controller?.abort();
  }
  #renewAt(expiresAt:number){const now=this.#now(),remaining=expiresAt-now;return now+Math.max(1000,remaining-Math.min(60000,remaining/5));}
  #arm(row:Chain){
    if(!this.#guard(row))return;
    clearTimeout(this.#timer);this.#timer=undefined;const now=this.#now();
    // Once old expiry has been notified, the in-flight exchange owns its bounded deadline.
    if(this.#pending&&row.expiresAt<=now)return;
    const target=this.#pending||!row.refresh?row.expiresAt:row.retryAt!==undefined?row.retryAt:Math.min(row.renewAt,row.expiresAt>now?row.expiresAt:Infinity);
    const timer=setTimeout(()=>{if(this.#timer!==timer)return;this.#timer=undefined;void this.wake();},Math.min(2147483647,Math.max(0,target-now)));
    this.#timer=timer;
  }
  /** Timer, focus and visibility recovery use the same real-clock and in-flight checks. */
  wake():Promise<RenewalResult|undefined>{
    const row=this.#chain,token=this.#access.token;if(!row)return Promise.resolve(undefined);
    token.checkAvailability();if(!this.#guard(row))return Promise.resolve(undefined);
    const pending=this.#pending;if(pending){this.#arm(row);return pending;}
    if(row.refresh&&this.#now()>=(row.retryAt??row.renewAt))return this.renew();
    if(!row.refresh&&!token.read()){
      this.cancel();if(this.#owns(row))token.invalidate();return Promise.resolve({kind:'ended',expiresAt:row.expiresAt});
    }
    this.#arm(row);return Promise.resolve(undefined);
  }
  renew():Promise<RenewalResult>{
    if(this.#pending)return this.#pending;const row=this.#chain;if(!row)return Promise.resolve({kind:'cancelled'});
    let resolve!:(result:RenewalResult)=>void,reject!:(error:unknown)=>void;
    const pending=new Promise<RenewalResult>((done,fail)=>{resolve=done;reject=fail;});this.#pending=pending;
    const finish=()=>{if(this.#pending===pending){this.#pending=undefined;this.#arm(row);}};
    void pending.then(finish,finish);this.#arm(row);
    if(this.#chain===row)void this.#exchange().then(resolve,reject);else resolve({kind:'cancelled'});
    return pending;
  }
  #owns(row:Chain):boolean{const token=this.#access.token;return row.generation===token.sessionSnapshot()&&row.credential===token.credentialSnapshot();}
  #guard(row:Chain):boolean{
    if(this.#chain!==row)return false;const token=this.#access.token;
    if(row.generation!==token.sessionSnapshot()||row.credential!==token.credentialSnapshot()||token.unavailableSnapshot()){this.cancel();return false;}
    let current=false;try{current=this.#current();}catch{/* A failed shared binding read cannot retain the old identity. */}
    if(this.#chain!==row)return false;
    if(row.generation!==token.sessionSnapshot()||row.credential!==token.credentialSnapshot()||token.unavailableSnapshot()){this.cancel();return false;}
    if(!current){this.cancel();if(this.#owns(row))token.clear();return false;}return true;
  }
  async #verify(row:Chain,accessToken:string,expiresAt:number):Promise<void>{
    const token=this.#access.token,lifecycle=this.#lifecycle;let attempt=0;
    for(;;){
      const wait=attempt<VERIFY_BACKOFF.length?VERIFY_BACKOFF[attempt]:VERIFY_REPEAT;attempt++;
      if(this.#now()+wait>=expiresAt)return;
      await new Promise<void>(resolve=>setTimeout(resolve,wait));
      if(this.#chain!==row||row.expiresAt!==expiresAt||lifecycle!==this.#lifecycle)return;
      const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),VERIFY_MS);this.#verifier=controller;
      try{
        const human=await this.#access.verifyCandidate(accessToken,Math.max(1,(expiresAt-this.#now())/1000),controller.signal,this.#now,VERIFY_MS);
        if(!this.#guard(row)||lifecycle!==this.#lifecycle)return;
        if(human.subject_type!=='human'||human.subject_id!==row.human){this.cancel();if(this.#owns(row))token.clear();}
        return;
      }catch(error){
        if(!this.#guard(row)||lifecycle!==this.#lifecycle)return;
        if(error instanceof AccessHttpError&&(error.status===401||error.status===403)){this.cancel();if(this.#owns(row))token.invalidate();return;}
      }finally{clearTimeout(timer);if(this.#verifier===controller)this.#verifier=undefined;}
    }
  }
  async #exchange():Promise<RenewalResult>{
    const row=this.#chain,token=this.#access.token;
    if(!row||this.#controller)return {kind:'cancelled'};
    token.checkAvailability();if(!this.#guard(row))return {kind:'cancelled'};
    if(!row.refresh){
      if(!token.read()){this.cancel();if(this.#owns(row))token.invalidate();}
      return {kind:'ended',expiresAt:row.expiresAt};
    }
    const refresh=row.refresh;row.refresh='';const controller=new AbortController(),deadline=this.#now()+15000;
    this.#controller=controller;let fatal=false,timer:ReturnType<typeof setTimeout>|undefined,onAbort:(()=>void)|undefined;
    const run=async():Promise<RenewalResult>=>{
      const response=await this.#transport(this.#endpoint,{method:'POST',credentials:'omit',redirect:'error',headers:{'Content-Type':'application/x-www-form-urlencoded'},
        body:new URLSearchParams({grant_type:'refresh_token',client_id:this.#clientId,refresh_token:refresh}),signal:controller.signal});
      const receivedAt=this.#now();if(!this.#guard(row)||controller.signal.aborted)return {kind:'cancelled'};
      if(receivedAt>=deadline){controller.abort();throw invalid();}
      if(!response.ok){if(response.status<500&&response.status!==429)fatal=true;throw invalid();}
      let result:unknown;
      try{result=await boundedBody(response,controller.signal,deadline,this.#now);}catch(error){if(!controller.signal.aborted&&!(error instanceof DataError&&error.code==='network'))fatal=true;throw invalid();}
      if(!this.#guard(row)||controller.signal.aborted)return {kind:'cancelled'};
      if(this.#now()>=deadline){controller.abort();throw invalid();}
      fatal=true; // A received but unusable response ends authentication.
      if(timer!==undefined){clearTimeout(timer);timer=undefined;} // the exchange deadline covers the token fetch only
      if(!result||typeof result!=='object'||Array.isArray(result))throw invalid();const values=result as Record<string,unknown>;
      if(!opaque(values.access_token)||typeof values.token_type!=='string'||values.token_type.toLowerCase()!=='bearer'||
        typeof values.expires_in!=='number'||!Number.isFinite(values.expires_in)||values.expires_in<=0||
        values.refresh_token!==undefined&&!opaque(values.refresh_token))throw invalid();
      const expiresAt=receivedAt+values.expires_in*1000;if(!Number.isFinite(expiresAt)||expiresAt<=this.#now())throw invalid();
      if(this.#now()>=deadline)throw invalid();
      const verification=new AbortController(),oldExpiry=row.expiresAt;this.#verifier=verification;
      const limit=setTimeout(()=>verification.abort(),Math.max(1000,Math.min(VERIFY_MS,oldExpiry-this.#now()-2000)));
      let human:AccessSession|undefined;
      try{human=await this.#access.verifyCandidate(values.access_token,(expiresAt-this.#now())/1000,verification.signal,this.#now,VERIFY_MS);}
      catch(error){
        if(!this.#guard(row)||controller.signal.aborted)return {kind:'cancelled'};
        if(error instanceof AccessHttpError&&(error.status===401||error.status===403)){fatal=true;throw error;}
        human=undefined; // slow, unreachable or 5xx: adopt provisionally and keep verifying below
      }finally{clearTimeout(limit);if(this.#verifier===verification)this.#verifier=undefined;}
      if(!this.#guard(row)||controller.signal.aborted)return {kind:'cancelled'};
      if(human&&(human.subject_type!=='human'||human.subject_id!==row.human)){this.cancel();if(this.#owns(row))token.clear();return {kind:'cancelled'};}
      if(expiresAt<=this.#now())throw invalid();
      if(!token.rotate(values.access_token,(expiresAt-this.#now())/1000,row.credential)){this.cancel();return {kind:'cancelled'};}
      row.credential++;if(!this.#guard(row)||controller.signal.aborted)return {kind:'cancelled'};
      row.expiresAt=expiresAt;row.renewAt=this.#renewAt(expiresAt);row.refresh=opaque(values.refresh_token)?values.refresh_token:'';
      row.failures=0;row.firstFailureAt=undefined;row.retryAt=undefined;
      if(!human)void this.#verify(row,values.access_token,expiresAt);
      return {kind:'renewed',expiresAt,renewable:!!row.refresh};
    };
    try{
      const stopped=new Promise<never>((_,reject)=>{
        onAbort=()=>reject(invalid());controller.signal.addEventListener('abort',onAbort,{once:true});
        timer=setTimeout(()=>controller.abort(),15000);
      });
      return await Promise.race([run(),stopped]);
    }catch(error){
      if(!this.#guard(row))return {kind:'cancelled'};
      // A provider/platform 503 is transient: keep the session like a transport failure.
      const transient=error instanceof AccessHttpError&&error.status===503;
      if(fatal&&!transient){this.cancel();if(this.#owns(row))token.invalidate();return {kind:'ended',expiresAt:row.expiresAt};}
      // Transient: the same refresh token stays usable (the provider does not revoke it); retry on the schedule.
      const now=this.#now();row.refresh=refresh;row.firstFailureAt??=now;
      const delay=[2000,5000,10000][row.failures]??15000;row.failures++;
      if(now+delay-row.firstFailureAt>RETRY_LIMIT_MS){this.cancel();if(this.#owns(row))token.invalidate();return {kind:'ended',expiresAt:row.expiresAt};}
      row.retryAt=now+delay;
      return {kind:'ended',expiresAt:row.expiresAt};
    }finally{
      if(timer!==undefined)clearTimeout(timer);if(onAbort)controller.signal.removeEventListener('abort',onAbort);
      if(this.#controller===controller)this.#controller=undefined;controller.abort();
    }
  }
}
