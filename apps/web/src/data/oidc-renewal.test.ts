import { afterEach,expect,it,vi } from 'vitest';
import { AccessService,MemoryAccessToken,type AccessSession } from './access';
import { OidcRenewal } from './oidc-renewal';

const human:AccessSession={subject_id:'e58e07e9-3097-4526-a888-1eccd6e6c406',subject_type:'human',policy_version:2};
const refreshed={access_token:'candidate',refresh_token:'next-refresh',token_type:'Bearer',expires_in:60};
const cleanups:OidcRenewal[]=[];
function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {resolve,promise};}
function fixture(){
  let now=0,current=true,throws=false;const token=new MemoryAccessToken(()=>now);token.accept('original',60);
  const transport=vi.fn<typeof fetch>(),service=new AccessService('/api',transport,token);
  const binding={issuer:'https://identity.example/realms/company',clientId:'platform-web',current:()=>{if(throws)throw new Error('synthetic storage unavailable');return current;}};
  const renewal=new OidcRenewal(binding,service,transport,()=>now);renewal.start(human,'initial-refresh',60000);
  cleanups.push(renewal);return {token,transport,renewal,binding,setNow:(value:number)=>{now=value;},invalidateBinding:()=>{current=false;},throwBinding:()=>{throws=true;}};
}
afterEach(()=>{for(const renewal of cleanups.splice(0))renewal.cancel();vi.useRealTimers();});

it('publishes only after same-Human verification, preserving identity and hiding every credential',async()=>{
  const f=fixture(),late=deferred<Response>(),identity=f.token.sessionSnapshot(),policy=f.token.snapshot();
  f.transport.mockResolvedValueOnce(Response.json(refreshed)).mockReturnValueOnce(late.promise);
  const pending=f.renewal.renew();await vi.waitFor(()=>expect(f.transport).toHaveBeenCalledTimes(2));
  expect(f.token.read()).toBe('original');expect(JSON.stringify(f.renewal)).toBe('{}');
  expect(f.transport.mock.calls[0][0]).toBe(f.binding.issuer+'/protocol/openid-connect/token');
  expect(f.transport.mock.calls[0][1]).toMatchObject({method:'POST',credentials:'omit',redirect:'error'});
  expect(String(f.transport.mock.calls[0][1]?.body)).toBe('grant_type=refresh_token&client_id=platform-web&refresh_token=initial-refresh');
  expect(new Headers(f.transport.mock.calls[1][1]?.headers).get('Authorization')).toBe('Bearer candidate');
  late.resolve(Response.json(human));expect(await pending).toEqual({kind:'renewed',expiresAt:60000,renewable:true});
  expect(f.token.read()).toBe('candidate');expect(f.token.sessionSnapshot()).toBe(identity);expect(f.token.snapshot()).toBe(policy);
  f.transport.mockResolvedValueOnce(Response.json({...refreshed,refresh_token:undefined})).mockResolvedValueOnce(Response.json(human));
  expect((await f.renewal.renew()).kind).toBe('renewed');expect(String(f.transport.mock.calls[2][1]?.body)).toContain('refresh_token=next-refresh');
  await f.renewal.renew();expect(f.transport).toHaveBeenCalledTimes(4);f.renewal.cancel();
});
it('subtracts slow body and verification time from the receipt deadline and recovers natural expiry',async()=>{
  const f=fixture(),body=deferred<Uint8Array>(),session=deferred<Response>();
  f.transport.mockResolvedValueOnce(new Response(new ReadableStream({async start(controller){controller.enqueue(await body.promise);controller.close();}}))).mockReturnValueOnce(session.promise);
  f.setNow(59000);const pending=f.renewal.renew();await Promise.resolve();f.setNow(61000);body.resolve(new TextEncoder().encode(JSON.stringify({...refreshed,expires_in:120})));
  await vi.waitFor(()=>expect(f.transport).toHaveBeenCalledTimes(2));f.setNow(64000);f.token.checkAvailability();
  session.resolve(Response.json(human));expect(await pending).toMatchObject({kind:'renewed',expiresAt:179000});
  f.setNow(179001);expect(f.token.read()).toBe('');f.renewal.cancel();
});
it.each(['network','expired-network','http','malformed','oversize','candidate'])('ends %s without retrying an uncertain refresh',async kind=>{
  const f=fixture(),identity=f.token.sessionSnapshot();
  if(kind.endsWith('network')){if(kind==='expired-network')f.setNow(60001);f.transport.mockRejectedValue(new Error('synthetic network'));}
  else if(kind==='http')f.transport.mockResolvedValue(new Response(null,{status:400}));
  else if(kind==='malformed')f.transport.mockResolvedValue(Response.json({...refreshed,expires_in:-1}));
  else if(kind==='oversize')f.transport.mockResolvedValue(new Response(' '.repeat(65537)));
  else f.transport.mockResolvedValueOnce(Response.json(refreshed)).mockResolvedValueOnce(new Response(null,{status:401}));
  expect((await f.renewal.renew()).kind).toBe('ended');
  expect(f.token.read()).toBe(kind==='network'?'original':'');expect(f.token.sessionSnapshot()).toBe(identity);
  const calls=f.transport.mock.calls.length;await f.renewal.renew();expect(f.transport).toHaveBeenCalledTimes(calls);
});
it('keeps the session on a transient provider 503 during candidate verification',async()=>{
  const f=fixture(),identity=f.token.sessionSnapshot();
  f.transport.mockResolvedValueOnce(Response.json(refreshed)).mockResolvedValueOnce(new Response(JSON.stringify({code:'identity_provider_unavailable'}),{status:503,headers:{'Content-Type':'application/json'}}));
  expect((await f.renewal.renew()).kind).toBe('ended');
  expect(f.token.read()).toBe('original');expect(f.token.sessionSnapshot()).toBe(identity);expect(f.token.unavailableSnapshot()).toBe(false);
  const calls=f.transport.mock.calls.length;expect((await f.renewal.renew()).kind).toBe('ended');expect(f.transport).toHaveBeenCalledTimes(calls);
});
it.each(['human','service'])('clears the old identity for a different %s candidate',async subjectType=>{
  const f=fixture(),identity=f.token.sessionSnapshot();
  f.transport.mockResolvedValueOnce(Response.json(refreshed)).mockResolvedValueOnce(Response.json({...human,subject_type:subjectType,subject_id:'d58e07e9-3097-4526-a888-1eccd6e6c406'}));
  await f.renewal.renew();expect(f.token.read()).toBe('');expect(f.token.sessionSnapshot()).toBeGreaterThan(identity);
});
it.each(['cancel','identity','credential','binding','throw'])('does not publish a late result after %s changes',async kind=>{
  const f=fixture(),late=deferred<Response>(),identity=f.token.sessionSnapshot();f.transport.mockReturnValue(late.promise);
  const pending=f.renewal.renew();
  if(kind==='cancel')f.renewal.cancel();
  if(kind==='identity')f.token.accept('replacement',60);
  if(kind==='credential')f.token.rotate('replacement',60,f.token.credentialSnapshot());
  if(kind==='binding')f.invalidateBinding();
  if(kind==='throw')f.throwBinding();
  late.resolve(Response.json(refreshed));expect((await pending).kind).toBe('cancelled');
  expect(f.token.read()).toBe(['identity','credential'].includes(kind)?'replacement':kind==='cancel'?'original':'');
  if(['binding','throw'].includes(kind))expect(f.token.sessionSnapshot()).toBeGreaterThan(identity);
  expect(f.transport).toHaveBeenCalledTimes(1);f.renewal.cancel();
});
it.each(['fetch','body','verification'])('bounds a hanging %s by one total fifteen-second deadline',async phase=>{
  vi.useFakeTimers();const f=fixture();
  if(phase==='fetch')f.transport.mockReturnValue(new Promise(()=>{}));
  if(phase==='body')f.transport.mockResolvedValue(new Response(new ReadableStream({start(){}})));
  if(phase==='verification')f.transport.mockResolvedValueOnce(Response.json(refreshed)).mockReturnValueOnce(new Promise(()=>{}));
  const pending=f.renewal.renew();await vi.advanceTimersByTimeAsync(14999);expect(f.token.read()).toBe('original');
  f.setNow(15000);await vi.advanceTimersByTimeAsync(1);expect((await pending).kind).toBe('ended');
  expect(f.token.read()).toBe(phase==='verification'?'':'original');expect(vi.getTimerCount()).toBe(phase==='verification'?0:1);
  f.setNow(60000);await vi.advanceTimersByTimeAsync(45000);
  expect(f.token.read()).toBe('');expect(f.token.unavailableSnapshot()).toBe(true);expect(vi.getTimerCount()).toBe(0);
});
it('checks the absolute deadline after delayed headers before sending a candidate bearer',async()=>{
  const f=fixture(),late=deferred<Response>();f.transport.mockReturnValue(late.promise);
  const pending=f.renewal.renew();f.setNow(15001);late.resolve(Response.json(refreshed));
  expect((await pending).kind).toBe('ended');expect(f.token.read()).toBe('original');expect(f.transport).toHaveBeenCalledOnce();
});
it('rejects insecure destinations except the original explicit loopback option',()=>{
  const f=fixture();f.renewal.cancel();const service=new AccessService('/api',f.transport,f.token);
  expect(()=>new OidcRenewal({...f.binding,issuer:'http://identity.example'},service)).toThrow();
  expect(()=>new OidcRenewal({...f.binding,issuer:'http://127.0.0.1:19000',allowInsecureLoopback:true},service)).not.toThrow();
  expect(f.transport).not.toHaveBeenCalled();
});
it('keeps the original deadline after a token body network interruption',async()=>{
  const f=fixture();f.transport.mockResolvedValue(new Response(new ReadableStream({start(controller){controller.error(new Error('synthetic interrupted body'));}})));
  expect(await f.renewal.renew()).toEqual({kind:'ended',expiresAt:60000});expect(f.token.read()).toBe('original');
  await f.renewal.renew();expect(f.transport).toHaveBeenCalledOnce();f.setNow(60000);expect(f.token.read()).toBe('');
});
it('does not start candidate verification when a body arrives beyond the absolute deadline',async()=>{
  const f=fixture(),body=deferred<Uint8Array>();
  f.transport.mockResolvedValue(new Response(new ReadableStream({async start(controller){controller.enqueue(await body.promise);controller.close();}})));
  const pending=f.renewal.renew();await Promise.resolve();f.setNow(15001);body.resolve(new TextEncoder().encode(JSON.stringify(refreshed)));
  expect(await pending).toEqual({kind:'ended',expiresAt:60000});expect(f.token.read()).toBe('original');expect(f.transport).toHaveBeenCalledOnce();
});
it.each(['logout','replacement','external-rotation','binding'])('does not install a renewal chain after synchronous recovery notification %s',async change=>{
  const f=fixture();f.setNow(60000);const identity=f.token.sessionSnapshot();let notified=false;
  const unsubscribe=f.token.subscribe(()=>{
    if(notified||f.token.read()!=='candidate')return;notified=true;
    if(change==='logout')f.token.clear();
    if(change==='replacement')f.token.accept('replacement',60);
    if(change==='external-rotation')f.token.rotate('replacement',60,f.token.credentialSnapshot());
    if(change==='binding')f.invalidateBinding();
  });
  f.transport.mockResolvedValueOnce(Response.json(refreshed)).mockResolvedValueOnce(Response.json(human));
  expect(await f.renewal.renew()).toEqual({kind:'cancelled'});expect(notified).toBe(true);
  expect(f.token.read()).toBe(['replacement','external-rotation'].includes(change)?'replacement':'');
  if(change==='logout'||change==='binding')expect(f.token.sessionSnapshot()).toBeGreaterThan(identity);
  await f.renewal.renew();expect(f.transport).toHaveBeenCalledTimes(2);unsubscribe();
});
it.each([true,false])('does not clear or authorize a replacement made by a binding read returning %s',async verdict=>{
  const f=fixture();f.renewal.cancel();let replace=false;
  // Use the same synthetic time domain as the accepted bearer.
  const owned=new OidcRenewal({...f.binding,current:()=>{if(replace){replace=false;f.token.accept('replacement',60);return verdict;}return true;}},new AccessService('/api',f.transport,f.token),f.transport,()=>0);
  cleanups.push(owned);owned.start(human,'synthetic-refresh',60000);replace=true;
  expect(await owned.renew()).toEqual({kind:'cancelled'});expect(f.token.read()).toBe('replacement');expect(f.transport).not.toHaveBeenCalled();
});
it('enforces the deadline during repeated empty body chunks before the timer is dispatched',async()=>{
  const f=fixture();let reads=0;f.transport.mockResolvedValue(new Response(new ReadableStream({pull(controller){f.setNow(++reads*1000);controller.enqueue(new Uint8Array());if(reads===20)controller.close();}})));
  expect(await f.renewal.renew()).toEqual({kind:'ended',expiresAt:60000});expect(f.token.read()).toBe('original');expect(reads).toBeLessThan(20);expect(f.transport).toHaveBeenCalledOnce();
});
it.each(['binding','candidate'])('does not clear a replacement created during %s cancellation',async phase=>{
  const f=fixture(),late=deferred<Response>();
  f.transport.mockImplementationOnce((_input,init)=>{init?.signal?.addEventListener('abort',()=>f.token.accept('replacement',60),{once:true});return late.promise;}).mockResolvedValueOnce(new Response(null,{status:403}));
  const pending=f.renewal.renew();if(phase==='binding')f.invalidateBinding();late.resolve(Response.json(refreshed));
  await pending;expect(f.token.read()).toBe('replacement');expect(f.transport).toHaveBeenCalledTimes(phase==='binding'?1:2);
});
