import { afterEach,beforeEach,expect,it,vi } from 'vitest';
import { AccessService,MemoryAccessToken,type AccessSession } from './access';
import { OidcRenewal } from './oidc-renewal';

const human:AccessSession={subject_id:'e58e07e9-3097-4526-a888-1eccd6e6c406',subject_type:'human',policy_version:2};
const cleanups:OidcRenewal[]=[];
function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {resolve,promise};}
function fixture(lifetime=60,refresh:unknown='initial-refresh'){
  const token=new MemoryAccessToken();token.accept('original',lifetime);let count=0;
  const transport=vi.fn<typeof fetch>(async input=>String(input).endsWith('/token')?
    Response.json({access_token:'candidate-'+(++count),refresh_token:'refresh-'+count,token_type:'Bearer',expires_in:lifetime}):Response.json(human));
  const renewal=new OidcRenewal({issuer:'https://identity.example/realms/company',clientId:'web',current:()=>true},new AccessService('/api',transport,token),transport);
  renewal.start(human,refresh,Date.now()+lifetime*1000);cleanups.push(renewal);return {token,transport,renewal};
}
beforeEach(()=>vi.useFakeTimers({now:0}));
afterEach(()=>{for(const renewal of cleanups.splice(0))renewal.cancel();expect(vi.getTimerCount()).toBe(0);vi.useRealTimers();});

it('renews across three scheduled lifetimes without identity or policy notifications',async()=>{
  const f=fixture(),identity=f.token.sessionSnapshot(),policy=f.token.snapshot(),listener=vi.fn();f.token.subscribe(listener);
  await vi.advanceTimersByTimeAsync(162000);
  expect(f.transport).toHaveBeenCalledTimes(6);expect(f.token.read()).toBe('candidate-3');
  expect(f.token.sessionSnapshot()).toBe(identity);expect(f.token.snapshot()).toBe(policy);expect(listener).not.toHaveBeenCalled();
  expect(vi.getTimerCount()).toBe(1);
});
it('ignores early wakeups and shares one promise between timer, focus and visible wakeups',async()=>{
  const f=fixture(),late=deferred<Response>();f.transport.mockReturnValueOnce(late.promise);
  await f.renewal.wake();await f.renewal.wake();expect(f.transport).not.toHaveBeenCalled();
  await vi.advanceTimersByTimeAsync(54000);
  const pending=f.renewal.wake();expect(f.renewal.wake()).toBe(pending);expect(f.renewal.renew()).toBe(pending);
  expect(f.transport).toHaveBeenCalledOnce();
  late.resolve(Response.json({access_token:'candidate',refresh_token:'next',token_type:'Bearer',expires_in:60}));
  expect((await pending)?.kind).toBe('renewed');expect(f.transport).toHaveBeenCalledTimes(2);expect(vi.getTimerCount()).toBe(1);
});
it('checks the real clock on background recovery before verifying a new bearer',async()=>{
  const f=fixture(),identity=f.token.sessionSnapshot(),listener=vi.fn();f.token.subscribe(listener);
  vi.setSystemTime(70000);const pending=f.renewal.wake();
  expect(f.token.read()).toBe('');expect(listener).toHaveBeenCalledOnce();expect(f.token.unavailableSnapshot()).toBe(false);
  await pending;expect(f.token.read()).toBe('candidate-1');expect(f.token.sessionSnapshot()).toBe(identity);
  expect(f.transport).toHaveBeenCalledTimes(2);expect(vi.getTimerCount()).toBe(1);
});
it('adopts the candidate before old expiry while verification is in flight (policy change)',async()=>{
  const f=fixture(),late=deferred<Response>(),epoch=f.token.availabilitySnapshot();
  f.transport.mockResolvedValueOnce(Response.json({access_token:'candidate',refresh_token:'next',token_type:'Bearer',expires_in:60})).mockReturnValueOnce(late.promise);
  await vi.advanceTimersByTimeAsync(54000);const pending=f.renewal.wake();
  await vi.advanceTimersByTimeAsync(6001);
  // POLICY CHANGE (deliberate): a slow verification no longer lets the old token lapse; the candidate is adopted
  // provisionally before the old expiry and verification continues in the background.
  expect(f.token.read()).toBe('candidate');expect(f.token.availabilitySnapshot()).toBe(epoch);expect(f.token.unavailableSnapshot()).toBe(false);
  expect(f.transport.mock.calls.length).toBeGreaterThanOrEqual(2);late.resolve(Response.json(human));await pending;
  expect(f.token.read()).toBe('candidate');expect(f.token.unavailableSnapshot()).toBe(false);
});
it('maintains the original expiry watchdog when login has no refresh token',async()=>{
  const f=fixture(60,null),identity=f.token.sessionSnapshot();
  await vi.advanceTimersByTimeAsync(59999);expect(f.token.read()).toBe('original');expect(f.transport).not.toHaveBeenCalled();
  await vi.advanceTimersByTimeAsync(1);
  expect(f.token.read()).toBe('');expect(f.token.unavailableSnapshot()).toBe(true);expect(f.token.sessionSnapshot()).toBe(identity);
  expect(f.transport).not.toHaveBeenCalled();expect(vi.getTimerCount()).toBe(0);
});
it('keeps an uncertain refresh and retries it after the original bearer deadline',async()=>{
  const f=fixture();f.transport.mockRejectedValue(new Error('synthetic connection loss'));
  await vi.advanceTimersByTimeAsync(48000);expect(f.token.read()).toBe('original');expect(f.transport).toHaveBeenCalledOnce();
  await f.renewal.wake();expect(f.transport).toHaveBeenCalledOnce(); // the retry is not due yet
  await vi.advanceTimersByTimeAsync(12000);
  expect(f.token.read()).toBe('');expect(f.token.unavailableSnapshot()).toBe(false);expect(vi.getTimerCount()).toBe(1);
  expect(f.transport.mock.calls.length).toBeGreaterThan(1);
});
it('keeps automatic requests at least one second apart for very short lifetimes',async()=>{
  const f=fixture(0.1);await vi.advanceTimersByTimeAsync(999);
  expect(f.transport).not.toHaveBeenCalled();expect(f.token.read()).toBe('');expect(f.token.unavailableSnapshot()).toBe(false);
  await vi.advanceTimersByTimeAsync(2001);expect(f.transport).toHaveBeenCalledTimes(6);expect(vi.getTimerCount()).toBe(1);
});
it('segments long browser timers without early exchange or a zero-delay loop',async()=>{
  const f=fixture(4000000);await vi.advanceTimersByTimeAsync(2147483647);
  expect(f.transport).not.toHaveBeenCalled();expect(f.token.read()).toBe('original');expect(vi.getTimerCount()).toBe(1);
});
it.each(['cancel','logout','replace','invalidate'])('removes scheduled work immediately on %s',async kind=>{
  const f=fixture();
  if(kind==='cancel')f.renewal.cancel();if(kind==='logout')f.token.clear();
  if(kind==='replace')f.token.accept('replacement',60);if(kind==='invalidate')f.token.invalidate();
  expect(vi.getTimerCount()).toBe(0);await vi.advanceTimersByTimeAsync(120000);expect(f.transport).not.toHaveBeenCalled();
});
it('does not let a cancelled pending promise clear the replacement chain or its schedule',async()=>{
  const f=fixture(),old=deferred<Response>();f.transport.mockReturnValueOnce(old.promise);
  const previous=f.renewal.renew();await Promise.resolve();
  f.renewal.cancel();f.token.accept('replacement',60);f.renewal.start(human,'replacement-refresh',60000);
  const next=f.renewal.renew();expect(next).not.toBe(previous);old.resolve(Response.json({access_token:'old',token_type:'Bearer',expires_in:60}));
  expect((await previous).kind).toBe('cancelled');expect((await next).kind).toBe('renewed');
  expect(f.token.read()).toBe('candidate-1');expect(vi.getTimerCount()).toBe(1);
  await vi.advanceTimersByTimeAsync(54000);expect(f.token.read()).toBe('candidate-2');
});
it('ends final failures without another scheduled exchange',async()=>{
  const f=fixture();f.transport.mockResolvedValue(new Response(null,{status:400}));
  await vi.advanceTimersByTimeAsync(54000);expect(f.token.unavailableSnapshot()).toBe(true);expect(vi.getTimerCount()).toBe(0);
  await vi.advanceTimersByTimeAsync(120000);await f.renewal.wake();expect(f.transport).toHaveBeenCalledOnce();
});
it('shares pending work even when the transport synchronously triggers another wakeup',async()=>{
  const f=fixture();let during:ReturnType<OidcRenewal['wake']>|undefined;
  f.transport.mockImplementationOnce(async()=>{
    during=f.renewal.wake();expect(f.renewal.renew()).toBe(during);
    return Response.json({access_token:'candidate',refresh_token:'next',token_type:'Bearer',expires_in:60});
  });
  const pending=f.renewal.renew();expect(during).toBe(pending);
  await pending;expect(f.transport).toHaveBeenCalledTimes(2);expect(vi.getTimerCount()).toBe(1);
});
it('preserves a replacement started synchronously by an aborted exchange listener',async()=>{
  const f=fixture();let next:ReturnType<OidcRenewal['renew']>|undefined;
  f.transport.mockImplementationOnce((_input,init)=>new Promise(()=>{
    init?.signal?.addEventListener('abort',()=>{
      f.token.accept('replacement',60);f.renewal.start(human,'replacement-refresh',Date.now()+60000);next=f.renewal.renew();
    },{once:true});
  }));
  const previous=f.renewal.renew();f.renewal.cancel();expect(next).toBeDefined();
  expect((await previous).kind).toBe('cancelled');expect((await next)?.kind).toBe('renewed');
  expect(f.token.read()).toBe('candidate-1');expect(vi.getTimerCount()).toBe(1);
});
it('watches the new bearer deadline when a successful response has no next refresh',async()=>{
  const f=fixture();f.transport.mockResolvedValueOnce(Response.json({access_token:'candidate',token_type:'Bearer',expires_in:60}));
  await vi.advanceTimersByTimeAsync(48000);expect(f.token.read()).toBe('candidate');expect(vi.getTimerCount()).toBe(1);
  await vi.advanceTimersByTimeAsync(59999);expect(f.token.read()).toBe('candidate');
  await vi.advanceTimersByTimeAsync(1);expect(f.token.unavailableSnapshot()).toBe(true);
  expect(f.transport).toHaveBeenCalledTimes(2);expect(vi.getTimerCount()).toBe(0);
});
it('keeps the session and retries when an expired bearer cannot reach the provider',async()=>{
  const f=fixture(),identity=f.token.sessionSnapshot();f.transport.mockRejectedValue(new Error('synthetic offline'));
  vi.setSystemTime(70000);await f.renewal.wake();
  expect(f.token.read()).toBe('');expect(f.token.unavailableSnapshot()).toBe(false);expect(f.token.sessionSnapshot()).toBe(identity);
  expect(f.transport).toHaveBeenCalledOnce();expect(vi.getTimerCount()).toBe(1);
});
