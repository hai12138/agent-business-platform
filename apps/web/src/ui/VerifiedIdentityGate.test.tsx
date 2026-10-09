import { afterEach,beforeEach,expect,it,vi } from 'vitest';
import { VerifiedIdentityGate } from './VerifiedIdentityGate';
import { access,accessToken } from '../data/access';
const h=vi.hoisted(()=>({verified:undefined as number|undefined,effect:undefined as undefined|(()=>()=>void),navigate:vi.fn(),location:'/dashboard'}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),
  useState:()=>[h.verified,(value:number)=>{h.verified=value;}],
  useEffect:(effect:()=>()=>void)=>{h.effect=effect;},
  useSyncExternalStore:(_subscribe:unknown,snapshot:()=>number)=>snapshot(),
}));
vi.mock('./router',()=>({navigate:h.navigate,useLocation:()=>h.location}));
let cleanup:(()=>void)|undefined;
function render(){return VerifiedIdentityGate({children:'protected-product-child'});}
function effect(){cleanup?.();cleanup=h.effect?.();}
function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {promise,resolve};}
beforeEach(()=>{vi.useFakeTimers();h.verified=undefined;h.location='/dashboard';h.navigate.mockClear();accessToken.clear();});
afterEach(()=>{cleanup?.();cleanup=undefined;vi.restoreAllMocks();vi.useRealTimers();});
it('does not mount unauthenticated product routes or call the session endpoint without a token',()=>{
  const session=vi.spyOn(access,'session');expect(render()).not.toBe('protected-product-child');effect();
  expect(session).not.toHaveBeenCalled();expect(h.navigate).toHaveBeenCalledExactlyOnceWith('/login?reason=session&returnTo=%2Fdashboard',true);
});
it('mounts only after Human verification including a zero-policy user; route and policy refresh retain drafts',async()=>{
  accessToken.accept('synthetic',60);const pending=deferred<Awaited<ReturnType<typeof access.session>>>();vi.spyOn(access,'session').mockReturnValue(pending.promise);
  expect(render()).not.toBe('protected-product-child');effect();pending.resolve({subject_id:'synthetic-test-subject',subject_type:'human',policy_version:0});await Promise.resolve();
  expect(render()).toBe('protected-product-child');accessToken.recheck();expect(render()).toBe('protected-product-child');h.location='/settings/models';expect(render()).toBe('protected-product-child');
  accessToken.clear();expect(render()).not.toBe('protected-product-child');
});
it.each(['service','failure'])('rejects %s without mounting the product',async kind=>{
  accessToken.accept('synthetic',60);const session=vi.spyOn(access,'session');
  if(kind==='service')session.mockResolvedValue({subject_id:'synthetic-test-subject',subject_type:'service',policy_version:0});else session.mockRejectedValue(new Error('private-service-detail'));
  render();effect();await Promise.resolve();await Promise.resolve();expect(render()).not.toBe('protected-product-child');expect(h.navigate).toHaveBeenCalledOnce();expect(accessToken.read()).toBe('');
});
it('ignores a successful verification from before logout or replacement identity',async()=>{
  accessToken.accept('old-synthetic',60);const pending=deferred<Awaited<ReturnType<typeof access.session>>>();vi.spyOn(access,'session').mockReturnValue(pending.promise);render();effect();
  accessToken.clear();accessToken.accept('new-synthetic',60);pending.resolve({subject_id:'synthetic-test-subject',subject_type:'human',policy_version:0});await Promise.resolve();
  expect(render()).not.toBe('protected-product-child');expect(h.navigate).not.toHaveBeenCalled();expect(accessToken.read()).toBe('new-synthetic');
});
it('returns an expired idle session to login without repeated remounts while valid',async()=>{
  accessToken.accept('synthetic',1);vi.spyOn(access,'session').mockResolvedValue({subject_id:'synthetic-test-subject',subject_type:'human',policy_version:0});render();effect();await Promise.resolve();expect(render()).toBe('protected-product-child');
  vi.spyOn(accessToken,'read').mockReturnValue('');await vi.advanceTimersByTimeAsync(1001);expect(accessToken.read()).toBe('');expect(render()).not.toBe('protected-product-child');expect(h.navigate).toHaveBeenCalledOnce();
});
