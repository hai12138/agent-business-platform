import {expect,it,vi} from 'vitest';
import {AccessService,MemoryAccessToken} from './access';
import {OidcLogin,LOGOUT_EPOCH} from './oidc';
const config={issuer:'https://identity.example/realms/company',clientId:'platform-web',redirectUri:'https://platform.example/login'};
const human={subject_id:'e58e07e9-3097-4526-a888-1eccd6e6c406',subject_type:'human',policy_version:2};
const bearer={access_token:'synthetic-sso-access',expires_in:60,token_type:'Bearer',id_token:'synthetic-sso-id',refresh_token:'synthetic-sso-refresh'};
function storage(){const values=new Map<string,string>();return {values,getItem:(key:string)=>values.get(key)??null,setItem:(key:string,value:string)=>{values.set(key,value);},removeItem:(key:string)=>{values.delete(key);}};}
function fixture(shared=storage(),saved=storage()) {const token=new MemoryAccessToken(),transport=vi.fn<typeof fetch>();return {shared,saved,token,transport,login:new OidcLogin(config,saved,new AccessService('/api',transport,token),transport,Date.now,shared)};}
function callback(start:string){return config.redirectUri+'?'+new URLSearchParams({code:'synthetic',state:new URL(start).searchParams.get('state')!,iss:config.issuer});}
function success(f:ReturnType<typeof fixture>){f.transport.mockResolvedValueOnce(Response.json(bearer)).mockResolvedValueOnce(Response.json(human));}
function deferred<T>(){let resolve!:(value:T)=>void;return {promise:new Promise<T>(done=>{resolve=done;}),resolve:(value:T)=>resolve(value)};}
it('ordinary restoration delegates SSO interaction to IdP without weakening PKCE or forcing prompt=none',async()=>{
  const f=fixture(),url=new URL(await f.login.begin('/settings/models?view=gateway'));
  expect(url.searchParams.has('prompt')).toBe(false);expect(url.searchParams.has('max_age')).toBe(false);
  expect(url.searchParams.get('scope')).toBe('openid');expect(url.searchParams.get('response_type')).toBe('code');expect(url.searchParams.get('response_mode')).toBe('query');expect(url.searchParams.get('code_challenge_method')).toBe('S256');expect(url.searchParams.get('redirect_uri')).toBe(config.redirectUri);
  success(f);expect((await f.login.complete(callback(url.href))).returnTo).toBe('/settings/models?view=gateway');expect(f.token.read()).toBe(bearer.access_token);
  expect(f.saved.values.size).toBe(0);expect(JSON.stringify([...f.shared.values])).not.toMatch(/synthetic/);f.login.cancel();
});
it.each(['refresh','new-tab'])('%s obtains fresh platform verification without recovering any persisted token',async kind=>{
  const first=fixture();success(first);await first.login.complete(callback(await first.login.begin('/dashboard')));
  const next=fixture(first.shared,kind==='refresh'?first.saved:storage());expect(next.token.read()).toBe('');const start=await next.login.begin('/settings/models');expect(new URL(start).searchParams.has('prompt')).toBe(false);
  success(next);expect((await next.login.complete(callback(start))).session).toEqual(human);expect(next.transport).toHaveBeenCalledTimes(2);expect(JSON.stringify([...next.saved.values,...next.shared.values])).not.toMatch(/synthetic/);first.login.cancel();next.login.cancel();
});
it('forces explicit logout re-entry even when another successful tab has cleared the shared pause',async()=>{
  const tab=fixture();tab.login.beginLogout();const other=fixture(tab.shared);expect(new URL(await other.login.begin('/dashboard')).searchParams.get('prompt')).toBe('login');
  success(other);await other.login.complete(callback(await other.login.begin('/dashboard')));expect(tab.login.loginPaused()).toBe(false);
  expect(new URL(await tab.login.begin('/settings/models',true)).searchParams.get('prompt')).toBe('login');tab.login.cancel();other.login.cancel();
});
it('does not let an in-progress ordinary bootstrap swallow a later explicit account-switch intent',async()=>{
  const f=fixture();const ordinary=f.login.begin('/dashboard');const rejected=expect(ordinary).rejects.toThrow();const explicit=f.login.begin('/dashboard',true);
  expect(explicit).not.toBe(ordinary);expect(f.login.begin('/dashboard')).toBe(explicit);expect(new URL(await explicit).searchParams.get('prompt')).toBe('login');await rejected;f.login.cancel();
});
it('a stale callback reached through browser history cannot recreate an ended login',async()=>{
  const f=fixture();success(f);const old=callback(await f.login.begin('/dashboard'));await f.login.complete(old);f.login.beginLogout();
  await expect(f.login.complete(old)).rejects.toThrow();expect(f.token.read()).toBe('');expect(f.login.loginPaused()).toBe(true);expect(f.transport).toHaveBeenCalledTimes(2);
});
it.each(['token','human'])('late SSO %s response after a different tab exits cannot reestablish the session',async boundary=>{
  const f=fixture(),other=fixture(f.shared),late=deferred<Response>();
  if(boundary==='token')f.transport.mockReturnValueOnce(late.promise);else f.transport.mockResolvedValueOnce(Response.json(bearer)).mockReturnValueOnce(late.promise);
  const pending=f.login.complete(callback(await f.login.begin('/dashboard')));if(boundary==='human')await vi.waitFor(()=>expect(f.transport).toHaveBeenCalledTimes(2));
  other.login.beginLogout();late.resolve(Response.json(boundary==='token'?bearer:human));await expect(pending).rejects.toThrow();expect(f.token.read()).toBe('');expect(f.login.loginPaused()).toBe(true);
});
it.each(['login_required','interaction_required','access_denied'])('expired/rejected IdP restoration (%s) fails once without a new authorization request',async error=>{
  const f=fixture(),start=new URL(await f.login.begin('/dashboard'));
  await expect(f.login.complete(config.redirectUri+'?'+new URLSearchParams({error,state:start.searchParams.get('state')!,iss:config.issuer}))).rejects.toThrow();
  expect(f.transport).not.toHaveBeenCalled();expect(f.saved.values.size).toBe(0);expect(f.token.read()).toBe('');
});
it('does not treat a historic logout epoch alone as a permanent requirement for password entry',async()=>{
  const f=fixture();f.shared.setItem(LOGOUT_EPOCH,'historic');expect(new URL(await f.login.begin('/dashboard')).searchParams.has('prompt')).toBe(false);f.login.cancel();
});
it('rejects a logout interleaved between epoch and pause reads at bootstrap',async()=>{
  const shared=storage(),f=fixture(shared),other=fixture(shared);const get=shared.getItem;let injected=false;
  shared.getItem=key=>{const value=get(key);if(key==='abp.oidc.logout.paused'&&!injected){injected=true;other.login.beginLogout();}return value;};
  await expect(f.login.begin('/dashboard')).rejects.toThrow();expect(f.saved.getItem('abp.oidc.pkce.pending')).toBeNull();expect([...f.saved.values]).toEqual([['abp.oidc.login.force','true']]);expect(f.transport).not.toHaveBeenCalled();expect(f.login.loginPaused()).toBe(true);
});
it('a late successful Human check cannot erase a newer logout pause when writing its acknowledgement',async()=>{
  const shared=storage(),f=fixture(shared),other=fixture(shared);success(f);const set=shared.setItem;let injected=false;
  shared.setItem=(key,value)=>{if(key==='abp.oidc.logout.paused'&&value.startsWith('resumed:')&&!injected){injected=true;other.login.beginLogout();}set(key,value);};
  await expect(f.login.complete(callback(await f.login.begin('/dashboard')))).rejects.toThrow();expect(f.token.read()).toBe('');expect(f.login.loginPaused()).toBe(true);
  const fresh=fixture(shared);expect(new URL(await fresh.login.begin('/dashboard')).searchParams.get('prompt')).toBe('login');fresh.login.cancel();
});
it('legacy true markers remain paused; successful verification acknowledges only that logout epoch',async()=>{
  const f=fixture();f.shared.setItem('abp.oidc.logout.paused','true');f.shared.setItem(LOGOUT_EPOCH,'legacy-epoch');expect(f.login.loginPaused()).toBe(true);
  success(f);await f.login.complete(callback(await f.login.begin('/dashboard')));expect(f.shared.getItem('abp.oidc.logout.paused')).toBe('resumed:legacy-epoch');expect(f.login.loginPaused()).toBe(false);f.login.cancel();
});

it.each(['access_denied','token-rejected','human-rejected'])('tab-local forced intent survives fresh document %s and another tab SSO until verified success',async fault=>{
  const a=fixture();a.login.beginLogout();const start=await a.login.begin('/settings/models',true);
  const b=fixture(a.shared);success(b);await b.login.complete(callback(await b.login.begin('/dashboard')));expect(a.login.loginPaused()).toBe(false);
  const returned=fixture(a.shared,a.saved);
  if(fault==='token-rejected')returned.transport.mockResolvedValueOnce(new Response('',{status:400}));
  if(fault==='human-rejected')returned.transport.mockResolvedValueOnce(Response.json(bearer)).mockResolvedValueOnce(Response.json({...human,subject_type:'service'}));
  const url=fault==='access_denied'?config.redirectUri+'?'+new URLSearchParams({error:'access_denied',state:new URL(start).searchParams.get('state')!,iss:config.issuer}):callback(start);
  await expect(returned.login.complete(url)).rejects.toThrow();expect(returned.token.read()).toBe('');
  // The consumed PKCE record never survives failure; only this nonsecret boolean does.
  expect([...a.saved.values]).toEqual([['abp.oidc.login.force','true']]);
  const refreshed=fixture(a.shared,a.saved);const retry=await refreshed.login.begin('/settings/models');expect(new URL(retry).searchParams.get('prompt')).toBe('login');
  refreshed.login.cancel();const retried=await refreshed.login.begin('/settings/models');expect(new URL(retried).searchParams.get('prompt')).toBe('login');
  success(refreshed);await refreshed.login.complete(callback(retried));expect(a.saved.values.size).toBe(0);
  const normal=fixture(a.shared,a.saved);expect(new URL(await normal.login.begin('/dashboard')).searchParams.has('prompt')).toBe(false);
  a.login.cancel();b.login.cancel();returned.login.cancel();refreshed.login.cancel();normal.login.cancel();
});
it('a late failed callback cannot clear its tab forced intent after a newer logout',async()=>{
  const a=fixture();a.login.beginLogout();const start=await a.login.begin('/dashboard',true);const b=fixture(a.shared);b.login.beginLogout();
  await expect(a.login.complete(callback(start))).rejects.toThrow();expect(a.saved.getItem('abp.oidc.login.force')).toBe('true');expect(a.login.loginPaused()).toBe(true);
});
it('restores forced intent if logout races its removal, even after another tab resumes the new epoch',async()=>{
  const a=fixture(),b=fixture(a.shared);a.login.beginLogout();success(a);const start=await a.login.begin('/dashboard',true);
  const remove=a.saved.removeItem;let raced=false;a.saved.removeItem=key=>{if(key==='abp.oidc.login.force'&&!raced){raced=true;b.login.beginLogout();}remove(key);};
  await expect(a.login.complete(callback(start))).rejects.toThrow();expect(a.token.read()).toBe('');expect(a.login.forceLoginPending()).toBe(true);
  success(b);await b.login.complete(callback(await b.login.begin('/dashboard')));expect(a.login.loginPaused()).toBe(false);
  const restored=fixture(a.shared,a.saved);expect(new URL(await restored.login.begin('/dashboard')).searchParams.get('prompt')).toBe('login');
  a.login.cancel();b.login.cancel();restored.login.cancel();
});
it('an old failed forced exchange cannot re-pause a newer verified login when it never released the marker',async()=>{
  const f=fixture(),late=deferred<Response>();f.transport.mockReturnValueOnce(late.promise);const old=f.login.complete(callback(await f.login.begin('/dashboard',true)));
  success(f);await f.login.complete(callback(await f.login.begin('/dashboard',true)));expect(f.login.forceLoginPending()).toBe(false);
  late.resolve(new Response('',{status:400}));await expect(old).rejects.toThrow();expect(f.token.read()).toBe(bearer.access_token);expect(f.login.forceLoginPending()).toBe(false);
  expect(new URL(await f.login.begin('/dashboard')).searchParams.has('prompt')).toBe(false);f.login.cancel();
});
