import { formatDateTime } from '../ui/datetime';
import { Children, isValidElement, type ChangeEvent, type ReactElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { accessToken } from '../data/access';
import type { AccountLabel } from '../data/account-labels';
import { AgentAssemblyClient, type AgentBusinessGroup, type AgentConfiguration, type AgentDraft } from '../data/agent-assembly';
import { ConversationRuntimeClient } from '../data/conversation-runtime';
import { DataError, HttpResponseError } from '../data/contracts';
import { Button, Field, Input, Modal, Tabs } from '../ui/components';
import { navigate } from '../ui/router';
import { RealAgents } from './RealAgents';

const h=vi.hoisted(()=>({capture:false,cursor:0,slots:[] as unknown[],effects:[] as (()=>void|(()=>void))[],labels:vi.fn<(ids:readonly string[],enabled:boolean)=>ReadonlyMap<string,AccountLabel>>()}));
vi.mock('../ui/use-account-labels',()=>({useAccountLabels:h.labels}));
vi.mock('react',async original=>{
 const actual=await original<typeof import('react')>();
 return {...actual,useState:(initial:unknown)=>{
  if(!h.capture)return actual.useState(initial);
  const index=h.cursor++;if(!(index in h.slots))h.slots[index]=typeof initial==='function'?initial():initial;
  return [h.slots[index],(value:unknown)=>{h.slots[index]=typeof value==='function'?value(h.slots[index]):value;}];
 },useRef:(initial:unknown)=>{if(!h.capture)return actual.useRef(initial);const index=h.cursor++;if(!(index in h.slots))h.slots[index]={current:initial};return h.slots[index];},
 useEffect:(effect:()=>void|(()=>void),deps:unknown[])=>{if(!h.capture)return actual.useEffect(effect,deps);h.effects.push(effect);},
 useSyncExternalStore:(subscribe:()=>()=>void,snapshot:()=>number,server:()=>number)=>h.capture?snapshot():actual.useSyncExternalStore(subscribe,snapshot,server)};
});
vi.mock('../ui/router',async original=>({...await original<typeof import('../ui/router')>(),navigate:vi.fn()}));
const id='a5300000-0000-4000-8000-000000000001',actor='a5300000-0000-4000-8000-000000000002',publication='a5300000-0000-4000-8000-000000000003';
const businessId='a5300000-0000-4000-8000-000000000004',versionId='a5300000-0000-4000-8000-000000000005';
function configuration():AgentConfiguration{return {name:'Agent 用户名称（虚构）',description:'TEST 用户描述（虚构）',instruction:'Query instruction（虚构）',model_policy:{resource_id:actor,version:'policy.raw.1'},publication_ids:[publication],extra_knowledge:[{resource_id:actor,version:'knowledge.raw.2'}],channel_intent:['web','h5'],router:{mode:'authorized_intent',ambiguous:'clarify',no_match:'clarify'}};}
function draft(config=configuration()):AgentDraft{return {id,revision:2,configuration:config,created_by:actor,created_at:'2026-10-17T00:00:00Z',updated_at:'2026-10-17T01:00:00Z'};}
function groups():AgentBusinessGroup[]{return [{key:businessId+':'+versionId,businessId,versionId,hash:'ab'.repeat(32),revision:7,name:'Business 用户名称（虚构）',purpose:'原用途（虚构）',selectable:true,capabilities:[{publicationId:publication,candidateId:id,capabilityId:actor,name:'Query 用户能力（虚构）',kind:'Query',version:'cap.raw.3',operation:'instances',semantics:'原语义（虚构）',sideEffects:'',inputFields:[],outputFields:[],selectable:true}]}];}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...['children','footer','actions'].flatMap(key=>elements(child.props[key] as ReactNode))]:[]);}
function find<T>(node:ReactNode,type:unknown,match:(props:T)=>boolean=()=>true):ReactElement<T>{const found=elements(node).find(element=>element.type===type&&match(element.props as T));if(!found)throw new Error('Expected actual component was not rendered');return found as ReactElement<T>;}
function view(){h.capture=true;h.cursor=0;h.effects=[];try{const session=RealAgents() as ReactElement<{generation:number}>;return (session.type as (props:typeof session.props)=>ReactNode)(session.props);}finally{h.capture=false;}}
const button=(node:ReactNode,label:string)=>find<Parameters<typeof Button>[0]>(node,Button,props=>props.children===label);
const dialog=(node:ReactNode)=>find<Parameters<typeof Modal>[0]>(node,Modal,props=>props.title==='创建业务智能体');
const field=(node:ReactNode,label:string)=>find<Parameters<typeof Field>[0]>(node,Field,props=>props.label===label);
const input=(node:ReactNode,label:string)=>find<Parameters<typeof Input>[0]>(field(node,label),Input);
function change(node:ReactNode,label:string,value:string){input(node,label).props.onChange?.({target:{value}} as ChangeEvent<HTMLInputElement>);}
function click(node:ReactNode,label:string){button(node,label).props.onClick?.({} as never);}
async function flush(){for(let index=0;index<12;index++)await Promise.resolve();}
function deferred<T>(){let resolve!:(value:T)=>void;return {promise:new Promise<T>(done=>{resolve=done;}),resolve:(value:T)=>resolve(value)};}
async function loaded(rows:AgentDraft[]=[draft()],catalogue=groups()){
 vi.spyOn(AgentAssemblyClient.prototype,'list').mockResolvedValue(rows);vi.spyOn(ConversationRuntimeClient.prototype,'subject').mockResolvedValue(actor);
 vi.spyOn(AgentAssemblyClient.prototype,'versions').mockResolvedValue([]);vi.spyOn(AgentAssemblyClient.prototype,'businesses').mockResolvedValue(catalogue);
 view();h.effects.forEach(effect=>effect());await flush();view();h.effects[1]();await flush();return view();
}
async function filled(){await loaded([]);click(view(),'创建智能体');change(dialog(view()),'智能体名称','  New Agent 名称（虚构）  ');change(dialog(view()),'用途说明','  Original TEST 用途（虚构）  ');}
const createConfiguration:AgentConfiguration={name:'New Agent 名称（虚构）',description:'Original TEST 用途（虚构）',instruction:'',model_policy:null,publication_ids:[],extra_knowledge:[],channel_intent:['web','h5'],router:{mode:'authorized_intent',ambiguous:'clarify',no_match:'clarify'},base_capabilities:['current_time','attachments','knowledge_search']};
beforeEach(()=>{h.capture=false;h.cursor=0;h.slots=[];h.effects=[];h.labels.mockReset().mockReturnValue(new Map());vi.mocked(navigate).mockClear();accessToken.accept('synthetic-centre-only',600);vi.stubGlobal('location',{search:''});});
afterEach(()=>{vi.restoreAllMocks();vi.unstubAllGlobals();accessToken.clear();});

it.each(['available','unavailable'] as const)('labels only the current Human creator while creation is open with %s accounts',async status=>{
 const label:AccountLabel=status==='available'?{platform_user_id:actor,status,username:'Creator 账号（虚构）'}:{platform_user_id:actor,status,username:null};
 h.labels.mockReturnValue(new Map([[actor,label]]));
 const historic={...draft(),created_by:publication},original=structuredClone(historic),tree=await loaded([historic]);
 expect(h.labels).toHaveBeenNthCalledWith(1,[],false);expect(h.labels).toHaveBeenLastCalledWith([actor],false);
 click(tree,'创建智能体');const current=dialog(view());
 expect(h.labels).toHaveBeenLastCalledWith([actor],true);
 expect(input(current,'归属管理员').props.value).toBe('当前创建者 '+(status==='available'?'Creator 账号（虚构）':'账号不可用 · '+actor.slice(0,8))+' · '+actor+'');
 expect(h.labels.mock.calls.flatMap(([ids])=>ids)).not.toContain(publication);expect(historic).toEqual(original);
 click(current,'取消');view();expect(h.labels).toHaveBeenLastCalledWith([actor],false);
});

it('renders translated centre tabs while retaining source names, reference versions and exact navigation',async()=>{
 const agent=draft(),catalogue=groups(),original=structuredClone({agent,catalogue}),tree=await loaded([agent],catalogue),html=renderToStaticMarkup(tree);
 for(const expected of ['智能体中心','管理智能体与版本。','搜索智能体名称、描述或标签…','智能体依赖关系','尚无已冻结智能体版本','补充知识引用','运行状态未读取'])expect(html).toContain(expected);
 for(const raw of [agent.configuration.name,agent.configuration.description,catalogue[0].name,versionId,formatDateTime(agent.updated_at)])expect(html).toContain(raw);
 const tabs=find<Parameters<typeof Tabs>[0]>(tree,Tabs);expect(tabs.props.tabs.map(tab=>[tab.id,tab.label])).toEqual([['overview','概览'],['business','关联业务'],['capability','能力'],['knowledge','知识'],['testing','测试'],['releases','发布']]);
 for(const [key,label,raw] of [['business','关联的已发布业务',versionId],['capability','已发布业务能力','cap.raw.3'],['knowledge','固定知识版本','knowledge.raw.2'],['releases','部署与渠道','读取该智能体的精确上下文']] as const){tabs.props.onChange(key);const markup=renderToStaticMarkup(view());expect(markup).toContain(label);expect(markup).toContain(raw);}
 click(view(),'编辑装配');expect(navigate).toHaveBeenLastCalledWith('/agents/'+id+'/builder');
 click(view(),'进入测试');expect(navigate).toHaveBeenLastCalledWith('/agents/'+id+'/testing');
 expect({agent,catalogue}).toEqual(original);
});

it('keeps creation inputs after cancel and sends the original closed configuration once through translated controls',async()=>{
 const pending=deferred<AgentDraft>(),create=vi.spyOn(AgentAssemblyClient.prototype,'create').mockReturnValue(pending.promise);
 await loaded([]);click(view(),'创建智能体');click(dialog(view()),'创建并进入装配');
 expect(renderToStaticMarkup(dialog(view()))).toContain('智能体名称和用途说明必填');expect(create).not.toHaveBeenCalled();
 change(dialog(view()),'智能体名称','  New Agent 名称（虚构）  ');change(dialog(view()),'用途说明','  Original TEST 用途（虚构）  ');
 const creator=dialog(view());expect(input(creator,'默认交互').props.value).toBe('会话 + 动态业务表单');
 for(const label of ['唯一标识','默认交互','归属管理员','模型策略来源','初始版本'])expect(input(creator,label).props.readOnly).toBe(true);
 click(creator,'取消');expect(dialog(view()).props.open).toBe(false);expect(create).not.toHaveBeenCalled();
 click(view(),'创建智能体');expect(input(dialog(view()),'智能体名称').props.value).toBe('  New Agent 名称（虚构）  ');
 click(dialog(view()),'创建并进入装配');click(dialog(view()),'创建并进入装配');
 expect(create).toHaveBeenCalledExactlyOnceWith(createConfiguration);expect(dialog(view()).props.dismissible).toBe(false);
 expect(input(dialog(view()),'用途说明').props.disabled).toBe(true);expect(button(dialog(view()),'取消').props.disabled).toBe(true);
 pending.resolve({...draft(createConfiguration),revision:1});await flush();
 expect(navigate).toHaveBeenCalledExactlyOnceWith('/agents/'+id+'/builder?choose_business=1');
});

it('keeps an uncertain create locked across cancellation and reopening without repeating its request',async()=>{
 const create=vi.spyOn(AgentAssemblyClient.prototype,'create').mockRejectedValue(new DataError('network','网络结果未确认（虚构）'));
 await filled();click(dialog(view()),'创建并进入装配');await flush();
 expect(button(dialog(view()),'创建并进入装配').props.disabled).toBe(true);expect(input(dialog(view()),'智能体名称').props.disabled).toBe(true);
 expect(renderToStaticMarkup(dialog(view()))).toContain("创建结果待核实。请关闭后刷新目录核查，避免重复创建。输入已保留。");
 click(dialog(view()),'取消');click(view(),'创建智能体');click(dialog(view()),'创建并进入装配');await flush();
 expect(create).toHaveBeenCalledExactlyOnceWith(createConfiguration);expect(navigate).not.toHaveBeenCalled();expect(input(dialog(view()),'用途说明').props.value).toBe('  Original TEST 用途（虚构）  ');
});

it('preserves editable input after a definite rejection and permits only the explicit next creation',async()=>{
 const create=vi.spyOn(AgentAssemblyClient.prototype,'create').mockRejectedValueOnce(new HttpResponseError(422,'validation','输入拒绝（虚构）')).mockResolvedValueOnce({...draft(createConfiguration),revision:1});
 await filled();click(dialog(view()),'创建并进入装配');await flush();
 expect(button(dialog(view()),'创建并进入装配').props.disabled).toBe(false);expect(input(dialog(view()),'智能体名称').props.value).toBe('  New Agent 名称（虚构）  ');
 click(dialog(view()),'创建并进入装配');await flush();expect(create.mock.calls).toEqual([[createConfiguration],[createConfiguration]]);expect(navigate).toHaveBeenCalledExactlyOnceWith('/agents/'+id+'/builder?choose_business=1');
});

it.each([{created_by:publication,revision:1},{created_by:actor,revision:2}])('rejects a mismatched create identity/revision with a translated explanation: %o',async mismatch=>{
 const create=vi.spyOn(AgentAssemblyClient.prototype,'create').mockResolvedValue({...draft(createConfiguration),...mismatch});
 await filled();click(dialog(view()),'创建并进入装配');await flush();
 expect(renderToStaticMarkup(dialog(view()))).toContain('创建响应与当前人员或初始修订不匹配，请读取目录核查');
 expect(button(dialog(view()),'创建并进入装配').props.disabled).toBe(true);expect(navigate).not.toHaveBeenCalled();expect(create).toHaveBeenCalledOnce();
});

it('discards a late creation result after the current identity changes',async()=>{
 const pending=deferred<AgentDraft>(),create=vi.spyOn(AgentAssemblyClient.prototype,'create').mockReturnValue(pending.promise);
 await filled();click(dialog(view()),'创建并进入装配');accessToken.accept('synthetic-replacement-only',600);
 pending.resolve({...draft(createConfiguration),revision:1});await flush();expect(create).toHaveBeenCalledExactlyOnceWith(createConfiguration);expect(navigate).not.toHaveBeenCalled();
});

it('keeps incomplete directory counts qualified and translates the search empty state',async()=>{
 const agent=draft({...configuration(),publication_ids:[publication,actor]}),original=structuredClone(agent);await loaded([agent]);
 expect(renderToStaticMarkup(view())).toContain('当前目录页尚未读取 1 个装配引用');
 expect(renderToStaticMarkup(view())).toContain('关联业务<strong>待读取</strong>');
 find<Parameters<typeof Input>[0]>(view(),Input,props=>props['aria-label']==='搜索智能体').props.onChange?.({target:{value:'not-present（虚构）'}} as ChangeEvent<HTMLInputElement>);
 expect(renderToStaticMarkup(view())).toContain('暂无匹配的智能体');expect(agent).toEqual(original);
});
