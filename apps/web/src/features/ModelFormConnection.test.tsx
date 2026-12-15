import { formatDateTime } from '../ui/datetime';
import {Children,isValidElement,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {afterAll,afterEach,beforeEach,expect,it,vi} from 'vitest';
import {accessToken} from '../data/access';
import {DataError,HttpResponseError,type RecordModel} from '../data/contracts';
import {connectionStatus,readModelConnectionStatuses} from '../data/model-connection-status';
import {HttpRepository} from '../data/http';
import type {ConnectionTest,CredentialState} from '../data/model-credentials';
import type {MetadataRecord,ModelConfiguration} from '../data/model-governance';
import {readinessKeys} from '../data/probe-readiness';
import {platform} from '../data/service';
import {Button,Card} from '../ui/components';
import {ModelRegistryView} from './ModelRegistryView';
import {ModelFormConnection,resetConnectionAttemptsForTests,unresolvedModelConnection} from './ModelFormConnection';
import {initialModelConfiguration} from './model-provider-presets';

// The singleton captures this stable clock before imports; later fake-timer installs stay visible.
const h=vi.hoisted(()=>{const originalNow=Date.now;Date.now=()=>new Date().getTime();return {originalNow,slots:[] as unknown[],cursor:0,effects:[] as (()=>void|(()=>void))[]};});
const mountedCleanups=new Set<()=>void>();
vi.mock('react',async original=>({...await original<typeof import('react')>(),
  useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(value:unknown)=>{h.slots[i]=typeof value==='function'?value(h.slots[i]):value;}];},
  useRef:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},
  useSyncExternalStore:(_subscribe:unknown,snapshot:()=>unknown)=>snapshot(),
  useEffect:(effect:()=>void|(()=>void))=>{h.effects.push(effect);},
}));

const owner='a8800000-0000-4000-8000-0000000000aa';
const credentialGeneration='a8800000-0000-4000-8000-0000000000bb';
const oldTestId='edd4fb3b-96c3-48c5-862a-568c70596bb4';
const newTestId='a8800000-0000-4000-8000-0000000000cc';
const policyId='1962355f-760f-45c6-aba2-eb5a9bb8e596';
const createdAt='2026-10-12T09:06:41Z';
const completedAt='2026-10-12T09:06:44Z';
let session=0;

function model(id:string,modelId='deepseek-flash'){
  return {id,revision:10,selected_revision:10,disabled:false,configuration:{...initialModelConfiguration(),model_id:modelId}} as MetadataRecord<ModelConfiguration>;
}
const primary=model('25ed537d-1f09-479d-8f40-b37b31d99bab');
const other=model('a8800000-0000-4000-8000-0000000000d1','deepseek-reasoner');

function credential(row:MetadataRecord<ModelConfiguration>):CredentialState{
  return {registry_id:row.id,registry_revision:row.revision,credential_reference:`credential://encrypted/${owner}/${credentialGeneration}`,generation:credentialGeneration,owner_id:owner,status:'available',expires_at:null,storage:'encrypted_postgres',test_admission:'provider'};
}
function connection(row:MetadataRecord<ModelConfiguration>,id:string,patch:Partial<ConnectionTest>={}):ConnectionTest{
  return {id,registry_id:row.id,registry_revision:row.revision,credential_generation:credentialGeneration,status:'unknown',evidence_kind:null,code:'connection_test_unknown',attempt_count:1,created_at:createdAt,completed_at:completedAt,...patch};
}
function qualification(row:MetadataRecord<ModelConfiguration>,test:ConnectionTest|null,diagnostic:'invalid_key'|'timeout'|'provider_rejected'|'unknown'|null=test?.status==='unknown'?'unknown':null){
  return {registry_id:row.id,registry_revision:row.revision,credential:credential(row),test,runtime_eligible:false,evidence_kind:test?.evidence_kind??null,diagnostic_code:diagnostic};
}
function quote(row:MetadataRecord<ModelConfiguration>,minor=211,currency='CNY',expiresAt=new Date(Date.now()+60_000).toISOString()){
  return {offer_hash:'a'.repeat(64),offer:{registry_id:row.id,registry_revision:row.revision,credential_generation:credentialGeneration,policy_id:policyId,policy_revision:1,operator_policy_hash:'b'.repeat(64),protocol:'deepseek-chat/1' as const,endpoint:row.configuration.endpoint,model_id:row.configuration.model_id,currency,max_cost_minor_units:minor,attempts:1 as const,expires_at:expiresAt,probe:'Synthetic connection check' as const}};
}
function readiness(row:MetadataRecord<ModelConfiguration>,blocked?:'profile'){
  const checks=readinessKeys.map(key=>({key,status:key===blocked?'blocked':'ready',code:key===blocked?'probe_profile_missing_or_expired':'ready'}));
  return {schema_version:'model-probe-readiness/1',registry_id:row.id,registry_revision:row.revision,credential_status:'available',credential_expires_at:null,ready:checks.every(item=>item.status==='ready'),checks};
}
function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {promise,resolve};}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
function render(row=primary){h.cursor=0;h.effects=[];return ModelFormConnection({row,generation:session,dirty:false});}
function mount(view:ReactNode){void view;const cleanups=h.effects.map(effect=>effect());const cleanup=()=>{for(const done of cleanups)done?.();mountedCleanups.delete(cleanup);};mountedCleanups.add(cleanup);return cleanup;}
function viewWith(patch:Partial<Parameters<typeof ModelFormConnection>[0]>={}){h.cursor=0;h.effects=[];return ModelFormConnection({row:primary,generation:session,dirty:false,...patch});}
function recover(){const credential=accessToken.credentialSnapshot();vi.setSystemTime(601_000);expect(accessToken.checkAvailability()).toBe(false);expect(accessToken.rotate('synthetic-recovered',600,credential)).toBe(true);}
function button(node:ReactNode,label='测试连接'){const found=elements(node).find(item=>item.type===Button&&item.props.children===label);if(!found)throw new Error(`missing ${label}`);return found;}
function click(node:ReactNode,label='测试连接'){(button(node,label).props.onClick as ()=>void)();}
function activate(node:ReactNode,label='测试连接'){const control=button(node,label);if(control.props.disabled)return 'disabled';(control.props.onClick as ()=>void)();return 'clicked';}
function idempotencyKey(spy:{mock:{calls:unknown[][]}},index=0){return (posts(spy)[index][2] as {idempotency_key:string}).idempotency_key;}
function posts(spy:{mock:{calls:unknown[][]}}){return spy.mock.calls.filter(call=>call[1]==='POST');}
async function flush(){for(let i=0;i<30;i++)await Promise.resolve();}
function route(responses:(path:string,method:string|undefined,body:unknown)=>unknown){
  return vi.spyOn(platform.http,'request').mockImplementation(async (path,method,body)=>responses(String(path),method,body));
}

beforeEach(()=>{vi.useFakeTimers({now:0});resetConnectionAttemptsForTests();h.slots=[];h.cursor=0;h.effects=[];accessToken.clear();accessToken.accept('synthetic-connection-flow',600);session=accessToken.snapshot();});
afterEach(()=>{for(const cleanup of mountedCleanups)cleanup();vi.clearAllTimers();vi.useRealTimers();vi.restoreAllMocks();accessToken.clear();});
afterAll(()=>{Date.now=h.originalNow;});

it('shows a completed historical unknown without locking the new offer',async()=>{
  const historical=connection(primary,oldTestId);
  const request=route((path)=>path.endsWith('/qualification')?qualification(primary,historical):path.endsWith('/offer')?quote(primary):Promise.reject(new Error(`unexpected ${path}`)));
  const cleanup=mount(render());
  await flush();
  const node=render();
  expect(renderToStaticMarkup(node)).toContain('结果未知；不会自动重试。');
  expect(renderToStaticMarkup(node)).toContain('结果未知；保留费用预留，不自动重试。');
  expect(request.mock.calls.some(call=>String(call[0]).endsWith('/offer'))).toBe(true);
  expect(button(node).props.disabled).toBe(false);
  expect(posts(request)).toHaveLength(0);
  cleanup();
});

it('reopens onto the same completed unknown and still does not send',async()=>{
  const historical=connection(primary,oldTestId);
  const late=deferred<unknown>();
  let opened=0;
  const request=route((path)=>{
    if(!path.endsWith('/qualification'))return path.endsWith('/offer')?quote(primary):Promise.reject(new Error(`unexpected ${path}`));
    opened+=1;
    return opened===1?late.promise:qualification(primary,historical);
  });
  const first=mount(render());
  first();
  h.slots=[];
  const second=mount(render());
  await flush();
  late.resolve(qualification(primary,connection(primary,'a8800000-0000-4000-8000-0000000000ee',{status:'failed',evidence_kind:'synthetic_transport',code:'connection_test_failed'})));
  await flush();
  const node=render();
  expect(renderToStaticMarkup(node)).toContain('结果未知；不会自动重试。');
  expect(renderToStaticMarkup(node)).not.toContain('测试失败');
  expect(button(node).props.disabled).toBe(false);
  expect(posts(request)).toHaveLength(0);
  second();
});

it('sends one confirm for repeated clicks and then follows only the returned test',async()=>{
  vi.useFakeTimers();
  const historical=connection(primary,oldTestId);
  const accepted=connection(primary,newTestId,{status:'accepted',code:null,attempt_count:0,completed_at:null,created_at:'2026-10-13T02:50:00Z'});
  const pending=deferred<ConnectionTest>();
  let qualificationResult:ConnectionTest|null=historical;
  const request=route((path,method)=>{
    if(path.endsWith('/confirm')&&method==='POST')return pending.promise;
    if(path.endsWith('/qualification'))return qualification(primary,qualificationResult);
    if(path.endsWith('/offer'))return quote(primary);
    return Promise.reject(new Error(`unexpected ${path}`));
  });
  const cleanup=mount(render());
  await flush();
  const ready=render();
  click(ready);click(ready);
  expect(posts(request)).toHaveLength(1);
  expect(posts(request)[0][0]).toBe(`/model-registry/${primary.id}/connection-tests/confirm`);
  expect(posts(request)[0][2]).toMatchObject({expected_revision:10,credential_generation:credentialGeneration,offer_hash:'a'.repeat(64),confirmed:true});
  pending.resolve(accepted);
  qualificationResult=historical;
  await flush();
  await vi.advanceTimersByTimeAsync(700);
  const node=render();
  expect(renderToStaticMarkup(node)).toContain('测试已受理，正在自动读取本次结果。');
  expect(renderToStaticMarkup(node)).not.toContain('结果未知；不会自动重试。');
  expect(button(node).props.disabled).toBe(true);
  expect(posts(request)).toHaveLength(1);
  cleanup();
});

it('ignores a late response after the model changes',async()=>{
  const late=deferred<ReturnType<typeof qualification>>();
  const failed=connection(primary,'a8800000-0000-4000-8000-0000000000ee',{status:'failed',evidence_kind:'synthetic_transport',code:'connection_test_failed'});
  const request=route((path)=>{
    if(path.includes(primary.id)&&path.endsWith('/qualification'))return late.promise;
    if(path.includes(other.id)&&path.endsWith('/qualification'))return qualification(other,connection(other,oldTestId));
    if(path.includes(other.id)&&path.endsWith('/offer'))return quote(other);
    return Promise.reject(new Error(`unexpected ${path}`));
  });
  const first=mount(render(primary));
  first();
  const second=mount(render(other));
  await flush();
  late.resolve(qualification(primary,failed,null));
  await flush();
  const node=render(other);
  const html=renderToStaticMarkup(node);
  expect(html).toContain('结果未知；不会自动重试。');
  expect(html).toContain('结果未知');
  expect(html).not.toContain('测试失败');
  expect(posts(request)).toHaveLength(0);
  second();
});

it('does not confirm when the offer is expired or readiness is blocked',async()=>{
  const historical=connection(primary,oldTestId);
  const openedAt=Date.now();
  const request=route((path)=>path.endsWith('/qualification')?qualification(primary,historical):path.endsWith('/offer')?quote(primary,211,'CNY',new Date(openedAt+60_000).toISOString()):readiness(primary,'profile'));
  const cleanup=mount(render());
  await flush();
  vi.spyOn(Date,'now').mockReturnValue(openedAt+120_000);
  const expired=render();
  expect(button(expired).props.disabled).toBe(false);
  expect(posts(request)).toHaveLength(0);
  expect(activate(expired)).toBe('clicked');
  await flush();
  expect(posts(request)).toHaveLength(0);
  expect(renderToStaticMarkup(render())).toContain('测试配置：模型的使用批准缺失或已过期，请保存一次模型配置后再测试');
  cleanup();
  h.slots=[];
  vi.spyOn(Date,'now').mockRestore();
  const blocked=route((path)=>path.endsWith('/qualification')?qualification(primary,historical):path.endsWith('/offer')?Promise.reject(new Error('synthetic capacity')):readiness(primary,'profile'));
  const next=mount(render());
  await flush();
  const node=render();
  expect(renderToStaticMarkup(node)).toContain('测试配置：模型的使用批准缺失或已过期，请保存一次模型配置后再测试');
  expect(button(node).props.disabled).toBe(false);
  expect(activate(node)).toBe('clicked');
  await flush();
  expect(posts(blocked)).toHaveLength(0);
  next();
});

it('one click without an unexpired offer runs the preflight and then confirms exactly once, in that order',async()=>{
  const historical=connection(primary,oldTestId);
  const accepted=connection(primary,newTestId,{status:'accepted',code:null,attempt_count:0,completed_at:null,created_at:'2026-10-13T02:50:00Z'});
  const openedAt=Date.now();
  let offers=0;
  const request=route((path,method)=>{
    if(path.endsWith('/confirm')&&method==='POST')return accepted;
    if(path.endsWith('/qualification'))return qualification(primary,historical);
    if(path.endsWith('/offer')){offers++;return quote(primary,211,'CNY',new Date(openedAt+(offers===1?60_000:600_000)).toISOString());}
    return Promise.reject(new Error(`unexpected ${path}`));
  });
  const cleanup=mount(render());
  await flush();
  vi.spyOn(Date,'now').mockReturnValue(openedAt+120_000);
  const before=request.mock.calls.length;
  const node=render();
  expect(button(node).props.disabled).toBe(false);
  click(node);click(node);
  await flush();
  const calls=request.mock.calls.slice(before).map(call=>`${String(call[1]??'GET')} ${String(call[0]).replace(/.*connection-tests/,'')}`);
  expect(calls.slice(0,3)).toEqual(['GET /qualification','GET /offer','POST /confirm']);
  expect(calls.filter(call=>call.startsWith('POST'))).toHaveLength(1);
  expect(posts(request)[0][2]).toMatchObject({offer_hash:'a'.repeat(64),confirmed:true});
  cleanup();
});

it('does not confirm and shows the reason when the preflight behind the click fails',async()=>{
  const historical=connection(primary,oldTestId);
  const openedAt=Date.now();
  let fail=false;
  const request=route((path)=>{
    if(path.endsWith('/qualification')){if(fail)return Promise.reject(new HttpResponseError(403,'permission','Untrusted'));return qualification(primary,historical);}
    if(path.endsWith('/offer'))return quote(primary,211,'CNY',new Date(openedAt+60_000).toISOString());
    return readiness(primary,'profile');
  });
  const cleanup=mount(render());
  await flush();
  vi.spyOn(Date,'now').mockReturnValue(openedAt+120_000);
  fail=true;
  click(render());
  await flush();
  expect(posts(request)).toHaveLength(0);
  expect(renderToStaticMarkup(render())).toContain('（403）');
  cleanup();
});

it('keeps waiting on an unfinished test without using unknown as the completion signal',async()=>{
  vi.useFakeTimers();
  const unfinished=connection(primary,oldTestId,{code:null,completed_at:null});
  const request=route((path)=>path.endsWith('/qualification')?qualification(primary,unfinished):Promise.reject(new Error(`unexpected ${path}`)));
  const cleanup=mount(render());
  await flush();
  await vi.advanceTimersByTimeAsync(1_000);
  const node=render();
  expect(renderToStaticMarkup(node)).toContain('测试已受理，正在自动读取本次结果。');
  expect(button(node).props.disabled).toBe(true);
  expect(request.mock.calls.some(call=>String(call[0]).endsWith('/offer'))).toBe(false);
  expect(posts(request)).toHaveLength(0);
  cleanup();
});

it.each([
  ['rejected confirmation',new DataError('conflict','模型或凭据修订已变化')],
  ['lost confirmation response',new DataError('network','请求结果未知')],
] as const)('does not post again after a %s',async (_label,failure)=>{
  vi.useFakeTimers();
  const historical=connection(primary,oldTestId);
  const request=route((path,method)=>{
    if(path.endsWith('/confirm')&&method==='POST')return Promise.reject(failure);
    if(path.endsWith('/qualification'))return qualification(primary,historical);
    if(path.endsWith('/offer'))return quote(primary);
    return Promise.reject(new Error(`unexpected ${path}`));
  });
  const cleanup=mount(render());
  await flush();
  click(render());
  await flush();
  await vi.advanceTimersByTimeAsync(3_000);
  expect(posts(request)).toHaveLength(1);
  expect(renderToStaticMarkup(render())).toContain('结果未知；不会自动重试。');
  cleanup();
});

it('holds a lost confirm for review and does not let the old unknown clear it',async()=>{
  vi.useFakeTimers();
  const historical=connection(primary,oldTestId);
  const request=route((path,method)=>{
    if(path.endsWith('/confirm')&&method==='POST')return Promise.reject(new DataError('network','请求结果未知'));
    if(path.endsWith('/qualification'))return qualification(primary,historical);
    if(path.endsWith('/offer'))return quote(primary);
    return Promise.reject(new Error(`unexpected ${path}`));
  });
  const cleanup=mount(render());
  await flush();
  click(render());
  await flush();
  await vi.advanceTimersByTimeAsync(3_000);
  const node=render();
  const html=renderToStaticMarkup(node);
  const key=idempotencyKey(request);
  expect(html).toContain('本次确认结果待核实');
  expect(html).toContain('也不能再次发送');
  expect(html).not.toContain('可以再试一次');
  expect(html).not.toContain(key);
  expect(html).toContain('结果未知；不会自动重试。');
  expect(activate(node)).toBe('disabled');
  await flush();
  expect(posts(request)).toHaveLength(1);
  expect(posts(request).every(call=>(call[2] as {idempotency_key:string}).idempotency_key===key)).toBe(true);
  cleanup();
  h.slots=[];
  const reopened=mount(render());
  await flush();
  const again=render();
  const reopenedHtml=renderToStaticMarkup(again);
  expect(reopenedHtml).toContain('本次确认结果待核实');
  expect(reopenedHtml).toContain('也不能再次发送');
  expect(reopenedHtml).not.toContain('可以再试一次');
  expect(reopenedHtml).not.toContain(key);
  expect(activate(again)).toBe('disabled');
  expect(posts(request)).toHaveLength(1);
  reopened();
});

it('keeps an explicit rejection from resending and uses a new key only after another click',async()=>{
  vi.useFakeTimers();
  const historical=connection(primary,oldTestId);
  const request=route((path,method)=>{
    if(path.endsWith('/confirm')&&method==='POST')return Promise.reject(new DataError('conflict','模型或凭据修订已变化'));
    if(path.endsWith('/qualification'))return qualification(primary,historical);
    if(path.endsWith('/offer'))return quote(primary);
    return Promise.reject(new Error(`unexpected ${path}`));
  });
  const cleanup=mount(render());
  await flush();
  click(render());
  await flush();
  await vi.advanceTimersByTimeAsync(3_000);
  const node=render();
  const html=renderToStaticMarkup(node);
  const key=idempotencyKey(request);
  expect(posts(request)).toHaveLength(1);
  expect(html).not.toContain(key);
  expect(html).toContain('模型或凭据修订已变化');
  expect(html).not.toContain('本次确认结果待核实');
  expect(activate(node)).toBe('clicked');
  await flush();
  expect(posts(request)).toHaveLength(2);
  expect(idempotencyKey(request,1)).not.toBe(key);
  cleanup();
});

it('keeps a late confirm with its model across close, switch, and return',async()=>{
  const historical=connection(primary,oldTestId);
  const accepted=connection(primary,newTestId,{status:'accepted',code:null,attempt_count:0,completed_at:null,created_at:'2026-10-13T03:20:00Z'});
  const pending=deferred<ConnectionTest>();
  const request=route((path,method)=>{
    if(path.includes(primary.id)&&path.endsWith('/confirm')&&method==='POST')return pending.promise;
    if(path.includes(primary.id)&&path.endsWith('/qualification'))return qualification(primary,historical);
    if(path.includes(primary.id)&&path.endsWith('/offer'))return quote(primary);
    if(path.includes(other.id)&&path.endsWith('/qualification'))return qualification(other,connection(other,oldTestId));
    if(path.includes(other.id)&&path.endsWith('/offer'))return quote(other);
    return Promise.reject(new Error(`unexpected ${path}`));
  });
  const first=mount(render(primary));
  await flush();
  click(render(primary));
  await flush();
  const key=idempotencyKey(request);
  first();
  h.slots=[];
  const reopened=mount(render(primary));
  await flush();
  expect(renderToStaticMarkup(render(primary))).toContain('本次确认结果待核实');
  expect(renderToStaticMarkup(render(primary))).not.toContain(key);
  expect(activate(render(primary))).toBe('disabled');
  reopened();
  const switched=mount(render(other));
  await flush();
  pending.resolve(accepted);
  await flush();
  const away=renderToStaticMarkup(render(other));
  expect(away).toContain('结果未知');
  expect(away).not.toContain(key);
  expect(away).not.toContain('测试已受理');
  switched();
  const back=mount(render(primary));
  await flush();
  const returned=renderToStaticMarkup(render(primary));
  expect(returned).toContain('测试已受理，正在自动读取本次结果。');
  expect(returned).not.toContain(key);
  expect(posts(request)).toHaveLength(1);
  expect(activate(render(primary))).toBe('disabled');
  back();
});

it.each(['passed','failed','unknown'] as const)('replaces the accepted receipt with its %s terminal result',async status=>{
  vi.useFakeTimers();
  const historical=connection(primary,oldTestId);
  const accepted=connection(primary,newTestId,{status:'accepted',code:null,attempt_count:0,completed_at:null});
  const completed=connection(primary,newTestId,{status,...(status==='passed'?{code:null,evidence_kind:'synthetic_transport',provider_completion_id:newTestId}:status==='failed'?{code:'connection_test_failed',evidence_kind:'synthetic_transport'}:{})});
  let submitted=false;
  const request=route((path,method)=>{
    if(path.endsWith('/confirm')&&method==='POST'){submitted=true;return accepted;}
    if(path.endsWith('/qualification'))return qualification(primary,submitted?completed:historical);
    if(path.endsWith('/offer'))return quote(primary);
    throw new Error('unexpected synthetic request');
  });
  const cleanup=mount(render());await flush();click(render());await flush();
  expect(renderToStaticMarkup(render())).toContain('测试已受理');
  await vi.advanceTimersByTimeAsync(800);
  const html=renderToStaticMarkup(render());
  expect(html).toContain(status==='passed'?'连接测试已通过；业务调用条件尚未就绪，请查看具体原因':status==='failed'?'测试失败':'结果未知；不会自动重试。');
  expect(html).not.toContain('测试已受理');
  expect(html).not.toContain('正在只读核对本次测试');
  expect(html).not.toContain(idempotencyKey(request));
  const reads=request.mock.calls.length;
  await vi.advanceTimersByTimeAsync(5_000);
  expect(request.mock.calls).toHaveLength(reads);
  expect(posts(request)).toHaveLength(1);
  cleanup();
});

it.each([
  ['HTTP 503',503,'{}'],['HTTP 500',500,'{}'],['HTTP 408',408,'{}'],
  ['invalid JSON',200,'{'],['invalid receipt',200,'{}'],
] as const)('retains the uncertain attempt after %s through the real HTTP client',async(_label,status,response)=>{
  const transport=vi.fn<typeof fetch>(async(input,init)=>{
    if(init?.method==='POST')return new Response(response,{status});
    const path=String(input);
    if(path.endsWith('/qualification'))return Response.json(qualification(primary,connection(primary,oldTestId)));
    if(path.endsWith('/offer'))return Response.json(quote(primary));
    throw new Error('unexpected synthetic request');
  });
  const client=new HttpRepository('/synthetic',transport,accessToken);
  vi.spyOn(platform.http,'request').mockImplementation(client.request.bind(client));
  const first=mount(render());await flush();click(render());await flush();
  const uncertain=renderToStaticMarkup(render());
  expect(uncertain).toContain('本次确认结果待核实');
  expect(uncertain).toContain('也不能再次发送');
  expect(uncertain).not.toContain('可以再试一次');
  expect(activate(render())).toBe('disabled');
  await flush();
  expect(activate(render())).toBe('disabled');
  first();h.slots=[];
  const second=mount(render());await flush();
  const reopened=renderToStaticMarkup(render());
  expect(reopened).toContain('本次确认结果待核实');
  expect(reopened).toContain('也不能再次发送');
  expect(reopened).not.toContain('可以再试一次');
  expect(activate(render())).toBe('disabled');
  expect(transport.mock.calls.filter(call=>call[1]?.method==='POST')).toHaveLength(1);
  second();
});

it('does not carry the previous login attempt into a denied new session',async()=>{
  const pending=deferred<ConnectionTest>();
  let denied=false;
  const request=route((path,method)=>{
    if(denied)throw new DataError('permission','synthetic permission denial');
    if(method==='POST')return pending.promise;
    return path.endsWith('/qualification')?qualification(primary,connection(primary,oldTestId)):quote(primary);
  });
  const first=mount(render());await flush();click(render());await flush();
  first();h.slots=[];
  accessToken.clear();accessToken.accept('synthetic-different-session',600);session=accessToken.snapshot();denied=true;
  const second=mount(render());await flush();
  pending.resolve(connection(primary,newTestId,{status:'accepted',code:null,attempt_count:0,completed_at:null}));await flush();
  const html=renderToStaticMarkup(render());
  expect(html).not.toContain('本次确认结果待核实');
  expect(html).not.toContain('测试已受理');
  expect(html).not.toContain(idempotencyKey(request));
  expect(activate(render())).toBe('clicked');
  expect(posts(request)).toHaveLength(1);
  second();
});

it('ignores an older accepted read after a concurrent read established the terminal result',async()=>{
  vi.useFakeTimers();
  const accepted=connection(primary,newTestId,{status:'accepted',code:null,attempt_count:0,completed_at:null});
  const completed=connection(primary,newTestId,{status:'passed',code:null,evidence_kind:'synthetic_transport',provider_completion_id:newTestId});
  let reads=0;
  const request=route((path,method)=>{
    if(method==='POST')return accepted;
    if(path.endsWith('/offer'))return quote(primary);
    if(path.endsWith('/qualification')){
      reads++;
      if(reads===1)return qualification(primary,connection(primary,oldTestId));
      if(reads===2)return qualification(primary,accepted);
      return {...qualification(primary,completed),runtime_eligible:true};
    }
    throw new Error('unexpected synthetic request');
  });
  const cleanup=mount(render());await flush();click(render());await flush();
  await vi.advanceTimersByTimeAsync(700);
  await flush();
  expect(renderToStaticMarkup(render())).toContain('测试已受理');
  await vi.advanceTimersByTimeAsync(1500);
  await flush();
  expect(renderToStaticMarkup(render())).toContain('模拟测试通过，此配置仅用于模拟业务验证。');
  await vi.advanceTimersByTimeAsync(2500);await flush();
  const html=renderToStaticMarkup(render());
  expect(html).toContain('模拟测试通过，此配置仅用于模拟业务验证。');
  expect(html).not.toContain('正在只读核对本次测试');
  expect(button(render()).props.disabled).toBe(false);
  const requests=request.mock.calls.length;
  await vi.advanceTimersByTimeAsync(5_000);
  expect(request.mock.calls).toHaveLength(requests);
  expect(posts(request)).toHaveLength(1);
  cleanup();
});


it('shows the finite provider rejection without inventing success or retrying',async()=>{
  const request=route(path=>path.endsWith('/qualification')?qualification(primary,connection(primary,newTestId),'provider_rejected'):path.endsWith('/offer')?quote(primary):Promise.reject(new Error('unexpected synthetic request')));
  const cleanup=mount(render());await flush();
  const html=renderToStaticMarkup(render());
  expect(html).toContain('供应商拒绝了本次请求');
  expect(html).toContain('不会自动重试');
  expect(html).not.toContain('测试通过');
  expect(posts(request)).toHaveLength(0);
  cleanup();
});

it.each([
  ['qualification',401],['qualification',403],['offer',401],['offer',403],['readiness',401],['readiness',403],
] as const)('preserves %s HTTP %s instead of claiming missing configuration',async(endpoint,status)=>{
  const request=route(path=>{
    if(path.endsWith('/'+endpoint))throw new HttpResponseError(status,'permission','Untrusted diagnostic must not be shown');
    if(path.endsWith('/qualification'))return qualification(primary,connection(primary,oldTestId));
    if(path.endsWith('/offer'))throw new DataError('validation','Synthetic offer unavailable');
    throw new Error('unexpected synthetic request');
  });
  const cleanup=mount(render());await flush();
  const node=render(),html=renderToStaticMarkup(node);
  expect(html).toContain('（'+status+'）');
  expect(html).toContain('不会自动重发测试');
  expect(html).not.toContain('请先保存 API 密钥');
  expect(html).not.toContain('Untrusted diagnostic');
  expect(activate(node)).toBe('clicked');
  expect(posts(request)).toHaveLength(0);
  if(endpoint==='offer')expect(request.mock.calls.some(call=>String(call[0]).endsWith('/readiness'))).toBe(false);
  cleanup();
});

it('keeps an uncertain confirmation locked when a later read is forbidden',async()=>{
  let denied=false;
  const request=route((path,method)=>{
    if(method==='POST')throw new DataError('network','Synthetic lost confirmation');
    if(denied)throw new HttpResponseError(403,'permission','Untrusted diagnostic');
    return path.endsWith('/qualification')?qualification(primary,connection(primary,oldTestId)):quote(primary);
  });
  const cleanup=mount(render());await flush();click(render());await flush();
  denied=true;cleanup();h.slots=[];
  mount(render());await flush();
  const node=render(),html=renderToStaticMarkup(node);
  expect(html).toContain('（403）');
  expect(activate(node)).toBe('clicked');await flush();
  expect(posts(request)).toHaveLength(1);
  cleanup();
});

it('stops forbidden polling without resending an accepted test',async()=>{
  vi.useFakeTimers();let submitted=false;
  const request=route((path,method)=>{
    if(method==='POST'){submitted=true;return connection(primary,newTestId,{status:'accepted',code:null,attempt_count:0,completed_at:null});}
    if(submitted)throw new HttpResponseError(403,'permission','Untrusted diagnostic');
    return path.endsWith('/qualification')?qualification(primary,connection(primary,oldTestId)):quote(primary);
  });
  const cleanup=mount(render());await flush();click(render());await flush();
  await vi.advanceTimersByTimeAsync(3000);
  const reads=request.mock.calls.length;
  const node=render();expect(renderToStaticMarkup(node)).toContain('（403）');
  expect(activate(node)).toBe('disabled');
  await vi.advanceTimersByTimeAsync(10000);expect(request.mock.calls).toHaveLength(reads);
  expect(posts(request)).toHaveLength(1);
  cleanup();
});

it.each([
  ['business_disabled', '业务调用尚未开放'],
  ['runtime_unconfigured', '运行配置尚未就绪'],
  ['configuration_changed', '当前配置与连接测试证据不一致'],
  ['permission_denied', '当前账号无权'],
  ['egress_denied', '当前数据外发规则'],
  ['budget_exhausted', '预算或次数已用尽'],
] as const)('shows passed connection independently from runtime blocker %s without sending', async (runtime_blocker, message) => {
  const passed = connection(primary, newTestId, {status:'passed', code:null, evidence_kind:'real_provider', provider_completion_id:newTestId});
  const request = route(path => path.endsWith('/qualification') ? {...qualification(primary, passed), runtime_blocker} : quote(primary));
  const cleanup = mount(render()); await flush();
  const html = renderToStaticMarkup(render());
  expect(html).toContain('连接测试已通过');
  expect(html).toContain(message);
  expect(html).not.toContain('此配置可用于业务分析');
  if (runtime_blocker !== 'budget_exhausted') expect(html).not.toContain('额度尚未满足');
  expect(posts(request)).toHaveLength(0);
  cleanup();
});
it('uses the unknown-reason fallback for a legacy passed but ineligible connection', async () => {
  const passed = connection(primary, newTestId, {status:'passed', code:null, evidence_kind:'real_provider', provider_completion_id:newTestId});
  const request = route(path => path.endsWith('/qualification') ? qualification(primary, passed) : quote(primary));
  const cleanup = mount(render()); await flush();
  const html = renderToStaticMarkup(render());
  expect(html).toContain('连接测试已通过；业务调用条件尚未就绪，请查看具体原因');
  expect(html).not.toContain('额度尚未满足');
  expect(html).not.toContain('重新测试');
  expect(posts(request)).toHaveLength(0);
  cleanup();
});
it('fails closed when a server marks eligibility true with a non-null blocker', async () => {
  const passed = connection(primary, newTestId, {status:'passed', code:null, evidence_kind:'real_provider', provider_completion_id:newTestId});
  const request = route(() => ({...qualification(primary, passed), runtime_eligible:true, runtime_blocker:'business_disabled'}));
  const cleanup = mount(render()); await flush();
  const node = render();
  expect(renderToStaticMarkup(node)).toContain('无法读取当前凭据和测试状态');
  expect(renderToStaticMarkup(node)).not.toContain('测试通过');
  expect(activate(node)).toBe('clicked');
  expect(posts(request)).toHaveLength(0);
  cleanup();
});

it.each([
  ['real_provider', '测试通过，此配置可用于业务分析。'],
  ['synthetic_transport', '模拟测试通过，此配置仅用于模拟业务验证。'],
] as const)('preserves eligible %s evidence with the explicit null blocker', async (evidence_kind, message) => {
  const passed = connection(primary, newTestId, {status:'passed', code:null, evidence_kind, provider_completion_id:newTestId});
  const request = route(path => path.endsWith('/qualification') ? {...qualification(primary, passed), runtime_eligible:true, runtime_blocker:null} : quote(primary));
  const cleanup = mount(render()); await flush();
  const html = renderToStaticMarkup(render());
  expect(html).toContain(message);
  if (evidence_kind === 'synthetic_transport') expect(html).toContain("模拟证据，未连接真实供应商。");
  expect(posts(request)).toHaveLength(0);
  cleanup();
});

it('localizes stored-key and failure guidance without sending a connection request',async()=>{
  const failed=connection(primary,newTestId,{status:'failed',code:'connection_test_failed',evidence_kind:'synthetic_transport'});
  const request=route(path=>path.endsWith('/qualification')?qualification(primary,failed,'invalid_key'):quote(primary));
  const cleanup=mount(render());await flush();
  const html=renderToStaticMarkup(render());
  expect(html).toContain('API 密钥已加密持久保存，重启后可恢复；没有默认过期时间，留空保留。');
  expect(html).toContain('测试失败，请核对配置和 API 密钥。');
  expect(html).toContain('供应商拒绝了 API 密钥，请在此更换。');
  expect(html).toContain('撤销并删除 API 密钥');
  expect(html).toContain('不会撤销供应商账户中的原始密钥');
  expect(posts(request)).toHaveLength(0);cleanup();
});

it('retains the explicit removal request value behind the Chinese confirmation',async()=>{
  const request=route((path,method)=>method==='POST'?{...credential(primary),registry_revision:11,status:'revoked'}:path.endsWith('/qualification')?qualification(primary,null):quote(primary));
  const cleanup=mount(render());await flush();
  const node=render();
  expect(renderToStaticMarkup(node)).toContain('确认撤销当前密钥');
  const checkbox=elements(node).find(item=>item.type==='input'&&item.props.type==='checkbox');
  (checkbox!.props.onChange as (event:{target:{checked:boolean}})=>void)({target:{checked:true}});
  expect(activate(render(),'确认撤销并删除')).toBe('clicked');await flush();
  expect(posts(request)).toHaveLength(1);
  expect(posts(request)[0][0]).toBe('/model-registry/'+primary.id+'/credential/revoke');
  expect(posts(request)[0][2]).toEqual({expected_revision:10,generation:credentialGeneration,reason:'Explicit credential removal',idempotency_key:expect.any(String)});
  expect(renderToStaticMarkup(render())).toContain('API 密钥已撤销并删除存储材料。');
  cleanup();
});

it('notifies registry readback after current qualification and accepted confirm without retry',async()=>{
  vi.useFakeTimers();const onChanged=vi.fn(),accepted=connection(primary,newTestId,{status:'accepted',code:null,attempt_count:0,completed_at:null});
  const request=route((path,method)=>method==='POST'?accepted:path.endsWith('/qualification')?qualification(primary,null):quote(primary));
  const view=()=>{h.cursor=0;h.effects=[];return ModelFormConnection({row:primary,generation:session,dirty:false,onChanged});};
  const cleanup=mount(view());await flush();expect(onChanged).toHaveBeenCalledOnce();
  click(view());await flush();expect(onChanged.mock.calls).toEqual([[undefined],['pending'],['pending']]);
  await vi.advanceTimersByTimeAsync(1000);expect(onChanged.mock.calls).toEqual([[undefined],['pending'],['pending']]);expect(posts(request)).toHaveLength(1);cleanup();
});
it('does not notify registry from a qualification read belonging to a replaced session',async()=>{
  const onChanged=vi.fn(),late=deferred<unknown>(),request=route(()=>late.promise);
  h.cursor=0;h.effects=[];const cleanup=mount(ModelFormConnection({row:primary,generation:session,dirty:false,onChanged}));
  accessToken.accept('replacement-status-reader',600);late.resolve(qualification(primary,null));await flush();
  expect(onChanged).not.toHaveBeenCalled();expect(posts(request)).toHaveLength(0);cleanup();
});
it('does not notify registry when a confirm settles after its session was replaced',async()=>{
  const onChanged=vi.fn(),late=deferred<unknown>(),request=route((path,method)=>method==='POST'?late.promise:path.endsWith('/qualification')?qualification(primary,null):quote(primary));
  const view=()=>{h.cursor=0;h.effects=[];return ModelFormConnection({row:primary,generation:session,dirty:false,onChanged});};
  const cleanup=mount(view());await flush();expect(onChanged).toHaveBeenCalledOnce();click(view());
  accessToken.accept('replacement-confirm-owner',600);late.resolve(connection(primary,newTestId,{status:'accepted',code:null,attempt_count:0,completed_at:null}));await flush();
  expect(onChanged.mock.calls).toEqual([[undefined],['pending']]);expect(posts(request)).toHaveLength(1);cleanup();
});

it.each(['lost','malformed'] as const)('keeps a %s new confirmation unknown even when reopening reads an old pass',async failure=>{
  const onChanged=vi.fn(),pending=deferred<unknown>();
  const historical=connection(primary,oldTestId,{status:'passed',code:null,evidence_kind:'real_provider',provider_completion_id:oldTestId});
  const request=route((path,method)=>method==='POST'?pending.promise:path.endsWith('/qualification')?qualification(primary,historical):quote(primary));
  const view=()=>{h.cursor=0;h.effects=[];return ModelFormConnection({row:primary,generation:session,dirty:false,onChanged});};
  const cleanup=mount(view());await flush();onChanged.mockClear();
  click(view());expect.soft(onChanged).toHaveBeenLastCalledWith('pending');
  pending.resolve(failure==='lost'?Promise.reject(new DataError('network','虚构确认响应丢失')):{id:newTestId,status:'passed'});
  await flush();expect.soft(onChanged).toHaveBeenLastCalledWith('unknown');
  expect.soft(onChanged.mock.calls.every(call=>call[0]==='pending'||call[0]==='unknown')).toBe(true);
  expect(activate(view())).toBe('disabled');expect(posts(request)).toHaveLength(1);cleanup();
  h.slots=[];onChanged.mockClear();const reopened=mount(view());await flush();
  expect.soft(onChanged).toHaveBeenCalledExactlyOnceWith('unknown');
  expect(renderToStaticMarkup(view())).toContain('本次确认结果待核实');
  expect(activate(view())).toBe('disabled');expect(posts(request)).toHaveLength(1);reopened();
});
it('clears the pending registry override only after the exact new terminal qualification',async()=>{
  vi.useFakeTimers();const onChanged=vi.fn(),pending=deferred<unknown>();
  const accepted=connection(primary,newTestId,{status:'accepted',code:null,attempt_count:0,completed_at:null});
  let latest=connection(primary,oldTestId,{status:'passed',code:null,evidence_kind:'real_provider',provider_completion_id:oldTestId});
  const request=route((path,method)=>method==='POST'?pending.promise:path.endsWith('/qualification')?qualification(primary,latest):quote(primary));
  const view=()=>{h.cursor=0;h.effects=[];return ModelFormConnection({row:primary,generation:session,dirty:false,onChanged});};
  const cleanup=mount(view());await flush();onChanged.mockClear();click(view());
  expect.soft(onChanged).toHaveBeenLastCalledWith('pending');pending.resolve(accepted);await flush();
  await vi.advanceTimersByTimeAsync(700);expect.soft(onChanged.mock.calls.every(call=>call[0]==='pending')).toBe(true);
  const previousReads=onChanged.mock.calls.length;
  latest=connection(primary,newTestId,{status:'passed',code:null,evidence_kind:'real_provider',provider_completion_id:newTestId});
  await vi.advanceTimersByTimeAsync(900);expect(onChanged).toHaveBeenCalledTimes(previousReads+1);expect(onChanged.mock.calls.at(-1)?.[0]).toBeUndefined();
  expect(renderToStaticMarkup(view())).toContain('连接测试已通过');expect(posts(request)).toHaveLength(1);cleanup();
});
it.each([false,true])('reports an initial qualification failure only to its current session (replaced=%s)',async replaced=>{
  const onChanged=vi.fn(),late=deferred<unknown>(),request=route(()=>late.promise);
  h.cursor=0;h.effects=[];const cleanup=mount(ModelFormConnection({row:primary,generation:session,dirty:false,onChanged}));
  if(replaced)accessToken.accept('fictional-replaced-failed-reader',600);
  late.resolve(Promise.reject(new HttpResponseError(403,'permission','虚构只读拒绝')));await flush();
  if(replaced)expect(onChanged).not.toHaveBeenCalled();else expect(onChanged).toHaveBeenCalledExactlyOnceWith('unavailable');
  expect(posts(request)).toHaveLength(0);cleanup();
});
it.each(['lost','accepted'] as const)('preserves the %s attempt when a remounted registry reads only existing qualifications',async outcome=>{
  const pending=deferred<unknown>(),historical=connection(primary,oldTestId,{status:'passed',code:null,evidence_kind:'real_provider',provider_completion_id:oldTestId});
  const request=route((path,method)=>method==='POST'?pending.promise:path.endsWith('/qualification')?qualification(primary,historical):quote(primary));
  const cleanup=mount(render());await flush();click(render());cleanup();h.slots=[];
  let latest=historical;
  const read=vi.fn(async()=>qualification(primary,latest));
  const list=async()=>(await readModelConnectionStatuses([primary],{request:read},()=>true,unresolvedModelConnection))[primary.id+':10'];
  expect((await list()).status).toBe('pending');
  pending.resolve(outcome==='lost'?Promise.reject(new DataError('network','虚构关闭后响应丢失')):connection(primary,newTestId,{status:'accepted',code:null,attempt_count:0,completed_at:null}));
  await flush();expect((await list()).status).toBe(outcome==='lost'?'unknown':'pending');
  latest=connection(primary,newTestId,{status:'passed',code:null,evidence_kind:'real_provider',provider_completion_id:newTestId});
  expect((await list()).status).toBe(outcome==='lost'?'unknown':'passed');
  expect(read.mock.calls).toEqual(Array(3).fill(['/model-registry/'+primary.id+'/connection-tests/qualification','GET']));
  expect(posts(request)).toHaveLength(1);
  accessToken.accept('fictional-remounted-session-replacement',600);
  expect((await list()).status).toBe('passed');expect(posts(request)).toHaveLength(1);
});

it.each([
  [null,'not_tested'],['accepted','pending'],['failed','failed'],['blocked','blocked'],['unknown','unknown'],
  ['real_provider','passed'],['synthetic_transport','synthetic_passed'],
] as const)('projects %s connection evidence independently of Business permission',async(kind,status)=>{
  const passed=kind==='real_provider'||kind==='synthetic_transport';
  const test=kind===null?null:connection(primary,newTestId,passed?{status:'passed',code:null,evidence_kind:kind,provider_completion_id:newTestId}:kind==='accepted'?{status:kind,code:null,attempt_count:0,completed_at:null}:{status:kind});
  const q={...qualification(primary,test),...(passed?{runtime_blocker:'business_disabled' as const}:{})},state=connectionStatus(q);
  expect(state.status).toBe(status);expect(state.checkedAt).toBe(test?.completed_at??undefined);
  if(passed)expect(state.message).toContain('业务调用尚未开放');
  const request=vi.fn(async()=>q);expect((await readModelConnectionStatuses([primary],{request}))[primary.id+':10']).toEqual(state);
  expect(request).toHaveBeenCalledExactlyOnceWith('/model-registry/'+primary.id+'/connection-tests/qualification','GET');
});
it.each(['403','revision','generation'] as const)('keeps %s read failures unavailable instead of untested or passed',async(failure)=>{
  const test=connection(primary,newTestId,{status:'passed',code:null,evidence_kind:'real_provider',provider_completion_id:newTestId});
  const q=qualification(primary,test);if(failure==='revision')q.registry_revision++;if(failure==='generation')q.test={...test,credential_generation:owner};
  const request=vi.fn(async()=>{if(failure==='403')throw new HttpResponseError(403,'permission','fictional denial');return q;});
  expect((await readModelConnectionStatuses([primary],{request}))[primary.id+':10'].status).toBe('unavailable');expect(request).toHaveBeenCalledOnce();
});
it('does not read disabled, production or historical model targets',async()=>{
  const rows=[{...primary,disabled:true},{...other,configuration:{...other.configuration,environment:'PROD' as never}},{...primary,revision:11}];
  const request=vi.fn(),states=await readModelConnectionStatuses(rows,{request});expect(request).not.toHaveBeenCalled();
  expect(states[primary.id+':10'].status).toBe('disabled');expect(states[other.id+':10'].status).toBe('unsupported');expect(states[primary.id+':11'].status).toBe('unsupported');
});
it('bounds qualification reads at four and discards late sessions without dispatching queued reads',async()=>{
  const rows=Array.from({length:9},(_,i)=>model('a8800000-0000-4000-8000-'+String(i+1).padStart(12,'0'))),waiting=rows.map(()=>deferred<unknown>());
  let inFlight=0,peak=0;const request=vi.fn((path:string,method?:string)=>{expect(method).toBe('GET');const index=rows.findIndex(row=>path.includes(row.id));peak=Math.max(peak,++inFlight);return waiting[index].promise.finally(()=>{inFlight--;});});
  const read=readModelConnectionStatuses(rows,{request});await flush();expect(request).toHaveBeenCalledTimes(4);
  for(let i=0;i<rows.length;i++){waiting[i].resolve(qualification(rows[i],null));await flush();}
  expect(Object.keys(await read)).toHaveLength(9);expect(peak).toBe(4);expect(request).toHaveBeenCalledTimes(9);
  let current=true;const late=deferred<unknown>(),stale=vi.fn(()=>late.promise),old=readModelConnectionStatuses(rows,{request:stale},()=>current);
  await flush();expect(stale).toHaveBeenCalledTimes(4);current=false;late.resolve(qualification(rows[0],null));expect(await old).toEqual({});expect(stale).toHaveBeenCalledTimes(4);
});
it('shows current list/detail facts and time without fabricating capabilities or changing preview semantics',()=>{
  const record=(row:typeof primary):RecordModel=>({id:row.id,module:'models',name:'虚构模型',status:'Draft',description:'',revision:row.revision,updatedAt:createdAt,source:'api',fields:{type:row.configuration.type,environment:row.configuration.environment,location:row.configuration.location,model_id:row.configuration.model_id,endpoint:row.configuration.endpoint,health:'unverified',verified_capabilities:'[]'},links:[]});
  const rows=[record(primary),record(other)],passed=connection(primary,newTestId,{status:'passed',code:null,evidence_kind:'real_provider',provider_completion_id:newTestId});
  const states={[primary.id+':10']:connectionStatus({...qualification(primary,passed),runtime_blocker:'business_disabled' as const}),[other.id+':10']:connectionStatus(qualification(other,connection(other,newTestId,{status:'passed',code:null,evidence_kind:'synthetic_transport'})))};
  const props={records:rows,selected:rows[0],loading:false,error:'',onReload:vi.fn(),onSelect:vi.fn(),onTest:vi.fn(),onEdit:vi.fn(),onImpact:vi.fn(),onSynchronize:vi.fn(),busy:false,connectionStates:states};
  const view=(metadataOnly:boolean)=>{h.slots=[];h.cursor=0;h.effects=[];return ModelRegistryView({...props,metadataOnly});};
  const tree=view(true),html=renderToStaticMarkup(tree),metric=elements(tree).find(e=>e.type===Card&&elements(e.props.children as ReactNode).some(p=>p.type==='p'&&p.props.children==='连接测试通过'))!;
  expect(html.match(/>连接测试通过<\/span>/g)).toHaveLength(2);expect(html).toContain('模拟测试通过');expect(html).toContain(formatDateTime(completedAt));
  expect(elements(metric).find(e=>e.type==='strong')?.props.children).toBe(1);expect(html).toContain('业务调用尚未开放');expect(html).not.toContain('没有已验证能力');expect(html).not.toContain('✓');
  const preview=renderToStaticMarkup(view(false));expect(preview).toContain('未测试');expect(preview).not.toContain('连接测试通过');expect(preview).not.toContain('模拟测试通过');
});


it('stops polling at expiry and recovers by reading without replaying the attempt',async()=>{
  const accepted=connection(primary,newTestId,{status:'accepted',completed_at:null,attempt_count:0,code:null});
  const request=route(path=>path.endsWith('/qualification')?qualification(primary,accepted):quote(primary));
  const cleanup=mount(render());await flush();expect(vi.getTimerCount()).toBe(1);
  const reads=request.mock.calls.length;expect(accessToken.rotate('synthetic-rotated',600,accessToken.credentialSnapshot())).toBe(true);
  render();await flush();expect(request).toHaveBeenCalledTimes(reads);expect(vi.getTimerCount()).toBe(1);
  vi.setSystemTime(601_000);expect(accessToken.checkAvailability()).toBe(false);expect(vi.getTimerCount()).toBe(0);
  await vi.advanceTimersByTimeAsync(3000);expect(request).toHaveBeenCalledTimes(reads);expect(button(render()).props.disabled).toBe(true);
  expect(accessToken.rotate('synthetic-recovered',600,accessToken.credentialSnapshot())).toBe(true);
  render();h.effects[2]();await flush();expect(request.mock.calls.length).toBeGreaterThan(reads);expect(posts(request)).toHaveLength(0);cleanup();
});
it('rejects a prior offer on the recovery first frame and blocks dirty save while unavailable',async()=>{
  const request=route(path=>path.endsWith('/qualification')?qualification(primary,null):quote(primary,211,'CNY',new Date(900_000).toISOString()));
  mount(render());await flush();const old=render();expect(button(old).props.disabled).toBe(false);
  recover();click(old);expect(posts(request)).toHaveLength(0);expect(button(render()).props.disabled).toBe(false);
  const save=vi.fn();const dirty=viewWith({dirty:true,onSaveForTest:save});accessToken.invalidate();click(dirty);
  await flush();expect(save).not.toHaveBeenCalled();expect(posts(request)).toHaveLength(0);
});
it.each(['qualification','offer','readiness'] as const)('ignores late %s after expiry and same-Human recovery',async phase=>{
  const late=deferred<unknown>(),onChanged=vi.fn(),onCredentialState=vi.fn();
  const request=route(path=>path.endsWith('/'+phase)?late.promise:path.endsWith('/qualification')?qualification(primary,null):Promise.reject(new Error('no offer')));
  mount(viewWith({onChanged,onCredentialState}));await flush();const reads=request.mock.calls.length;onChanged.mockClear();onCredentialState.mockClear();recover();
  late.resolve(phase==='qualification'?qualification(primary,null):phase==='offer'?quote(primary):readiness(primary,'profile'));await flush();
  expect(onChanged).not.toHaveBeenCalled();expect(onCredentialState).not.toHaveBeenCalled();expect(request).toHaveBeenCalledTimes(reads);
  expect(button(render()).props.disabled).toBe(false);expect(renderToStaticMarkup(render())).not.toContain('模型的使用批准缺失或已过期，请保存一次模型配置后再测试');
});
it('rechecks ownership after synchronous qualification and pending callbacks',async()=>{
  const onChanged=vi.fn(),request=route(path=>path.endsWith('/qualification')?qualification(primary,null):quote(primary));
  const first=mount(viewWith({onChanged,onCredentialState:()=>recover()}));await flush();
  expect(request).toHaveBeenCalledTimes(1);expect(onChanged).not.toHaveBeenCalled();first();h.slots=[];
  const changed=vi.fn((status?:string)=>{if(status==='pending')accessToken.invalidate();});mount(viewWith({onChanged:changed}));await flush();
  click(viewWith({onChanged:changed}));await flush();expect(posts(request)).toHaveLength(0);
  expect(unresolvedModelConnection(qualification(primary,null))).toBeUndefined();
});
it('keeps a real HTTP 200 delayed body crossing expiry unknown and locked after recovery and reopening',async()=>{
  const body=deferred<unknown>(),bodyRead=vi.fn(()=>body.promise);
  const transport=vi.fn(async(input:RequestInfo|URL)=>String(input).endsWith('/confirm')?Object.assign(new Response('{}',{status:200}),{json:bodyRead}):new Response(JSON.stringify(String(input).endsWith('/qualification')?qualification(primary,null):quote(primary)),{status:200}));
  const http=new HttpRepository('/api',transport,accessToken),request=vi.spyOn(platform.http,'request').mockImplementation((...args)=>http.request(...args));
  const cleanup=mount(render());await flush();click(render());await flush();expect(bodyRead).toHaveBeenCalledOnce();const key=idempotencyKey(request);
  recover();body.resolve(connection(primary,newTestId));await flush();expect(unresolvedModelConnection(qualification(primary,null))).toBe('unknown');
  cleanup();h.slots=[];mount(render());await flush();expect(button(render()).props.disabled).toBe(true);click(render());await flush();
  expect(posts(request)).toHaveLength(1);expect(idempotencyKey(request)).toBe(key);expect(renderToStaticMarkup(render())).toContain('本次确认结果待核实');
});
it.each([401,403,200])('preserves explicit HTTP %s and exact receipts across healthy rotation',async status=>{
  const late=deferred<Response>(),accepted=connection(primary,newTestId,{status:'accepted',attempt_count:0,completed_at:null,code:null});
  const transport=vi.fn(async(input:RequestInfo|URL)=>String(input).endsWith('/confirm')?late.promise:new Response(JSON.stringify(String(input).endsWith('/qualification')?qualification(primary,null):quote(primary)),{status:200}));
  const http=new HttpRepository('/api',transport,accessToken),request=vi.spyOn(platform.http,'request').mockImplementation((...args)=>http.request(...args));
  mount(render());await flush();click(render());expect(accessToken.rotate('synthetic-rotated',600,accessToken.credentialSnapshot())).toBe(true);
  late.resolve(new Response(JSON.stringify(status===200?accepted:{}),{status}));await flush();
  expect(accessToken.read()).toBe('synthetic-rotated');expect(unresolvedModelConnection(qualification(primary,null))).toBe(status===200?'pending':undefined);
  expect(renderToStaticMarkup(render())).toContain(status===200?'测试已受理':'当前会话或凭据权限不足');expect(posts(request)).toHaveLength(1);
});
it.each(['current','late','callback'] as const)('keeps revoke callback ownership for %s completion',async phase=>{
  const late=deferred<unknown>(),onRevoked=vi.fn(async()=>{}),onCredentialState=vi.fn((saved:boolean)=>{if(!saved&&phase==='callback')recover();});
  const request=route((path,method)=>method==='POST'?late.promise:path.endsWith('/qualification')?qualification(primary,null):quote(primary));
  const view=()=>viewWith({onCredentialState,onRevoked});mount(view());await flush();
  const checkbox=elements(view()).find(item=>item.type==='input'&&item.props.type==='checkbox');(checkbox!.props.onChange as (event:{target:{checked:boolean}})=>void)({target:{checked:true}});
  click(view(),'确认撤销并删除');if(phase==='late')recover();late.resolve({...credential(primary),registry_revision:11,status:'revoked'});await flush();
  expect(onCredentialState.mock.calls).toEqual(phase==='late'?[[true]]:[[true],[false]]);expect(onRevoked).toHaveBeenCalledTimes(phase==='current'?1:0);
  expect(posts(request)).toHaveLength(1);expect(renderToStaticMarkup(view())).toContain(phase==='current'?'API 密钥已撤销并删除存储材料。':'正在核对凭据和测试状态。');
});
it('does not save dirty input when availability notification replaces the identity synchronously',async()=>{
  const save=vi.fn(),view=viewWith({dirty:true,onSaveForTest:save});mount(view);
  const unsubscribe=accessToken.subscribe(()=>{if(!accessToken.isAvailable())accessToken.accept('synthetic-replacement',600);});
  try{vi.setSystemTime(601_000);click(view);await flush();expect(save).not.toHaveBeenCalled();expect(accessToken.read()).toBe('synthetic-replacement');}finally{unsubscribe();}
});

it.each(['qualification','offer'] as const)('bounds an old %s HTTP 401 after healthy rotation without invalidating the current session',async phase=>{
  const late=deferred<Response>(),transport=vi.fn(async(input:RequestInfo|URL)=>String(input).endsWith('/'+phase)?late.promise:new Response(JSON.stringify(qualification(primary,null)),{status:200}));
  const http=new HttpRepository('/api',transport,accessToken),request=vi.spyOn(platform.http,'request').mockImplementation((...args)=>http.request(...args));
  mount(render());await flush();expect(accessToken.rotate('synthetic-rotated',600,accessToken.credentialSnapshot())).toBe(true);
  late.resolve(new Response('{}',{status:401}));await flush();
  const html=renderToStaticMarkup(render());expect(html).toContain('登录凭证已更新，请重新点击测试连接');expect(html).not.toContain('当前会话已失效');
  expect(accessToken.read()).toBe('synthetic-rotated');expect(request).toHaveBeenCalledTimes(phase==='qualification'?1:2);expect(posts(request)).toHaveLength(0);
});
it('stops accepted-confirm callbacks after synchronous expiry while retaining its exact receipt',async()=>{
  let pending=0;const onChanged=vi.fn((status?:string)=>{if(status==='pending'&&++pending===2)recover();});
  const accepted=connection(primary,newTestId,{status:'accepted',completed_at:null,attempt_count:0,code:null});
  const request=route((path,method)=>method==='POST'?accepted:path.endsWith('/qualification')?qualification(primary,null):quote(primary));
  mount(viewWith({onChanged}));await flush();click(viewWith({onChanged}));await flush();
  expect(unresolvedModelConnection(qualification(primary,null))).toBe('pending');expect(vi.getTimerCount()).toBe(0);expect(posts(request)).toHaveLength(1);
  expect(renderToStaticMarkup(render())).not.toContain('测试已受理');
});

function runAutoEffect(){h.effects[h.effects.length-1]();}
it('continues a click that had to save: the preflight offer is confirmed once, and not again on later renders',async()=>{
  const accepted=connection(primary,newTestId,{status:'accepted',code:null,attempt_count:0,completed_at:null});
  const request=route((path,method)=>method==='POST'?accepted:path.endsWith('/qualification')?qualification(primary,null):quote(primary));
  const done=vi.fn();
  mount(viewWith({autoTest:true,onAutoTestDone:done}));await flush();
  expect(posts(request)).toHaveLength(0);
  viewWith({autoTest:true,onAutoTestDone:done});runAutoEffect();await flush();
  expect(posts(request)).toHaveLength(1);expect(done).toHaveBeenCalledOnce();
  viewWith({autoTest:true,onAutoTestDone:done});runAutoEffect();await flush();
  expect(posts(request)).toHaveLength(1);expect(done).toHaveBeenCalledOnce();
});
it('does not continue while the input is still unsaved, and gives up when no offer could be read',async()=>{
  const request=route((path,method)=>method==='POST'?Promise.reject(new Error('no send')):path.endsWith('/qualification')?qualification(primary,null):quote(primary));
  const done=vi.fn();
  mount(viewWith({autoTest:true,dirty:true,onAutoTestDone:done}));await flush();
  viewWith({autoTest:true,dirty:true,onAutoTestDone:done});runAutoEffect();await flush();
  expect(posts(request)).toHaveLength(0);expect(done).not.toHaveBeenCalled();
});
it('shows no unknown-outcome box under a definite rejection',async()=>{
  const rejected=connection(primary,oldTestId,{status:'blocked',code:'connection_test_denied',failure_code:'provider_model_unsupported'} as Partial<ConnectionTest>);
  route(path=>path.endsWith('/qualification')?qualification(primary,rejected,'unknown'):path.endsWith('/offer')?quote(primary):Promise.reject(new Error(`unexpected ${path}`)));
  const cleanup=mount(render());await flush();
  const html=renderToStaticMarkup(render());
  expect(html).toContain('role="status"');expect(html).not.toContain('保留费用预留');
  cleanup();
});
it('reports the measured vector size of a passed test, and nothing for other results',async()=>{
  const passed=connection(primary,oldTestId,{status:'passed',evidence_kind:'real_provider',code:null,attempt_count:1,provider_completion_id:oldTestId,measured_dimensions:1024} as Partial<ConnectionTest>);
  const onMeasured=vi.fn();
  route(path=>path.endsWith('/qualification')?qualification(primary,passed,null):path.endsWith('/offer')?quote(primary):Promise.reject(new Error(`unexpected ${path}`)));
  const cleanup=mount(viewWith({onMeasured}));await flush();
  expect(onMeasured).toHaveBeenLastCalledWith(1024);
  cleanup();
});
