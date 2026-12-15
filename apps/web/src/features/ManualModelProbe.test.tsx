import { formatDateTime } from '../ui/datetime';
import {Children,isValidElement,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {accessToken} from '../data/access';
import type {CredentialState} from '../data/model-credentials';
import type {MetadataRecord,ModelConfiguration} from '../data/model-governance';
import {platform} from '../data/service';
import {Button} from '../ui/components';
import {ManualModelProbe,readProbeQuote,supportsManualProbe,type ProbeQuote,bailianOperation,openaiCompatibleConfigured,openaiOperation} from './ManualModelProbe';
import {initialModelConfiguration} from './model-provider-presets';
const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(v:unknown)=>{h.slots[i]=v;}];},useRef:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},useEffect:()=>{}}));
vi.mock('./ModelProbeReadiness',()=>({ModelProbeReadiness:()=>null}));
const id='a8800000-0000-4000-8000-000000000001',gen='a8800000-0000-4000-8000-000000000002';
const row={id,revision:2,selected_revision:2,disabled:false,configuration:initialModelConfiguration()} as MetadataRecord<ModelConfiguration>;
const state={registry_id:id,registry_revision:2,generation:gen,status:'available',test_admission:'unconfigured'} as CredentialState;
const quote=():ProbeQuote=>({offer_hash:'a'.repeat(64),offer:{registry_id:id,registry_revision:2,credential_generation:gen,policy_id:id,policy_revision:1,operator_policy_hash:'b'.repeat(64),protocol:'deepseek-chat/1',endpoint:row.configuration.endpoint,model_id:'deepseek-flash',currency:'USD',max_cost_minor_units:5,attempts:1,expires_at:new Date(Date.now()+60000).toISOString(),probe:'Synthetic connection check'}});
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
function view(allowed=true,currentState=state,currentRow=row){h.cursor=0;return ManualModelProbe({row:currentRow,state:currentState,generation:accessToken.snapshot(),allowed});}
function button(node:ReactNode,label:string){return elements(node).find(e=>e.type===Button&&e.props.children===label)!;}
async function flush(){for(let i=0;i<12;i++)await Promise.resolve();}
beforeEach(()=>{h.slots=[];h.cursor=0;accessToken.accept('synthetic-probe-test',600);});
afterEach(()=>{vi.restoreAllMocks();accessToken.clear();});
it('rejects unsupported protocols, addresses and non-Chat configurations while leaving model approval to the server',()=>{
  expect(supportsManualProbe(row.configuration)).toBe(true);
  for(const change of [{provider:'OpenAI-compatible'},{endpoint:'https://other.invalid'},{type:'Embedding' as const},{environment:'PROD' as never}])expect(supportsManualProbe({...row.configuration,...change})).toBe(false);
  expect(supportsManualProbe({...row.configuration,model_id:'other-model'})).toBe(true);
});
it('rejects forged, stale, excessive or mismatched quote fields',()=>{
  expect(readProbeQuote(quote(),row,state).offer.attempts).toBe(1);
  for(const patch of [{attempts:2},{max_cost_minor_units:0},{max_cost_minor_units:1000001},{credential_generation:id},{registry_revision:1},{endpoint:'http://127.0.0.1'},{expires_at:'2020-01-01T00:00:00Z'},{extra:'untrusted'}]){const q=quote();expect(()=>readProbeQuote({...q,offer:{...q.offer,...patch}},row,state)).toThrow();}
});
it('accepts a Bailian quote for any saved compatible model',()=>{
  const configuration={...row.configuration,provider:'阿里百炼',type:'Chat' as const,model_id:'qwen-plus',endpoint:'https://dashscope.aliyuncs.com/compatible-mode/v1'};
  const bailian={...row,configuration};
  const offered=quote();
  offered.offer={...offered.offer,protocol:'dashscope-compatible/1',endpoint:bailianOperation(configuration),model_id:'qwen-plus'};
  expect(readProbeQuote(offered,bailian,state).offer.endpoint).toBe('https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions');
});
it('accepts OpenAI-compatible cloud and local quotes bound to the operation endpoint',()=>{
  const cloud={...row.configuration,provider:'OpenAI-compatible',type:'Chat' as const,model_id:'my-chat-model',endpoint:'https://api.example.com/v1'};
  const cloudRow={...row,configuration:cloud},offered=quote();
  offered.offer={...offered.offer,protocol:'openai-compatible/1',endpoint:openaiOperation(cloud),model_id:'my-chat-model'};
  expect(readProbeQuote(offered,cloudRow,state).offer.endpoint).toBe('https://api.example.com/v1/chat/completions');
  const local={...row.configuration,provider:'OpenAI-compatible-local',type:'Embedding' as const,model_id:'nomic-embed',endpoint:'http://localhost:11434/v1',location:'local' as const};
  const localRow={...row,configuration:local},localOffer=quote();
  localOffer.offer={...localOffer.offer,protocol:'openai-compatible/1',endpoint:openaiOperation(local),model_id:'nomic-embed'};
  expect(readProbeQuote(localOffer,localRow,state).offer.endpoint).toBe('http://localhost:11434/v1/embeddings');
  for(const patch of [{endpoint:'https://api.example.com/v1/rerank'},{endpoint:'https://api.example.com/v1'},{protocol:'deepseek-chat/1' as const}]){const bad=quote();bad.offer={...bad.offer,protocol:'openai-compatible/1',endpoint:openaiOperation(cloud),model_id:'my-chat-model',...patch};expect(()=>readProbeQuote(bad,cloudRow,state)).toThrow();}
});
it('gates the probe flow on OpenAI-compatible shape while leaving approval to the server',()=>{
  expect(openaiCompatibleConfigured({...row.configuration,provider:'OpenAI-compatible',type:'Chat',model_id:'m',endpoint:'https://api.example.com/v1'})).toBe(true);
  expect(openaiCompatibleConfigured({...row.configuration,provider:'OpenAI-compatible-local',type:'Reranker',model_id:'m',endpoint:'http://127.0.0.1:8000/v1',location:'local'})).toBe(true);
  // where a name resolves is the server's call: the page accepts the shape
  for(const endpoint of ['http://api.example.com/v1','http://localhost:11434/v1','https://203.0.113.5/v1'])expect(openaiCompatibleConfigured({...row.configuration,provider:'OpenAI-compatible',type:'Chat',model_id:'m',endpoint})).toBe(true);
  // Vision is text in, text out: it is probed like a chat model
  expect(openaiCompatibleConfigured({...row.configuration,provider:'OpenAI-compatible',type:'Vision',model_id:'m',endpoint:'https://api.example.com/v1'})).toBe(true);
  // an intranet model (CR-OFFLINE-DEPLOY): private addresses over http or https, never link-local or public numeric hosts
  for(const endpoint of ['http://192.168.1.5:8000/v1','http://10.0.0.7/v1','https://model.corp.local/v1','http://100.64.1.1:9000/v1'])expect(openaiCompatibleConfigured({...row.configuration,provider:'OpenAI-compatible-local',type:'Chat',model_id:'m',endpoint,location:'local'})).toBe(true);
  for(const endpoint of ['http://169.254.169.254/v1','http://8.8.8.8/v1','http://[fe80::1]/v1'])expect(openaiCompatibleConfigured({...row.configuration,provider:'OpenAI-compatible-local',type:'Chat',model_id:'m',endpoint,location:'local'})).toBe(false);
  for(const change of [{environment:'PROD' as never},{endpoint:'https://api.example.com/v1?key=1'},{endpoint:'http://127.1:8000/v1',location:'local' as const}])expect(openaiCompatibleConfigured({...row.configuration,provider:'OpenAI-compatible',type:'Chat',model_id:'m',endpoint:'https://api.example.com/v1',...change})).toBe(false);
  const node=view(true,state,{...row,configuration:{...row.configuration,provider:'OpenAI-compatible',type:'Chat',model_id:'m',endpoint:'https://api.example.com/v1'}});
  expect(button(node,'读取本次测试条件')).toBeTruthy();
});
it('does no automatic request, requires explicit confirmation, and locks duplicate submits',async()=>{
  const request=vi.spyOn(platform.http,'request').mockResolvedValueOnce(quote());
  let node=view();expect(request).not.toHaveBeenCalled();expect(button(node,'确认并执行一次连接测试').props.disabled).toBe(true);
  (button(node,'读取本次测试条件').props.onClick as ()=>void)();await flush();node=view();expect(request).toHaveBeenCalledTimes(1);expect(request.mock.calls[0][0]).toContain('/offer');
  expect(button(node,'确认并执行一次连接测试').props.disabled).toBe(true);
  const check=elements(node).find(e=>e.type==='input')!;(check.props.onChange as (e:unknown)=>void)({target:{checked:true}});node=view();
  let resolve!:(value:unknown)=>void;request.mockImplementationOnce(()=>new Promise(done=>{resolve=done;}));
  const submit=button(node,'确认并执行一次连接测试').props.onClick as ()=>void;submit();submit();expect(request).toHaveBeenCalledTimes(2);
  const [,method,body]=request.mock.calls[1];expect(method).toBe('POST');expect(body).toMatchObject({expected_revision:2,credential_generation:gen,confirmed:true});expect(Object.keys(body as object)).toEqual(['expected_revision','credential_generation','idempotency_key','offer_hash','confirmed']);
  resolve({id:gen,registry_id:id,registry_revision:2,credential_generation:gen,status:'accepted',evidence_kind:null,code:null,attempt_count:0,created_at:new Date().toISOString(),completed_at:null});await flush();node=view();expect(button(node,'确认并执行一次连接测试').props.disabled).toBe(true);
  request.mockResolvedValueOnce({id:gen,registry_id:id,registry_revision:2,credential_generation:gen,status:'unknown',evidence_kind:null,code:'connection_test_unknown',attempt_count:1,created_at:new Date().toISOString(),completed_at:new Date().toISOString()});
  (button(node,'读取本次测试结果').props.onClick as ()=>void)();await flush();expect(request.mock.calls[2][1]).toBeUndefined();expect(request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
});
it('denied permission disables the flow and cannot issue a request',()=>{
  const request=vi.spyOn(platform.http,'request').mockResolvedValue(quote());
  expect(button(view(false),'读取本次测试条件').props.disabled).toBe(true);
  (button(view(false),'读取本次测试条件').props.onClick as ()=>void)();expect(request).not.toHaveBeenCalled();
});

it.each(['expired','revoked','unavailable'] as const)('keeps result reads available after credential becomes %s',async status=>{
  const test={id:gen,registry_id:id,registry_revision:2,credential_generation:gen,status:'unknown',evidence_kind:null,code:'connection_test_unknown',attempt_count:1,created_at:new Date().toISOString(),completed_at:null};
  const request=vi.spyOn(platform.http,'request').mockResolvedValueOnce(quote()).mockResolvedValue(test);
  (button(view(),'读取本次测试条件').props.onClick as ()=>void)();await flush();
  (elements(view()).find(e=>e.type==='input')!.props.onChange as (e:unknown)=>void)({target:{checked:true}});
  (button(view(),'确认并执行一次连接测试').props.onClick as ()=>void)();await flush();
  request.mockClear();
  const node=view(true,{...state,status},{...row,disabled:true});
  expect(button(node,'读取本次测试条件').props.disabled).toBe(true);
  expect(button(node,'确认并执行一次连接测试').props.disabled).toBe(true);
  expect(button(node,'读取本次测试结果').props.disabled).toBe(false);
  (button(node,'读取本次测试结果').props.onClick as ()=>void)();await flush();
  expect(request.mock.calls).toEqual([[`/model-registry/${id}/connection-tests/${gen}`]]);
  (button(view(false,{...state,status}),'读取本次测试结果').props.onClick as ()=>void)();
  expect(request).toHaveBeenCalledTimes(1);
});

it('clears old confirmation when reading new conditions fails',async()=>{
  const request=vi.spyOn(platform.http,'request').mockResolvedValueOnce(quote());
  (button(view(),'读取本次测试条件').props.onClick as ()=>void)();await flush();
  (elements(view()).find(e=>e.type==='input')!.props.onChange as (e:unknown)=>void)({target:{checked:true}});
  expect(button(view(),'确认并执行一次连接测试').props.disabled).toBe(false);
  request.mockRejectedValueOnce(new Error('synthetic policy revocation'));
  (button(view(),'读取本次测试条件').props.onClick as ()=>void)();await flush();
  expect(button(view(),'确认并执行一次连接测试').props.disabled).toBe(true);
  expect(request.mock.calls.every(call=>call[1]===undefined)).toBe(true);
});
it('localizes the probe explanation while showing the exact offered content, price and expiry',async()=>{
  const offered=quote(),request=vi.spyOn(platform.http,'request').mockResolvedValueOnce(offered);
  expect(renderToStaticMarkup(view())).toContain('不会执行历史测试或业务分析助手任务');
  (button(view(),'读取本次测试条件').props.onClick as ()=>void)();await flush();
  const html=renderToStaticMarkup(view());expect(html).toContain('发送内容：Synthetic connection check（公开级别合成内容，附固定结构化响应要求）');
  expect(html).toContain('费用上限：5 最小货币单位（USD）；最多 1 次，不自动重试。有效至 '+formatDateTime(offered.offer.expires_at));
  expect(html).toContain(offered.offer.endpoint);expect(html).toContain(offered.offer.model_id);
  expect(request.mock.calls).toEqual([[`/model-registry/${id}/connection-tests/offer`]]);expect(readProbeQuote(offered,row,state)).toBe(offered);
});
it('localizes unsupported-type guidance without admitting that configuration',()=>{
  const unsupported={...row,configuration:{...row.configuration,type:'Embedding' as const}};
  expect(renderToStaticMarkup(view(true,state,unsupported))).toContain("当前配置不支持真实连接测试，仅可保存。真实测试适配器支持 DeepSeek deepseek-chat/1、阿里百炼兼容模式与 OpenAI 兼容协议。");
  expect(supportsManualProbe(unsupported.configuration)).toBe(false);
});
it('localizes a real-provider receipt without treating it as intelligent-agent eligibility',async()=>{
  const created_at=new Date().toISOString(),request=vi.spyOn(platform.http,'request').mockResolvedValueOnce(quote()).mockResolvedValueOnce({id:gen,registry_id:id,registry_revision:2,credential_generation:gen,status:'passed',evidence_kind:'real_provider',provider_completion_id:gen,code:null,attempt_count:1,created_at,completed_at:created_at});
  (button(view(),'读取本次测试条件').props.onClick as ()=>void)();await flush();
  (elements(view()).find(e=>e.type==='input')!.props.onChange as (e:unknown)=>void)({target:{checked:true}});
  (button(view(),'确认并执行一次连接测试').props.onClick as ()=>void)();await flush();
  const html=renderToStaticMarkup(view());expect(html).toContain("固定探针通过");expect(html).toContain('供应商执行回执');expect(html).toContain('测试 ID：'+gen);
  expect(request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);expect(button(view(),'确认并执行一次连接测试').props.disabled).toBe(true);
});
