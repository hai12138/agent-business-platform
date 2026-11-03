import {Children,isValidElement,type ReactElement,type ReactNode} from 'react';
import {afterAll,afterEach,beforeEach,expect,it,vi} from 'vitest';
import {accessToken} from '../data/access';
import {HttpRepository} from '../data/http';
import {platform} from '../data/service';
import type {CredentialState} from '../data/model-credentials';
import type {MetadataRecord,ModelConfiguration} from '../data/model-governance';
import {Button,Textarea} from '../ui/components';
import {CredentialControls,RealModelCredentials} from './RealModelCredentials';
import {ManualModelProbe} from './ManualModelProbe';

const h=vi.hoisted(()=>{vi.useFakeTimers({now:0,toFake:['Date']});return {slots:[] as unknown[],cursor:0,effects:[] as (()=>void|(()=>void))[],granted:true};});
vi.mock('react',async original=>({...await original<typeof import('react')>(),useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(v:unknown)=>{h.slots[i]=typeof v==='function'?v(h.slots[i]):v;}];},useRef:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},useCallback:(fn:unknown)=>fn,useSyncExternalStore:(_subscribe:unknown,snapshot:()=>unknown)=>snapshot(),useEffect:(effect:()=>void|(()=>void))=>{h.effects.push(effect);}}));
vi.mock('../ui/access',()=>({useAccessGrant:()=>h.granted}));
const id='a8900000-0000-4000-8000-000000000001',key='a8900000-0000-4000-8000-000000000002';
const row:MetadataRecord<ModelConfiguration>={id,revision:1,selected_revision:1,disabled:false,configuration:{name:'Synthetic',provider:'DeepSeek',model_id:'synthetic',endpoint:'https://model.invalid',type:'Chat',location:'cloud',environment:'TEST',credential_reference:null},verification_status:'unverified',credential_status:'unresolved',verified_capabilities:[],runtime_eligible:false,effective:false,actor_id:id,trace_id:id,reason:'synthetic',created_at:'2026-10-20T00:00:00Z',updated_at:'2026-10-20T00:00:00Z'};
const state:CredentialState={registry_id:id,registry_revision:1,credential_reference:'credential://test-memory/'+id+'/'+key,generation:key,owner_id:id,status:'available',expires_at:'2026-10-20T00:30:00Z',storage:'process_memory',test_admission:'unconfigured'};
const test={id:key,registry_id:id,registry_revision:1,credential_generation:key,status:'accepted',evidence_kind:null,code:null,attempt_count:0,created_at:'2026-10-20T00:00:00Z',completed_at:null};
const changed=vi.fn(),reload=vi.fn(),close=vi.fn(),fetcher=vi.fn<typeof fetch>(),cleanups:Array<()=>void>=[];
let generation=0,secret:{value:string};
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
function view(){h.cursor=0;h.effects=[];return RealModelCredentials({row,generation,onChanged:changed,onReload:reload,onClose:close});}
function controls(node:ReactNode=view()){return elements(node).find(e=>e.type===CredentialControls)!.props as Parameters<typeof CredentialControls>[0];}
function note(node:ReactNode=view()){return elements(node).find(e=>e.type===Textarea)?.props;}
function write(value:string){const input=elements(view()).find(e=>e.type==='input'&&e.props.type==='password')!;secret.value=value;(input.props.onChange as (event:unknown)=>void)({currentTarget:secret});}
function describe(value:string){(note()!.onChange as (event:unknown)=>void)({currentTarget:{value}});}
function click(label:string,node:ReactNode=view()){const button=elements(node).find(e=>e.type===Button&&e.props.children===label)!;expect(button).toBeDefined();(button.props.onClick as ()=>void)();}
function deferred(){let resolve!:(response:Response)=>void;const promise=new Promise<Response>(done=>{resolve=done;});return {promise,resolve};}
const response=(value:unknown,status=200)=>new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json'}});
async function flush(){for(let i=0;i<15;i++)await Promise.resolve();}
async function mount(admission:CredentialState['test_admission']='unconfigured'){
  fetcher.mockResolvedValue(response({...state,test_admission:admission}));
  const node=view();secret={value:''};(elements(node).find(e=>e.type==='input')!.props.ref as {current:unknown}).current=secret;
  h.effects.forEach(effect=>{const cleanup=effect();if(cleanup)cleanups.push(cleanup);});await flush();view();
}
function expire(){vi.setSystemTime(600001);expect(accessToken.checkAvailability()).toBe(false);}
function recover(){expect(accessToken.rotate('synthetic-recovered',600,accessToken.credentialSnapshot())).toBe(true);}
beforeEach(()=>{vi.setSystemTime(0);h.slots=[];h.granted=true;fetcher.mockReset();changed.mockReset();reload.mockReset();close.mockReset();vi.stubGlobal('window',{isSecureContext:true,location:{protocol:'https:'}});accessToken.accept('synthetic-original',600);generation=accessToken.snapshot();const http=new HttpRepository('/api',fetcher);vi.spyOn(platform.http,'request').mockImplementation((...args)=>http.request(...args));});
afterEach(()=>{cleanups.splice(0).forEach(cleanup=>cleanup());vi.restoreAllMocks();vi.unstubAllGlobals();accessToken.clear();});
afterAll(()=>vi.useRealTimers());

it('clears secret state synchronously while retaining the readable note slot and manual child during auth loss',async()=>{
  await mount();describe('ordinary note');write('SYNTHETIC_ONLY');const child=elements(view()).find(e=>e.type===ManualModelProbe)!;expire();h.granted=false;
  expect(secret.value).toBe('');expect(note()).toMatchObject({value:'ordinary note',readOnly:true,disabled:false});
  const retained=elements(view()).find(e=>e.type===ManualModelProbe)!;expect(retained.key).toBe(child.key);expect(retained.props.allowed).toBe(false);
  h.granted=true;recover();expect(controls().hasSecret).toBe(false);expect(note()!.value).toBe('ordinary note');expect(changed).not.toHaveBeenCalled();
});
it('notices epoch changes even when a prior subscriber recovers before React renders',async()=>{
  cleanups.push(accessToken.subscribe(()=>{if(!accessToken.isAvailable())recover();}));
  await mount();describe('ordinary note');write('SYNTHETIC_ONLY');const stale=controls();vi.setSystemTime(600001);expect(accessToken.checkAvailability()).toBe(true);
  expect(secret.value).toBe('');expect(controls().hasSecret).toBe(false);write('NEW_SYNTHETIC_ONLY');stale.onRead();stale.onCommand('provision');await flush();expect(fetcher).toHaveBeenCalledOnce();expect(note()!.value).toBe('ordinary note');expect(secret.value).toBe('NEW_SYNTHETIC_ONLY');
});
it('does not clear recovered secret input when HTTP availability reenters during provision dispatch',async()=>{
  cleanups.push(accessToken.subscribe(()=>{if(!accessToken.isAvailable()){recover();secret.value='NEW_SYNTHETIC_ONLY';}}));
  await mount();describe('ordinary note');write('SYNTHETIC_ONLY');const late=deferred();fetcher.mockReturnValueOnce(late.promise);
  const check=accessToken.checkAvailability.bind(accessToken);let checks=0;
  vi.spyOn(accessToken,'checkAvailability').mockImplementation(()=>{if(++checks===2)vi.setSystemTime(600001);return check();});
  controls().onCommand('provision');expect(secret.value).toBe('NEW_SYNTHETIC_ONLY');
  late.resolve(response({...state,registry_revision:2}));await flush();expect(secret.value).toBe('NEW_SYNTHETIC_ONLY');expect(changed).not.toHaveBeenCalled();expect(note()!.value).toBe('ordinary note');
});
it.each(['provision','revoke','test','refresh'] as const)('ignores late %s success and finally after loss/recovery, without clearing new input',async kind=>{
  await mount('synthetic');describe('ordinary note');write('SYNTHETIC_ONLY');
  if(kind==='refresh'){fetcher.mockResolvedValueOnce(response(test));click('执行一次合成连接测试');await flush();}
  const late=deferred();fetcher.mockReturnValueOnce(late.promise);
  if(kind==='test')click('执行一次合成连接测试');else if(kind==='refresh')click('读取测试状态');else controls().onCommand(kind);
  expire();recover();describe('new ordinary note');write('NEW_SYNTHETIC_ONLY');
  late.resolve(response(kind==='test'||kind==='refresh'?test:{...state,registry_revision:2,status:kind==='revoke'?'revoked':'available'}));await flush();
  expect(secret.value).toBe('NEW_SYNTHETIC_ONLY');expect(note()!.value).toBe('new ordinary note');expect(changed).not.toHaveBeenCalled();expect(controls().busy).toBe(false);
});
it.each(['read','provision'] as const)('isolates late %s rejection after recovery and before React rerenders',async kind=>{
  await mount();describe('ordinary note');write('SYNTHETIC_ONLY');const late=deferred();fetcher.mockReturnValueOnce(late.promise);
  if(kind==='read')controls().onRead();else controls().onCommand(kind);expire();recover();secret.value='NEW_SYNTHETIC_ONLY';
  late.resolve(response({code:'denied'},403));await flush();expect(secret.value).toBe('NEW_SYNTHETIC_ONLY');expect(note()!.value).toBe('ordinary note');
  expect(elements(view()).find(e=>e.type===ManualModelProbe)).toBeDefined();expect(changed).not.toHaveBeenCalled();
});
it.each(['test','provision','revoke'] as const)('keeps an unknown %s fenced while permitting read-only state checks after recovery',async kind=>{
  await mount('synthetic');describe('ordinary note');write('SYNTHETIC_ONLY');const late=deferred();fetcher.mockReturnValueOnce(late.promise);if(kind==='test')click('执行一次合成连接测试');else controls().onCommand(kind);expire();recover();
  fetcher.mockResolvedValue(response({...state,test_admission:'synthetic'}));controls().onRead();await flush();
  expect(fetcher).toHaveBeenCalledTimes(3);click('执行一次合成连接测试');controls().onCommand('revoke');click('重新读取模型修订');expect(fetcher).toHaveBeenCalledTimes(3);expect(reload).not.toHaveBeenCalled();
  late.resolve(response({code:'denied'},403));await flush();click('执行一次合成连接测试');controls().onCommand('provision');expect(fetcher).toHaveBeenCalledTimes(3);
  expect(JSON.stringify(view())).toContain("操作结果待核实，仅可读取当前状态。");if(kind==='test')expect(JSON.stringify(view())).toContain('测试已提交或结果未知');expect(controls().busy).toBe(false);
});
it.each([['read',401],['read',403],['read',200],['provision',401],['provision',403],['provision',200]] as const)('preserves exact late %s HTTP %s meaning through the real credential client after healthy rotation',async(kind,status)=>{
  await mount();describe('ordinary note');write('SYNTHETIC_ONLY');const late=deferred();fetcher.mockReturnValueOnce(late.promise);if(kind==='read')controls().onRead();else controls().onCommand(kind);
  const epoch=accessToken.availabilitySnapshot();expect(accessToken.rotate('synthetic-rotated',600,accessToken.credentialSnapshot())).toBe(true);expect(accessToken.availabilitySnapshot()).toBe(epoch);
  late.resolve(response(status===200?{...state,registry_revision:kind==='provision'?2:1}:{code:'denied'},status));await flush();const child=elements(view()).find(e=>e.type===ManualModelProbe);
  if(status===403){expect(child).toBeUndefined();expect(note()!.value).toBe('');}else{expect(child).toBeDefined();expect(note()!.value).toBe('ordinary note');}
  expect(accessToken.isAvailable()).toBe(true);expect(fetcher).toHaveBeenCalledTimes(2);
  if(status===200&&kind==='provision')expect(changed).toHaveBeenCalledExactlyOnceWith({...state,registry_revision:2});else expect(changed).not.toHaveBeenCalled();
});
it('retains the note and child on a current HTTP 401 while stopping new protected reads',async()=>{
  await mount();describe('ordinary note');fetcher.mockResolvedValueOnce(response({code:'denied'},401));controls().onRead();await flush();
  expect(accessToken.isAvailable()).toBe(false);expect(note()).toMatchObject({value:'ordinary note',readOnly:true,disabled:false});expect(elements(view()).find(e=>e.type===ManualModelProbe)).toBeDefined();
  controls().onRead();click('重新读取模型修订');await flush();expect(fetcher).toHaveBeenCalledTimes(2);expect(reload).not.toHaveBeenCalled();
});
it('leaves inputs intact on healthy rotation and clears all inputs on explicit cancellation',async()=>{
  await mount();describe('ordinary note');write('SYNTHETIC_ONLY');expect(accessToken.rotate('synthetic-rotated',600,accessToken.credentialSnapshot())).toBe(true);
  expect(secret.value).toBe('SYNTHETIC_ONLY');expect(note()!.value).toBe('ordinary note');click('取消并清空输入');expect(secret.value).toBe('');expect(note()!.value).toBe('');expect(close).toHaveBeenCalledOnce();
});
it('rejects retained handlers and clears secrets when another identity replaces the session',async()=>{
  await mount();write('SYNTHETIC_ONLY');const stale=controls();accessToken.accept('synthetic-other-human',600);stale.onCommand('provision');await flush();expect(secret.value).toBe('');expect(fetcher).toHaveBeenCalledOnce();
});
