import { Children, isValidElement, type ChangeEvent, type ReactElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { accessToken } from '../data/access';
import type { AccountLabel } from '../data/account-labels';
import { type AgentDraft, type FrozenAgentVersion } from '../data/agent-assembly';
import { AgentRuntimeTestClient, agentDeploymentReference, type AgentTestAvailability, type AgentTestConfiguration, type AgentTestReadback } from '../data/agent-runtime-test';
import { AgentTestPendingStore } from '../data/agent-test-pending';
import { DataError, HttpResponseError } from '../data/contracts';
import { Alert, Button, Checkbox, Field, Select, Textarea } from '../ui/components';
import { AvailabilityControls, AvailabilityPanel, EntryEditor, RealAgentRuntimeTest, TestForm,defaultVersion,legacyTestingTarget,testingHref} from './RealAgentRuntimeTest';
import { PeoplePicker, RolePicker } from './EntryPickers';
import { displayAgentError, displayAgentModelEvidence, displayAgentTestState } from './agent-display';

const h=vi.hoisted(()=>({capture:false,cursor:0,slots:[] as unknown[],effects:[] as (()=>void|(()=>void))[],data:null as unknown,error:undefined as string|undefined,reads:[] as (()=>Promise<unknown>)[],navigate:vi.fn(),reload:vi.fn(),labels:vi.fn<(ids:readonly string[],enabled?:boolean) => ReadonlyMap<string,AccountLabel>>()}));
vi.mock('../ui/use-account-labels',()=>({useAccountLabels:h.labels}));
vi.mock('react',async original=>{
 const actual=await original<typeof import('react')>();
 return {...actual,useState:(initial:unknown)=>{
  if(!h.capture)return actual.useState(initial);
  const index=h.cursor++;if(!(index in h.slots))h.slots[index]=typeof initial==='function'?initial():initial;
  return [h.slots[index],(value:unknown)=>{h.slots[index]=typeof value==='function'?value(h.slots[index]):value;}];
 },useRef:(initial:unknown)=>{if(!h.capture)return actual.useRef(initial);const index=h.cursor++;if(!(index in h.slots))h.slots[index]={current:initial};return h.slots[index];},
 useEffect:(effect:()=>void|(()=>void),deps:unknown[])=>{if(h.capture)h.effects.push(effect);else actual.useEffect(effect,deps);},
 useCallback:(callback:unknown,deps:unknown[])=>h.capture?callback:actual.useCallback(callback as never,deps),
 useSyncExternalStore:(subscribe:()=>()=>void,snapshot:()=>number,server:()=>number)=>h.capture?snapshot():actual.useSyncExternalStore(subscribe,snapshot,server)};
});
vi.mock('./RuntimeInteraction',()=>({useRuntimeRead:(read:()=>Promise<unknown>)=>{h.reads.push(read);return {data:h.data,loading:false,error:h.error,reload:h.reload};}}));
vi.mock('../ui/router',()=>({navigate:h.navigate,useLocation:()=>'/testing',Link:({children}:{children:ReactNode})=>children}));
const uuid=(index:number)=>'a5330000-0000-4000-8000-'+String(index).padStart(12,'0');
const id=uuid(1),digest='ab'.repeat(32),code='AGENT_TEST_UNAVAILABLE';
const version:FrozenAgentVersion={id:uuid(2),agent_id:id,revision:2,integrity_hash:digest,capabilities:[],actor_id:id,trace_id:id,frozen_at:'2026-10-10T00:00:00Z',configuration:{name:'Agent 名称（虚构）',description:'TEST 用途原文（虚构）',instruction:'Query 原指令（虚构）',model_policy:{resource_id:id,version:'1'},publication_ids:[],extra_knowledge:[],channel_intent:['web','h5'],router:{mode:'authorized_intent',ambiguous:'clarify',no_match:'clarify'}}};
const configuration:AgentTestConfiguration={id:uuid(3),revision:1,digest,version,channels:['web','h5'],policy:{access:{kind:'users',user_ids:[id]},test_audience_user_ids:[id],channels:['web','h5']}};
const draft:AgentDraft={id,revision:2,configuration:version.configuration,created_by:id,created_at:version.frozen_at,updated_at:version.frozen_at};
const evidence:AgentTestReadback={state:'passed',matches:true,resultId:uuid(5),resultHash:digest,coverage:'selected_query',claim:{id:uuid(4),hash:digest,configurationId:configuration.id,configurationRevision:1,configurationDigest:digest,versionId:version.id,actorId:id,traceId:id,modelHash:digest,modelEvidence:'test_adapter',channel:'h5',input:'Query 用户输入（虚构）',key:'test-original',capabilities:[]}};
const availability:AgentTestAvailability={actorId:id,configurationId:configuration.id,configurationRevision:1,configurationDigest:digest,revision:1,enabled:true,matches:true,claimId:evidence.claim.id,claimHash:digest,resultId:evidence.resultId!,resultHash:digest,modelHash:digest,hash:digest};
const pending={ownerId:id,versionId:version.id,configurationId:configuration.id,revision:1,digest,key:'test-original',channel:'h5' as const,inputHash:digest};
const client=new AgentRuntimeTestClient({request:async()=>{throw new Error('unexpected transport');}}),saved=vi.fn(),close=vi.fn();
function capture<T>(render:()=>T):T{h.capture=true;h.cursor=0;h.effects=[];try{return render();}finally{h.capture=false;}}
const entry=()=>capture(()=>EntryEditor({version,initial:configuration,ownerId:id,client,onSaved:saved,onClose:close}));
const form=(retainedId:string|null=null,inPlace=false)=>capture(()=>TestForm({configuration,draft,ownerId:id,client,retainedId,inPlace}));
const panel=(result:AgentTestReadback|undefined=evidence)=>capture(()=>AvailabilityControls({configuration,result,client,ownerId:id}));
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode),...elements(child.props.footer as ReactNode),...elements(child.props.actions as ReactNode)]:[]);}
function find<T>(node:ReactNode,type:unknown,match:(props:T)=>boolean=()=>true):ReactElement<T>{const found=elements(node).find(element=>element.type===type&&match(element.props as T));if(!found)throw new Error('Expected actual component was not rendered');return found as ReactElement<T>;}
const button=(node:ReactNode,label:string)=>find<Parameters<typeof Button>[0]>(node,Button,props=>props.children===label);
function click(node:ReactNode,label:string){button(node,label).props.onClick?.({} as never);}
function field(node:ReactNode,label:string){return find<{label:string;children:ReactElement<Parameters<typeof Textarea>[0]>}>(node,Field,props=>props.label===label).props.children;}
function picker(node:ReactNode,label:string){return elements(node).find(element=>(element.type===PeoplePicker||element.type===RolePicker)&&element.props.label===label)!.props as {ids:string[];onChange:(ids:string[])=>void};}
function pick(node:ReactNode,label:string,ids:string[]){picker(node,label).onChange(ids);}
function change(node:ReactNode,label:string,value:string){field(node,label).props.onChange?.({target:{value}} as ChangeEvent<HTMLTextAreaElement>);}
function startEffects(){h.effects.forEach(effect=>effect());}
async function flush(){for(let index=0;index<12;index++)await Promise.resolve();}
const explained=(value:string)=>'请求结果待核查，请核对后重新读取（错误码：'+value+'）';
const suffixes=['；本次请求明确被拒绝，输入保留，可核对前置条件后重新提交。','；本次请求被拒绝，但浏览器未能清理申请标识。输入和原标识保留，请恢复会话存储后核对。','；请求标识已保留，重试必须使用同一输入与标识。','；未发送测试申请，输入已保留。'];
beforeEach(()=>{h.capture=false;h.cursor=0;h.slots=[];h.effects=[];h.data=null;h.error=undefined;h.reads=[];h.navigate.mockReset();h.reload.mockReset();saved.mockReset();close.mockReset();accessToken.accept('synthetic-runtime-only',600);const rows=new Map<string,string>();vi.stubGlobal('sessionStorage',{getItem:(key:string)=>rows.get(key)??null,setItem:(key:string,value:string)=>rows.set(key,value),removeItem:(key:string)=>rows.delete(key)});});
afterEach(()=>{vi.restoreAllMocks();vi.unstubAllGlobals();accessToken.clear();});
beforeEach(()=>{h.labels.mockReset().mockReturnValue(new Map());});
beforeEach(() => { const rows = new Map<string,string>(); vi.stubGlobal('localStorage', { getItem: (key:string) => rows.get(key) ?? null, setItem: (key:string,value:string) => rows.set(key,value), removeItem: (key:string) => rows.delete(key) }); });

it.each([code,'__proto__','constructor','toString','agent.test:unknown-1'])('adds a neutral explanation to an opaque code %s',value=>{expect(displayAgentError(value)).toBe(explained(value));});
it.each(suffixes)('explains only the code and preserves the complete existing suffix: %s',suffix=>{expect(displayAgentError(code+suffix)).toBe(explained(code)+suffix);});
it.each(['服务请求失败（403）','unchanged diagnostic text','用户输入（虚构）',code+'；未识别后缀',code+'；'+suffixes[0]])('preserves non-code text verbatim: %s',value=>{expect(displayAgentError(value)).toBe(value);});
it.each(['__proto__','constructor','toString','future_state'])('retains unknown display values without inheriting object properties: %s',value=>{expect(displayAgentTestState(value)).toBe(value);expect(displayAgentModelEvidence(value)).toBe(value);});

const states=[['requested','测试已受理，等待后台执行器'],['accepted','消息已受理'],['routing','正在生成回复'],['failed','本轮回复失败'],['cancelled','本轮回复已取消'],['routing_completed','回复已生成，尚无执行通过证据'],['outcome_unproven','执行结果待核实'],['passed','所选查询测试通过']] as const;
it.each(states)('renders state %s while retaining exact claim/result facts and enable guards',async(state,label)=>{
 const result={...evidence,state,...(state==='passed'?{}:{resultId:undefined,resultHash:undefined,coverage:undefined})},before=structuredClone(result),read=vi.spyOn(client,'read').mockResolvedValue(result),request=vi.spyOn(client,'request'),deploy=vi.spyOn(client,'deploy');
 form(evidence.claim.id);startEffects();await flush();const tree=form(evidence.claim.id),html=renderToStaticMarkup(tree);
 expect(html).toContain(label);if(state==='passed')expect(html).toContain("仅覆盖本次所选查询。");else expect(html).not.toContain('覆盖：所选查询；');expect(html).toContain('测试适配器；不代表真实模型质量。');
 for(const raw of [evidence.claim.id,version.id])expect(html).toContain(raw);if(state==='passed'){expect(html).toContain(evidence.resultId!);expect(html).toContain(digest);}
 expect(find<Parameters<typeof Alert>[0]>(tree,Alert,props=>props.title===label).props.tone).toBe(state==='passed'?'green':'amber');
 const availabilityElement=find<Parameters<typeof AvailabilityPanel>[0]>(tree,AvailabilityPanel);expect(availabilityElement.props.result).toEqual(result);
 h.slots=[];expect(button(capture(()=>AvailabilityControls(availabilityElement.props)),'确认启用测试入口').props.disabled).toBe(state!=='passed');
 expect(read).toHaveBeenCalledExactlyOnceWith(evidence.claim.id,configuration,id);expect(request).not.toHaveBeenCalled();expect(deploy).not.toHaveBeenCalled();expect(result).toEqual(before);
});
it.each([['real_provider','真实模型策略绑定；不证明本轮已调用模型，也不代表模型质量评估。知识原文答复不调用模型。'],['constructor','constructor']])('renders model evidence %s without changing the readback',async(raw,label)=>{
 const result={...evidence,claim:{...evidence.claim,modelEvidence:raw}} as AgentTestReadback;const before=structuredClone(result);vi.spyOn(client,'read').mockResolvedValue(result);
 form(evidence.claim.id);startEffects();await flush();expect(renderToStaticMarkup(form(evidence.claim.id))).toContain('模型证据：'+label);expect(result).toEqual(before);
});
it('does not describe a knowledge reply under a real model binding as a provider call',async()=>{
 const result:AgentTestReadback={...evidence,state:'routing_completed',resultId:undefined,resultHash:undefined,coverage:undefined,claim:{...evidence.claim,modelEvidence:'real_provider'}};
 const before=structuredClone(result);vi.spyOn(client,'read').mockResolvedValue(result);form(evidence.claim.id);startEffects();await flush();
 const tree=form(evidence.claim.id),html=renderToStaticMarkup(tree);expect(html).toContain('真实模型策略绑定');expect(html).toContain('不证明本轮已调用模型');expect(html).toContain('知识原文答复不调用模型');expect(html).not.toContain('真实模型单次意图分类');
 h.slots=[];expect(button(panel(result),'确认启用测试入口').props.disabled).toBe(true);expect(result).toEqual(before);
});
it('renders an unknown state safely and never enables it',async()=>{
 const result={...evidence,state:'constructor'} as unknown as AgentTestReadback;vi.spyOn(client,'read').mockResolvedValue(result);form(evidence.claim.id);startEffects();await flush();
 const tree=form(evidence.claim.id);expect(find<Parameters<typeof Alert>[0]>(tree,Alert,props=>props.title==='constructor').props.tone).toBe('amber');h.slots=[];expect(button(panel(result),'确认启用测试入口').props.disabled).toBe(true);
});

it('offers people and department access only (business roles are retired) and submits the closed entry policy with raw channels and IDs',async()=>{
 const before=structuredClone(configuration),configure=vi.spyOn(client,'configure').mockResolvedValue(configuration);let tree=entry();startEffects();
 const choices=find<Parameters<typeof Select>[0]>(tree,Select);expect(elements(choices.props.children).filter(Boolean).map(option=>[option.props.value,option.props.children])).toEqual([['users','指定人员'],['subjects','按人员 / 部门']]);
 choices.props.onChange?.({target:{value:'users'}} as ChangeEvent<HTMLSelectElement>);tree=entry();pick(tree,'访问人员',[uuid(8)]);tree=entry();pick(tree,'测试人员',[id]);
 const channels=elements(tree).filter(element=>element.type===Checkbox);expect(channels.map(element=>[element.props.label,element.props.checked])).toEqual([['测试渠道 网页端',true],['测试渠道 移动网页端',true],['对外开放（访客可用）',false]]);
 (channels[0].props.onChange as (event:{target:{checked:boolean}})=>void)({target:{checked:false}});click(entry(),'保存测试入口');await flush();
 expect(configure).toHaveBeenCalledExactlyOnceWith(version,configuration,{access:{kind:'users',user_ids:[uuid(8)]},test_audience_user_ids:[id],channels:['h5']});expect(saved).toHaveBeenCalledExactlyOnceWith(configuration);expect(configuration).toEqual(before);
});
it('keeps latest access JSON raw while mapping only displayed channel names',async()=>{
 const latest={...configuration,revision:2,policy:{...configuration.policy,access:{kind:'business_roles' as const,role_ids:[uuid(8)]}},channels:['h5' as const]},before=structuredClone(latest);vi.spyOn(client,'configuration').mockResolvedValue(latest);
 entry();startEffects();click(entry(),'读取最新配置并保留输入');await flush();const html=renderToStaticMarkup(entry());
 expect(html).toContain('最新测试人员：');expect(html).toContain(id);expect(html).toContain('渠道：移动网页端');expect(html).toContain('最新访问对象：角色 '+uuid(8).slice(0,8));expect(html).not.toContain('role_ids');expect(latest).toEqual(before);
});
it('keeps actual test-channel options and sends the original closed request arguments',async()=>{
 const before=structuredClone(configuration),prepare=vi.spyOn(AgentTestPendingStore.prototype,'prepare').mockResolvedValue(pending),accepted=vi.spyOn(AgentTestPendingStore.prototype,'accepted').mockImplementation(()=>undefined),request=vi.spyOn(client,'request').mockResolvedValue(evidence.claim);
 const tree=form();startEffects();const channel=field(tree,'测试渠道');expect(elements(channel.props.children).map(option=>[option.props.value,option.props.children])).toEqual([['web','网页端'],['h5','移动网页端']]);
 change(tree,'测试渠道','h5');change(tree,'测试输入','  Query 用户输入（虚构）  ');click(form(),'确认提交智能体测试');await flush();
 expect(prepare).toHaveBeenCalledExactlyOnceWith(configuration,id,'h5','  Query 用户输入（虚构）  ');expect(request).toHaveBeenCalledExactlyOnceWith(configuration,id,'h5','Query 用户输入（虚构）','test-original');expect(accepted).toHaveBeenCalledExactlyOnceWith(pending,evidence.claim.id);expect(configuration).toEqual(before);
});

it('formats session read errors without changing raw read state or choosing a version',()=>{
 h.error=code;const tree=capture(()=>{const session=RealAgentRuntimeTest({agentId:id});return (session.type as (props:{agentId:string})=>ReactNode)(session.props);});
 expect(renderToStaticMarkup(tree)).toContain(explained(code));expect(elements(tree).some(element=>element.type===Select)).toBe(false);expect(h.error).toBe(code);
});
it('formats configuration read errors at the nested render boundary',()=>{
 h.data={draft,versions:[version],ownerId:id};const session=capture(()=>{const element=RealAgentRuntimeTest({agentId:id});return (element.type as (props:{agentId:string})=>ReactNode)(element.props);});
 const configured=elements(session).find(element=>typeof element.type==='function'&&'version' in element.props&&'retainedId' in element.props)!;expect(configured).toBeDefined();
 h.slots=[];h.data=null;h.error=code;const tree=capture(()=>(configured.type as (props:Record<string,unknown>)=>ReactNode)(configured.props));expect(renderToStaticMarkup(tree)).toContain(explained(code));expect(h.error).toBe(code);
});
it('explains unknown entry writes and keeps edits locked until exact original readback',async()=>{
 const configure=vi.spyOn(client,'configure').mockRejectedValue(new DataError('network',code)),recover=vi.spyOn(client,'recoverConfiguration').mockResolvedValue(configuration);
 entry();startEffects();click(entry(),'保存测试入口');await flush();const tree=entry();expect(renderToStaticMarkup(tree)).toContain(explained(code)+'；输入已保留。');expect(button(tree,'保存测试入口').props.disabled).toBe(true);expect(picker(tree,'访问人员').ids).toEqual([id]);
 click(tree,'保存测试入口');await flush();expect(configure).toHaveBeenCalledOnce();click(entry(),'读取本次配置结果');await flush();expect(recover).toHaveBeenCalledExactlyOnceWith(version,configuration,configuration.policy);expect(saved).toHaveBeenCalledExactlyOnceWith(configuration);
});
it.each([0,1,2,3])('explains request error path %s while retaining its existing suffix and retry behavior',async scenario=>{
 const prepare=vi.spyOn(AgentTestPendingStore.prototype,'prepare').mockResolvedValue(pending),clear=vi.spyOn(AgentTestPendingStore.prototype,'clear');
 if(scenario===1)clear.mockImplementation(()=>{throw new Error('storage denied');});
 if(scenario===3)prepare.mockRejectedValue(new DataError('network',code));
 const request=vi.spyOn(client,'request').mockRejectedValue(scenario<2?new HttpResponseError(403,'permission',code):new DataError('network',code));
 form();startEffects();change(form(),'测试输入',evidence.claim.input);click(form(),'确认提交智能体测试');await flush();const tree=form();expect(renderToStaticMarkup(tree)).toContain(explained(code)+suffixes[scenario]);expect(field(tree,'测试输入').props.value).toBe(evidence.claim.input);
 expect(request).toHaveBeenCalledTimes(scenario===3?0:1);expect(clear).toHaveBeenCalledTimes(scenario<2?1:0);expect(button(tree,scenario===1||scenario===2?'核对同一测试申请':'确认提交智能体测试')).toBeDefined();
 if(scenario===2){click(tree,'核对同一测试申请');await flush();expect(request).toHaveBeenNthCalledWith(2,configuration,id,'h5',evidence.claim.input,pending.key);}
});
it('formats storage-load errors and blocks test writes without changing the code',()=>{
 vi.spyOn(AgentTestPendingStore.prototype,'load').mockImplementation(()=>{throw new Error(code);});const request=vi.spyOn(client,'request'),tree=form();expect(renderToStaticMarkup(tree)).toContain(explained(code));expect(button(tree,'确认提交智能体测试').props.disabled).toBe(true);click(tree,'确认提交智能体测试');expect(request).not.toHaveBeenCalled();
});
it('formats initial and manual evidence read errors and retains the exact claim read',async()=>{
 const read=vi.spyOn(client,'read').mockRejectedValue(new DataError('network',code));form(evidence.claim.id);startEffects();await flush();expect(renderToStaticMarkup(form(evidence.claim.id))).toContain(explained(code));click(form(evidence.claim.id),'读取测试证据');await flush();
 expect(renderToStaticMarkup(form(evidence.claim.id))).toContain(explained(code));expect(read.mock.calls).toEqual([[evidence.claim.id,configuration,id],[evidence.claim.id,configuration,id]]);
});
it('formats availability read errors and keeps both writes disabled',()=>{
 h.error=code;const tree=panel();expect(renderToStaticMarkup(tree)).toContain(explained(code));expect(button(tree,'确认启用测试入口').props.disabled).toBe(true);expect(button(tree,'确认停用测试入口').props.disabled).toBe(true);expect(h.error).toBe(code);
});
it('explains unknown availability writes, locks duplicate writes, and recovers using unchanged evidence',async()=>{
 const before=structuredClone(evidence),deploy=vi.spyOn(client,'deploy').mockRejectedValue(new DataError('network',code)),recover=vi.spyOn(client,'recoverDeployReference').mockResolvedValue(availability);
 panel();startEffects();click(panel(),'确认启用测试入口');await flush();const tree=panel();expect(renderToStaticMarkup(tree)).toContain(explained(code));expect(button(tree,'确认启用测试入口').props.disabled).toBe(true);expect(button(tree,'确认停用测试入口').props.disabled).toBe(true);click(tree,'确认启用测试入口');await flush();expect(deploy).toHaveBeenCalledOnce();
 click(panel(),'读取本次可用性结果');await flush();expect(recover).toHaveBeenCalledExactlyOnceWith(configuration,0,agentDeploymentReference(configuration,evidence),id);expect(renderToStaticMarkup(panel())).toContain('已读到匹配的当前状态：测试入口启用 · 修订 1');expect(evidence).toEqual(before);
});

function accountRows(): ReadonlyMap<string, AccountLabel> {
 return new Map([[id, '合成当前账号'], [uuid(7), '合成访问账号'], [uuid(8), '合成受众账号']]
  .map(([platform_user_id, username]) => [platform_user_id, { platform_user_id, username, status: 'available' as const }]));
}
function configuredView(value: AgentTestConfiguration) {
 h.data = { draft, versions: [version], ownerId: id };
 const session = capture(() => {
  const element = RealAgentRuntimeTest({ agentId: id });
  return (element.type as (props: { agentId: string }) => ReactNode)(element.props);
 });
 const nested = elements(session).find(element => typeof element.type === 'function' && 'version' in element.props && 'retainedId' in element.props)!;
 h.slots = []; h.data = value;
 return () => capture(() => (nested.type as (props: Record<string, unknown>) => ReactNode)(nested.props));
}
it.each([true, false])('labels saved Human audiences without changing their IDs (available=%s)', available => {
 const value: AgentTestConfiguration = { ...configuration, policy: {
  ...configuration.policy, access: { kind: 'users', user_ids: [uuid(7)] }, test_audience_user_ids: [uuid(8)],
 } };
 const before = structuredClone(value);
 if (available) h.labels.mockReturnValue(accountRows());
 const render = configuredView(value), tree = render();
 const markup = renderToStaticMarkup(find<Parameters<typeof TestForm>[0]>(tree, TestForm).props.configurationPanel);
 expect(h.labels).toHaveBeenLastCalledWith([uuid(7), uuid(8)], true);
 for (const [target, name] of [[uuid(7), '合成访问账号'], [uuid(8), '合成受众账号']]) {
  expect(markup).toContain(available ? name : '账号不可用 · ' + target.slice(0, 8));
  expect(markup).toContain(target);
 }
 expect(value).toEqual(before);
 h.error = code; render(); expect(h.labels).toHaveBeenLastCalledWith([], false);
});
it('keeps saved business-role selectors outside Human account reads', () => {
 const value: AgentTestConfiguration = { ...configuration, policy: {
  ...configuration.policy, access: { kind: 'business_roles', role_ids: [uuid(7)] }, test_audience_user_ids: [uuid(8)],
 } };
 h.labels.mockReturnValue(accountRows());
 const tree = configuredView(value)();
 const markup = renderToStaticMarkup(find<Parameters<typeof TestForm>[0]>(tree, TestForm).props.configurationPanel);
 expect(h.labels).toHaveBeenLastCalledWith([uuid(8)], true);
 expect(markup).toContain('访问对象：角色 ' + uuid(7).slice(0, 8));
 expect(markup).not.toContain('合成访问账号'); expect(markup).toContain('合成受众账号');
});
it.each(['users', 'business_roles'] as const)('describes saved latest %s without querying unsaved editor text', async kind => {
 const latest: AgentTestConfiguration = { ...configuration, revision: 2, policy: {
  ...configuration.policy, access: kind === 'users' ? { kind, user_ids: [uuid(7)] } : { kind, role_ids: [uuid(7)] },
  test_audience_user_ids: [uuid(8)],
 } };
 const before = structuredClone(latest);
 h.labels.mockReturnValue(accountRows());
 vi.spyOn(client, 'configuration').mockResolvedValue(latest);
 entry(); startEffects(); pick(entry(), '访问人员', [uuid(9)]); pick(entry(), '测试人员', [uuid(10)]);
 click(entry(), '读取最新配置并保留输入'); await flush(); const tree = entry(), markup = renderToStaticMarkup(tree);
 expect(h.labels).toHaveBeenLastCalledWith(kind === 'users' ? [uuid(7), uuid(8)] : [uuid(8)], true);
 expect(markup).toContain(kind === 'users' ? uuid(7) : '最新访问对象：角色 ' + uuid(7).slice(0, 8));
 expect(markup).toContain('最新测试人员：'); expect(markup).toContain(uuid(8)); expect(markup).toContain('修订对比：原 1 / 最新 2');
 expect(markup).toContain('合成受众账号'); expect(markup.includes('合成访问账号')).toBe(kind === 'users');
 expect(picker(tree, '访问人员').ids).toEqual([uuid(9)]);
 expect(picker(tree, '测试人员').ids).toEqual([uuid(10)]); expect(latest).toEqual(before);
});
it.each([true, false])('labels the verified Human owner without changing its request identity (available=%s)', available => {
 if (available) h.labels.mockReturnValue(accountRows());
 const markup = renderToStaticMarkup(form());
 expect(h.labels).toHaveBeenLastCalledWith([id], true);
 expect(markup).toContain(available ? '合成当前账号' : '账号不可用 · ' + id.slice(0, 8));
 expect(markup).toContain(id);
});


it('submits pinned knowledge for server admission and retains a definite source denial',async()=>{
 const pinnedVersion={...version,configuration:{...version.configuration,extra_knowledge:[{resource_id:uuid(80),version:'2'}]}};
 const pinned={...configuration,version:pinnedVersion};
 const render=()=>capture(()=>TestForm({configuration:pinned,draft:{...draft,configuration:pinnedVersion.configuration},ownerId:id,client,retainedId:null}));
 vi.spyOn(AgentTestPendingStore.prototype,'prepare').mockResolvedValue(pending);
 const request=vi.spyOn(client,'request').mockRejectedValue(new HttpResponseError(409,'conflict','agent_knowledge_policy_unresolved'));
 render();startEffects();change(render(),'测试输入',evidence.claim.input);
 expect(button(render(),'确认提交智能体测试').props.disabled).toBe(false);
 click(render(),'确认提交智能体测试');await flush();
 expect(request).toHaveBeenCalledExactlyOnceWith(pinned,id,'h5',evidence.claim.input,pending.key);
 expect(renderToStaticMarkup(render())).toContain('agent_knowledge_policy_unresolved');
 expect(field(render(),'测试输入').props.value).toBe(evidence.claim.input);
 expect(pinned.version.configuration.extra_knowledge).toEqual([{resource_id:uuid(80),version:'2'}]);
});

it('still requires matching evidence for an Agent with capabilities and knowledge and preserves server deployment denial',async()=>{
 const capability={publication_id:uuid(81),candidate_id:uuid(82),digest,business_id:uuid(83),business_version_id:uuid(84),business_hash:digest,capability_id:uuid(85),capability_version:'1'};
 const pinned={...configuration,version:{...version,capabilities:[capability],configuration:{...version.configuration,extra_knowledge:[{resource_id:uuid(80),version:'2'}]}}};
 const render=(result:AgentTestReadback|undefined)=>capture(()=>AvailabilityControls({configuration:pinned,result,client,ownerId:id}));
 expect(button(render(undefined),'确认启用测试入口').props.disabled).toBe(true);
 expect(button(render({...evidence,matches:false}),'确认启用测试入口').props.disabled).toBe(true);
 const deploy=vi.spyOn(client,'deploy').mockRejectedValue(new HttpResponseError(409,'conflict','agent_knowledge_policy_unresolved'));
 startEffects();expect(button(render(evidence),'确认启用测试入口').props.disabled).toBe(false);
 click(render(evidence),'确认启用测试入口');await flush();
 expect(deploy).toHaveBeenCalledExactlyOnceWith(pinned,null,evidence);
 const html=renderToStaticMarkup(render(evidence));
 expect(html).toContain('agent_knowledge_policy_unresolved');
 expect(html).not.toContain('已保存：测试入口启用');
});

it('enables a knowledge-only Agent without any test result and says why',async()=>{
 const pinned={...configuration,version:{...version,configuration:{...version.configuration,extra_knowledge:[{resource_id:uuid(80),version:'2'}]}}};
 const render=()=>capture(()=>AvailabilityControls({configuration:pinned,client,ownerId:id}));
 startEffects();
 expect(button(render(),'确认启用测试入口').props.disabled).toBe(false);
 expect(renderToStaticMarkup(render())).toContain('这个智能体只装配了知识库，无需能力测试即可启用');
 const deploy=vi.spyOn(client,'deployWithoutResult').mockResolvedValue({...availability,enabled:true,matches:true,actorId:id,revision:1} as never);
 click(render(),'确认启用测试入口');await flush();
 expect(deploy).toHaveBeenCalledExactlyOnceWith(pinned,null,id);
});

const externalPanel = (ownerId=id, config=configuration) => capture(() => AvailabilityControls({ configuration:config, client, ownerId }));
function externalConfirm() {
 const tree=externalPanel();change(tree,'已有通过结果 ID',evidence.resultId!);
 find<Parameters<typeof Checkbox>[0]>(externalPanel(),Checkbox).props.onChange?.({target:{checked:true}} as ChangeEvent<HTMLInputElement>);
}
it('requires an explicit external-result confirmation and submits no tester claim read',async()=>{
 const deploy=vi.spyOn(client,'deployReference').mockResolvedValue(availability),read=vi.spyOn(client,'read');
 externalPanel();startEffects();expect(button(externalPanel(),'确认启用测试入口').props.disabled).toBe(true);
 change(externalPanel(),'已有通过结果 ID',evidence.resultId!);expect(button(externalPanel(),'确认启用测试入口').props.disabled).toBe(true);
 externalConfirm();expect(button(externalPanel(),'确认启用测试入口').props.disabled).toBe(false);
 click(externalPanel(),'确认启用测试入口');click(externalPanel(),'确认启用测试入口');await flush();
 expect(deploy).toHaveBeenCalledExactlyOnceWith(configuration,0,{resultId:evidence.resultId,lineage:null},id);expect(read).not.toHaveBeenCalled();
 expect(renderToStaticMarkup(externalPanel())).toContain('已保存：测试入口启用');
});
it.each([403,409])('external result HTTP %s preserves the ID but resets consent and never claims success',async status=>{
 const deploy=vi.spyOn(client,'deployReference').mockRejectedValue(new HttpResponseError(status,'conflict','explicit_rejection'));
 externalPanel();startEffects();externalConfirm();click(externalPanel(),'确认启用测试入口');await flush();
 const tree=externalPanel();expect(field(tree,'已有通过结果 ID').props.value).toBe(evidence.resultId);
 expect(find<Parameters<typeof Checkbox>[0]>(tree,Checkbox).props.checked).toBe(false);expect(button(tree,'确认启用测试入口').props.disabled).toBe(true);
 expect(renderToStaticMarkup(tree)).not.toContain('已保存：');expect(deploy).toHaveBeenCalledOnce();
});
it('unknown external POST survives reopen and empty/denied readback, then only GET recovers the exact result',async()=>{
 const deploy=vi.spyOn(client,'deployReference').mockRejectedValue(new DataError('network','lost'));
 const recover=vi.spyOn(client,'recoverDeployReference').mockRejectedValueOnce(new HttpResponseError(404,'not_found','missing')).mockRejectedValueOnce(new HttpResponseError(403,'permission','revoked')).mockResolvedValue(availability);
 externalPanel();startEffects();externalConfirm();click(externalPanel(),'确认启用测试入口');await flush();
 for(let i=0;i<3;i++) {
  h.slots=[];const tree=externalPanel();startEffects();expect(renderToStaticMarkup(tree)).toContain(evidence.resultId!);
  expect(button(tree,'确认启用测试入口').props.disabled).toBe(true);click(tree,'确认启用测试入口');click(tree,'读取本次可用性结果');await flush();
 }
 expect(deploy).toHaveBeenCalledOnce();expect(recover).toHaveBeenCalledTimes(3);
 for(const args of recover.mock.calls)expect(args).toEqual([configuration,0,{resultId:evidence.resultId,lineage:null},id]);
 expect(renderToStaticMarkup(externalPanel())).toContain('已读到匹配的当前状态：测试入口启用');
});
it('switching actor cannot expose or recover the previous actor result lock',async()=>{
 vi.spyOn(client,'deployReference').mockRejectedValue(new DataError('network','lost'));const recover=vi.spyOn(client,'recoverDeployReference');
 externalPanel();startEffects();externalConfirm();click(externalPanel(),'确认启用测试入口');await flush();h.slots=[];
 const tree=externalPanel(uuid(99));startEffects();expect(renderToStaticMarkup(tree)).not.toContain(evidence.resultId!);expect(field(tree,'已有通过结果 ID').props.value).toBe('');expect(recover).not.toHaveBeenCalled();
 h.slots=[];expect(renderToStaticMarkup(externalPanel())).toContain('操作结果待核实');
});
it('version/configuration/actor changes remount the controls and discard unsubmitted result binding',()=>{
 const original=AvailabilityPanel({configuration,ownerId:id,client});
 for(const props of [{configuration:{...configuration,version:{...version,id:uuid(88)}},ownerId:id},{configuration:{...configuration,revision:2},ownerId:id},{configuration,ownerId:uuid(89)}]) {
  expect(AvailabilityPanel({...props,client}).key).not.toBe(original.key);
 }
});
it('a local failed result cannot be replaced with an external result reference',()=>{
 const tree=panel({...evidence,state:'failed',resultId:undefined,resultHash:undefined});
 expect(elements(tree).some(element=>element.type===Field&&element.props.label==='已有通过结果 ID')).toBe(false);
 expect(button(tree,'确认启用测试入口').props.disabled).toBe(true);
});
it('corrupt recovery storage blocks all availability writes',()=>{
 vi.stubGlobal('localStorage',{getItem:()=>'{broken',setItem:vi.fn(),removeItem:vi.fn()});
 const deploy=vi.spyOn(client,'deployReference'),tree=externalPanel();startEffects();externalConfirm();click(externalPanel(),'确认启用测试入口');
 expect(renderToStaticMarkup(tree)).toContain('无法安全核对启停恢复记录');expect(button(externalPanel(),'确认启用测试入口').props.disabled).toBe(true);expect(deploy).not.toHaveBeenCalled();
});
it('late deploy settlement cannot erase another controller unknown disable lock',async()=>{
 let resolve!:(value:AgentTestAvailability)=>void;
 vi.spyOn(client,'deployReference').mockReturnValue(new Promise(done=>{resolve=done;}));
 vi.spyOn(client,'recoverDeployReference').mockResolvedValue(availability);
 vi.spyOn(client,'disable').mockRejectedValue(new DataError('network','disable_lost'));
 externalPanel();startEffects();externalConfirm();click(externalPanel(),'确认启用测试入口');const first=h.slots;
 h.slots=[];externalPanel();startEffects();click(externalPanel(),'读取本次可用性结果');await flush();
 click(externalPanel(),'确认停用测试入口');await flush();const second=h.slots;
 h.slots=first;resolve(availability);await flush();h.slots=second;
 expect(renderToStaticMarkup(externalPanel())).toContain('操作结果待核实');
 expect(button(externalPanel(),'确认启用测试入口').props.disabled).toBe(true);
 const recover=vi.spyOn(client,'recoverDisable').mockResolvedValue({...availability,enabled:false,revision:2});
 click(externalPanel(),'读取本次可用性结果');await flush();expect(recover).toHaveBeenCalledExactlyOnceWith(configuration,availability);
});

it('a retained own failed claim cannot expose external-result entry while its refresh is pending or denied', async () => {
 const failed={...evidence,state:'failed' as const,resultId:undefined,resultHash:undefined};
 vi.spyOn(client,'read').mockResolvedValueOnce(failed).mockRejectedValueOnce(new HttpResponseError(403,'permission','revoked'));
 form(evidence.claim.id);startEffects();await flush();
 expect(find<Parameters<typeof AvailabilityPanel>[0]>(form(evidence.claim.id),AvailabilityPanel).props.externalReferenceAllowed).toBe(false);
 click(form(evidence.claim.id),'读取测试证据');await flush();
 const props=find<Parameters<typeof AvailabilityPanel>[0]>(form(evidence.claim.id),AvailabilityPanel).props;
 expect(props.result).toBeUndefined();expect(props.externalReferenceAllowed).toBe(false);
 h.slots=[];const tree=capture(()=>AvailabilityControls(props));
 expect(elements(tree).some(element=>element.type===Field&&element.props.label==='已有通过结果 ID')).toBe(false);
 expect(button(tree,'确认启用测试入口').props.disabled).toBe(true);
});

it('successful unknown recovery replaces the old GET error, while a later explicit denied refresh closes controls again', async () => {
 vi.spyOn(client,'deployReference').mockRejectedValue(new DataError('network','lost'));
 const recover=vi.spyOn(client,'recoverDeployReference').mockResolvedValue(availability);
 externalPanel();startEffects();externalConfirm();click(externalPanel(),'确认启用测试入口');await flush();
 h.slots=[];h.error='old_read_404';externalPanel();startEffects();
 expect(renderToStaticMarkup(externalPanel())).toContain(explained('old_read_404'));
 click(externalPanel(),'读取本次可用性结果');await flush();
 const tree=externalPanel(),html=renderToStaticMarkup(tree);
 expect(recover).toHaveBeenCalledExactlyOnceWith(configuration,0,{resultId:evidence.resultId,lineage:null},id);
 expect(html).toContain('保存的状态：已启用测试入口');expect(html).toContain('已读到匹配的当前状态：测试入口启用');
 expect(html).not.toContain('old_read_404');expect(button(tree,'确认停用测试入口').props.disabled).toBe(false);
 click(tree,'重新读取可用性');h.error='new_read_403';
 const denied=externalPanel();expect(renderToStaticMarkup(denied)).toContain(explained('new_read_403'));
 expect(renderToStaticMarkup(denied)).not.toContain('已读到匹配的当前状态：');expect(button(denied,'确认停用测试入口').props.disabled).toBe(true);
});

async function submitAccepted(inPlace:boolean){
 vi.spyOn(AgentTestPendingStore.prototype,'prepare').mockResolvedValue(pending);vi.spyOn(AgentTestPendingStore.prototype,'accepted').mockImplementation(()=>undefined);vi.spyOn(client,'request').mockResolvedValue(evidence.claim);
 const tree=form(null,inPlace);startEffects();change(tree,'测试输入','输入');click(form(null,inPlace),'确认提交智能体测试');await flush();
}
it('moves an accepted test to the one standard agent test address, with the version and the claim',async()=>{
 await submitAccepted(false);
 expect(h.navigate).toHaveBeenCalledExactlyOnceWith('/agents/'+id+'/testing?version='+version.id+'&claim='+evidence.claim.id);
});
it('keeps an embedded accepted test on the page it was started from',async()=>{
 await submitAccepted(true);
 expect(h.navigate).not.toHaveBeenCalled();
});
it('has one standard address, and the old ?agent= form leads to it',()=>{
 expect(testingHref('a','')).toBe('/agents/a/testing');
 expect(testingHref('a','version=v')).toBe('/agents/a/testing?version=v');
 expect(legacyTestingTarget('agent=a&revision=3')).toBe('/agents/a/testing?revision=3');
});
it('defaults to the latest frozen version, and an explicit revision wins',()=>{
 const frozen=(revision:number)=>({...version,id:uuid(100+revision),revision});
 const versions=[frozen(2),frozen(5),frozen(3)];
 expect(defaultVersion(versions,null)?.revision).toBe(5);
 expect(defaultVersion(versions,'3')?.revision).toBe(3);
 expect(defaultVersion(versions,'9')).toBeUndefined();
 expect(defaultVersion([],null)).toBeUndefined();
});
