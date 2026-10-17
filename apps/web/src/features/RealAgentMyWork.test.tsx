import { Children, isValidElement, type ChangeEvent, type ReactElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { accessToken } from '../data/access';
import { AgentMyWorkService } from '../data/agent-my-work';
import { ConversationRuntimeClient, type RuntimeAgentEntry } from '../data/conversation-runtime';
import { Button, Select, Tabs } from '../ui/components';
import { RealRuntimeList, RealWorkItems } from './RealRuntime';
import { RealAgentMyWork } from './RealAgentMyWork';

const h=vi.hoisted(()=>({capture:false,cursor:0,scope:'selection',slots:{} as Record<string,unknown[]>,entries:[] as RuntimeAgentEntry[],loading:false,error:undefined as string|undefined,reads:[] as (()=>Promise<unknown>)[],reload:vi.fn()}));
vi.mock('react',async original=>{
 const actual=await original<typeof import('react')>();
 return {...actual,useState:(initial:unknown)=>{
  if(!h.capture)return actual.useState(initial);
  const slots=h.slots[h.scope]??(h.slots[h.scope]=[]),index=h.cursor++;
  if(!(index in slots))slots[index]=typeof initial==='function'?initial():initial;
  return [slots[index],(value:unknown)=>{slots[index]=typeof value==='function'?value(slots[index]):value;}];
 },useCallback:(callback:unknown,deps:unknown[])=>h.capture?callback:actual.useCallback(callback as never,deps),
 useSyncExternalStore:(subscribe:()=>()=>void,snapshot:()=>number,server:()=>number)=>h.capture?snapshot():actual.useSyncExternalStore(subscribe,snapshot,server)};
});
vi.mock('./RuntimeInteraction',()=>({useRuntimeRead:(read:()=>Promise<unknown>)=>{h.reads.push(read);return {data:h.entries,loading:h.loading,error:h.error,reload:h.reload};}}));
vi.mock('./RealRuntime',()=>({RealWorkItems:()=>null,RealRuntimeList:()=>null}));
const uuid=(index:number)=>'a5320000-0000-4000-8000-'+String(index).padStart(12,'0');
const agentId=uuid(1),hash='cd'.repeat(32);
const entry:RuntimeAgentEntry={agentId,versionId:uuid(2),configurationId:uuid(3),configurationRevision:4,hash,name:'Agent 用户名称（虚构）',description:'原 TEST 用途（虚构）',capabilities:[]};
type Props=Parameters<typeof RealAgentMyWork>[0];
const props:Props={agentId,mobile:false,activeOnly:true,query:'Agent 查询原文（虚构）'};
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
function find<T>(node:ReactNode,type:unknown,match:(props:T)=>boolean=()=>true):ReactElement<T>{const found=elements(node).find(element=>element.type===type&&match(element.props as T));if(!found)throw new Error('Expected actual component was not rendered');return found as ReactElement<T>;}
function capture<T>(scope:string,render:()=>T):T{h.capture=true;h.scope=scope;h.cursor=0;try{return render();}finally{h.capture=false;}}
function view(input:Props=props){return capture('selection',()=>{const session=RealAgentMyWork(input) as ReactElement<Props>;return (session.type as (props:Props)=>ReactNode)(session.props);});}
const selector=(node:ReactNode)=>find<Parameters<typeof Select>[0]>(node,Select,props=>props['aria-label']==='智能体装配版本');
function select(node:ReactNode,id:string){selector(node).props.onChange?.({target:{value:id}} as ChangeEvent<HTMLSelectElement>);}
function click(node:ReactNode,label:string){find<Parameters<typeof Button>[0]>(node,Button,props=>props.children===label).props.onClick?.({} as never);}
function selected(node:ReactNode){const element=elements(node).find(element=>typeof element.type==='function'&&'entry' in element.props);expect(element).toBeDefined();return element!;}
function selectedView(node:ReactNode){const element=selected(node);return capture('selected',()=> (element.type as (props:Record<string,unknown>)=>ReactNode)(element.props));}
beforeEach(()=>{h.capture=false;h.cursor=0;h.slots={};h.entries=[structuredClone(entry),{...entry,agentId:uuid(8),configurationId:uuid(9),name:'其他智能体（虚构）'}];h.loading=false;h.error=undefined;h.reads=[];h.reload.mockReset();accessToken.accept('synthetic-my-work-only',600);});
afterEach(()=>{vi.restoreAllMocks();accessToken.clear();});

it('renders the Chinese exact-version selector without translating names or exposing another Agent',()=>{
 const before=structuredClone(h.entries),tree=view(),html=renderToStaticMarkup(tree);
 expect(html).toContain('智能体装配版本');expect(html).toContain('请选择可用智能体版本');expect(html).toContain('没有可见版本时不会读取全局待办作为替代');
 expect(html).toContain(entry.name+' · '+entry.versionId+' · 修订 4');expect(html).not.toContain('其他智能体（虚构）');
 expect(selector(tree).props.value).toBe('');expect(elements(tree).filter(element=>'entry' in element.props)).toEqual([]);expect(h.entries).toEqual(before);
});

it.each([false,true])('preserves configuration IDs and the raw channel in shared work reads (mobile=%s)',async mobile=>{
 const before=structuredClone(h.entries),input={...props,mobile},directory=vi.spyOn(ConversationRuntimeClient.prototype,'entries').mockResolvedValue(h.entries);
 const tasks=vi.spyOn(AgentMyWorkService.prototype,'tasks').mockResolvedValue([]),instances=vi.spyOn(AgentMyWorkService.prototype,'instances').mockResolvedValue([]);
 const tree=view(input);await h.reads.at(-1)!();expect(directory).toHaveBeenCalledExactlyOnceWith(mobile?'h5':'web',100,0);
 select(tree,entry.configurationId);const chosen=view(input);expect(selector(chosen).props.value).toBe(entry.configurationId);
 expect(selected(chosen).key).toContain([entry.configurationId,4,entry.versionId,hash].join('=2'));
 const body=selectedView(chosen),html=renderToStaticMarkup(body);expect(html).toContain('精确智能体版本 '+entry.versionId);expect(html).toContain('不授予审批权限');
 const taskView=find<Parameters<typeof RealWorkItems>[0]>(body,RealWorkItems);
 expect(taskView.props).toMatchObject({initialQuery:props.query,activeOnly:true,endUser:true,mobile});await taskView.props.readTasks!();
 expect(tasks).toHaveBeenCalledExactlyOnceWith(entry,mobile?'h5':'web');expect(instances).not.toHaveBeenCalled();
 const tabs=find<Parameters<typeof Tabs>[0]>(body,Tabs);expect(tabs.props.tabs.map(tab=>[tab.id,tab.label])).toEqual([['tasks','工作事项'],['instances','业务实例']]);tabs.props.onChange('instances');
 const instanceView=find<NonNullable<Parameters<typeof RealRuntimeList>[0]>>(selectedView(chosen),RealRuntimeList);expect(instanceView.props).toMatchObject({endUser:true,mobile});await instanceView.props.readInstances!();
 expect(instances).toHaveBeenCalledExactlyOnceWith(entry,mobile?'h5':'web');expect(h.entries).toEqual(before);
});

it('clears a selection before paging and keeps the original directory limit and offset',async()=>{
 const directory=vi.spyOn(ConversationRuntimeClient.prototype,'entries').mockResolvedValue(h.entries);
 select(view(),entry.configurationId);click(view(),'下一页版本');const next=view();expect(selector(next).props.value).toBe('');await h.reads.at(-1)!();
 expect(directory).toHaveBeenLastCalledWith('web',100,100);expect(elements(next).filter(element=>'entry' in element.props)).toEqual([]);
 click(next,'上一页版本');const previous=view();await h.reads.at(-1)!();expect(directory.mock.calls).toEqual([['web',100,100],['web',100,0]]);
 expect(find<Parameters<typeof Button>[0]>(previous,Button,props=>props.children==='上一页版本').props.disabled).toBe(true);click(previous,'刷新可用版本');expect(h.reload).toHaveBeenCalledOnce();
});

it('does not substitute global work when the exact selection becomes unavailable',()=>{
 select(view(),entry.configurationId);expect(selected(view()).props.entry).toEqual(entry);h.entries=[];
 const tree=view();expect(selector(tree).props.value).toBe('');expect(elements(tree).filter(element=>'entry' in element.props)).toEqual([]);expect(renderToStaticMarkup(tree)).toContain('请选择可用智能体版本');
});

it.each(['SOURCE_CHANGED','constructor','__proto__','toString'])('explains an opaque source error %s without changing the original read state',code=>{
 h.error=code;const tree=view(),html=renderToStaticMarkup(tree);
 expect(html).toContain('请求结果待核查，请核对后重新读取（错误码：'+code+'）');expect(selector(tree).props.disabled).toBe(true);expect(h.error).toBe(code);
 expect(elements(tree).filter(element=>'entry' in element.props)).toEqual([]);
});

it.each(['服务请求失败（403）','智能体待办来源已变更或响应无效，请重新选择当前版本','unchanged diagnostic text'])('preserves an existing error explanation: %s',message=>{
 h.error=message;const tree=view();expect(renderToStaticMarkup(tree)).toContain(message);expect(h.error).toBe(message);expect(selector(tree).props.disabled).toBe(true);
});

it('keeps the outer identity and exact selected-source remount keys',()=>{
 const key=(input:Props)=>capture('selection',()=>RealAgentMyWork(input).key);
 const original=key(props);expect(key({...props,agentId:uuid(8)})).not.toBe(original);expect(key({...props,mobile:true})).not.toBe(original);expect(key({...props,configurationId:entry.configurationId})).not.toBe(original);
 accessToken.accept('synthetic-my-work-replacement-only',600);expect(key(props)).not.toBe(original);
 select(view(),entry.configurationId);const first=selected(view()).key;h.entries=[{...entry,configurationRevision:5}];expect(selected(view()).key).not.toBe(first);
 h.loading=true;const tree=view();expect(selector(tree).props.disabled).toBe(true);expect(elements(tree).filter(element=>'entry' in element.props)).toEqual([]);
});
