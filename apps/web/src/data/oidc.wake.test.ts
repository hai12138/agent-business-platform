import {afterEach,beforeEach,expect,it,vi} from 'vitest';

const origin='https://platform.example',issuer='https://identity.example/realms/company';
const human={subject_id:'e58e07e9-3097-4526-a888-1eccd6e6c406',subject_type:'human',policy_version:2};
let module:typeof import('./oidc')|undefined;
function storage(){const values=new Map<string,string>();return {getItem:(key:string)=>values.get(key)??null,setItem:(key:string,value:string)=>{values.set(key,value);},removeItem:(key:string)=>{values.delete(key);}};}
function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {resolve,promise};}
async function fixture(){
  const saved=storage(),shared=storage(),location={origin,href:origin+'/login',replace:vi.fn()};
  const replaceState=vi.fn((_state:unknown,_title:string,path:string)=>{location.href=origin+path;});
  const win=Object.assign(new EventTarget(),{location,sessionStorage:saved,localStorage:shared,history:{replaceState}});
  const doc=Object.assign(new EventTarget(),{visibilityState:'visible'});
  let number=0;
  const transport=vi.fn<typeof fetch>(async input=>String(input).endsWith('/token')
    ?Response.json({access_token:'synthetic-access-'+(++number),refresh_token:'synthetic-refresh-'+number,token_type:'Bearer',expires_in:60})
    :Response.json(human));
  vi.stubGlobal('window',win);vi.stubGlobal('document',doc);vi.stubGlobal('fetch',transport);
  vi.stubEnv('VITE_OIDC_ISSUER',issuer);vi.stubEnv('VITE_OIDC_CLIENT_ID','web');
  module=await import('./oidc');const {accessToken}=await import('./access');
  const start=new URL(await module.beginLoginRedirect('/dashboard'));
  location.href=origin+'/login?'+new URLSearchParams({code:'synthetic-code',state:start.searchParams.get('state')!,iss:issuer});
  await module.completeLoginRedirect();
  return {win,doc,transport,token:accessToken,location,replaceState,shared,saved};
}
beforeEach(()=>{vi.resetModules();vi.useFakeTimers({now:0});});
afterEach(()=>{
  module?.endPlatformSession();module=undefined;expect(vi.getTimerCount()).toBe(0);
  vi.unstubAllGlobals();vi.unstubAllEnvs();vi.useRealTimers();vi.resetModules();
});

it('ignores early focus and hidden visibility changes without starting authentication',async()=>{
  const f=await fixture();
  f.win.dispatchEvent(new Event('focus'));f.doc.dispatchEvent(new Event('visibilitychange'));
  await vi.advanceTimersByTimeAsync(0);expect(f.transport).toHaveBeenCalledTimes(2);
  vi.setSystemTime(54000);f.doc.visibilityState='hidden';f.doc.dispatchEvent(new Event('visibilitychange'));
  await vi.advanceTimersByTimeAsync(0);expect(f.transport).toHaveBeenCalledTimes(2);
  f.doc.visibilityState='visible';f.doc.dispatchEvent(new Event('visibilitychange'));
  await vi.advanceTimersByTimeAsync(0);expect(f.transport).toHaveBeenCalledTimes(4);
  expect(f.token.read()).toBe('synthetic-access-2');expect(f.location.replace).not.toHaveBeenCalled();
  expect(f.replaceState).toHaveBeenCalledOnce();expect(f.saved.getItem('abp.oidc.pkce.pending')).toBeNull();
});
it('coalesces browser focus, visibility and timer wakeups into one exchange',async()=>{
  const f=await fixture(),late=deferred<Response>(),identity=f.token.sessionSnapshot();
  f.transport.mockReturnValueOnce(late.promise);await vi.advanceTimersByTimeAsync(54000);
  f.win.dispatchEvent(new Event('focus'));f.doc.dispatchEvent(new Event('visibilitychange'));f.win.dispatchEvent(new Event('focus'));
  await vi.advanceTimersByTimeAsync(0);expect(f.transport).toHaveBeenCalledTimes(3);
  late.resolve(Response.json({access_token:'synthetic-renewed',refresh_token:'synthetic-next',token_type:'Bearer',expires_in:60}));
  await vi.advanceTimersByTimeAsync(0);expect(f.transport).toHaveBeenCalledTimes(4);expect(f.token.read()).toBe('synthetic-renewed');
  expect(f.token.sessionSnapshot()).toBe(identity);
  await vi.advanceTimersByTimeAsync(54000);expect(f.transport).toHaveBeenCalledTimes(6);
  expect(f.location.href).toBe(origin+'/login');expect(f.location.replace).not.toHaveBeenCalled();expect(f.replaceState).toHaveBeenCalledOnce();
});
it('checks actual expiry on a background focus before releasing a verified replacement',async()=>{
  const f=await fixture(),late=deferred<Response>(),identity=f.token.sessionSnapshot();
  f.transport.mockReturnValueOnce(late.promise);vi.setSystemTime(70000);f.win.dispatchEvent(new Event('focus'));
  expect(f.token.read()).toBe('');expect(f.token.isAvailable()).toBe(false);expect(f.token.unavailableSnapshot()).toBe(false);
  expect(f.transport).toHaveBeenCalledTimes(3);
  late.resolve(Response.json({access_token:'synthetic-recovered',refresh_token:'synthetic-next',token_type:'Bearer',expires_in:60}));
  await vi.advanceTimersByTimeAsync(0);expect(f.token.read()).toBe('synthetic-recovered');expect(f.token.sessionSnapshot()).toBe(identity);
  expect(f.location.replace).not.toHaveBeenCalled();
});
it.each(['cancel','storage'])('cannot revive an ended session through wakeups or late replies after %s',async kind=>{
  const f=await fixture(),late=deferred<Response>();f.transport.mockReturnValueOnce(late.promise);
  vi.setSystemTime(54000);f.win.dispatchEvent(new Event('focus'));expect(f.transport).toHaveBeenCalledTimes(3);
  if(kind==='cancel')module!.endPlatformSession();
  else{
    f.shared.setItem(module!.LOGOUT_EPOCH,'synthetic-other-tab');
    f.win.dispatchEvent(Object.assign(new Event('storage'),{key:module!.LOGOUT_EPOCH,newValue:'synthetic-other-tab',oldValue:null,storageArea:f.shared}));
  }
  const identity=f.token.sessionSnapshot();expect(f.token.read()).toBe('');
  late.resolve(Response.json({access_token:'must-not-revive',refresh_token:'discarded',token_type:'Bearer',expires_in:60}));
  f.win.dispatchEvent(new Event('focus'));f.doc.dispatchEvent(new Event('visibilitychange'));await vi.advanceTimersByTimeAsync(120000);
  expect(f.token.read()).toBe('');expect(f.token.sessionSnapshot()).toBe(identity);expect(f.transport).toHaveBeenCalledTimes(3);
  expect(f.location.replace).not.toHaveBeenCalled();expect(f.saved.getItem('abp.oidc.pkce.pending')).toBeNull();
});
