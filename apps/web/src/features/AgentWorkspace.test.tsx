import { Children, isValidElement, type ChangeEvent, type ReactElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import type { RecordModel } from '../data/contracts';
import { platform } from '../data/service';
import { agentWorkspace } from '../data/agent-workspace';
import { Button, Checkbox, Field, Input, Modal, Select, Tabs, Textarea } from '../ui/components';
import { Link, navigate } from '../ui/router';
import { AgentTabs } from './BusinessAgentShared';
import { AgentDetail, Agents } from './AgentWorkspace';
const h=vi.hoisted(()=>({capture:false,cursor:0,states:[] as unknown[],rows:[] as RecordModel[]}));
vi.mock('react',async importOriginal=>{
 const actual=await importOriginal<typeof import('react')>();
 return {...actual,useState:(initial:unknown)=>{
  if(!h.capture)return actual.useState(initial);
  const index=h.cursor++;if(!(index in h.states))h.states[index]=typeof initial==='function'?initial():initial;
  return [h.states[index],(next:unknown)=>{h.states[index]=typeof next==='function'?next(h.states[index]):next;}];
 }};
});
vi.mock('../data/hooks',()=>({useRecords:(module:string)=>({rows:h.rows.filter(row=>row.module===module),reload:vi.fn()})}));
vi.mock('../ui/router',async importOriginal=>({...await importOriginal<typeof import('../ui/router')>(),navigate:vi.fn()}));
vi.mock('./BusinessAgentShared',async importOriginal=>({...await importOriginal<typeof import('./BusinessAgentShared')>(),useWorkspaceCommand:()=>({busy:false,run:async(action:()=>unknown,after?:()=>void)=>{const result=await action();after?.();return result;}})}));
function record(id:string,module:RecordModel['module'],status='Published',fields:RecordModel['fields']={}):RecordModel {
 return {id,module,status,name:id+' Agent 原名（虚构）',description:'Business 原始说明（虚构）',revision:7,updatedAt:'2026-10-17T00:00:00Z',source:'mock',fields:{version:'1.2.3',...fields},links:[]};
}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[] {return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...['children','footer','actions'].flatMap(key=>elements(child.props[key] as ReactNode))]:[]);}
function find<T>(node:ReactNode,type:unknown,match:(props:T)=>boolean=()=>true):ReactElement<T> {
 const result=elements(node).find(element=>element.type===type&&match(element.props as T));if(!result)throw new Error('Expected actual component was not rendered');return result as ReactElement<T>;
}
function tree(view?:string) {h.capture=true;h.cursor=0;try {const context=view?AgentDetail({id:'agent-draft',view}):Agents();return (context.type as (props:typeof context.props)=>ReactElement)(context.props);}finally {h.capture=false;}}
function click(node:ReactNode,label:string) {find<Parameters<typeof Button>[0]>(node,Button,props=>props.children===label).props.onClick?.({} as never);}
beforeEach(()=>{
 h.capture=false;h.cursor=0;h.states=[];
 const draft=record('agent-draft','agents','Draft',{version:'0.2.0-draft',code:'agent-code',business_ids:'["business-published"]',required_knowledge:'[]',strategy:'Router 原始指令（虚构）',tests_passed:true,router_confirmed:true});draft.links=['cap-exact'];
 h.rows=[draft,record('agent-published','agents'),record('business-published','businesses'),record('business-draft','businesses','Draft'),record('cap-exact','capabilities','Published',{scope:'business',business:'business-published',business_version:'1.2.3',input:'{"Agent":"exact input（虚构）"}',output:'Business exact output（虚构）'}),record('owner-exact','users','enabled')];
 vi.stubGlobal('location',{search:''});vi.spyOn(platform,'modeFor').mockReturnValue('mock');
});
afterEach(()=>{vi.restoreAllMocks();vi.unstubAllGlobals();vi.clearAllMocks();});
it('renders Chinese center and state while filtering by original enums and preserving explicit draft version identities',()=>{
 const original=structuredClone(h.rows),node=tree(),html=renderToStaticMarkup(node);
 for(const value of ['智能体中心','创建智能体','0.2.0-draft · 草稿','Agent 原名（虚构）','Business 原始说明（虚构）'])expect(html).toContain(value);
 const select=find<Parameters<typeof Select>[0]>(node,Select,props=>props['aria-label']==='智能体状态');
 expect(Children.toArray(select.props.children).filter(isValidElement<{value:string;children:string}>).map(option=>[option.props.value,option.props.children])).toEqual([['','全部状态'],['Published','已发布'],['Draft','草稿']]);
 select.props.onChange?.({target:{value:'Published'}} as ChangeEvent<HTMLSelectElement>);
 expect(renderToStaticMarkup(tree())).toContain('agent-published Agent 原名');expect(renderToStaticMarkup(tree())).not.toContain('agent-draft Agent 原名');expect(h.rows).toEqual(original);
});
it.each(['future-state','constructor','__proto__','toString'])('keeps unknown snapshot state %s intact at the actual display boundary',status=>{
 h.rows=h.rows.filter(row=>row.id!=='agent-published');h.rows[0]={...h.rows[0],status};expect(renderToStaticMarkup(tree())).toContain('0.2.0-draft · '+status);expect(h.rows[0].status).toBe(status);
});
it('keeps the center tab key and all detail navigation targets behind translated labels',()=>{
 const tabs=find<Parameters<typeof Tabs>[0]>(tree(),Tabs);expect(tabs.props.tabs.find(tab=>tab.id==='capability')?.label).toBe('能力');tabs.props.onChange('capability');expect(renderToStaticMarkup(tree())).toContain('已发布业务能力');
 const nav=AgentTabs({id:'agent-draft',view:'builder'}),links=elements(nav).filter(element=>element.type===Link);
 expect(links.map(link=>[link.props.href,link.props.children])).toEqual([['/agents/agent-draft','概览'],['/agents/agent-draft/builder','装配'],['/agents/agent-draft/capabilities','能力'],['/agents/agent-draft/knowledge','知识'],['/agents/agent-draft/model-policy','模型策略'],['/testing?agent=agent-draft','测试'],['/agents/agent-draft/versions','版本'],['/releases?agent=agent-draft','发布'],['/resources/assets/agent-draft?kind=agent','资源引用']]);
 expect(renderToStaticMarkup(nav)).toContain('aria-label="智能体详情"');expect(links[1].props.className).toBe('active');
});
it('creates the same draft payload through translated fields without translating arbitrary input',async()=>{
 click(tree(),'创建智能体');
 for(const [label,value] of [['智能体名称','My Agent（虚构）'],['唯一标识','custom-agent'],['用途说明','Business purpose（虚构）']]){
  const field=find<Parameters<typeof Field>[0]>(tree(),Field,props=>props.label===label);find<Parameters<typeof Input>[0]>(field.props.children,label==='用途说明'?Textarea:Input).props.onChange?.({target:{value}} as ChangeEvent<HTMLInputElement>);
 }
 const owner=find<Parameters<typeof Field>[0]>(tree(),Field,props=>props.label==='归属管理员');find<Parameters<typeof Select>[0]>(owner.props.children,Select).props.onChange?.({target:{value:'owner-exact'}} as ChangeEvent<HTMLSelectElement>);
 const create=vi.spyOn(platform,'create').mockResolvedValue(h.rows[0]);click(tree(),'创建并进入装配');await Promise.resolve();
 expect(create).toHaveBeenCalledExactlyOnceWith('agents',{name:'My Agent（虚构）',description:'Business purpose（虚构）',status:'Draft',fields:{code:'custom-agent',owner:'owner-exact',interaction:'对话 + 业务表单',version:'0.1.0-draft',policy_source:'继承平台默认',business_ids:'[]',required_knowledge:'[]',router_confirmed:false},links:[]});expect(navigate).toHaveBeenCalledWith('/agents/agent-draft/builder');
});
it('selects only published business IDs and leaves capability input/output and versions read-only',()=>{
 const original=structuredClone(h.rows),node=tree('builder');for(const value of ['业务 / 能力选择','已发布业务能力','业务必需知识','补充知识','默认模型 / 推理模型','Router 原始指令（虚构）'])expect(renderToStaticMarkup(node)).toContain(value);
 click(node,'添加已有业务');const modal=find<Parameters<typeof Modal>[0]>(tree('builder'),Modal,props=>props.open&&props.title==='选择业务与版本');const choices=elements(modal.props.children).filter(element=>element.type===Checkbox);expect(choices.map(choice=>choice.props.disabled)).toEqual([false,true]);
 const apply=vi.spyOn(agentWorkspace,'selectBusinesses').mockResolvedValue(h.rows[0]);click(tree('builder'),'应用业务选择');expect(apply).toHaveBeenCalledExactlyOnceWith(h.rows[0],['business-published']);
 find<{className:string;onClick:()=>void}>(tree('builder'),'button',props=>props.className==='link-button').props.onClick();
 const contract=find<Parameters<typeof Modal>[0]>(tree('builder'),Modal,props=>props.open&&props.title==='已发布业务能力（只读）'),html=renderToStaticMarkup(<>{contract.props.children}</>);
 for(const value of ['1.2.3','&quot;Agent&quot;','exact input（虚构）','Business exact output（虚构）','输出'])expect(html).toContain(value);expect(h.rows).toEqual(original);
});
it('retains publication blockers and sends the original version record when publishing',()=>{
 const publish=vi.spyOn(platform,'publish').mockResolvedValue(h.rows[0]);expect(renderToStaticMarkup(tree('versions'))).toContain('不可变智能体版本');click(tree('versions'),'发布智能体版本');expect(publish).toHaveBeenCalledExactlyOnceWith(h.rows[0]);
 for(const blocker of [{tests_passed:false},{router_confirmed:false},{integration_pending:true}]){h.rows[0]={...h.rows[0],fields:{...h.rows[0].fields,tests_passed:true,router_confirmed:true,integration_pending:false,...blocker}};expect(find<Parameters<typeof Button>[0]>(tree('versions'),Button,props=>props.children==='发布智能体版本').props.disabled).toBe(true);}
 h.rows[0]={...h.rows[0],status:'Published',fields:{...h.rows[0].fields,tests_passed:true,router_confirmed:true,integration_pending:false}};expect(find<Parameters<typeof Button>[0]>(tree('versions'),Button,props=>props.children==='发布智能体版本').props.disabled).toBe(true);
});
