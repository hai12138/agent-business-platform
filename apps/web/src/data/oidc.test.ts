import { afterEach,expect,it,vi } from 'vitest';
import { AccessService,MemoryAccessToken } from './access';
import { OidcLogin } from './oidc';
const config={issuer:'https://identity.example/realms/company',clientId:'platform-web',redirectUri:'https://platform.example/login'};
const subject='e58e07e9-3097-4526-a888-1eccd6e6c406';
const logins:OidcLogin[]=[];
afterEach(()=>{for(const login of logins.splice(0))login.cancel();});
function storage(){const values=new Map<string,string>();return {values,getItem:(key:string)=>values.get(key)??null,setItem:(key:string,value:string)=>{values.set(key,value);},removeItem:(key:string)=>{values.delete(key);}};}
it('completes a PKCE redirect into a verified platform session without persisting tokens',async()=>{
  const saved=storage();const token=new MemoryAccessToken();
  const transport=vi.fn<typeof fetch>().mockResolvedValueOnce(new Response(JSON.stringify({access_token:'synthetic-bearer',token_type:'Bearer',expires_in:60,refresh_token:'must-discard'}))).mockResolvedValueOnce(new Response(JSON.stringify({subject_id:subject,subject_type:'human',policy_version:2})));
  const login=new OidcLogin(config,saved,new AccessService('/api',transport,token),transport);
  const start=new URL(await login.begin('/security/platform-roles'));
  expect(start.origin+start.pathname).toBe(config.issuer+'/protocol/openid-connect/auth');
  expect(start.searchParams.get('code_challenge_method')).toBe('S256');
  expect(start.searchParams.get('response_type')).toBe('code');
  const callback=config.redirectUri+'?code=synthetic-code&state='+start.searchParams.get('state')+'&iss='+encodeURIComponent(config.issuer);
  expect(await login.complete(callback)).toEqual({returnTo:'/security/platform-roles',session:{subject_id:subject,subject_type:'human',policy_version:2}});
  expect(saved.values.size).toBe(0);expect(token.read()).toBe('synthetic-bearer');
  await expect(login.complete(callback)).rejects.toMatchObject({code:'permission'});
});
it('rejects state, issuer and callback-origin mismatches before exchange and ignores preview storage',async()=>{
  for(const mismatch of ['state','issuer','origin']){
    const saved=storage();const transport=vi.fn<typeof fetch>();const login=new OidcLogin(config,saved,new AccessService('/api',transport,new MemoryAccessToken()),transport);
    const start=new URL(await login.begin('//evil.example'));
    const callback=(mismatch==='origin'?'https://evil.example/login':config.redirectUri)+'?code=c&state='+(mismatch==='state'?'wrong':start.searchParams.get('state'))+'&iss='+encodeURIComponent(mismatch==='issuer'?'https://evil.example':config.issuer);
    await expect(login.complete(callback)).rejects.toMatchObject({code:'permission'});expect(transport).not.toHaveBeenCalled();expect(saved.values.size).toBe(0);
  }
});
it('rejects a Service Identity at the Human login boundary and removes the bearer',async()=>{
  const saved=storage();const token=new MemoryAccessToken();const transport=vi.fn<typeof fetch>().mockResolvedValueOnce(Response.json({access_token:'service-token',expires_in:60,token_type:'Bearer'})).mockResolvedValueOnce(Response.json({subject_id:subject,subject_type:'service',policy_version:2}));
  const login=new OidcLogin(config,saved,new AccessService('/api',transport,token),transport);const start=new URL(await login.begin('/dashboard'));
  await expect(login.complete(config.redirectUri+'?code=c&state='+start.searchParams.get('state')+'&iss='+encodeURIComponent(config.issuer))).rejects.toMatchObject({code:'permission'});
  expect(token.read()).toBe('');expect(saved.values.size).toBe(0);
});
it('rejects aged PKCE attempts and insecure non-loopback configuration before sending secrets',async()=>{
  let now=0;const saved=storage();const transport=vi.fn<typeof fetch>();const service=new AccessService('/api',transport,new MemoryAccessToken());const login=new OidcLogin(config,saved,service,transport,()=>now);const start=new URL(await login.begin('/dashboard'));now=600001;
  await expect(login.complete(config.redirectUri+'?code=c&state='+start.searchParams.get('state')+'&iss='+encodeURIComponent(config.issuer))).rejects.toMatchObject({code:'permission'});
  await expect(new OidcLogin({...config,issuer:'http://identity.example/realm',allowInsecureLoopback:true},saved,service,transport).begin('/dashboard')).rejects.toMatchObject({code:'permission'});expect(transport).not.toHaveBeenCalled();
});

function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {promise,resolve};}
function callback(start:string){return config.redirectUri+'?'+new URLSearchParams({code:'synthetic-code',state:new URL(start).searchParams.get('state')!,iss:config.issuer});}
function fixture(){const saved=storage(),token=new MemoryAccessToken(),transport=vi.fn<typeof fetch>(),login=new OidcLogin(config,saved,new AccessService('/api',transport,token),transport);logins.push(login);return {saved,token,transport,login};}
const human={subject_id:subject,subject_type:'human',policy_version:0};
const bearer={access_token:'synthetic-bearer',expires_in:60,token_type:'Bearer'};

it('single-flights concurrent starts and cancels a pending PKCE digest on logout',async()=>{
  const f=fixture();const first=f.login.begin('/dashboard'),second=f.login.begin('/settings/models');
  expect(first).toBe(second);expect(await first).toBe(await second);expect(f.saved.values.size).toBe(1);
  const cancelled=f.login.begin('/dashboard');f.login.cancel();
  await expect(cancelled).rejects.toMatchObject({code:'permission'});expect(f.saved.values.size).toBe(0);expect(f.token.read()).toBe('');
  expect(await f.login.begin('/dashboard')).not.toBe(await first);
});

it.each(['error','duplicate-state','duplicate-code','duplicate-iss','empty-code','fragment','path','future'])('rejects %s without exchanging or retaining the attempt',async kind=>{
  const f=fixture();const url=new URL(callback(await f.login.begin('/dashboard')));
  if(kind==='error')url.searchParams.set('error','access_denied');
  if(kind.startsWith('duplicate-')){const key=kind.slice(10);url.searchParams.append(key,url.searchParams.get(key)!);}
  if(kind==='empty-code')url.searchParams.set('code','');
  if(kind==='fragment')url.hash='credentials';
  if(kind==='path')url.pathname='/dashboard';
  if(kind==='future'){for(const [key,value] of f.saved.values)f.saved.setItem(key,JSON.stringify({...JSON.parse(value),createdAt:Date.now()+60000}));}
  await expect(f.login.complete(url.href)).rejects.toMatchObject({code:'permission'});
  expect(f.transport).not.toHaveBeenCalled();expect(f.saved.values.size).toBe(0);expect(f.token.read()).toBe('');
});

it.each(['//evil.example','https://evil.example','/\\evil.example','/login?next=elsewhere','/unregistered'])('bounds return path %s to the product',async returnTo=>{
  const f=fixture();f.transport.mockResolvedValueOnce(Response.json(bearer)).mockResolvedValueOnce(Response.json(human));
  expect((await f.login.complete(callback(await f.login.begin(returnTo)))).returnTo).toBe('/dashboard');
});

it.each(['token-response','human-session'])('logout during %s cannot restore a session or navigate',async boundary=>{
  const f=fixture(),late=deferred<Response>();
  if(boundary==='token-response')f.transport.mockReturnValueOnce(late.promise);
  else f.transport.mockResolvedValueOnce(Response.json(bearer)).mockReturnValueOnce(late.promise);
  const pending=f.login.complete(callback(await f.login.begin('/dashboard')));
  if(boundary==='human-session')await vi.waitFor(()=>expect(f.transport).toHaveBeenCalledTimes(2));
  f.login.cancel();late.resolve(Response.json(boundary==='token-response'?bearer:human));
  await expect(pending).rejects.toMatchObject({code:'permission'});expect(f.token.read()).toBe('');expect(f.saved.values.size).toBe(0);
});

it.each([200,401])('an old %s session response cannot clear or authorize a newer login',async status=>{
  const f=fixture(),late=deferred<Response>();
  f.transport.mockResolvedValueOnce(Response.json(bearer)).mockReturnValueOnce(late.promise);
  const old=f.login.complete(callback(await f.login.begin('/dashboard')));
  await vi.waitFor(()=>expect(f.transport).toHaveBeenCalledTimes(2));
  f.login.cancel();f.transport.mockResolvedValueOnce(Response.json({...bearer,access_token:'new-synthetic'})).mockResolvedValueOnce(Response.json(human));
  await f.login.complete(callback(await f.login.begin('/settings/models')));
  late.resolve(status===200?Response.json(human):new Response(null,{status}));
  await expect(old).rejects.toMatchObject({code:'permission'});expect(f.token.read()).toBe('new-synthetic');
});

it.each([401,403,500])('a failed platform session (%s) never completes login',async status=>{
  const f=fixture();f.transport.mockResolvedValueOnce(Response.json(bearer)).mockResolvedValueOnce(new Response(null,{status}));
  await expect(f.login.complete(callback(await f.login.begin('/dashboard')))).rejects.toMatchObject({code:'permission'});expect(f.token.read()).toBe('');
});

it('classifies expired, missing and mismatched callback state as callback_expired',async()=>{
  const f=fixture();
  await expect(f.login.complete(config.redirectUri+'?code=c&state=wrong&iss='+encodeURIComponent(config.issuer))).rejects.toMatchObject({code:'permission',reason:'callback_expired'});
  const start=await f.login.begin('/dashboard');
  await expect(f.login.complete(config.redirectUri+'?code=c&state=wrong&iss='+encodeURIComponent(config.issuer))).rejects.toMatchObject({code:'permission',reason:'callback_expired'});
  expect(f.transport).not.toHaveBeenCalled();expect(start).toContain('state=');
});
it('classifies a provider error parameter as provider_rejected before state checks',async()=>{
  const f=fixture();await f.login.begin('/dashboard');
  await expect(f.login.complete(config.redirectUri+'?error=access_denied&state=wrong&iss='+encodeURIComponent(config.issuer))).rejects.toMatchObject({code:'permission',reason:'provider_rejected'});
  expect(f.transport).not.toHaveBeenCalled();
});
it('classifies token endpoint transport failures as provider_unreachable',async()=>{
  vi.useFakeTimers();
  try{
    const f=fixture();const start=await f.login.begin('/dashboard');f.transport.mockRejectedValue(new TypeError('fetch failed'));
    const outcome=expect(f.login.complete(callback(start))).rejects.toMatchObject({code:'permission',reason:'provider_unreachable'});
    await vi.advanceTimersByTimeAsync(16000);await outcome;
    expect(f.transport).toHaveBeenCalledTimes(5);
  }finally{vi.useRealTimers();}
});
it.each([
  ['http-status',()=>new Response(null,{status:400})],
  ['malformed-tokens',()=>Response.json({access_token:'x'})],
  ['non-json',()=>new Response('not-json',{status:200,headers:{'Content-Type':'application/json'}})],
] as const)('classifies %s token responses as exchange_rejected',async(_kind,respond)=>{
  const f=fixture();const start=await f.login.begin('/dashboard');f.transport.mockResolvedValueOnce(respond());
  await expect(f.login.complete(callback(start))).rejects.toMatchObject({code:'permission',reason:'exchange_rejected'});
});
it.each([
  ['account_not_provisioned',401,'{"code":"account_not_provisioned"}','account_not_provisioned'],
  ['identity_provider_unavailable',503,'{"code":"identity_provider_unavailable"}','identity_provider_unavailable'],
  ['session_rejected',401,'{"code":"authentication_required"}','session_rejected'],
  ['session_rejected-empty',401,null,'session_rejected'],
  ['platform_unavailable',500,null,'platform_unavailable'],
  ['unknown-forbidden',403,null,'unknown'],
  ['unknown-malformed-session',200,'{"subject_id":"not-a-platform-id"}','unknown'],
] as const)('classifies session failure %s',async(_name,status,body,reason)=>{
  vi.useFakeTimers();
  try{
    const f=fixture();const start=await f.login.begin('/dashboard');
    f.transport.mockResolvedValueOnce(Response.json(bearer));
    f.transport.mockImplementation(async()=>body===null?new Response(null,{status}):new Response(body,{status,headers:{'Content-Type':'application/json'}}));
    const outcome=expect(f.login.complete(callback(start))).rejects.toMatchObject({code:'permission',reason});
    await vi.advanceTimersByTimeAsync(16000);await outcome;
    expect(f.token.read()).toBe('');
    expect(f.transport).toHaveBeenCalledTimes(status===503?6:2);
  }finally{vi.useRealTimers();}
});
it('classifies a session transport failure as platform_unavailable',async()=>{
  vi.useFakeTimers();
  try{
    const f=fixture();const start=await f.login.begin('/dashboard');
    f.transport.mockResolvedValueOnce(Response.json(bearer)).mockRejectedValue(new TypeError('offline'));
    const outcome=expect(f.login.complete(callback(start))).rejects.toMatchObject({code:'permission',reason:'platform_unavailable'});
    await vi.advanceTimersByTimeAsync(16000);await outcome;
    expect(f.token.read()).toBe('');
  }finally{vi.useRealTimers();}
});
it('recovers when the platform answers after a few transient failures and never retries the code exchange after an answer',async()=>{
  vi.useFakeTimers();
  try{
    const f=fixture();const start=await f.login.begin('/dashboard');
    f.transport.mockResolvedValueOnce(Response.json(bearer))
      .mockResolvedValueOnce(new Response('{"code":"identity_provider_unavailable"}',{status:503,headers:{'Content-Type':'application/json'}}))
      .mockRejectedValueOnce(new TypeError('offline'))
      .mockResolvedValueOnce(Response.json({subject_id:subject,subject_type:'human',policy_version:2}));
    const outcome=f.login.complete(callback(start));
    await vi.advanceTimersByTimeAsync(16000);
    await expect(outcome).resolves.toMatchObject({returnTo:'/dashboard'});
    expect(f.transport).toHaveBeenCalledTimes(4);
    const tokenCalls=f.transport.mock.calls.filter(call=>String(call[0]).includes('/token'));
    expect(tokenCalls).toHaveLength(1);
  }finally{vi.useRealTimers();}
});
it('classifies a non-human platform subject as not_human',async()=>{
  const f=fixture();const start=await f.login.begin('/dashboard');
  f.transport.mockResolvedValueOnce(Response.json(bearer)).mockResolvedValueOnce(Response.json({subject_id:subject,subject_type:'service',policy_version:2}));
  await expect(f.login.complete(callback(start))).rejects.toMatchObject({code:'permission',reason:'not_human'});
  expect(f.token.read()).toBe('');
});
it('deduplicates StrictMode callbacks, scrubs URL first, and resets completion after exit and retry',async()=>{
  vi.resetModules();vi.stubEnv('VITE_OIDC_ISSUER',config.issuer);vi.stubEnv('VITE_OIDC_CLIENT_ID',config.clientId);
  const saved=storage(),location={origin:'https://platform.example',href:config.redirectUri};
  const replaceState=vi.fn((_state:unknown,_title:string,path:string)=>{location.href=location.origin+path;});
  const transport=vi.fn<typeof fetch>().mockImplementation(async input=>String(input).endsWith('/token')?Response.json(bearer):Response.json(human));
  vi.stubGlobal('window',{location,history:{replaceState},sessionStorage:saved});vi.stubGlobal('fetch',transport);
  try{
    const module=await import('./oidc');
    const callbackUrl=callback(await module.beginLoginRedirect('/settings/models'));location.href=callbackUrl;
    const first=module.completeLoginRedirect(),strict=module.completeLoginRedirect();
    expect(first).toBe(strict);expect(location.href).toBe(config.redirectUri);expect(replaceState).toHaveBeenCalledOnce();
    expect((await first).returnTo).toBe('/settings/models');expect(transport).toHaveBeenCalledTimes(2);
    location.href=callbackUrl;expect(module.completeLoginRedirect()).toBe(first);expect(location.href).toBe(config.redirectUri);expect(transport).toHaveBeenCalledTimes(2);
    module.endPlatformSession();expect(saved.values.size).toBe(0);
    location.href=callback(await module.beginLoginRedirect('/dashboard'));
    const next=module.completeLoginRedirect();expect(next).not.toBe(first);expect((await next).returnTo).toBe('/dashboard');
    await module.beginLoginRedirect('/dashboard'); // Synthetic provider cancellation.
    location.href=config.redirectUri+'?error=access_denied';
    await expect(module.completeLoginRedirect()).rejects.toMatchObject({code:'permission'});
    location.href=callback(await module.beginLoginRedirect('/dashboard'));
    expect((await module.completeLoginRedirect()).returnTo).toBe('/dashboard');
    module.endPlatformSession();
  }finally{vi.unstubAllGlobals();vi.unstubAllEnvs();vi.resetModules();}
});

it.each(['api','hybrid','mock'])('selects the authentication boundary for %s mode',async mode=>{
  vi.resetModules();vi.stubEnv('VITE_DATA_MODE',mode==='api'?'api':'mock');vi.stubEnv('VITE_MODE_MODELS',mode==='hybrid'?'api':'mock');
  try{expect((await import('./oidc')).realAccessEnabled).toBe(mode!=='mock');}finally{vi.unstubAllEnvs();vi.resetModules();}
});

it('does not confuse a policy refresh with cancellation during a Human callback',async()=>{
  const f=fixture(),late=deferred<Response>();f.transport.mockResolvedValueOnce(Response.json(bearer)).mockReturnValueOnce(late.promise);
  const pending=f.login.complete(callback(await f.login.begin('/dashboard')));await vi.waitFor(()=>expect(f.transport).toHaveBeenCalledTimes(2));
  f.token.recheck();late.resolve(Response.json(human));expect((await pending).session.subject_type).toBe('human');expect(f.token.read()).toBe(bearer.access_token);
});

function logoutFixture(shared=storage()){
  const saved=storage(),token=new MemoryAccessToken(),transport=vi.fn<typeof fetch>(),login=new OidcLogin(config,saved,new AccessService('/api',transport,token),transport,Date.now,shared);
  logins.push(login);return {saved,shared,token,transport,login};
}
function logoutCallback(target:string){return config.redirectUri+'?'+new URLSearchParams({state:new URL(target).searchParams.get('state')!});}
it('uses exact native RP logout without exporting any bearer and requires a fresh credential login',async()=>{
  const f=logoutFixture();f.token.accept('private-synthetic-access',60);
  const target=new URL(f.login.beginLogout());
  expect(f.token.read()).toBe('');expect(f.login.loginPaused()).toBe(true);
  expect(target.origin+target.pathname).toBe(config.issuer+'/protocol/openid-connect/logout');
  expect([...target.searchParams.keys()].sort()).toEqual(['client_id','post_logout_redirect_uri','state']);
  expect(target.searchParams.get('post_logout_redirect_uri')).toBe(config.redirectUri);
  expect(target.searchParams.get('state')).toMatch(/^[A-Za-z0-9_-]{43}$/);
  expect(JSON.stringify([...f.saved.values,...f.shared.values])).not.toContain('private-synthetic-access');
  expect(f.transport).not.toHaveBeenCalled();
  f.login.completeLogout(logoutCallback(target.href));expect(f.login.loginPaused()).toBe(true);
  expect(()=>f.login.completeLogout(logoutCallback(target.href))).toThrow();
  const next=new URL(await f.login.begin('/dashboard'));
  expect(next.searchParams.get('prompt')).toBe('login');expect(next.searchParams.get('state')).not.toBe(target.searchParams.get('state'));
});
it.each(['state','duplicate','origin','path','hash','code','issuer','client','redirect','aged','future','malformed'])('rejects %s logout callback without claiming IdP success',kind=>{
  const f=logoutFixture(),url=new URL(logoutCallback(f.login.beginLogout()));
  if(kind==='state')url.searchParams.set('state','wrong');
  if(kind==='duplicate')url.searchParams.append('state',url.searchParams.get('state')!);
  if(kind==='origin')url.hostname='evil.example';
  if(kind==='path')url.pathname='/dashboard';
  if(kind==='hash')url.hash='fragment';
  if(kind==='code')url.searchParams.set('code','unexpected');
  const key='abp.oidc.logout.pending',row=JSON.parse(f.saved.getItem(key)!);
  if(kind==='issuer')row.issuer='https://other.example';
  if(kind==='client')row.clientId='other-client';
  if(kind==='redirect')row.redirectUri='https://other.example/login';
  if(kind==='aged')row.createdAt=Date.now()-600001;
  if(kind==='future')row.createdAt=Date.now()+60000;
  f.saved.setItem(key,kind==='malformed'?'null':JSON.stringify(row));
  expect(()=>f.login.completeLogout(url.href)).toThrow();expect(f.login.loginPaused()).toBe(true);
  expect(f.saved.getItem(key)).toBeNull();expect(f.transport).not.toHaveBeenCalled();
});
it('does not reuse a logout callback after an explicit newer sign-in',async()=>{
  const f=logoutFixture(),old=logoutCallback(f.login.beginLogout());await f.login.begin('/dashboard');
  expect(()=>f.login.completeLogout(old)).toThrow();
});
it.each(['pkce','before-exchange','token-response','human-session'])('another tab logout invalidates %s even before its storage event arrives',async boundary=>{
  const shared=storage(),f=logoutFixture(shared),other=logoutFixture(shared),late=deferred<Response>();
  if(boundary==='pkce'){
    const pending=f.login.begin('/dashboard');other.login.beginLogout();await expect(pending).rejects.toThrow();expect(f.saved.values.size).toBe(0);return;
  }
  const url=callback(await f.login.begin('/dashboard'));
  if(boundary==='before-exchange'){
    other.login.beginLogout();await expect(f.login.complete(url)).rejects.toThrow();expect(f.transport).not.toHaveBeenCalled();return;
  }
  if(boundary==='token-response')f.transport.mockReturnValueOnce(late.promise);
  else f.transport.mockResolvedValueOnce(Response.json(bearer)).mockReturnValueOnce(late.promise);
  const pending=f.login.complete(url);
  if(boundary==='human-session')await vi.waitFor(()=>expect(f.transport).toHaveBeenCalledTimes(2));
  other.login.beginLogout();late.resolve(Response.json(boundary==='token-response'?bearer:human));
  await expect(pending).rejects.toThrow();expect(f.token.read()).toBe('');expect(f.login.loginPaused()).toBe(true);
});
it('clears the pause only after a fresh successful Human login and keeps credentials in memory only',async()=>{
  const f=logoutFixture();f.login.beginLogout();f.transport.mockResolvedValueOnce(Response.json({...bearer,id_token:'discard-id',refresh_token:'discard-refresh'})).mockResolvedValueOnce(Response.json(human));
  await f.login.complete(callback(await f.login.begin('/dashboard')));
  expect(f.login.loginPaused()).toBe(false);expect(f.shared.values.size).toBe(2);expect(f.saved.values.size).toBe(0);
  expect(JSON.stringify([...f.shared.values])).not.toMatch(/discard-|synthetic-bearer/);
});
it('clears the memory bearer even when browser storage refuses logout cleanup',()=>{
  const token=new MemoryAccessToken();token.accept('synthetic',60);const saved=storage();saved.removeItem=()=>{throw Error('storage unavailable');};
  const login=new OidcLogin(config,saved,new AccessService('/api',vi.fn(),token));
  expect(()=>login.beginLogout()).toThrow();expect(token.read()).toBe('');
});
it('scrubs and single-flights the native logout return, and invalidates same-origin tabs on storage events',async()=>{
  vi.resetModules();vi.stubEnv('VITE_OIDC_ISSUER',config.issuer);vi.stubEnv('VITE_OIDC_CLIENT_ID',config.clientId);
  const saved=storage(),shared=storage(),location={origin:'https://platform.example',href:config.redirectUri};
  const replaceState=vi.fn((_state:unknown,_title:string,path:string)=>{location.href=location.origin+path;});
  const listeners=new Map<string,(event:Partial<StorageEvent>)=>void>();
  vi.stubGlobal('window',{location,sessionStorage:saved,localStorage:shared,history:{replaceState},addEventListener:(name:string,listener:(event:Partial<StorageEvent>)=>void)=>{listeners.set(name,listener);}});
  try{
    const module=await import('./oidc'),{accessToken}=await import('./access');
    const receive=listeners.get('storage');
    accessToken.accept('synthetic',60);location.href=logoutCallback(module.oidcLogin!.beginLogout());
    module.completeLogoutRedirect();module.completeLogoutRedirect();
    expect(location.href).toBe(config.redirectUri+'?reason=logout');expect(replaceState).toHaveBeenCalledOnce();expect(module.loginPausedAfterLogout()).toBe(true);
    accessToken.accept('other-tab-token',60);receive?.({key:module.LOGOUT_EPOCH,newValue:'next',oldValue:'prior',storageArea:shared as unknown as Storage});
    expect(accessToken.read()).toBe('');
    accessToken.accept('replacement',60);receive?.({key:'unrelated',newValue:'next',storageArea:shared as unknown as Storage});expect(accessToken.read()).toBe('replacement');
    module.endPlatformSession();
  }finally{vi.unstubAllGlobals();vi.unstubAllEnvs();vi.resetModules();}
});
