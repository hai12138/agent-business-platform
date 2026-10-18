import {Children,isValidElement,type ReactElement,type ReactNode,type ChangeEvent} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {beforeEach,expect,it,vi} from 'vitest';
import {Dashboard,Search} from './Dashboard';
import {Governance} from './Governance';
import {Button,Field,Select,Textarea} from '../ui/components';
import {DashboardService} from '../data/dashboard';
import {PlatformService} from '../data/service';
import {MockRepository} from '../data/mock';
import {HttpRepository} from '../data/http';
import {governanceDomains} from '../data/system-admin';
import type {RecordModel} from '../data/contracts';
const h=vi.hoisted(()=>({capture:false,cursor:0,slots:[] as unknown[],policy:undefined as RecordModel|undefined,save:vi.fn(),reload:vi.fn()}));
vi.mock('react',async original=>{const actual=await original<typeof import('react')>();return {...actual,useState:(initial:unknown)=>{if(!h.capture)return actual.useState(initial);const i=h.cursor++;if(!(i in h.slots))h.slots[i]=initial;return [h.slots[i],(value:unknown)=>{h.slots[i]=value;}];}};});
vi.mock('../ui/session',()=>({usePreviewActorId:()=> 'u1'}));
vi.mock('../data/oidc',()=>({realAccessEnabled:false}));
vi.mock('../data/hooks',()=>({useRecords:(module:string)=>({rows:module==='policies'?[h.policy]:[],loading:false,error:'',reload:h.reload})}));
vi.mock('../data/system-admin',async original=>({...await original<typeof import('../data/system-admin')>(),saveGovernanceDraft:h.save}));
const html=(node:ReactNode)=>renderToStaticMarkup(node);
function capture<T>(fn:()=>T):T{h.cursor=0;h.capture=true;try{return fn();}finally{h.capture=false;}}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode),...elements(child.props.actions as ReactNode)]:[]);}
function find<T>(node:ReactNode,type:unknown,match:(props:T)=>boolean=()=>true):ReactElement<T>{const found=elements(node).find(element=>element.type===type&&match(element.props as T));if(!found)throw Error('Expected public component');return found as ReactElement<T>;}
const button=(node:ReactNode,label:string)=>find<Parameters<typeof Button>[0]>(node,Button,p=>html(p.children)===label);
const setup=()=>new PlatformService(new MockRepository(),new HttpRepository());
beforeEach(()=>{h.capture=false;h.cursor=0;h.slots=[];h.save.mockReset();h.reload.mockReset();});
it('shows Chinese dashboard labels while preserving original records, readiness colors and links',async()=>{
 const service=setup();const row=await service.create('agents',{name:'Published TEST（虚构）',description:'Draft 原说明（虚构）',status:'Draft',fields:{version:'TEST-version'}});
 const data=await new DashboardService(service).load('u1');data.changes=[row];const original=structuredClone(data);h.slots=[data,'',0];const result=capture(()=>html(<Dashboard/>));
 for(const text of ['创建智能体','关联智能体','智能体概况','草稿智能体','已发布智能体','待测试智能体','草稿 · TEST-version','Published TEST（虚构）'])expect(result).toContain(text);
 expect(result).toContain('href="/agents?create=1"');expect(result).toContain('href="/agents/'+row.id+'"');expect(result).toContain('badge tone-amber');expect(data).toEqual(original);
});
it('retains search text, result content, route and status while explaining only complete errors',async()=>{
 const row=await setup().create('agents',{name:'TEST 名称（虚构）',description:'Draft 原说明（虚构）',status:'Draft',fields:{}});h.slots=[[row],'',false];
 const result=capture(()=>html(<Search query="TEST"/>));expect(result).toContain('搜索：TEST');expect(result).toContain(row.name);expect(result).toContain(row.description);expect(result).toContain('href="/agents"');expect(result).toContain('badge tone-amber">草稿');
 h.slots=[[],'SEARCH_DENIED',false];expect(capture(()=>html(<Search query="TEST"/>))).toContain('错误码：SEARCH_DENIED');
 h.slots=[[],'plain upstream sentence',false];expect(capture(()=>html(<Search query="TEST"/>))).toContain('plain upstream sentence');
});
it('labels governance choices without changing stored options, draft payload or current effective policy',async()=>{
 h.policy=await setup().get('policies','governance1');const original=structuredClone(h.policy),domains=structuredClone(governanceDomains);const render=()=>capture(Governance);let tree=render();
 for(const text of ['策略与许可中心','平台 → 环境 → 业务 / 智能体 → 部署 / 渠道','生效策略领域','许可 / 使用额度治理','许可 ≠ 权限 ≠ 配额','认证移动端'])expect(html(tree)).toContain(text);
 const domain=governanceDomains.find(d=>d.key==='channel_fallback')!;const field=find<Parameters<typeof Field>[0]>(tree,Field,p=>p.label===domain.label);
 const select=find<Parameters<typeof Select>[0]>(field.props.children,Select);const options=elements(select.props.children).filter(e=>e.type==='option');expect(options.map(e=>e.props.value)).toEqual(domain.options);expect(options.map(e=>e.props.children)).toEqual(['认证移动端','拒绝请求']);
 select.props.onChange?.({target:{value:'认证 H5'}} as ChangeEvent<HTMLSelectElement>);tree=render();expect(button(tree,'保存平台策略').props.disabled).toBe(true);expect(h.save).not.toHaveBeenCalled();
 find<Parameters<typeof Textarea>[0]>(tree,Textarea).props.onChange?.({target:{value:'TEST 原因（虚构）'}} as ChangeEvent<HTMLTextAreaElement>);tree=render();expect(button(tree,'保存平台策略').props.disabled).toBe(false);
 await button(tree,'运行策略验证').props.onClick?.({} as never);expect(html(render())).toContain('此预览不执行生产策略或权限判定');expect(h.save).not.toHaveBeenCalled();
 await button(render(),'保存平台策略').props.onClick?.({} as never);expect(h.save).toHaveBeenCalledExactlyOnceWith(original,{...original.fields,channel_fallback:'认证 H5'},'TEST 原因（虚构）');expect(h.reload).toHaveBeenCalledOnce();expect(html(render())).toContain('当前生效值与生产实例未改变');expect(h.policy).toEqual(original);expect(governanceDomains).toEqual(domains);
});
