import { afterEach,beforeEach,expect,it,vi } from 'vitest';
import { AccessService,MemoryAccessToken,type AccessSession } from './access';
import { HttpRepository } from './http';
import { OidcRenewal } from './oidc-renewal';

const human:AccessSession={subject_id:'e58e07e9-3097-4526-a888-1eccd6e6c406',subject_type:'human',policy_version:2};
const other:AccessSession={...human,subject_id:'d58e07e9-3097-4526-a888-1eccd6e6c406'};
const refreshed={access_token:'candidate-synthetic',refresh_token:'next-refresh-synthetic',token_type:'Bearer',expires_in:60};
const cleanups:OidcRenewal[]=[];
function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {resolve,promise};}
function fixture(){
  const token=new MemoryAccessToken();token.accept('original-synthetic',60);
  const config={issuer:'https://identity.example/realms/company',clientId:'web',redirectUri:'https://platform.example/login'};
  const fixed={...config};let epoch='first',broken=false;
  const api=vi.fn<typeof fetch>(async()=>Response.json(human)),exchange=vi.fn<typeof fetch>(async()=>Response.json(refreshed));
  const service=new AccessService('/api',api,token),http=new HttpRepository('/api',api,token);
  const renewal=new OidcRenewal({...config,current:()=>{
    if(broken)throw new Error('synthetic inaccessible epoch');
    return epoch==='first'&&config.issuer===fixed.issuer&&config.clientId===fixed.clientId&&config.redirectUri===fixed.redirectUri;
  }},service,exchange);
  renewal.start(human,'initial-refresh-synthetic',60000);cleanups.push(renewal);
  return {token,api,exchange,service,http,renewal,config,nextEpoch:()=>{epoch='next';},breakEpoch:()=>{broken=true;}};
}
beforeEach(()=>vi.useFakeTimers({now:0}));
afterEach(()=>{
  for(const renewal of cleanups.splice(0))renewal.cancel();
  expect(vi.getTimerCount()).toBe(0);vi.restoreAllMocks();vi.unstubAllGlobals();vi.useRealTimers();
});

it.each(['same-identity','replacement'])('preserves a newer start triggered synchronously by cancellation: %s',async change=>{
  const f=fixture();let next:Promise<unknown>|undefined;
  f.exchange.mockImplementationOnce((_input,init)=>new Promise(()=>{
    init?.signal?.addEventListener('abort',()=>{
      if(change==='replacement'){f.token.accept('replacement-synthetic',60);f.api.mockImplementation(async()=>Response.json(other));}
      expect(f.renewal.start(change==='replacement'?other:human,'new-chain-refresh',60000)).toBe(true);
      next=f.renewal.renew();
    },{once:true});
  }));
  const previous=f.renewal.renew();
  expect(f.renewal.start(human,'stale-outer-refresh',60000)).toBe(false);
  expect(next).toBeDefined();expect(await previous).toEqual({kind:'cancelled'});
  expect(await next).toMatchObject({kind:'renewed'});expect(f.token.read()).toBe('candidate-synthetic');
  expect(String(f.exchange.mock.calls[1][1]?.body)).toContain('refresh_token=new-chain-refresh');
  await vi.advanceTimersByTimeAsync(54000);expect(f.exchange).toHaveBeenCalledTimes(3);
  expect(String(f.exchange.mock.calls[2][1]?.body)).toContain('refresh_token=next-refresh-synthetic');
  expect(f.exchange.mock.calls.some(([,init])=>String(init?.body).includes('stale-outer-refresh'))).toBe(false);
  expect(vi.getTimerCount()).toBe(1);f.token.clear();expect(vi.getTimerCount()).toBe(0);
});
it.each(['identity','credential'])('does not bind old start input to a synchronously replaced %s',async change=>{
  const f=fixture();
  f.exchange.mockImplementationOnce((_input,init)=>new Promise(()=>{
    init?.signal?.addEventListener('abort',()=>{
      if(change==='identity')f.token.accept('replacement-synthetic',60);
      else f.token.rotate('replacement-synthetic',60,f.token.credentialSnapshot());
    },{once:true});
  }));
  const previous=f.renewal.renew();
  expect(f.renewal.start(human,'stale-outer-refresh',60000)).toBe(false);
  expect(await previous).toEqual({kind:'cancelled'});expect(f.token.read()).toBe('replacement-synthetic');
  expect(await f.renewal.renew()).toEqual({kind:'cancelled'});expect(f.exchange).toHaveBeenCalledOnce();expect(vi.getTimerCount()).toBe(0);
});

it.each(['fetch','body'] as const)('isolates logout, replacement and epoch changes during candidate %s',async phase=>{
  for(const change of ['logout','replacement','epoch','inaccessible'] as const){
    const f=fixture(),response=deferred<Response>(),body=deferred<unknown>(),candidate=Response.json(human);
    if(phase==='fetch')f.api.mockReturnValueOnce(response.promise);
    else {vi.spyOn(candidate,'json').mockReturnValue(body.promise);f.api.mockResolvedValueOnce(candidate);}
    const pending=f.renewal.renew();await vi.advanceTimersByTimeAsync(0);
    expect(f.api).toHaveBeenCalledOnce();const identity=f.token.sessionSnapshot();
    if(change==='logout')f.token.clear();if(change==='replacement')f.token.accept('replacement-synthetic',60);
    if(change==='epoch')f.nextEpoch();if(change==='inaccessible')f.breakEpoch();
    if(change==='logout'||change==='replacement')expect(await pending).toEqual({kind:'cancelled'});
    // Late results must recheck the binding without needing a storage event or wakeup.
    response.resolve(Response.json(human));body.resolve(human);expect(await pending).toEqual({kind:'cancelled'});
    await vi.advanceTimersByTimeAsync(0);
    expect(f.token.read()).toBe(change==='replacement'?'replacement-synthetic':'');
    expect(f.token.sessionSnapshot()).toBeGreaterThan(identity);
    expect(f.api.mock.calls[0][1]?.signal?.aborted).toBe(true);
    await f.renewal.wake();await f.renewal.renew();expect(f.exchange).toHaveBeenCalledOnce();
    expect(vi.getTimerCount()).toBe(0);f.renewal.cancel();
  }
});
it('ignores an old candidate refusal after another identity has been accepted',async()=>{
  const f=fixture(),late=deferred<Response>();f.api.mockReturnValueOnce(late.promise);
  const pending=f.renewal.renew();await vi.advanceTimersByTimeAsync(0);
  f.token.accept('replacement-synthetic',60);const identity=f.token.sessionSnapshot(),credential=f.token.credentialSnapshot();
  late.resolve(new Response(null,{status:401}));expect(await pending).toEqual({kind:'cancelled'});
  await vi.advanceTimersByTimeAsync(0);expect(f.token.read()).toBe('replacement-synthetic');
  expect(f.token.sessionSnapshot()).toBe(identity);expect(f.token.credentialSnapshot()).toBe(credential);
  expect(f.token.unavailableSnapshot()).toBe(false);expect(vi.getTimerCount()).toBe(0);
});
it.each(['issuer','clientId','redirectUri'] as const)('rejects a changed %s binding before sending refresh',async key=>{
  const f=fixture(),identity=f.token.sessionSnapshot();f.config[key]+='changed';
  expect(await f.renewal.renew()).toEqual({kind:'cancelled'});expect(f.exchange).not.toHaveBeenCalled();
  expect(f.token.read()).toBe('');expect(f.token.sessionSnapshot()).toBeGreaterThan(identity);expect(vi.getTimerCount()).toBe(0);
});

it.each(['access','http'] as const)('keeps the live renewal chain after an old %s 401 and stops it after a current 401',async kind=>{
  const f=fixture(),late=deferred<Response>();f.api.mockReturnValueOnce(late.promise);
  const request=()=>kind==='access'?f.service.session():f.http.request('/synthetic','POST',{value:'synthetic'});
  const old=request().catch(error=>error),identity=f.token.sessionSnapshot();
  expect(await f.renewal.renew()).toMatchObject({kind:'renewed'});
  late.resolve(new Response(null,{status:401}));expect(await old).toMatchObject({code:'permission'});
  expect(f.token.read()).toBe('candidate-synthetic');expect(f.token.sessionSnapshot()).toBe(identity);expect(vi.getTimerCount()).toBe(1);
  await vi.advanceTimersByTimeAsync(54000);expect(f.exchange).toHaveBeenCalledTimes(2);expect(f.api).toHaveBeenCalledTimes(3);
  if(kind==='http')expect(f.api.mock.calls.filter(([,init])=>init?.method==='POST')).toHaveLength(1);
  f.api.mockResolvedValueOnce(new Response(null,{status:401}));
  await expect(request()).rejects.toMatchObject({code:'permission'});
  expect(f.token.unavailableSnapshot()).toBe(true);expect(f.token.sessionSnapshot()).toBe(identity);expect(vi.getTimerCount()).toBe(0);
  const calls=f.api.mock.calls.length;await vi.advanceTimersByTimeAsync(120000);await f.renewal.wake();
  await expect(request()).rejects.toMatchObject({code:'permission'});expect(f.api).toHaveBeenCalledTimes(calls);
  expect(f.exchange).toHaveBeenCalledTimes(2);
});
it.each(['access','http'] as const)('cancels candidate verification when a current %s request is refused',async kind=>{
  const f=fixture(),candidate=deferred<Response>();f.api.mockReturnValueOnce(candidate.promise);
  const pending=f.renewal.renew();await vi.advanceTimersByTimeAsync(0);
  f.api.mockResolvedValueOnce(new Response(null,{status:401}));
  await expect(kind==='access'?f.service.session():f.http.request('/synthetic')).rejects.toMatchObject({code:'permission'});
  expect(await pending).toEqual({kind:'cancelled'});candidate.resolve(Response.json(human));await vi.advanceTimersByTimeAsync(0);
  expect(f.token.read()).toBe('');expect(f.token.unavailableSnapshot()).toBe(true);expect(vi.getTimerCount()).toBe(0);
  await f.renewal.wake();expect(f.exchange).toHaveBeenCalledOnce();expect(f.api).toHaveBeenCalledTimes(2);
});

it('keeps renewal credentials out of storage, navigation, logs and public results',async()=>{
  const forbidden=vi.fn(()=>{throw new Error('forbidden browser side effect');});
  const store={getItem:forbidden,setItem:forbidden,removeItem:forbidden,clear:forbidden};
  const location={assign:forbidden,replace:forbidden,set href(_value:string){forbidden();}};
  const history={pushState:forbidden,replaceState:forbidden};
  for(const [key,value] of Object.entries({localStorage:store,sessionStorage:store,indexedDB:{open:forbidden,deleteDatabase:forbidden},location,history}))vi.stubGlobal(key,value);
  vi.stubGlobal('window',{localStorage:store,sessionStorage:store,indexedDB:{open:forbidden},location,history});
  const logs=['debug','info','warn','error','log'] as const,spies=logs.map(name=>vi.spyOn(console,name).mockImplementation(()=>{}));
  const f=fixture(),results=[await f.renewal.renew()];
  f.exchange.mockRejectedValueOnce(new Error('next-refresh-synthetic'));results.push(await f.renewal.renew());f.renewal.cancel();
  expect(forbidden).not.toHaveBeenCalled();for(const spy of spies)expect(spy).not.toHaveBeenCalled();
  expect(Reflect.ownKeys(f.renewal)).toEqual([]);expect(JSON.stringify(f.renewal)).toBe('{}');
  const publicResult=JSON.stringify(results);for(const secret of ['original-synthetic','candidate-synthetic','initial-refresh-synthetic','next-refresh-synthetic'])expect(publicResult).not.toContain(secret);
  for(const [url,init] of f.exchange.mock.calls){
    expect(url).toBe('https://identity.example/realms/company/protocol/openid-connect/token');
    expect(init).toMatchObject({credentials:'omit',redirect:'error'});
    expect([...new URLSearchParams(String(init?.body)).keys()].sort()).toEqual(['client_id','grant_type','refresh_token']);
  }
  expect(f.api).toHaveBeenCalledOnce();expect(f.api.mock.calls[0][0]).toBe('/api/v1/access/session');
  expect(f.api.mock.calls[0][1]?.body).toBeUndefined();expect(new Headers(f.api.mock.calls[0][1]?.headers).get('Authorization')).toBe('Bearer candidate-synthetic');
  expect(String(f.api.mock.calls[0][0])).not.toContain('synthetic');
});
