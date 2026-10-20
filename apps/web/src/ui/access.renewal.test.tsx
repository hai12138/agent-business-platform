import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {access,accessToken,AccessService,type AccessDecision,type AccessRequest} from '../data/access';
import {useAccessGrant} from './access';

type Effect=()=>void|(()=>void);
const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,effects:new Map<number,()=>void>(),cleanups:[] as (()=>void)[],
  dirty:false,mounted:true,updates:0,request:undefined as AccessRequest|undefined,preview:false,output:false}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),
  useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=initial;
    return [h.slots[i],(value:unknown)=>{h.slots[i]=typeof value==='function'?value(h.slots[i]):value;h.dirty=true;h.updates++;}];},
  useRef:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},
  useEffect:(effect:Effect,deps:unknown[])=>{const i=h.cursor++,prior=h.slots[i] as unknown[]|undefined;
    if(!prior||deps.some((value,j)=>!Object.is(value,prior[j]))){h.slots[i]=[...deps];h.effects.set(i,()=>{h.cleanups[i]?.();h.cleanups[i]=effect()??(()=>{});});}},
  useSyncExternalStore:(subscribe:(listener:()=>void)=>()=>void,snapshot:()=>number)=>{
    const i=h.cursor++;if(!(i in h.slots)){h.slots[i]=true;h.cleanups[i]=subscribe(()=>{h.dirty=true;});}return snapshot();},
}));
vi.mock('../data/access',async original=>{
  const actual=await original<typeof import('../data/access')>(),token=new actual.MemoryAccessToken(()=>Date.now());
  return {...actual,accessToken:token,access:new actual.AccessService('/synthetic',undefined,token)};
});
const request:AccessRequest={action:'read',resource_type:'model_registry'},other={...request,action:'update'};
const decision=(allowed:boolean):AccessDecision=>({subject_id:'a5550000-0000-4000-8000-000000000001',subject_type:'human',
  policy_version:1,...request,resource_id:null,decision:allowed?'allow':'deny',decision_code:'synthetic',reason:'合成权限（虚构）',trace_id:'synthetic',timestamp:'2026-10-20T00:00:00Z'});
function render(input=h.request,preview=h.preview){h.request=input;h.preview=preview;h.cursor=0;h.dirty=false;return h.output=useAccessGrant(input,preview);}
async function flush(){for(let i=0;i<8;i++){await Promise.resolve();if(h.dirty&&h.mounted)render();}}
async function effects(){const pending=[...h.effects.values()];h.effects.clear();for(const effect of pending)effect();await flush();}
function unmount(){h.mounted=false;h.cleanups.forEach(cleanup=>cleanup?.());h.cleanups=[];h.effects.clear();}
function deferred<T=AccessDecision>(){let resolve!:(value:T)=>void,reject!:(reason:Error)=>void;
  const promise=new Promise<T>((done,fail)=>{resolve=done;reject=fail;});return {promise,resolve,reject};}
const focus=()=>window.dispatchEvent(new Event('focus'));
function expire(){vi.setSystemTime(60001);accessToken.checkAvailability();}
function recover(){return accessToken.rotate('synthetic-renewed',60,accessToken.credentialSnapshot());}
beforeEach(()=>{
  vi.useFakeTimers({now:0});h.slots=[];h.cursor=0;h.effects.clear();h.cleanups=[];h.dirty=false;h.mounted=true;h.updates=0;h.request=request;h.preview=false;
  vi.stubGlobal('window',Object.assign(new EventTarget(),{setInterval,clearInterval}));
  vi.stubGlobal('fetch',vi.fn(()=>{throw Error('network forbidden');}));
  accessToken.clear();accessToken.accept('synthetic-current',60);vi.spyOn(access,'decide').mockResolvedValue(decision(true));
});
afterEach(()=>{unmount();expect(vi.getTimerCount()).toBe(0);expect(fetch).not.toHaveBeenCalled();vi.restoreAllMocks();vi.unstubAllGlobals();vi.useRealTimers();});

it.each([false,true])('keeps previewAllowed=%s without a permission request',async preview=>{
  accessToken.clear();h.request=undefined;render(undefined,preview);await effects();expect(h.output).toBe(preview);expect(access.decide).not.toHaveBeenCalled();
});
it.each(['cleared','expired'])('does not start permission polling when initially %s',async kind=>{
  if(kind==='cleared')accessToken.clear();else vi.setSystemTime(60001);
  render();await effects();expect(h.output).toBe(false);expect(access.decide).not.toHaveBeenCalled();expect(vi.getTimerCount()).toBe(0);
});
it('retains the ten-second and focus reads without adding a read or resetting allow on healthy rotation',async()=>{
  expect(render()).toBe(false);await effects();expect(h.output).toBe(true);expect(access.decide).toHaveBeenCalledExactlyOnceWith(request);
  expect(recover()).toBe(true);expect(render()).toBe(true);await effects();expect(access.decide).toHaveBeenCalledTimes(1);
  await vi.advanceTimersByTimeAsync(9999);expect(access.decide).toHaveBeenCalledTimes(1);
  await vi.advanceTimersByTimeAsync(1);await flush();focus();await flush();expect(access.decide).toHaveBeenCalledTimes(3);
});
it.each(['expiry','invalidation'])('synchronously removes interval and focus on %s before effect cleanup',async kind=>{
  const remove=vi.spyOn(window,'removeEventListener');render();await effects();expect(h.output).toBe(true);
  if(kind==='expiry')expire();else accessToken.invalidate();
  expect(render()).toBe(false);expect(vi.getTimerCount()).toBe(0);expect(remove).toHaveBeenCalledWith('focus',expect.any(Function));
  focus();await vi.advanceTimersByTimeAsync(30000);expect(access.decide).toHaveBeenCalledTimes(1);
});
it.each(['focus','interval'])('discovers unnotified expiry at the %s entry without a protected read',async trigger=>{
  render();await effects();vi.setSystemTime(60001);
  if(trigger==='focus')focus();else await vi.advanceTimersByTimeAsync(10000);
  await flush();expect(h.output).toBe(false);expect(access.decide).toHaveBeenCalledTimes(1);expect(vi.getTimerCount()).toBe(0);
});
it.each(['allow','reject'])('ignores an old %s after same-identity recovery and reads only the new decision',async late=>{
  const pending=deferred();vi.mocked(access.decide).mockReturnValueOnce(pending.promise).mockResolvedValue(decision(late==='reject'));
  render();await effects();expire();expect(render()).toBe(false);expect(recover()).toBe(true);
  expect(render()).toBe(false);await effects();expect(h.output).toBe(late==='reject');const updates=h.updates;
  if(late==='allow')pending.resolve(decision(true));else pending.reject(Error('old decision failed'));
  await flush();expect(h.updates).toBe(updates);expect(h.output).toBe(late==='reject');expect(access.decide).toHaveBeenCalledTimes(2);
});
it('does not reuse an earlier allowed decision during the recovered decision read',async()=>{
  render();await effects();expect(h.output).toBe(true);const pending=deferred();vi.mocked(access.decide).mockReturnValue(pending.promise);
  expire();recover();expect(render()).toBe(false);await effects();expect(h.output).toBe(false);
  pending.resolve(decision(false));await flush();expect(h.output).toBe(false);expect(access.decide).toHaveBeenCalledTimes(2);
});
it.each(['scope','identity','policy'])('rejects old results after %s changes before effect cleanup',async kind=>{
  const pending=deferred();vi.mocked(access.decide).mockReturnValueOnce(pending.promise).mockResolvedValue(decision(false));
  render();await effects();if(kind==='scope')render(other);else if(kind==='identity')accessToken.accept('replacement',60);else accessToken.recheck();
  const updates=h.updates;pending.resolve(decision(true));await flush();expect(h.updates).toBe(updates);expect(h.output).toBe(false);
  await effects();expect(h.output).toBe(false);expect(access.decide).toHaveBeenCalledTimes(2);
});
it.each(['allow','reject'])('isolates old %s after scope A to B to A before effect cleanup',async late=>{
  const pending=deferred();vi.mocked(access.decide).mockReturnValueOnce(pending.promise).mockResolvedValue(decision(false));
  render();await effects();render(other);expect(render(request)).toBe(false);const updates=h.updates;
  if(late==='allow')pending.resolve(decision(true));else pending.reject(Error('old scope failed'));
  await flush();expect(h.updates).toBe(updates);expect(h.output).toBe(false);await effects();
  expect(h.output).toBe(false);expect(access.decide).toHaveBeenCalledTimes(2);
});
it('does not reuse a completed allowed hint after scope A to B to A before cleanup',async()=>{
  render();await effects();expect(h.output).toBe(true);render(other);expect(render(request)).toBe(false);
  vi.mocked(access.decide).mockResolvedValue(decision(false));await effects();expect(h.output).toBe(false);expect(access.decide).toHaveBeenCalledTimes(2);
});
it.each(['allow','reject'])('only the latest same-scope decision may publish its %s result',async late=>{
  const first=deferred(),second=deferred();vi.mocked(access.decide).mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise);
  render();await effects();focus();second.resolve(decision(late==='reject'));await flush();const updates=h.updates;
  if(late==='allow')first.resolve(decision(true));else first.reject(Error('older failure'));
  await flush();expect(h.updates).toBe(updates);expect(h.output).toBe(late==='reject');
});
it.each(['rotate','replace'])('does not dispatch or arm an old effect after expiry notification synchronously causes %s',async change=>{
  const stop=accessToken.subscribe(()=>{if(!accessToken.isAvailable()){if(change==='rotate')recover();else accessToken.accept('replacement',60);}});
  try{render();vi.setSystemTime(60001);await effects();expect(access.decide).not.toHaveBeenCalled();expect(vi.getTimerCount()).toBe(0);
    render();await effects();expect(access.decide).toHaveBeenCalledTimes(1);expect(h.output).toBe(true);expect(vi.getTimerCount()).toBe(1);
  }finally{stop();}
});
it.each(['allow','reject'])('rechecks ownership after a %s continuation triggers expiry and synchronous recovery',async late=>{
  const pending=deferred();vi.mocked(access.decide).mockReturnValueOnce(pending.promise);render();await effects();
  const stop=accessToken.subscribe(()=>{if(!accessToken.isAvailable())recover();});
  try{vi.setSystemTime(60001);const updates=h.updates;if(late==='allow')pending.resolve(decision(true));else pending.reject(Error('late failure'));
    await flush();expect(h.updates).toBe(updates);expect(h.output).toBe(false);expect(vi.getTimerCount()).toBe(0);
    await effects();expect(h.output).toBe(true);expect(access.decide).toHaveBeenCalledTimes(2);
  }finally{stop();}
});
it('does not publish or retain polling after unmount',async()=>{
  const pending=deferred();vi.mocked(access.decide).mockReturnValue(pending.promise);render();await effects();unmount();
  pending.resolve(decision(true));await flush();focus();expect(h.updates).toBe(0);expect(access.decide).toHaveBeenCalledTimes(1);
});
it.each(['rotate-401','rotate-403','rotate-network','rotate-deny','rotate-allow','current-403','current-network','current-401'])('honors current authority without erasing a hint for a stale credential failure: %s',async kind=>{
  render();await effects();expect(h.output).toBe(true);
  const pending=deferred<Response>(),transport=vi.fn<typeof fetch>(()=>pending.promise),service=new AccessService('/synthetic',transport,accessToken);
  vi.mocked(access.decide).mockImplementation(input=>service.decide(input));focus();expect(transport).toHaveBeenCalledTimes(1);
  if(kind.startsWith('rotate'))expect(recover()).toBe(true);
  if(kind.endsWith('network'))pending.reject(Error('synthetic transport failure'));
  else if(kind.endsWith('401')||kind.endsWith('403'))pending.resolve(new Response(null,{status:Number(kind.slice(-3))}));
  else pending.resolve(new Response(JSON.stringify(decision(kind.endsWith('allow'))),{status:200}));
  await flush();expect(h.output).toBe(kind.startsWith('rotate')&&!kind.endsWith('deny'));expect(access.decide).toHaveBeenCalledTimes(2);
  expect(accessToken.isAvailable()).toBe(kind!=='current-401');expect(transport).toHaveBeenCalledTimes(1);
});
