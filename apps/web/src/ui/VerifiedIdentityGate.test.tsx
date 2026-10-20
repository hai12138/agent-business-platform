import { afterEach,beforeEach,expect,it,vi } from 'vitest';
import { Children,isValidElement,type ReactNode } from 'react';
import { VerifiedIdentityGate } from './VerifiedIdentityGate';
import { access,accessToken } from '../data/access';
import { Button } from './components';
import type { SessionRecovery } from './session-recovery-context';
const h=vi.hoisted(()=>({verified:undefined as number|undefined,ref:{current:undefined as unknown},effect:undefined as undefined|(()=>()=>void),guardEffect:undefined as undefined|(()=>undefined|(()=>void)),guard:vi.fn(),navigate:vi.fn(),end:vi.fn(),logout:vi.fn(),location:'/dashboard'}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),
  useState:()=>[h.verified,(value:number)=>{h.verified=value;}],
  useRef:()=>h.ref,
  useEffect:(effect:()=>()=>void)=>{h.effect=effect;},
  useLayoutEffect:(effect:()=>undefined|(()=>void))=>{h.guardEffect=effect;},
  useSyncExternalStore:(_subscribe:unknown,snapshot:()=>number)=>snapshot(),
}));
vi.mock('./session-interaction',()=>({installSessionInteractionGuard:h.guard}));
vi.mock('./router',()=>({navigate:h.navigate,useLocation:()=>h.location}));
vi.mock('../data/oidc',()=>({endPlatformSession:h.end,beginLogoutRedirect:h.logout}));
vi.mock('../data/access',async original=>{
  const real=await original<typeof import('../data/access')>(),token=new real.MemoryAccessToken(()=>Date.now());
  return {...real,accessToken:token,access:new real.AccessService('/api',undefined,token)};
});
let cleanup:(()=>void)|undefined;
const child='protected-product-child',human={subject_id:'synthetic-test-subject',subject_type:'human' as const,policy_version:0};
function render(){return VerifiedIdentityGate({children:child});}
function mounted(tree:ReactNode=render()){return tree===child||isValidElement<{children:ReactNode[]}>(tree)&&tree.props.children[1]===child;}
function provider(){const tree=render();if(!isValidElement<{children:ReactNode[];value:SessionRecovery}>(tree))throw Error('Expected provider');return tree;}
function buttons(node:ReactNode):Array<{children:ReactNode;onClick:()=>void}>{
  return Children.toArray(node).flatMap(row=>!isValidElement<{children:ReactNode;onClick:()=>void}>(row)?[]:row.type===Button?[row.props]:buttons(row.props.children));
}
function recovery(){return buttons(provider().props.value.notice);}
function effect(){cleanup?.();cleanup=h.effect?.();}
function deferred<T>(){let resolve!:(value:T)=>void,reject!:(error:Error)=>void;const promise=new Promise<T>((done,fail)=>{resolve=done;reject=fail;});return {promise,resolve,reject};}
async function verified(){accessToken.accept('synthetic',60);const session=vi.spyOn(access,'session').mockResolvedValue(human);render();effect();await Promise.resolve();return session;}
beforeEach(()=>{
  vi.useFakeTimers({now:0});h.verified=undefined;h.ref.current=undefined;h.location='/dashboard';h.navigate.mockReset();h.guard.mockReset();accessToken.clear();
  h.end.mockReset().mockImplementation(()=>accessToken.clear());h.logout.mockReset().mockImplementation(()=>accessToken.clear());
});
afterEach(()=>{cleanup?.();cleanup=undefined;vi.restoreAllMocks();vi.useRealTimers();});
it('does not mount unauthenticated product routes or call the session endpoint without a token',()=>{
  const session=vi.spyOn(access,'session');expect(mounted()).toBe(false);effect();
  expect(session).not.toHaveBeenCalled();expect(h.navigate).toHaveBeenCalledExactlyOnceWith('/login?reason=session&returnTo=%2Fdashboard',true);
});
it('mounts only after Human verification including a zero-policy user; route and policy refresh retain drafts',async()=>{
  accessToken.accept('synthetic',60);const pending=deferred<Awaited<ReturnType<typeof access.session>>>();vi.spyOn(access,'session').mockReturnValue(pending.promise);
  expect(mounted()).toBe(false);effect();pending.resolve(human);await Promise.resolve();
  expect(mounted()).toBe(true);accessToken.recheck();expect(mounted()).toBe(true);h.location='/settings/models';expect(mounted()).toBe(true);
  accessToken.clear();expect(mounted()).toBe(false);
});
it.each(['service','failure'])('rejects %s without mounting the product',async kind=>{
  accessToken.accept('synthetic',60);const session=vi.spyOn(access,'session');
  if(kind==='service')session.mockResolvedValue({subject_id:'synthetic-test-subject',subject_type:'service',policy_version:0});else session.mockRejectedValue(new Error('private-service-detail'));
  render();effect();await Promise.resolve();await Promise.resolve();expect(mounted()).toBe(false);expect(h.navigate).toHaveBeenCalledOnce();expect(accessToken.read()).toBe('');
});
it('ignores a successful verification from before logout or replacement identity',async()=>{
  accessToken.accept('old-synthetic',60);const pending=deferred<Awaited<ReturnType<typeof access.session>>>();vi.spyOn(access,'session').mockReturnValue(pending.promise);render();effect();
  accessToken.clear();accessToken.accept('new-synthetic',60);pending.resolve(human);await Promise.resolve();
  expect(mounted()).toBe(false);expect(h.navigate).not.toHaveBeenCalled();expect(accessToken.read()).toBe('new-synthetic');
});
it('returns an expired idle session to login without repeated remounts while valid',async()=>{
  await verified();expect(mounted()).toBe(true);await vi.advanceTimersByTimeAsync(60001);accessToken.checkAvailability();
  // Approved DEMO-15 replaces automatic navigation with an explicit unsaved-input choice.
  expect(accessToken.read()).toBe('');expect(mounted()).toBe(true);expect(h.navigate).not.toHaveBeenCalled();
  recovery()[0].onClick();expect(mounted()).toBe(false);expect(h.navigate).toHaveBeenCalledOnce();
});
it('keeps one provider identity and two child slots across rotation and authentication loss',async()=>{
  await verified();const before=provider();expect(before.props.children).toEqual([null,child]);
  accessToken.rotate('renewed',60,accessToken.credentialSnapshot());const rotated=provider();
  expect(rotated.type).toBe(before.type);expect(rotated.key).toBe(before.key);expect(rotated.props.children).toEqual([null,child]);
  accessToken.invalidate();const paused=provider();expect(paused.type).toBe(before.type);expect(paused.key).toBe(before.key);
  expect(paused.props.children[1]).toBe(child);expect(paused.props.children[0]).toBe(paused.props.value.notice);
  expect(recovery().map(button=>button.children)).toEqual(['已处理输入，重新登录','退出平台会话']);
  expect(JSON.stringify(paused.props.value)).toContain('未保存内容会丢失');expect(h.end).not.toHaveBeenCalled();expect(h.navigate).not.toHaveBeenCalled();
});
it('shares a live identity-bound block predicate with dialogs and capture without waiting for a rerender',async()=>{
  await verified();const value=provider().props.value;h.guardEffect?.();
  const blocked=h.guard.mock.calls[0][0] as ()=>boolean;expect(value.blocked()).toBe(false);expect(blocked()).toBe(false);
  vi.setSystemTime(60001);expect(value.blocked()).toBe(true);expect(blocked()).toBe(true);
  accessToken.rotate('recovered',60,accessToken.credentialSnapshot());expect(value.blocked()).toBe(false);expect(blocked()).toBe(false);
  accessToken.invalidate();expect(blocked()).toBe(true);accessToken.clear();expect(blocked()).toBe(false);expect(value.blocked()).toBe(false);
});
it('retains a natural-expiry candidate and removes the notice after verified same-identity recovery',async()=>{
  const session=await verified(),before=provider();vi.setSystemTime(60001);accessToken.checkAvailability();render();effect();
  expect(accessToken.unavailableSnapshot()).toBe(false);expect(mounted()).toBe(true);expect(session).toHaveBeenCalledOnce();
  accessToken.rotate('recovered',60,accessToken.credentialSnapshot());const recovered=provider();
  expect(recovered.key).toBe(before.key);expect(recovered.props.children).toEqual([null,child]);expect(h.end).not.toHaveBeenCalled();
});
it('invalidates current route-verification failures without replacing the verified page',async()=>{
  const session=await verified(),identity=accessToken.sessionSnapshot();session.mockRejectedValue(new Error('private-detail'));
  h.location='/settings/models';render();effect();await Promise.resolve();await Promise.resolve();
  expect(accessToken.read()).toBe('');expect(accessToken.unavailableSnapshot()).toBe(true);expect(accessToken.sessionSnapshot()).toBe(identity);
  expect(mounted()).toBe(true);expect(h.end).not.toHaveBeenCalled();expect(h.navigate).not.toHaveBeenCalled();expect(JSON.stringify(provider().props.value)).not.toContain('private-detail');
});
it.each(['current-401','natural-expiry'])('preserves the page across route failure after %s',async change=>{
  const session=await verified(),late=deferred<typeof human>(),identity=accessToken.sessionSnapshot();session.mockReturnValue(late.promise);
  h.location='/settings/models';render();effect();
  if(change==='current-401')accessToken.invalidate();else {vi.setSystemTime(60001);accessToken.checkAvailability();}
  late.reject(new Error('synthetic refusal'));await Promise.resolve();await Promise.resolve();
  expect(mounted()).toBe(true);expect(accessToken.sessionSnapshot()).toBe(identity);expect(accessToken.unavailableSnapshot()).toBe(change==='current-401');
  expect(h.end).not.toHaveBeenCalled();expect(h.navigate).not.toHaveBeenCalled();
});
it.each(['failure','service','different-human'])('ignores an old credential route response after rotation: %s',async kind=>{
  const session=await verified(),late=deferred<typeof human>();session.mockReturnValue(late.promise);
  h.location='/settings/models';render();effect();accessToken.rotate('renewed',60,accessToken.credentialSnapshot());
  if(kind==='failure')late.reject(new Error('old 401'));
  else late.resolve({...human,subject_type:kind==='service'?'service':'human',subject_id:'another'} as typeof human);
  await Promise.resolve();await Promise.resolve();expect(accessToken.read()).toBe('renewed');expect(mounted()).toBe(true);
  expect(h.end).not.toHaveBeenCalled();expect(h.navigate).not.toHaveBeenCalled();expect(session).toHaveBeenCalledTimes(2);
});
it.each(['service','different-human'])('ends the whole identity for a current %s response',async kind=>{
  const session=await verified(),identity=accessToken.sessionSnapshot();session.mockResolvedValue({...human,subject_type:kind==='service'?'service':'human',subject_id:'another'});
  h.location='/settings/models';render();effect();await Promise.resolve();
  expect(mounted()).toBe(false);expect(accessToken.read()).toBe('');expect(accessToken.sessionSnapshot()).toBeGreaterThan(identity);expect(h.end).toHaveBeenCalledOnce();
});
it('rechecks the current credential once before first mounting when an initial reply became stale',async()=>{
  accessToken.accept('original',60);const late=deferred<typeof human>(),session=vi.spyOn(access,'session').mockReturnValueOnce(late.promise).mockResolvedValue(human);
  render();effect();accessToken.rotate('renewed',60,accessToken.credentialSnapshot());late.resolve(human);await Promise.resolve();
  expect(mounted()).toBe(false);await Promise.resolve();expect(mounted()).toBe(true);expect(session).toHaveBeenCalledTimes(2);expect(h.end).not.toHaveBeenCalled();
});
it('gives a newly verified identity a different provider key',async()=>{
  await verified();const before=provider();accessToken.accept('replacement',60);expect(mounted()).toBe(false);
  render();effect();await Promise.resolve();expect(mounted()).toBe(true);expect(provider().key).not.toBe(before.key);
});
it.each(['relogin','logout','logout-failure'])('clears old input identity only after explicit %s',async action=>{
  await verified();accessToken.invalidate();const identity=accessToken.sessionSnapshot();
  h.navigate.mockImplementation(()=>expect(accessToken.read()).toBe(''));
  if(action==='logout-failure')h.logout.mockImplementation(()=>{accessToken.clear();throw new Error('native logout unavailable');});
  recovery()[action==='relogin'?0:1].onClick();
  expect(accessToken.sessionSnapshot()).toBeGreaterThan(identity);expect(mounted()).toBe(false);
  if(action==='relogin'){expect(h.end).toHaveBeenCalledOnce();expect(h.navigate).toHaveBeenCalledWith('/login?reason=session&returnTo=%2Fdashboard',true);}
  else {expect(h.logout).toHaveBeenCalledOnce();if(action==='logout-failure')expect(h.navigate).toHaveBeenCalledWith('/login?reason=logout',true);}
});
it('ignores a stale recovery action after rotation or identity replacement',async()=>{
  await verified();vi.setSystemTime(60001);accessToken.checkAvailability();const old=recovery();
  accessToken.rotate('recovered',60,accessToken.credentialSnapshot());old[0].onClick();old[1].onClick();
  vi.setSystemTime(120002);accessToken.checkAvailability();const identity=accessToken.sessionSnapshot();
  old[0].onClick();old[1].onClick();expect(accessToken.sessionSnapshot()).toBe(identity);
  accessToken.accept('replacement',60);old[0].onClick();old[1].onClick();
  expect(accessToken.read()).toBe('replacement');expect(h.end).not.toHaveBeenCalled();expect(h.logout).not.toHaveBeenCalled();expect(h.navigate).not.toHaveBeenCalled();
});
it.each(['rotate','accept'])('does not invalidate a credential synchronously recovered during failure handling: %s',async change=>{
  const session=await verified(),late=deferred<typeof human>();session.mockReturnValueOnce(late.promise);
  h.location='/settings/models';render();effect();vi.setSystemTime(60001);let replaced=false;
  const unsubscribe=accessToken.subscribe(()=>{if(!replaced&&!accessToken.read()){replaced=true;
    if(change==='rotate')accessToken.rotate('replacement',60,accessToken.credentialSnapshot());else accessToken.accept('replacement',60);
  }});
  try{late.reject(new Error('old failure'));await Promise.resolve();await Promise.resolve();
    expect(replaced).toBe(true);expect(accessToken.read()).toBe('replacement');expect(accessToken.unavailableSnapshot()).toBe(false);
    expect(h.end).not.toHaveBeenCalled();expect(h.navigate).not.toHaveBeenCalled();
  }finally{unsubscribe();}
});
it.each(['rotate','accept'])('does not authorize an initial response after synchronous recovery: %s',async change=>{
  accessToken.accept('original',1);const late=deferred<typeof human>();vi.spyOn(access,'session').mockReturnValue(late.promise);
  render();effect();vi.setSystemTime(1001);let replaced=false;
  const unsubscribe=accessToken.subscribe(()=>{if(!replaced&&!accessToken.read()){replaced=true;
    if(change==='rotate')accessToken.rotate('replacement',60,accessToken.credentialSnapshot());else accessToken.accept('replacement',60);
  }});
  try{late.resolve(human);await Promise.resolve();expect(replaced).toBe(true);expect(mounted()).toBe(false);
    expect(h.verified).toBeUndefined();expect(h.ref.current).toBeUndefined();
    expect(accessToken.read()).toBe('replacement');expect(h.end).not.toHaveBeenCalled();expect(h.navigate).not.toHaveBeenCalled();
  }finally{unsubscribe();}
});
it.each(['entry','retry'])('does not send an old verification after availability notification replaces identity at %s',async phase=>{
  accessToken.accept('original',1);const late=deferred<typeof human>(),session=vi.spyOn(access,'session').mockReturnValue(late.promise);
  if(phase==='retry'){render();effect();accessToken.rotate('rotated',1,accessToken.credentialSnapshot());}
  vi.setSystemTime(1001);let replaced=false;
  const unsubscribe=accessToken.subscribe(()=>{if(!replaced&&!accessToken.read()){replaced=true;accessToken.accept('replacement',60);}});
  try{
    if(phase==='entry'){render();effect();}else {late.resolve(human);await Promise.resolve();}
    expect(replaced).toBe(true);expect(session).toHaveBeenCalledTimes(phase==='entry'?0:1);expect(mounted()).toBe(false);
    expect(accessToken.read()).toBe('replacement');expect(h.end).not.toHaveBeenCalled();expect(h.navigate).not.toHaveBeenCalled();
  }finally{unsubscribe();}
});
it.each(['deny','relogin','logout-failure'])('does not navigate over a new pending identity installed during %s cleanup',async action=>{
  const session=await verified();if(action!=='deny')accessToken.invalidate();let restarted=false;
  const unsubscribe=accessToken.subscribe(()=>{if(!restarted&&!accessToken.read()){restarted=true;accessToken.clear();}});
  try{
    if(action==='relogin')recovery()[0].onClick();
    else if(action==='logout-failure'){h.logout.mockImplementation(()=>{accessToken.clear();throw new Error('native logout unavailable');});recovery()[1].onClick();}
    else {session.mockResolvedValueOnce({...human,subject_type:'service'});h.location='/settings/models';render();effect();await Promise.resolve();}
    expect(restarted).toBe(true);expect(accessToken.read()).toBe('');expect(mounted()).toBe(false);expect(h.navigate).not.toHaveBeenCalled();
  }finally{unsubscribe();}
});
