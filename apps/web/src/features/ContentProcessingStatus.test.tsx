import {Children,isValidElement,type ReactElement,type ReactNode} from 'react';
import {beforeEach,afterEach,expect,it,vi} from 'vitest';
import {accessToken} from '../data/access';
import type {ContentIntent} from '../data/content';
import {ContentProcessingClient,type ProcessingView} from '../data/content-processing';
import {HttpResponseError} from '../data/contracts';
import {Button,Modal} from '../ui/components';
import {ContentProcessingStatus} from './ContentProcessingStatus';
const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,effects:[] as (()=>void)[],cleanups:[] as (()=>void)[]}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),
  useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(v:unknown)=>{h.slots[i]=typeof v==='function'?v(h.slots[i]):v;}];},
  useRef:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},
  useEffect:(effect:()=>void|(()=>void),deps:unknown[])=>{const i=h.cursor++,old=h.slots[i] as unknown[]|undefined;if(!old||deps.some((v,n)=>v!==old[n])){h.slots[i]=deps;h.effects.push(()=>{h.cleanups[i]?.();const cleanup=effect();if(cleanup)h.cleanups[i]=cleanup;});}},
}));
vi.mock('../ui/router',()=>({Link:()=>null}));
const asset='11111111-1111-4111-8111-111111111111',id='22222222-2222-4222-8222-222222222222',generation='33333333-3333-4333-8333-333333333333';
const intent={id,current:true,generation:{asset_id:asset,id:generation,revision:1}} as ContentIntent;
const state:ProcessingView={asset_id:asset,intent_id:id,generation_id:generation,source_revision:1,state_revision:1,state:'blocked',attempt:0,cancel_requested:false,source_matches_current:true,execution_allowed:false,evidence_origin:'platform_journal'};
let service:ContentProcessingClient,onDenied:ReturnType<typeof vi.fn<()=>void>>;
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
function view(value=intent){h.cursor=0;const node=ContentProcessingStatus({intent:value,disabled:false,onDenied,service});for(const effect of h.effects.splice(0))effect();return node;}
function click(node:ReactNode,label:string){const button=elements(node).find(e=>e.type===Button&&e.props.children===label);expect(button).toBeDefined();return (button!.props.onClick as ()=>void)();}
function modal(node:ReactNode){return elements(node).find(e=>e.type===Modal)!;}
function text(node:ReactNode):string{return Children.toArray(node).map(child=>isValidElement<Record<string,unknown>>(child)?text(child.props.children as ReactNode):String(child)).join(' ');}
async function flush(){for(let i=0;i<8;i++)await Promise.resolve();}
function deferred<T>(){let resolve!:(v:T)=>void,reject!:(reason:unknown)=>void;const promise=new Promise<T>((done,fail)=>{resolve=done;reject=fail;});return {promise,resolve,reject};}
beforeEach(()=>{h.slots=[];h.cursor=0;h.effects=[];h.cleanups=[];onDenied=vi.fn();accessToken.accept('synthetic-processing',600);service=new ContentProcessingClient({request:async()=>null});vi.spyOn(service,'read').mockResolvedValue(state);});
afterEach(()=>{for(const cleanup of h.cleanups)cleanup?.();vi.restoreAllMocks();accessToken.clear();});
it.each([
  ['processing_not_configured','资源操作未完成，请核对当前状态（错误码：processing_not_configured）'],
  ['处理修订已变化，请重新读取','处理修订已变化，请重新读取'],
  ['response lost (temporary)','response lost (temporary)'],
])('localizes a read error only when it is a bare code: %s',async(message,expected)=>{
  const failure=new HttpResponseError(503,'network',message);
  vi.mocked(service.read).mockRejectedValue(failure);view();await flush();
  expect(text(view())).toContain(expected);expect(failure.message).toBe(message);expect(failure.code).toBe('network');
  expect(service.read).toHaveBeenCalledExactlyOnceWith({asset,intent:id,generation,revision:1});expect(onDenied).not.toHaveBeenCalled();
});
it.each([
  ['processing_revision_conflict','资源操作未完成，请核对当前状态（错误码：processing_revision_conflict）'],
  ['处理修订已变化，请重新读取','处理修订已变化，请重新读取'],
  ['response lost (temporary)','response lost (temporary)'],
])('localizes a cancellation error without changing confirmation or the request: %s',async(message,expected)=>{
  const failure=new HttpResponseError(409,'conflict',message),cancel=vi.spyOn(service,'cancel').mockRejectedValue(failure);
  view();await flush();click(view(),'取消处理请求');click(view(),'确认取消处理');await flush();
  expect(text(view())).toContain(expected);expect(failure.message).toBe(message);expect(failure.code).toBe('conflict');
  expect(cancel).toHaveBeenCalledExactlyOnceWith({asset,intent:id,generation,revision:1},1);
  expect(modal(view()).props.open).toBe(true);expect(modal(view()).props.dismissible).toBe(true);expect(onDenied).not.toHaveBeenCalled();
});
it('never mutates on mount, and cancellation requires explicit confirmation',async()=>{
  const cancel=vi.spyOn(service,'cancel').mockResolvedValue({...state,state:'cancelled',state_revision:2,cancel_requested:true}),register=vi.spyOn(service,'register');
  view();await flush();expect(register).not.toHaveBeenCalled();expect(cancel).not.toHaveBeenCalled();click(view(),'取消处理请求');expect(modal(view()).props.open).toBe(true);expect(cancel).not.toHaveBeenCalled();click(view(),'确认取消处理');await flush();expect(cancel).toHaveBeenCalledExactlyOnceWith({asset,intent:id,generation,revision:1},1);expect(text(view())).toContain('来源文件与原始请求保留');
});
it('single-flights synchronous double clicks without discarding the first accepted result',async()=>{
  const late=deferred<ProcessingView>(),cancel=vi.spyOn(service,'cancel').mockReturnValue(late.promise);view();await flush();click(view(),'取消处理请求');const node=view();click(node,'确认取消处理');click(node,'确认取消处理');expect(cancel).toHaveBeenCalledOnce();late.resolve({...state,state:'cancelled',state_revision:2,cancel_requested:true});await flush();expect(text(view())).toContain('已取消处理');expect(modal(view()).props.open).toBe(false);
});
it('dismisses an unknown cancellation dialog to expose read-only recovery',async()=>{
  vi.spyOn(service,'cancel').mockImplementation(async()=>{vi.spyOn(service,'pending').mockReturnValue({actor:asset,asset,intent:id,key:generation,action:'cancel'});throw new Error('response lost');});view();await flush();click(view(),'取消处理请求');click(view(),'确认取消处理');await flush();expect(modal(view()).props.open).toBe(false);expect(text(view())).toContain('核实处理命令');expect(text(view())).not.toContain('已取消处理 ·');
});
it('prevents native dismissal while cancelling and restores dismissal after a definitive conflict',async()=>{
  const late=deferred<ProcessingView>(),cancel=vi.spyOn(service,'cancel').mockReturnValue(late.promise);
  view();await flush();click(view(),'取消处理请求');expect(modal(view()).props.dismissible).toBe(true);
  click(view(),'确认取消处理');expect(modal(view()).props.dismissible).toBe(false);
  (modal(view()).props.onClose as ()=>void)();expect(modal(view()).props.open).toBe(true);
  late.reject(new HttpResponseError(409,'conflict','处理修订已变化'));await flush();
  expect(modal(view()).props.open).toBe(true);expect(modal(view()).props.dismissible).toBe(true);
  click(view(),'返回');expect(modal(view()).props.open).toBe(false);
  click(view(),'取消处理请求');expect(modal(view()).props.open).toBe(true);expect(cancel).toHaveBeenCalledOnce();
});
it('resets confirmation and busy state on target change and ignores the old command result',async()=>{
  const late=deferred<ProcessingView>();vi.spyOn(service,'cancel').mockReturnValue(late.promise);view();await flush();click(view(),'取消处理请求');click(view(),'确认取消处理');const next={...intent,id:generation};vi.mocked(service.read).mockResolvedValue({...state,intent_id:generation});view(next);await flush();expect(modal(view(next)).props.open).toBe(false);late.resolve({...state,state:'cancelled',state_revision:2,cancel_requested:true});await flush();expect(text(view(next))).toContain('处理受阻');expect(text(view(next))).not.toContain('已取消处理 ·');
});
it('clears visible state and tells the parent when current authorization is revoked',async()=>{
  view();await flush();vi.mocked(service.read).mockRejectedValue(new HttpResponseError(403,'permission','denied'));click(view(),'刷新处理状态');await flush();expect(onDenied).toHaveBeenCalledOnce();expect(text(view())).not.toContain('处理受阻 ·');
});
it('does not show success from a previous session or after unmount',async()=>{
  const late=deferred<ProcessingView>();vi.spyOn(service,'cancel').mockReturnValue(late.promise);view();await flush();click(view(),'取消处理请求');click(view(),'确认取消处理');accessToken.accept('replacement-processing',600);for(const cleanup of h.cleanups)cleanup?.();late.resolve({...state,state:'cancelled',state_revision:2,cancel_requested:true});await flush();expect(text(view())).not.toContain('已取消处理 ·');
});
it('retains pending cancellation wording without claiming the engine stopped',async()=>{
  vi.mocked(service.read).mockResolvedValue({...state,state:'pending_verification',attempt:1,cancel_requested:true,state_revision:4});view();await flush();expect(text(view())).toContain('这不表示引擎已经停止');
});

it.each([true,false])('settles loading when recovery supersedes the initial read (success=%s)',async success=>{
  const late=deferred<ProcessingView>();vi.mocked(service.read).mockReturnValue(late.promise);
  vi.spyOn(service,'pending').mockReturnValue({actor:asset,asset,intent:id,key:generation,action:'cancel'});
  const recover=vi.spyOn(service,'recover');if(success)recover.mockResolvedValue({...state,state:'cancelled',state_revision:2,cancel_requested:true});else recover.mockRejectedValue(new HttpResponseError(404,'not_found','not observed'));
  view();click(view(),'核实处理命令');await flush();
  const refresh=elements(view()).find(e=>e.type===Button&&e.props.children==='刷新处理状态')!;expect(refresh.props.disabled).toBe(false);expect(text(view())).not.toContain('读取处理状态…');
  late.resolve(state);await flush();if(success)expect(text(view())).toContain('已取消处理');else expect(text(view())).toContain('not observed');
});
