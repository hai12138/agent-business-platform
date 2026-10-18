import {Children,isValidElement,type ChangeEvent,type FormEvent,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {beforeEach,expect,it,vi} from 'vitest';
import {Input} from '../ui/components';
import {Link,navigate} from '../ui/router';
import {RealUserRuntime} from './RealUserRuntime';
import {RealRuntimeDetail,RealWorkItems} from './RealRuntime';
import {RealAgentMyWork} from './RealAgentMyWork';
import type {AccountLabel} from '../data/account-labels';

// 本文件的身份、标识、路由参数和搜索词均为测试数据（虚构）。
const h=vi.hoisted(()=>({capture:false,cursor:0,states:[] as unknown[],location:'/my-work',subject:'a5500000-0000-4000-8000-000000000001',subjectType:'human' as 'human'|'service',names:new Map<string,AccountLabel>(),labels:vi.fn()}));
vi.mock('react',async original=>{
 const actual=await original<typeof import('react')>();return {...actual,
 useState:(initial:unknown)=>{if(!h.capture)return actual.useState(initial);const i=h.cursor++;if(!(i in h.states))h.states[i]=typeof initial==='function'?initial():initial;return [h.states[i],(next:unknown)=>{h.states[i]=typeof next==='function'?next(h.states[i]):next;}];},
 useCallback:(fn:unknown,deps:unknown[])=>h.capture?fn:actual.useCallback(fn as never,deps)};
});
vi.mock('../ui/router',async original=>({...await original<typeof import('../ui/router')>(),useLocation:()=>h.location,navigate:vi.fn()}));
vi.mock('./RuntimeInteraction',()=>({useRuntimeRead:()=>({data:h.subject?{subject_id:h.subject,subject_type:h.subjectType,policy_version:1}:undefined,loading:false,reload:vi.fn()})}));
vi.mock('../ui/use-account-labels',()=>({useAccountLabels:h.labels}));
vi.mock('./RealRuntime',()=>({RealRuntimeDetail:()=>null,RealWorkItems:()=>null}));
vi.mock('./RealAgentMyWork',()=>({RealAgentMyWork:()=>null}));
type Props=Parameters<typeof RealUserRuntime>[0];
function view(props:Props={}){h.capture=true;h.cursor=0;try{return RealUserRuntime(props);}finally{h.capture=false;}}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
function find<T>(node:ReactNode,type:unknown):ReactElement<T>{const found=elements(node).find(child=>child.type===type);if(!found)throw new Error('Expected actual component missing');return found as ReactElement<T>;}
beforeEach(()=>{h.states=[];h.cursor=0;h.capture=false;h.location='/my-work';h.subject='a5500000-0000-4000-8000-000000000001';vi.mocked(navigate).mockReset();h.subjectType='human';h.names.clear();h.labels.mockReset().mockImplementation(()=>h.names);});
it.each([false,true])('localizes global work and keeps original filters and mobile routes (%s)',mobile=>{
 h.location='/my-work?business_id=business-original&query=Original+Query&view=tasks';const tree=view({mobile}),html=renderToStaticMarkup(tree);
 for(const text of ['Agent业务产出平台','全局我的工作','智能体首页','搜索全局我的工作','测试环境 · 运行事实','同一运行任务 / 业务实例','测试环境运行时'])expect(html).toContain(text);
 expect(find<Parameters<typeof RealWorkItems>[0]>(tree,RealWorkItems).props).toEqual({businessId:'business-original',initialQuery:'Original Query',activeOnly:true,endUser:true,mobile});
 const links=elements(tree).filter(element=>element.type===Link).map(element=>element.props.href);expect(links).toContain(mobile?'/h5':'/portal');expect(links).toContain(mobile?'/my-work?channel=h5':'/my-work');expect(links).toContain(mobile?'/my-work?channel=h5&view=tasks':'/my-work?view=tasks');expect(navigate).not.toHaveBeenCalled();
});
it.each([false,true])('keeps exact agent configuration context and current query on the shared projection (%s)',mobile=>{
 h.location='/agents/agent-original/my-work?configuration_id=config-original&query=TEST+Query&view=tasks';const tree=view({agentId:'agent-original',mobile}),html=renderToStaticMarkup(tree);
 expect(html).toContain('本智能体 · 我的工作');expect(find<Parameters<typeof RealAgentMyWork>[0]>(tree,RealAgentMyWork).props).toEqual({agentId:'agent-original',mobile,configurationId:'config-original',activeOnly:true,query:'TEST Query'});
 const links=elements(tree).filter(element=>element.type===Link).map(element=>element.props.href);expect(links).toContain('/agents/agent-original/my-work?'+(mobile?'channel=h5&':'')+'configuration_id=config-original');expect(links).toContain('/agents/agent-original/my-work?'+(mobile?'channel=h5&':'')+'configuration_id=config-original&view=tasks');
 expect(elements(tree).some(element=>element.type===RealWorkItems)).toBe(false);
});
it.each([false,true])('keeps instance identity and return composition unchanged (%s)',mobile=>{
 const tree=view({instanceId:'instance-original',mobile}),html=renderToStaticMarkup(tree);expect(html).toContain('业务办理进度');expect(find<Parameters<typeof RealRuntimeDetail>[0]>(tree,RealRuntimeDetail).props).toEqual({id:'instance-original',endUser:true,mobile});
 expect(elements(tree).find(element=>element.type===Link&&element.props['aria-label']==='返回')?.props.href).toBe(mobile?'/my-work?channel=h5':'/my-work');expect(elements(tree).some(element=>element.type===RealWorkItems||element.type===RealAgentMyWork)).toBe(false);
});
it('preserves raw search text and navigates only on explicit submission',()=>{
 const tree=view({mobile:true}),input=find<Parameters<typeof Input>[0]>(tree,Input);expect(input.props['aria-label']).toBe('搜索全局我的工作');expect(input.props.placeholder).toBe('搜索全局我的工作…');
 input.props.onChange?.({target:{value:'Original TEST & Query（虚构）'}} as ChangeEvent<HTMLInputElement>);expect(navigate).not.toHaveBeenCalled();const next=view({mobile:true}),form=find<{onSubmit:(event:FormEvent)=>void}>(next,'form'),preventDefault=vi.fn();form.props.onSubmit({preventDefault} as unknown as FormEvent);
 expect(preventDefault).toHaveBeenCalledOnce();expect(navigate).toHaveBeenCalledExactlyOnceWith('/my-work?query='+encodeURIComponent('Original TEST & Query（虚构）').replace(/%20/g,'+')+'&channel=h5');
});
it('retains verified identity and honest missing-session copy',()=>{
 expect(renderToStaticMarkup(view())).toContain(h.subject.slice(0,8));h.subject='';const html=renderToStaticMarkup(view());expect(html).toContain('请登录');expect(html).toContain('当前会话未验证');expect(html).toContain('需要有效会话');expect(navigate).not.toHaveBeenCalled();
});

it('shows the login account and keeps the stable identity as secondary information',()=>{
 h.names.set(h.subject,{platform_user_id:h.subject,status:'available',username:'演示登录账号'});
 const html=renderToStaticMarkup(view());expect(html).toContain('<strong title="'+h.subject+'">演示登录账号</strong>');
 expect(html).toContain(h.subject.slice(0,8));expect(h.labels).toHaveBeenLastCalledWith([h.subject],true);
 h.names.clear();expect(renderToStaticMarkup(view())).toContain('账号不可用 · '+h.subject.slice(0,8));
});
it('does not request Human names for service or missing identities',()=>{
 h.subjectType='service';expect(renderToStaticMarkup(view())).toContain(h.subject.slice(0,8));
 expect(h.labels).toHaveBeenLastCalledWith([],false);
 h.subject='';expect(renderToStaticMarkup(view())).toContain('请登录');expect(h.labels).toHaveBeenLastCalledWith([],false);
});
