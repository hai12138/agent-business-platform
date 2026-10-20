import { afterEach,expect,it,vi } from 'vitest';
import { AccessService,MemoryAccessToken } from './access';
import { LOGOUT_EPOCH,OidcLogin } from './oidc';
const base={issuer:'https://identity.example/realms/company',clientId:'platform-web',redirectUri:'https://platform.example/login'};
const human={subject_id:'e58e07e9-3097-4526-a888-1eccd6e6c406',subject_type:'human',policy_version:2};
const tokens={access_token:'synthetic-access',token_type:'Bearer',expires_in:60,id_token:'synthetic-opaque-id',refresh_token:'synthetic-refresh'};
function storage(){const values=new Map<string,string>();return {values,getItem:(key:string)=>values.get(key)??null,setItem:(key:string,value:string)=>{values.set(key,value);},removeItem:(key:string)=>{values.delete(key);}};}
function deferred<T>(){let resolve!:(value:T)=>void;return {promise:new Promise<T>(done=>{resolve=done;}),resolve:(value:T)=>resolve(value)};}
function callback(start:string){return base.redirectUri+'?'+new URLSearchParams({code:'synthetic-code',state:new URL(start).searchParams.get('state')!,iss:base.issuer});}
function fixture(){
  let now=1000;const config={...base},saved=storage(),shared=storage(),transport=vi.fn<typeof fetch>(),token=new MemoryAccessToken(()=>now);
  const login=new OidcLogin(config,saved,new AccessService('/api',transport,token),transport,()=>now,shared);
  const posted:{action:string;method:string;target:string;enctype:string;fields:Record<string,string>}[]=[];
  const inputs:{type:string;name:string;value:string}[]=[];const removed=vi.fn(),append=vi.fn(),replace=vi.fn();let submitError=false;
  class Form {
    action='';method='';target='';enctype='';hidden=false;children:typeof inputs=[];
    append(input:typeof inputs[number]){this.children.push(input);}
    remove(){removed();}
    submit(){posted.push({action:this.action,method:this.method,target:this.target,enctype:this.enctype,fields:Object.fromEntries(this.children.map(input=>[input.name,input.value]))});if(submitError)throw Error('synthetic submit failure');}
  }
  vi.stubGlobal('window',{location:{replace}});vi.stubGlobal('HTMLFormElement',Form);
  vi.stubGlobal('document',{body:{append},createElement:(name:string)=>{if(name==='form')return new Form();const input={type:'',name:'',value:''};inputs.push(input);return input;}});
  async function complete(extra:Record<string,unknown>={}){transport.mockResolvedValueOnce(Response.json({...tokens,...extra})).mockResolvedValueOnce(Response.json(human));await login.complete(callback(await login.begin('/dashboard')));}
  return {login,config,saved,shared,transport,token,posted,inputs,removed,append,replace,complete,setNow:(value:number)=>{now=value;},failSubmit:()=>{submitError=true;}};
}
afterEach(()=>{vi.unstubAllGlobals();vi.useRealTimers();});
it('posts the current opaque hint only to the trusted native endpoint and consumes/clears it synchronously',async()=>{
  const f=fixture();await f.complete();const fetchCount=f.transport.mock.calls.length;
  expect(JSON.stringify(f.login)).not.toContain(tokens.id_token);
  expect(JSON.stringify([...f.saved.values,...f.shared.values])).not.toMatch(/synthetic-(access|opaque-id|refresh)/);
  f.login.redirectLogout();
  expect(f.posted).toHaveLength(1);expect(f.posted[0]).toMatchObject({action:base.issuer+'/protocol/openid-connect/logout',method:'post',target:'_self',enctype:'application/x-www-form-urlencoded',fields:{client_id:base.clientId,post_logout_redirect_uri:base.redirectUri,id_token_hint:tokens.id_token}});
  expect(Object.keys(f.posted[0].fields).sort()).toEqual(['client_id','id_token_hint','post_logout_redirect_uri','state']);
  expect(f.posted[0].fields.state).toMatch(/^[A-Za-z0-9_-]{43}$/);expect(f.posted[0].action).not.toContain('?');
  expect(f.inputs.every(input=>input.value==='')).toBe(true);expect(f.removed).toHaveBeenCalledOnce();expect(f.replace).not.toHaveBeenCalled();expect(f.transport).toHaveBeenCalledTimes(fetchCount);expect(f.token.read()).toBe('');
  f.login.redirectLogout();expect(f.posted).toHaveLength(1);expect(f.replace).toHaveBeenCalledOnce();
});
it.each(['expired','timer','cancel','replacement','401','epoch','issuer','client','redirect','new-login'])('clears or refuses stale hint after %s',async boundary=>{
  vi.useFakeTimers();const f=fixture();await f.complete();
  if(boundary==='expired')f.setNow(61000);
  if(boundary==='timer'){f.setNow(61000);await vi.advanceTimersByTimeAsync(60000);}
  if(boundary==='cancel')f.login.cancel();
  if(boundary==='replacement')f.token.accept('new-access',60);
  if(boundary==='401')f.token.clear();
  if(boundary==='epoch')f.shared.setItem(LOGOUT_EPOCH,'other-tab-logout');
  if(boundary==='issuer')f.config.issuer='https://other.example/realms/company';
  if(boundary==='client')f.config.clientId='new-client';
  if(boundary==='redirect')f.config.redirectUri='https://other.example/login';
  if(boundary==='new-login')await f.login.begin('/dashboard');
  f.login.redirectLogout();expect(f.posted).toEqual([]);expect(f.replace).toHaveBeenCalledOnce();expect(f.replace.mock.calls[0][0]).not.toContain(tokens.id_token);expect(f.token.read()).toBe('');
});
it('retains same identity hint across policy rechecks and bounds even long-lived responses to five minutes',async()=>{
  vi.useFakeTimers();const f=fixture();await f.complete({expires_in:3600});f.token.recheck();f.setNow(300999);vi.advanceTimersByTime(299999);f.login.redirectLogout();expect(f.posted).toHaveLength(1);
  const g=fixture();await g.complete({expires_in:3600});g.setNow(301000);vi.advanceTimersByTime(300000);g.login.redirectLogout();expect(g.posted).toEqual([]);expect(g.replace).toHaveBeenCalledOnce();
});
it('does not renew hint expiry while the platform Human check is delayed',async()=>{
  const f=fixture(),late=deferred<Response>();f.transport.mockResolvedValueOnce(Response.json(tokens)).mockReturnValueOnce(late.promise);
  const pending=f.login.complete(callback(await f.login.begin('/dashboard')));await vi.waitFor(()=>expect(f.transport).toHaveBeenCalledTimes(2));f.setNow(61001);late.resolve(Response.json(human));await expect(pending).rejects.toMatchObject({code:'permission'});expect(f.token.read()).toBe('');
  f.login.redirectLogout();expect(f.posted).toEqual([]);expect(f.replace).toHaveBeenCalledOnce();
});
it.each([undefined,null,'','bad whitespace',42])('falls back safely for absent/malformed hint %s',async id_token=>{
  const f=fixture();await f.complete({id_token});f.login.redirectLogout();expect(f.posted).toEqual([]);expect(new URL(f.replace.mock.calls[0][0]).searchParams.has('id_token_hint')).toBe(false);
});
it('refresh/new instance cannot recover a hint from browser storage before a new verified exchange',async()=>{
  const f=fixture();await f.complete();const replacement=new OidcLogin(base,f.saved,new AccessService('/api',f.transport,f.token),f.transport,Date.now,f.shared);
  replacement.redirectLogout();expect(f.posted).toEqual([]);expect(f.replace).toHaveBeenCalledOnce();f.login.cancel();
});
it('ordinary refresh SSO obtains a new private hint and one click posts that fresh hint after Human verification',async()=>{
  const f=fixture();await f.complete();f.login.cancel();
  const token=new MemoryAccessToken();
  const refreshed=new OidcLogin(base,f.saved,new AccessService('/api',f.transport,token),f.transport,Date.now,f.shared);
  const start=await refreshed.begin('/settings/models');expect(new URL(start).searchParams.has('prompt')).toBe(false);expect(token.read()).toBe('');
  f.transport.mockResolvedValueOnce(Response.json({...tokens,access_token:'synthetic-refreshed-access',id_token:'synthetic-refreshed-id'})).mockResolvedValueOnce(Response.json(human));
  await refreshed.complete(callback(start));const requests=f.transport.mock.calls.length;
  refreshed.redirectLogout();expect(f.posted).toHaveLength(1);expect(f.posted[0].fields.id_token_hint).toBe('synthetic-refreshed-id');expect(f.posted[0].fields.id_token_hint).not.toBe(tokens.id_token);
  expect(f.posted[0].action).toBe(base.issuer+'/protocol/openid-connect/logout');expect(f.posted[0].method).toBe('post');expect(f.replace).not.toHaveBeenCalled();expect(f.transport).toHaveBeenCalledTimes(requests);expect(token.read()).toBe('');
  expect(JSON.stringify([...f.saved.values,...f.shared.values])).not.toMatch(/synthetic-(refreshed|opaque|refresh)/);
});
it.each(['cancel','epoch','failed-human','service-human'])('never retains hint after rejected/late %s response',async boundary=>{
  const f=fixture(),late=deferred<Response>();f.transport.mockResolvedValueOnce(Response.json(tokens)).mockReturnValueOnce(late.promise);
  const pending=f.login.complete(callback(await f.login.begin('/dashboard')));await vi.waitFor(()=>expect(f.transport).toHaveBeenCalledTimes(2));
  if(boundary==='cancel')f.login.cancel();if(boundary==='epoch')f.shared.setItem(LOGOUT_EPOCH,'other');
  late.resolve(boundary==='failed-human'?new Response(null,{status:401}):Response.json({...human,subject_type:boundary==='service-human'?'service':'human'}));await expect(pending).rejects.toThrow();
  f.login.redirectLogout();expect(f.posted).toEqual([]);expect(f.token.read()).toBe('');
});
it('cleans transient fields and local state even when native submit fails, without retry',async()=>{
  const f=fixture();await f.complete();f.failSubmit();expect(()=>f.login.redirectLogout()).toThrow('synthetic submit failure');expect(f.inputs.every(input=>input.value==='')).toBe(true);expect(f.removed).toHaveBeenCalledOnce();expect(f.token.read()).toBe('');expect(f.replace).not.toHaveBeenCalled();
  f.login.redirectLogout();expect(f.posted).toHaveLength(1);expect(f.replace).toHaveBeenCalledOnce();
});
it('never sends a retained hint to an invalid configured endpoint',async()=>{
  const f=fixture();await f.complete();f.config.issuer='http://external.example/realm';expect(()=>f.login.redirectLogout()).toThrow();expect(f.posted).toEqual([]);expect(f.replace).not.toHaveBeenCalled();expect(f.token.read()).toBe('');
});
it('the AppShell redirect wrapper consumes the hint before clearing the singleton session',async()=>{
  vi.resetModules();vi.stubEnv('VITE_OIDC_ISSUER',base.issuer);vi.stubEnv('VITE_OIDC_CLIENT_ID',base.clientId);
  const f=fixture(),location={origin:'https://platform.example',href:base.redirectUri,replace:f.replace};
  vi.stubGlobal('window',{location,sessionStorage:f.saved,localStorage:f.shared,history:{replaceState:(_value:unknown,_title:string,path:string)=>{location.href=location.origin+path;}}});
  vi.stubGlobal('fetch',vi.fn<typeof fetch>().mockResolvedValueOnce(Response.json(tokens)).mockResolvedValueOnce(Response.json(human)));
  try{const module=await import('./oidc');location.href=callback(await module.beginLoginRedirect('/dashboard'));await module.completeLoginRedirect();module.beginLogoutRedirect();expect(f.posted).toHaveLength(1);expect(f.posted[0].fields.id_token_hint).toBe(tokens.id_token);}
  finally{vi.unstubAllEnvs();vi.resetModules();}
});
it.each([0,2000])('successful renewal never refreshes the original hint deadline after body delay %s',async delay=>{
  vi.useFakeTimers();const f=fixture(),body=deferred<unknown>(),response=Response.json({}),read=vi.spyOn(response,'json').mockReturnValue(body.promise);
  f.transport.mockResolvedValueOnce(response).mockResolvedValueOnce(Response.json(human));
  const pending=f.login.complete(callback(await f.login.begin('/dashboard')));
  await vi.waitFor(()=>expect(read).toHaveBeenCalledOnce());f.setNow(1000+delay);body.resolve(tokens);await pending;
  f.transport.mockResolvedValueOnce(Response.json({...tokens,access_token:'synthetic-renewed',expires_in:120,id_token:'must-not-replace-original-hint'})).mockResolvedValueOnce(Response.json(human));
  f.setNow(56000);await f.login.wake();expect(f.token.read()).toBe('synthetic-renewed');
  f.setNow(61001);f.login.redirectLogout();expect(f.posted).toEqual([]);expect(f.replace).toHaveBeenCalledOnce();
  expect(f.replace.mock.calls[0][0]).not.toContain('must-not-replace-original-hint');
});
