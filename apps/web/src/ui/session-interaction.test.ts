import { afterEach,expect,it,vi } from 'vitest';
import { installSessionInteractionGuard } from './session-interaction';

const cleanups:Array<()=>void>=[];
function fixture(){
  let blocked=true;const target=new EventTarget(),location={pathname:'/businesses/new',search:'?analyst=fixture',hash:'#draft'},state={retained:true};
  const history={state,replaceState:vi.fn((_state:unknown,_unused:string,url:string)=>{const next=new URL(url,'https://fixture.test');Object.assign(location,{pathname:next.pathname,search:next.search,hash:next.hash});})};
  const add=vi.spyOn(target,'addEventListener'),remove=vi.spyOn(target,'removeEventListener');
  const dispose=installSessionInteractionGuard(()=>blocked,Object.assign(target,{location,history}) as unknown as Window);cleanups.push(dispose);
  const node=(tagName='INPUT',type='text',recovery=false)=>({tagName,type,closest:(selector:string)=>selector==='[data-session-recovery]'?(recovery?{}:null):['INPUT','TEXTAREA','BUTTON','SELECT','A'].includes(tagName)?{tagName,type}:null});
  function event(type:string,element:unknown=node(),keys:Record<string,unknown>={}){
    const value=new Event(type,{cancelable:true});Object.defineProperty(value,'target',{value:element});Object.assign(value,keys);
    const stop=vi.spyOn(value,'stopImmediatePropagation');target.dispatchEvent(value);return {value,stop};
  }
  return {target,location,history,state,add,remove,dispose,node,event,setBlocked:(value:boolean)=>{blocked=value;}};
}
afterEach(()=>{cleanups.splice(0).forEach(dispose=>dispose());vi.restoreAllMocks();});
it.each(['click','dblclick','pointerdown','pointerup','mousemove','contextmenu','copy','focusin','focusout'])('retains native text selection/copy but stops product handlers for %s',type=>{
  const f=fixture(),later=vi.fn();f.target.addEventListener(type,later);const e=f.event(type);
  expect(e.value.defaultPrevented).toBe(false);expect(e.stop).toHaveBeenCalledOnce();expect(later).not.toHaveBeenCalled();
});
it.each([{key:'ArrowLeft',shiftKey:true},{key:'Home'},{key:'a',metaKey:true},{key:'c',ctrlKey:true},{key:'Tab',shiftKey:true}])('allows only bounded selection/copy keys: %j',keys=>{
  const e=fixture().event('keydown',undefined,keys);expect(e.value.defaultPrevented).toBe(false);expect(e.stop).toHaveBeenCalledOnce();
});
it.each(['submit','reset','beforeinput','input','change','paste','cut','drop','dragstart'])('blocks stale editing or commands: %s',type=>{
  const e=fixture().event(type);expect(e.value.defaultPrevented).toBe(true);expect(e.stop).toHaveBeenCalledOnce();
});
it.each(['Enter','Escape','v','x','z'])('blocks activation/editing shortcuts: %s',key=>{
  const e=fixture().event('keydown',undefined,{key,ctrlKey:true});expect(e.value.defaultPrevented).toBe(true);
});
it('retains textarea selection but blocks ordinary typing, Enter, and modified Tab',()=>{
  const f=fixture(),textarea=f.node('TEXTAREA');expect(f.event('pointerdown',textarea).value.defaultPrevented).toBe(false);
  for(const keys of [{key:'a'},{key:'Enter'},{key:'Tab',ctrlKey:true}])expect(f.event('keydown',textarea,keys).value.defaultPrevented).toBe(true);
});
it.each(['number','date','range','password','file'])('does not grant text defaults to %s controls',type=>{
  const f=fixture();for(const event of ['pointerdown','click','wheel','keydown'])expect(f.event(event,f.node('INPUT',type),{key:'ArrowUp'}).value.defaultPrevented).toBe(true);
});
it('blocks buttons, links and selects while preserving scrolling and narrow recovery actions',()=>{
  const f=fixture();for(const tag of ['BUTTON','A','SELECT'])expect(f.event('click',f.node(tag)).value.defaultPrevented).toBe(true);
  expect(f.event('wheel',f.node('DIV')).value.defaultPrevented).toBe(false);
  const recovery=f.event('click',f.node('BUTTON','',true));expect(recovery.stop).not.toHaveBeenCalled();expect(recovery.value.defaultPrevented).toBe(false);
});
it.each(['focus','visibilitychange','storage'])('preserves lifecycle listeners while unavailable: %s',type=>{
  const f=fixture(),wake=vi.fn();f.target.addEventListener(type,wake);const e=f.event(type,f.target);
  expect(wake).toHaveBeenCalledOnce();expect(e.stop).not.toHaveBeenCalled();expect(e.value.defaultPrevented).toBe(false);
});
it('restores the complete last available URL before routing, then bypasses after identity cleanup',()=>{
  const f=fixture(),route=vi.fn();f.target.addEventListener('popstate',route);
  Object.assign(f.location,{pathname:'/login',search:'',hash:''});f.event('popstate',f.target);
  expect(f.history.replaceState).toHaveBeenCalledWith(f.state,'','/businesses/new?analyst=fixture#draft');expect(route).not.toHaveBeenCalled();
  f.setBlocked(false);Object.assign(f.location,{pathname:'/settings/models',search:'?model=fixture',hash:'#key'});f.event('popstate',f.target);expect(route).toHaveBeenCalledOnce();
  f.setBlocked(true);f.location.pathname='/login';f.event('popstate',f.target);expect(f.history.replaceState).toHaveBeenLastCalledWith(f.state,'','/settings/models?model=fixture#key');
});
it('uses native capture, completely bypasses available input, and removes every listener',()=>{
  const f=fixture();expect(f.add.mock.calls.every(([, ,options])=>typeof options==='object'&&options?.capture===true)).toBe(true);
  f.setBlocked(false);expect(f.event('submit').stop).not.toHaveBeenCalled();f.dispose();
  expect(f.remove).toHaveBeenCalledTimes(f.add.mock.calls.length);f.setBlocked(true);expect(f.event('click').stop).not.toHaveBeenCalled();
});
