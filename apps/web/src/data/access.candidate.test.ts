import { afterEach,expect,it,vi } from 'vitest';
import { AccessService,MemoryAccessToken } from './access';

const human={subject_id:'a6600000-0000-4000-8000-000000000001',subject_type:'human',policy_version:3};
const state=(token:MemoryAccessToken)=>({bearer:token.read(),identity:token.sessionSnapshot(),policy:token.snapshot(),credential:token.credentialSnapshot(),availability:token.availabilitySnapshot(),unavailable:token.unavailableSnapshot()});
function fixture(){
  let now=1000;const token=new MemoryAccessToken(()=>now);token.accept('current-synthetic',600);
  const before=state(token),listener=vi.fn();token.subscribe(listener);
  const transport=vi.fn<typeof fetch>(),service=new AccessService('/configured-api',transport,token);
  return {token,before,listener,transport,service,now:()=>now,setNow:(value:number)=>{now=value;},unchanged:()=>{expect(state(token)).toEqual(before);expect(listener).not.toHaveBeenCalled();}};
}
afterEach(()=>{vi.restoreAllMocks();vi.useRealTimers();});

it.each(['human','service'] as const)('verifies an isolated %s session through the configured public boundary',async subject_type=>{
  const f=fixture(),clear=vi.spyOn(MemoryAccessToken.prototype,'clear');f.transport.mockResolvedValue(Response.json({...human,subject_type}));
  await expect(f.service.verifyCandidate('candidate-synthetic',60,undefined,f.now)).resolves.toEqual({...human,subject_type});
  expect(f.transport).toHaveBeenCalledOnce();expect(f.transport.mock.calls[0][0]).toBe('/configured-api/v1/access/session');
  const init=f.transport.mock.calls[0][1];expect(init).toMatchObject({method:'GET',credentials:'omit',redirect:'error'});
  expect(new Headers(init?.headers).get('Authorization')).toBe('Bearer candidate-synthetic');expect(init?.body).toBeUndefined();
  expect(clear).toHaveBeenCalledOnce();const temporary=clear.mock.contexts[0];expect(temporary).not.toBe(f.token);
  if(!(temporary instanceof MemoryAccessToken))throw new Error('Expected isolated credential cleanup');expect(temporary.read()).toBe('');
  expect(init?.signal?.aborted).toBe(true);f.unchanged();
});

it.each([401,403])('rejects candidate HTTP %s without invalidating the current credential',async status=>{
  const f=fixture();f.transport.mockResolvedValue(Response.json({private:'SYNTHETIC_SECRET'},{status}));
  const error=await f.service.verifyCandidate('candidate-synthetic',60,undefined,f.now).catch(error=>error);
  expect(error).toMatchObject({code:'permission'});expect(String(error)).not.toContain('SYNTHETIC_SECRET');f.unchanged();
});

it.each([
  {...human,subject_id:'provider-private-subject'},
  {...human,subject_type:'unknown'},
  {...human,policy_version:-1},
])('retains the existing session parser for malformed candidate facts',async payload=>{
  const f=fixture();f.transport.mockResolvedValue(Response.json(payload));
  await expect(f.service.verifyCandidate('candidate-synthetic',60,undefined,f.now)).rejects.toMatchObject({code:'validation'});f.unchanged();
});

it('bounds network errors to the existing safe message',async()=>{
  const f=fixture();f.transport.mockRejectedValue(new Error('SYNTHETIC_SECRET'));
  const error=await f.service.verifyCandidate('candidate-synthetic',60,undefined,f.now).catch(error=>error);
  expect(error).toMatchObject({code:'network'});expect(String(error)).not.toContain('SYNTHETIC_SECRET');f.unchanged();
});

it.each([['',60],['bad whitespace',60],['synthetic',0],['synthetic',Infinity]] as const)('rejects invalid candidate material before transport',async(bearer,seconds)=>{
  const f=fixture();await expect(f.service.verifyCandidate(bearer,seconds,undefined,f.now)).rejects.toMatchObject({code:'permission'});
  expect(f.transport).not.toHaveBeenCalled();f.unchanged();
});

it('does not start a pre-aborted candidate verification or reflect its abort reason',async()=>{
  const f=fixture(),controller=new AbortController();controller.abort('SYNTHETIC_SECRET');
  const error=await f.service.verifyCandidate('candidate-synthetic',60,controller.signal,f.now).catch(error=>error);
  expect(error).toMatchObject({code:'permission'});expect(String(error)).not.toContain('SYNTHETIC_SECRET');expect(f.transport).not.toHaveBeenCalled();f.unchanged();
});

it.each(['fetch','body'])('aborts promptly even when the candidate %s ignores its signal',async phase=>{
  vi.useFakeTimers();const f=fixture(),controller=new AbortController(),response=Response.json(human),clear=vi.spyOn(MemoryAccessToken.prototype,'clear');
  let finish!:(value:Response)=>void;
  if(phase==='fetch')f.transport.mockReturnValue(new Promise(done=>{finish=done;}));
  else {vi.spyOn(response,'json').mockReturnValue(new Promise(()=>undefined));f.transport.mockResolvedValue(response);}
  const remove=vi.spyOn(controller.signal,'removeEventListener');
  const pending=f.service.verifyCandidate('candidate-synthetic',60,controller.signal,f.now).catch(error=>error);
  await Promise.resolve();controller.abort('SYNTHETIC_SECRET');const error=await pending;
  expect(error).toMatchObject({code:'permission'});expect(String(error)).not.toContain('SYNTHETIC_SECRET');
  expect(f.transport.mock.calls[0][1]?.signal?.aborted).toBe(true);expect(clear).toHaveBeenCalledOnce();expect(remove).toHaveBeenCalled();expect(vi.getTimerCount()).toBe(0);
  if(phase==='fetch'){finish(response);await Promise.resolve();await Promise.resolve();}
  f.unchanged();
});

it.each(['fetch','body'])('enforces the whole verification deadline when candidate %s never settles',async phase=>{
  vi.useFakeTimers();const f=fixture(),response=Response.json(human);
  if(phase==='fetch')f.transport.mockReturnValue(new Promise(()=>undefined));
  else {vi.spyOn(response,'json').mockReturnValue(new Promise(()=>undefined));f.transport.mockResolvedValue(response);}
  const pending=f.service.verifyCandidate('candidate-synthetic',60,undefined,f.now).catch(error=>error);
  await vi.advanceTimersByTimeAsync(15000);expect(await pending).toMatchObject({code:'network'});
  expect(f.transport.mock.calls[0][1]?.signal?.aborted).toBe(true);expect(vi.getTimerCount()).toBe(0);f.unchanged();
});

it('does not accept a result beyond the absolute deadline before its timer runs',async()=>{
  const f=fixture();let finish!:(value:Response)=>void;f.transport.mockReturnValue(new Promise(done=>{finish=done;}));
  const pending=f.service.verifyCandidate('candidate-synthetic',60,undefined,f.now);f.setNow(16000);finish(Response.json(human));
  await expect(pending).rejects.toMatchObject({code:'network'});f.unchanged();
});

it('rejects a candidate that expires during platform verification with the injected clock',async()=>{
  const f=fixture();let finish!:(value:Response)=>void;f.transport.mockReturnValue(new Promise(done=>{finish=done;}));
  const pending=f.service.verifyCandidate('candidate-synthetic',1,undefined,f.now);f.setNow(2000);finish(Response.json(human));
  await expect(pending).rejects.toMatchObject({code:'permission'});f.unchanged();
});

it('checks candidate expiry again after session parsing before returning the verified facts',async()=>{
  const f=fixture(),response=Response.json(human);
  vi.spyOn(response,'json').mockResolvedValue({...human,get policy_version(){f.setNow(2000);return 3;}});f.transport.mockResolvedValue(response);
  await expect(f.service.verifyCandidate('candidate-synthetic',1,undefined,f.now)).rejects.toMatchObject({code:'permission'});f.unchanged();
});

it('uses one absolute deadline across both delayed transport and body parsing',async()=>{
  vi.useFakeTimers();const f=fixture(),response=Response.json(human);let finish!:(value:Response)=>void;
  f.transport.mockReturnValue(new Promise(done=>{finish=done;}));vi.spyOn(response,'json').mockReturnValue(new Promise(()=>undefined));
  let settled=false;const pending=f.service.verifyCandidate('candidate-synthetic',60,undefined,f.now).catch(error=>{settled=true;return error;});
  await vi.advanceTimersByTimeAsync(8000);finish(response);await vi.advanceTimersByTimeAsync(6999);expect(settled).toBe(false);
  await vi.advanceTimersByTimeAsync(1);expect(await pending).toMatchObject({code:'network'});expect(vi.getTimerCount()).toBe(0);f.unchanged();
});

it('cannot resurrect the current identity when an isolated result arrives after logout',async()=>{
  const f=fixture();let finish!:(value:Response)=>void;f.transport.mockReturnValue(new Promise(done=>{finish=done;}));
  const pending=f.service.verifyCandidate('candidate-synthetic',60,undefined,f.now);f.token.clear();const loggedOut=state(f.token);finish(Response.json(human));
  await expect(pending).resolves.toEqual(human);expect(state(f.token)).toEqual(loggedOut);expect(f.listener).toHaveBeenCalledOnce();
});
