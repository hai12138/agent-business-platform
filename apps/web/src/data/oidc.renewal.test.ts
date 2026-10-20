import { afterEach,beforeEach,expect,it,vi } from 'vitest';
import { AccessService,MemoryAccessToken } from './access';
import { LOGOUT_EPOCH,OidcLogin } from './oidc';

const human={subject_id:'e58e07e9-3097-4526-a888-1eccd6e6c406',subject_type:'human',policy_version:2};
const tokens={access_token:'synthetic-access',token_type:'Bearer',expires_in:60,refresh_token:'synthetic-refresh'};
const logins:OidcLogin[]=[];
function storage(){const values=new Map<string,string>();return {values,getItem:(key:string)=>values.get(key)??null,setItem:(key:string,value:string)=>{values.set(key,value);},removeItem:(key:string)=>{values.delete(key);}};}
function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {resolve,promise};}
function fixture(){
  const config={issuer:'https://identity.example/realms/company',clientId:'web',redirectUri:'https://platform.example/login',allowInsecureLoopback:false};
  const saved=storage(),shared=storage(),token=new MemoryAccessToken();let refreshes=0;
  const transport=vi.fn<typeof fetch>(async(input,init)=>{
    if(!String(input).endsWith('/token'))return Response.json(human);
    const refresh=String(init?.body).includes('grant_type=refresh_token');if(refresh)refreshes++;
    return Response.json({...tokens,access_token:refresh?'synthetic-renewed-'+refreshes:tokens.access_token,refresh_token:refresh?'synthetic-next-'+refreshes:tokens.refresh_token});
  });
  const login=new OidcLogin(config,saved,new AccessService('/api',transport,token),transport,Date.now,shared);logins.push(login);
  async function callback(){const start=new URL(await login.begin('/settings/models'));return config.redirectUri+'?'+new URLSearchParams({code:'synthetic-code',state:start.searchParams.get('state')!,iss:config.issuer});}
  return {login,config,saved,shared,token,transport,callback,complete:async()=>login.complete(await callback())};
}
beforeEach(()=>vi.useFakeTimers({now:1000}));
afterEach(()=>{for(const login of logins.splice(0))login.cancel();expect(vi.getTimerCount()).toBe(0);vi.useRealTimers();});

it('starts private renewal only after Human verification and keeps three cycles in the same identity',async()=>{
  const f=fixture(),late=deferred<Response>();f.transport.mockResolvedValueOnce(Response.json(tokens)).mockReturnValueOnce(late.promise);
  const pending=f.complete();await vi.waitFor(()=>expect(f.transport).toHaveBeenCalledTimes(2));
  await vi.advanceTimersByTimeAsync(10000);expect(f.transport).toHaveBeenCalledTimes(2);
  late.resolve(Response.json(human));await pending;const identity=f.token.sessionSnapshot(),policy=f.token.snapshot();
  await vi.advanceTimersByTimeAsync(160000);
  expect(f.token.read()).toBe('synthetic-renewed-3');expect(f.token.sessionSnapshot()).toBe(identity);expect(f.token.snapshot()).toBe(policy);
  expect(f.transport).toHaveBeenCalledTimes(8);
  expect(JSON.stringify([...f.saved.values,...f.shared.values])).not.toMatch(/synthetic-(access|renewed|refresh|next)/);
  expect(JSON.stringify(f.login)).not.toMatch(/synthetic-(refresh|next)/);
});
it('does not extend initial bearer expiry by response-body or Human-verification time',async()=>{
  const f=fixture(),body=deferred<unknown>(),session=deferred<Response>(),response=Response.json({});
  const read=vi.spyOn(response,'json').mockReturnValue(body.promise);
  f.transport.mockResolvedValueOnce(response).mockReturnValueOnce(session.promise);
  const pending=f.complete();await vi.waitFor(()=>expect(read).toHaveBeenCalledOnce());const received=Date.now();
  await vi.advanceTimersByTimeAsync(2000);body.resolve({...tokens,expires_in:5,refresh_token:undefined});
  await vi.waitFor(()=>expect(f.transport).toHaveBeenCalledTimes(2));await vi.advanceTimersByTimeAsync(1000);
  session.resolve(Response.json(human));await pending;expect(f.token.read()).toBe(tokens.access_token);
  vi.setSystemTime(received+5001);await f.login.wake();
  expect(f.token.read()).toBe('');expect(f.token.unavailableSnapshot()).toBe(true);expect(f.transport).toHaveBeenCalledTimes(2);
});
it('rejects an initial token already expired while its body was read',async()=>{
  const f=fixture(),body=deferred<unknown>(),response=Response.json({}),read=vi.spyOn(response,'json').mockReturnValue(body.promise);
  f.transport.mockResolvedValueOnce(response);const pending=f.complete(),rejected=expect(pending).rejects.toMatchObject({code:'permission'});
  await vi.waitFor(()=>expect(read).toHaveBeenCalledOnce());await vi.advanceTimersByTimeAsync(6000);
  body.resolve({...tokens,expires_in:5});await rejected;expect(f.transport).toHaveBeenCalledOnce();expect(f.token.read()).toBe('');
});
it('maintains an expiry watchdog without a refresh token and does not automatically log in',async()=>{
  const f=fixture();f.transport.mockResolvedValueOnce(Response.json({...tokens,refresh_token:undefined}));
  await f.complete();const identity=f.token.sessionSnapshot();
  await vi.advanceTimersByTimeAsync(60000);expect(f.token.read()).toBe('');expect(f.token.unavailableSnapshot()).toBe(true);
  expect(f.token.sessionSnapshot()).toBe(identity);expect(f.transport).toHaveBeenCalledTimes(2);expect(vi.getTimerCount()).toBe(0);
});
it.each(['issuer','clientId','redirectUri','allowInsecureLoopback','epoch'])('ends the old lifecycle when its %s binding changes',async field=>{
  const f=fixture();await f.complete();const identity=f.token.sessionSnapshot();
  if(field==='epoch')f.shared.setItem(LOGOUT_EPOCH,'new-logout');
  else if(field==='allowInsecureLoopback')f.config.allowInsecureLoopback=true;
  else f.config[field as 'issuer'|'clientId'|'redirectUri']+='-changed';
  await f.login.wake();expect(f.token.read()).toBe('');expect(f.token.sessionSnapshot()).toBeGreaterThan(identity);
  expect(f.transport).toHaveBeenCalledTimes(2);expect(vi.getTimerCount()).toBe(0);
});
it.each(['issuer','clientId','redirectUri','allowInsecureLoopback'])('rejects an initial response after the %s configuration changes',async field=>{
  const f=fixture(),late=deferred<Response>();f.transport.mockReturnValueOnce(late.promise);
  const url=await f.callback(),pending=f.login.complete(url),rejected=expect(pending).rejects.toMatchObject({code:'permission'});
  if(field==='allowInsecureLoopback')f.config.allowInsecureLoopback=true;else f.config[field as 'issuer'|'clientId'|'redirectUri']+='-changed';
  late.resolve(Response.json(tokens));await rejected;expect(f.token.read()).toBe('');expect(f.transport).toHaveBeenCalledOnce();
});
it('does not let an old renewal or callback failure destroy a later verified lifecycle',async()=>{
  const f=fixture(),late=deferred<Response>();await f.complete();
  f.transport.mockResolvedValueOnce(Response.json({...tokens,access_token:'old-candidate'})).mockReturnValueOnce(late.promise);
  vi.setSystemTime(55001);const previous=f.login.wake();await vi.waitFor(()=>expect(f.transport).toHaveBeenCalledTimes(4));
  await f.complete();late.resolve(new Response(null,{status:401}));await previous;
  expect(f.token.read()).toBe(tokens.access_token);
  await vi.advanceTimersByTimeAsync(54000);expect(f.token.read()).toBe('synthetic-renewed-1');
  const old=deferred<Response>();f.transport.mockReturnValueOnce(old.promise);
  const rejected=f.login.complete(await f.callback()),assertRejected=expect(rejected).rejects.toThrow();
  await f.complete();old.resolve(new Response(null,{status:400}));await assertRejected;
  await vi.advanceTimersByTimeAsync(54000);expect(f.token.read()).toBe('synthetic-renewed-2');
});
it('cancels private renewal even when logout storage cleanup throws',async()=>{
  const f=fixture();await f.complete();f.saved.removeItem=()=>{throw Error('synthetic storage unavailable');};
  expect(()=>f.login.cancel()).toThrow();expect(f.token.read()).toBe('');expect(vi.getTimerCount()).toBe(0);
  f.saved.removeItem=key=>{f.saved.values.delete(key);};await vi.advanceTimersByTimeAsync(120000);expect(f.transport).toHaveBeenCalledTimes(2);
});
it('does not publish an old login response when an epoch read synchronously replaces identity',async()=>{
  const f=fixture(),late=deferred<Response>(),response=Response.json(tokens);f.transport.mockReturnValueOnce(late.promise);
  const pending=f.login.complete(await f.callback()),rejected=expect(pending).rejects.toMatchObject({code:'permission'});
  const read=f.shared.getItem;let changed=false;
  vi.spyOn(response,'json').mockImplementation(async()=>{
    f.shared.getItem=key=>{const value=read(key);if(key===LOGOUT_EPOCH&&!changed){changed=true;f.token.accept('replacement',60);}return value;};return tokens;
  });
  late.resolve(response);await rejected;
  expect(f.token.read()).toBe('replacement');expect(f.transport).toHaveBeenCalledOnce();expect(vi.getTimerCount()).toBe(0);
});
it.each(['begin','logout'])('stops old %s when abort synchronously starts a newer attempt',async action=>{
  const f=fixture();await f.complete();let replacement:Promise<string>|undefined;
  f.transport.mockImplementationOnce((_input,init)=>new Promise(()=>{
    init?.signal?.addEventListener('abort',()=>{replacement=f.login.begin('/dashboard',true);},{once:true});
  }));
  vi.setSystemTime(55001);const pending=f.login.wake();
  if(action==='begin')await expect(f.login.begin('/security/users')).rejects.toMatchObject({code:'permission'});
  else expect(()=>f.login.beginLogout()).toThrow();
  await pending;expect(replacement).toBeDefined();const target=new URL(await replacement!);
  const saved=JSON.parse(f.saved.getItem('abp.oidc.pkce.pending')!);
  expect(saved.state).toBe(target.searchParams.get('state'));expect(saved.returnTo).toBe('/dashboard');
  expect(target.searchParams.get('prompt')).toBe('login');expect(saved.forceAuthentication).toBe(true);
  expect(f.shared.getItem(LOGOUT_EPOCH)).toBeNull();
});
it.each(['begin','logout'])('stops old %s after a clear notification installs replacement identity and pending work',async action=>{
  const f=fixture();await f.complete();let replaced=false;
  const unsubscribe=f.token.subscribe(()=>{if(!replaced&&!f.token.read()){
    replaced=true;f.token.accept('replacement',60);f.saved.setItem('abp.oidc.pkce.pending','new-pending');f.shared.setItem(LOGOUT_EPOCH,'new-epoch');
  }});
  try{
    if(action==='begin')await expect(f.login.begin('/dashboard')).rejects.toMatchObject({code:'permission'});
    else expect(()=>f.login.beginLogout()).toThrow();
    expect(f.token.read()).toBe('replacement');expect(f.saved.getItem('abp.oidc.pkce.pending')).toBe('new-pending');
    expect(f.shared.getItem(LOGOUT_EPOCH)).toBe('new-epoch');
  }finally{unsubscribe();}
});
