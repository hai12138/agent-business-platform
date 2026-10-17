import {Children,isValidElement,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {accessToken} from '../data/access';
import {DataError,HttpResponseError} from '../data/contracts';
import {HttpRepository} from '../data/http';
import type {ConnectionTest,CredentialState} from '../data/model-credentials';
import type {MetadataRecord,ModelConfiguration} from '../data/model-governance';
import {readinessKeys} from '../data/probe-readiness';
import {platform} from '../data/service';
import {Button} from '../ui/components';
import {ModelFormConnection,resetConnectionAttemptsForTests} from './ModelFormConnection';
import {initialModelConfiguration} from './model-provider-presets';

const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,effects:[] as (()=>void|(()=>void))[]}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),
  useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(value:unknown)=>{h.slots[i]=typeof value==='function'?value(h.slots[i]):value;}];},
  useRef:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},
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
function readiness(row:MetadataRecord<ModelConfiguration>,blocked?:'budget'|'profile'){
  const checks=readinessKeys.map(key=>({key,status:blocked===key||blocked==='budget'&&key==='budget'||blocked==='profile'&&key==='profile'?'blocked':'ready',code:blocked==='budget'&&key==='budget'?'connection_test_capacity_exceeded':blocked==='profile'&&key==='profile'?'probe_profile_missing_or_expired':'ready'}));
  return {schema_version:'model-probe-readiness/1',registry_id:row.id,registry_revision:row.revision,credential_status:'available',credential_expires_at:null,ready:checks.every(item=>item.status==='ready'),checks};
}
function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {promise,resolve};}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
function render(row=primary){h.cursor=0;h.effects=[];return ModelFormConnection({row,generation:session,dirty:false});}
function mount(view:ReactNode){void view;const cleanups=h.effects.map(effect=>effect());return ()=>{for(const cleanup of cleanups)cleanup?.();};}
function button(node:ReactNode,label='测试连接'){const found=elements(node).find(item=>item.type===Button&&item.props.children===label);if(!found)throw new Error(`missing ${label}`);return found;}
function click(node:ReactNode,label='测试连接'){(button(node,label).props.onClick as ()=>void)();}
function activate(node:ReactNode,label='测试连接'){const control=button(node,label);if(control.props.disabled)return 'disabled';(control.props.onClick as ()=>void)();return 'clicked';}
function idempotencyKey(spy:{mock:{calls:unknown[][]}},index=0){return (posts(spy)[index][2] as {idempotency_key:string}).idempotency_key;}
function posts(spy:{mock:{calls:unknown[][]}}){return spy.mock.calls.filter(call=>call[1]==='POST');}
async function flush(){for(let i=0;i<30;i++)await Promise.resolve();}
function route(responses:(path:string,method:string|undefined,body:unknown)=>unknown){
  return vi.spyOn(platform.http,'request').mockImplementation(async (path,method,body)=>responses(String(path),method,body));
}

beforeEach(()=>{resetConnectionAttemptsForTests();h.slots=[];h.cursor=0;h.effects=[];accessToken.clear();accessToken.accept('synthetic-connection-flow',600);session=accessToken.snapshot();});
afterEach(()=>{vi.useRealTimers();vi.restoreAllMocks();accessToken.clear();});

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
  expect(html).toContain('deepseek-reasoner');
  expect(html).not.toContain('测试失败');
  expect(posts(request)).toHaveLength(0);
  second();
});

it('does not confirm when the offer is expired or the budget is exhausted',async()=>{
  const historical=connection(primary,oldTestId);
  const openedAt=Date.now();
  const request=route((path)=>path.endsWith('/qualification')?qualification(primary,historical):path.endsWith('/offer')?quote(primary,211,'CNY',new Date(openedAt+60_000).toISOString()):readiness(primary,'profile'));
  const cleanup=mount(render());
  await flush();
  vi.spyOn(Date,'now').mockReturnValue(openedAt+120_000);
  const expired=render();
  expect(button(expired).props.disabled).toBe(true);
  expect(activate(expired)).toBe('disabled');
  expect(posts(request)).toHaveLength(0);
  expect(button(expired,'更新测试条件').props.disabled).toBe(false);
  expect(activate(expired,'更新测试条件')).toBe('clicked');
  await flush();
  expect(posts(request)).toHaveLength(0);
  expect(renderToStaticMarkup(render())).toContain('测试配置：测试配置缺失或已到期');
  cleanup();
  h.slots=[];
  vi.spyOn(Date,'now').mockRestore();
  const blocked=route((path)=>path.endsWith('/qualification')?qualification(primary,historical):path.endsWith('/offer')?Promise.reject(new Error('synthetic capacity')):readiness(primary,'budget'));
  const next=mount(render());
  await flush();
  const node=render();
  expect(renderToStaticMarkup(node)).toContain('费用与次数：已达到批准的费用或次数上限');
  expect(button(node).props.disabled).toBe(true);
  expect(activate(node)).toBe('disabled');
  expect(button(node,'更新测试条件').props.disabled).toBe(false);
  expect(activate(node,'更新测试条件')).toBe('clicked');
  await flush();
  expect(posts(blocked)).toHaveLength(0);
  next();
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
  expect(away).toContain('deepseek-reasoner');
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
  expect(renderToStaticMarkup(render())).toContain('本次确认结果待核实');
  expect(activate(render())).toBe('disabled');
  expect(activate(render(),'更新测试条件')).toBe('clicked');await flush();
  expect(activate(render())).toBe('disabled');
  first();h.slots=[];
  const second=mount(render());await flush();
  expect(renderToStaticMarkup(render())).toContain('本次确认结果待核实');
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
  expect(activate(render())).toBe('disabled');
  expect(posts(request)).toHaveLength(1);
  second();
});

it('ignores an older accepted read after a concurrent read established the terminal result',async()=>{
  vi.useFakeTimers();
  const accepted=connection(primary,newTestId,{status:'accepted',code:null,attempt_count:0,completed_at:null});
  const completed=connection(primary,newTestId,{status:'passed',code:null,evidence_kind:'synthetic_transport',provider_completion_id:newTestId});
  const oldRead=deferred<ReturnType<typeof qualification>>();
  let reads=0;
  const request=route((path,method)=>{
    if(method==='POST')return accepted;
    if(path.endsWith('/offer'))return quote(primary);
    if(path.endsWith('/qualification')){
      reads++;
      if(reads===1)return qualification(primary,connection(primary,oldTestId));
      if(reads===2)return oldRead.promise;
      return {...qualification(primary,completed),runtime_eligible:true};
    }
    throw new Error('unexpected synthetic request');
  });
  const cleanup=mount(render());await flush();click(render());await flush();
  await vi.advanceTimersByTimeAsync(700);
  expect(activate(render(),'更新测试条件')).toBe('clicked');await flush();
  expect(renderToStaticMarkup(render())).toContain('模拟测试通过，此配置仅用于模拟业务验证。');
  oldRead.resolve(qualification(primary,accepted));await flush();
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
  expect(activate(node)).toBe('disabled');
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
  denied=true;activate(render(),'更新测试条件');await flush();
  const node=render(),html=renderToStaticMarkup(node);
  expect(html).toContain('（403）');
  expect(html).toContain('本次确认结果待核实');
  expect(activate(node)).toBe('disabled');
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
  expect(activate(node)).toBe('disabled');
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
  if (evidence_kind === 'synthetic_transport') expect(html).toContain('不证明供应商连通');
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
