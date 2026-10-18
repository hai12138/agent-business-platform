import { Children,isValidElement,type ReactElement,type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach,beforeEach,expect,it,vi } from 'vitest';
import { access,accessToken,type AccessSession } from '../data/access';
import type { AccountLabel } from '../data/account-labels';
import { AppShell } from './AppShell';
import { Dropdown } from './components';
const h=vi.hoisted(()=>({
  real:true,required:false,begin:vi.fn(),preview:vi.fn(),current:vi.fn(),navigate:vi.fn(),session:vi.fn(),
  labels:vi.fn<(ids:readonly string[],enabled:boolean)=>ReadonlyMap<string,AccountLabel>>(),
  names:new Map<string,AccountLabel>(),previewId:'',location:'/dashboard',cursor:0,slots:[] as unknown[],
  effects:new Map<number,()=>void>(),cleanups:[] as (()=>void)[],dirty:false,updates:0,
  notifications:0,subscriptions:0,tree:null as ReactNode,rerender:()=>{},
}));
vi.mock('./use-account-labels',()=>({useAccountLabels:h.labels}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),
  useState:(initial:unknown)=>{
    const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;
    return [h.slots[i],(value:unknown)=>{
      h.updates++;h.dirty=true;h.slots[i]=typeof value==='function'?value(h.slots[i]):value;
    }];
  },
  useEffect:(effect:()=>void|(()=>void),deps:unknown[])=>{
    const i=h.cursor++,prior=h.slots[i] as unknown[]|undefined;
    if(!prior||deps.length!==prior.length||deps.some((value,j)=>!Object.is(value,prior[j]))){
      h.slots[i]=[...deps];
      h.effects.set(i,()=>{h.cleanups[i]?.();h.cleanups[i]=effect()??(()=>{});});
    }
  },
  useSyncExternalStore:(subscribe:(listener:()=>void)=>()=>void,snapshot:()=>number)=>{
    const i=h.cursor++;
    if(!(i in h.slots)){
      h.slots[i]=true;h.subscriptions++;
      const unsubscribe=subscribe(()=>{h.notifications++;h.rerender();});
      h.cleanups[i]=()=>{unsubscribe();h.subscriptions--;};
    }
    return snapshot();
  },
}));
vi.mock('../data/oidc',()=>({get realAccessEnabled(){return h.real;},beginLogoutRedirect:h.begin}));
vi.mock('../data/session',()=>({previewSession:{signOut:h.preview,current:h.current}}));
vi.mock('./session',()=>({usePreviewActorId:()=>h.previewId}));
vi.mock('./router',async original=>({...await original<typeof import('./router')>(),useLocation:()=>h.location,navigate:h.navigate}));
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
const first='a9020001-0000-4000-8000-000000000001',second='a9020002-0000-4000-8000-000000000002';
const session=(subject_id=first,subject_type:AccessSession['subject_type']='human'):AccessSession=>({subject_id,subject_type,policy_version:1});
function render(){h.cursor=0;h.dirty=false;h.tree=AppShell({children:'content',requireVerifiedIdentity:h.required});return h.tree;}
function dropdown(){return elements(h.tree).find(node=>node.type===Dropdown)!;}
function trigger(){return dropdown().props.trigger as ReactNode;}
function profile(){return renderToStaticMarkup(trigger());}
function exit(){render();(dropdown().props.items as {action:()=>void}[]).at(-1)!.action();}
async function flush(){for(let i=0;i<8;i++){await Promise.resolve();if(h.dirty)render();}}
async function effects(){const pending=[...h.effects.values()];h.effects.clear();for(const effect of pending)effect();await flush();}
function deferred(){
  let resolve!:(value:AccessSession)=>void,reject!:(reason:unknown)=>void;
  const promise=new Promise<AccessSession>((done,failed)=>{resolve=done;reject=failed;});
  return {promise,resolve,reject};
}
beforeEach(()=>{
  h.real=true;h.required=false;h.previewId='';h.location='/dashboard';h.cursor=0;h.slots=[];
  h.effects.clear();h.cleanups=[];h.dirty=false;h.updates=0;h.notifications=0;h.subscriptions=0;
  h.rerender=()=>{render();};vi.clearAllMocks();h.begin.mockReset();h.preview.mockReset();
  h.session.mockReset().mockResolvedValue(session());h.current.mockReset();
  h.names=new Map([[first,{platform_user_id:first,status:'available',username:'合成Alice'}],
    [second,{platform_user_id:second,status:'available',username:'合成Bob'}]]);
  h.labels.mockImplementation(()=>h.names);vi.spyOn(access,'session').mockImplementation(h.session);
  accessToken.clear();accessToken.accept('synthetic-first',600);
  vi.stubGlobal('window',{location:{replace:vi.fn()}});
  vi.stubGlobal('fetch',vi.fn(()=>{throw new Error('network forbidden');}));
});
afterEach(()=>{
  for(const cleanup of h.cleanups)cleanup?.();
  expect(h.subscriptions).toBe(0);expect(fetch).not.toHaveBeenCalled();
  vi.restoreAllMocks();vi.unstubAllGlobals();accessToken.clear();
});
it('exits through native logout without depending on preview storage',()=>{
  h.preview.mockImplementation(()=>{throw Error('preview storage unavailable');});h.begin.mockImplementation(()=>{});
  exit();expect(h.preview).not.toHaveBeenCalled();expect(h.begin).toHaveBeenCalledOnce();expect(window.location.replace).not.toHaveBeenCalled();
});
it('leaves failed provider initiation at a local logout state without claiming completion',()=>{
  h.begin.mockImplementation(()=>{throw Error('private error');});exit();
  expect(h.navigate).toHaveBeenCalledWith('/login?reason=logout',true);expect(window.location.replace).not.toHaveBeenCalled();
});
it('retains local preview exit without starting real IdP logout',()=>{
  h.real=false;h.preview.mockImplementation(()=>{});exit();expect(h.preview).toHaveBeenCalledOnce();expect(h.begin).not.toHaveBeenCalled();expect(h.navigate).toHaveBeenCalledWith('/login',true);
});
it('keeps Human label reading disabled before a verified session arrives',()=>{
  render();
  expect(h.labels).toHaveBeenCalledWith([],false);
});
it('shows the current Human account with its original full and short platform IDs',async()=>{
  render();await effects();expect(h.labels).toHaveBeenLastCalledWith([first],true);
  const primary=elements(trigger()).find(node=>node.props.title===first)!;
  expect(primary.props.children).toBe('合成Alice');
  const secondary=elements(trigger()).find(node=>node.type==='small')!;
  expect(renderToStaticMarkup(secondary)).toContain('人员平台用户');
  expect(renderToStaticMarkup(secondary)).toContain(first.slice(0,8));
});
it('keeps an honest unavailable account and its stable ID',async()=>{
  h.names.set(first,{platform_user_id:first,status:'unavailable',username:null});
  render();await effects();expect(profile()).toContain('账号不可用');
  expect(profile()).toContain(first.slice(0,8));
  expect(elements(trigger()).some(node=>node.props.title===first)).toBe(true);
});
it.each(['service','preview'])('does not enable Human reads for %s',async kind=>{
  if(kind==='service')h.session.mockResolvedValue(session(first,'service'));
  else{
    h.real=false;h.previewId='preview-human';
    h.current.mockResolvedValue({id:h.previewId,name:'合成预览',description:'预览人员'});
  }
  render();await effects();expect(h.labels).toHaveBeenCalled();
  expect(h.labels.mock.calls.every(([ids,enabled])=>ids.length===0&&!enabled)).toBe(true);
  expect(profile()).not.toContain('合成Alice');
  if(kind==='service'){
    expect(profile()).toContain('服务身份');
    expect(elements(trigger()).find(node=>node.props.title===first)?.props.children).toBe(first);
  }
  else{expect(profile()).toContain('合成预览');expect(h.session).not.toHaveBeenCalled();}
});
it('honors explicit verified identity even when preview mode is otherwise enabled',async()=>{
  h.real=false;h.required=true;h.previewId='preview-human';
  render();await effects();expect(profile()).toContain('合成Alice');
  expect(h.labels).toHaveBeenLastCalledWith([first],true);expect(h.current).not.toHaveBeenCalled();
});
it.each(['logout','recheck'])('hides the verified actor immediately on %s notification',async kind=>{
  render();await effects();expect(profile()).toContain('合成Alice');const notifications=h.notifications;
  if(kind==='logout')accessToken.clear();else accessToken.recheck();
  expect(h.notifications).toBe(notifications+1);expect(profile()).not.toContain(first);
  expect(profile()).not.toContain('合成Alice');expect(h.labels).toHaveBeenLastCalledWith([],false);
  expect(h.session).toHaveBeenCalledTimes(1);
});
it('hides an expired verified actor even when the token generation did not change',async()=>{
  const now={value:0};
  vi.spyOn(accessToken as unknown as {now:()=>number},'now').mockImplementation(()=>now.value);
  accessToken.accept('synthetic-expiry',1);render();await effects();
  expect(profile()).toContain('合成Alice');const generation=accessToken.snapshot();
  now.value=1000;render();expect(accessToken.snapshot()).toBe(generation);
  expect(profile()).not.toContain(first);expect(profile()).not.toContain('合成Alice');
  expect(h.labels).toHaveBeenLastCalledWith([],false);
});
it.each([['success',true],['failure',true],['success',false],['failure',false]] as const)(
  'isolates late session %s (before cleanup=%s)',async(outcome,early)=>{
    render();await effects();expect(profile()).toContain('合成Alice');
    const old=deferred(),next=deferred();h.session.mockReturnValueOnce(old.promise);
    h.location='/settings/users';render();await effects();
    h.session.mockReturnValueOnce(next.promise);const notifications=h.notifications,updates=h.updates;
    accessToken.accept('synthetic-next',600);
    expect(h.notifications).toBe(notifications+1);expect(profile()).not.toContain('合成Alice');
    expect(profile()).not.toContain(first);expect(h.labels).toHaveBeenLastCalledWith([],false);
    const finish=()=>outcome==='success'?old.resolve(session()):old.reject(new Error('private old failure'));
    if(early){finish();await flush();expect(h.updates).toBe(updates);expect(profile()).not.toContain(first);}
    await effects();next.resolve(session(second));await flush();
    expect(profile()).toContain('合成Bob');expect(h.labels).toHaveBeenLastCalledWith([second],true);
    if(!early){finish();await flush();}
    expect(profile()).toContain('合成Bob');expect(profile()).not.toContain('合成Alice');
    expect(h.session).toHaveBeenCalledTimes(3);
  },
);
