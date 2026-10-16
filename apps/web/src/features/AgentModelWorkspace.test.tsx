import { Children, isValidElement, type ChangeEvent, type ReactElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import type { Module, RecordModel } from '../data/contracts';
import { agentWorkspace, type AgentModelPolicy } from '../data/agent-workspace';
import { captureReleaseSnapshot } from '../data/release-snapshot';
import { Button, Field, Input, Modal, Radio, Select } from '../ui/components';
import { navigate } from '../ui/router';
import { AgentModelWorkspace } from './AgentModelWorkspace';

const h=vi.hoisted(()=>({capture:false,cursor:0,states:[] as unknown[],rows:{} as Partial<Record<Module,RecordModel[]>>,location:'/agents/agent-example/model-policy'}));
vi.mock('react',async importOriginal=>{
 const actual=await importOriginal<typeof import('react')>();
 return {...actual,useState:(initial:unknown)=>{
  if(!h.capture)return actual.useState(initial);
  const index=h.cursor++;
  if(!(index in h.states))h.states[index]=typeof initial==='function'?initial():initial;
  return [h.states[index],(next:unknown)=>{h.states[index]=typeof next==='function'?next(h.states[index]):next;}];
 }};
});
vi.mock('../data/hooks',()=>({useRecords:(module:Module)=>({rows:h.rows[module]??[],loading:false,error:'',reload:vi.fn()})}));
vi.mock('../ui/router',async importOriginal=>({...await importOriginal<typeof import('../ui/router')>(),useLocation:()=>h.location,navigate:vi.fn()}));

function record(module:Module,id:string,fields:RecordModel['fields']={},status='enabled'):RecordModel {
 return {module,id,name:id+'（虚构）',description:'模型策略回归样例（虚构）',status,revision:3,updatedAt:'2026-10-17T00:00:00Z',source:'mock',fields,links:[]};
}
function setup(status='Draft') {
 const models=['Chat','Reasoning','Vision','Rerank'].map(purpose=>record('models','model-'+purpose,{type:purpose,location:'local',environment:'PROD',verified_capabilities:JSON.stringify([purpose])}));
 models.push(record('models','model-cloud',{type:'Chat',location:'cloud',environment:'PROD',verified_capabilities:'["Chat"]'}),record('models','model-test',{type:'Chat',location:'local',environment:'TEST',verified_capabilities:'["Chat"]'}));
 const owner=record('agents','agent-example',{version:'1.2.3',model:'model-Chat',priority_display:'priority.raw（虚构）'},status);
 const policy=agentWorkspace.modelPolicy(owner);
 owner.fields.model_policy=JSON.stringify(policy);
 const knowledge=record('knowledge','knowledge-example',{version:'4.5.6',model:'model-embedding'},'Published');
 owner.links=[knowledge.id];
 h.rows={models,knowledge:[knowledge],policies:[record('policies','platform-policy',{scope:'platform',max_timeout:60,data_location:'cloud',cloud_fallback:true})],deployments:[]};
 return {owner,policy,models,knowledge};
}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[] {
 return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...['children','footer','actions'].flatMap(key=>elements(child.props[key] as ReactNode))]:[]);
}
function find<T>(node:ReactNode,type:unknown,match:(props:T)=>boolean=()=>true):ReactElement<T> {
 const result=elements(node).find(element=>element.type===type&&match(element.props as T));
 if(!result)throw new Error('Expected actual component was not rendered');
 return result as ReactElement<T>;
}
function view(owner:RecordModel,onSaved=vi.fn()) {
 h.capture=true;h.cursor=0;
 try{return AgentModelWorkspace({record:owner,onSaved});}finally{h.capture=false;}
}
const field=(node:ReactNode,label:string)=>find<Parameters<typeof Field>[0]>(node,Field,props=>props.label===label);
const button=(node:ReactNode,label:string)=>find<Parameters<typeof Button>[0]>(node,Button,props=>props.children===label);
const modal=(node:ReactNode,title:string)=>find<Parameters<typeof Modal>[0]>(node,Modal,props=>props.title===title);
function click(node:ReactNode,label:string){button(node,label).props.onClick?.({} as never);}
function options(node:ReactNode){return Children.toArray(find<Parameters<typeof Select>[0]>(node,Select).props.children).filter(isValidElement<{value:string;children:ReactNode}>);}
function select(node:ReactNode,label:string,value:string){find<Parameters<typeof Select>[0]>(field(node,label),Select).props.onChange?.({target:{value}} as ChangeEvent<HTMLSelectElement>);}
function input(node:ReactNode,label:string,value:string){find<Parameters<typeof Input>[0]>(field(node,label),Input).props.onChange?.({target:{value}} as ChangeEvent<HTMLInputElement>);}
async function flush(){for(let i=0;i<10;i++)await Promise.resolve();}
beforeEach(()=>{h.capture=false;h.cursor=0;h.states=[];h.rows={};h.location='/agents/agent-example/model-policy';vi.mocked(navigate).mockClear();});
afterEach(()=>vi.restoreAllMocks());

it.each([['fast','快速模型','Chat'],['reasoning','推理模型','Reasoning'],['vision','视觉模型','Vision'],['reranker','重排模型','Rerank'],['fallback','备用模型','Chat']] as const)('keeps the original %s key and purpose while applying a translated model choice',async(key,label,purpose)=>{
 const {owner,policy,models}=setup(),original=structuredClone({owner,models}),onSaved=vi.fn();
 const eligibility=vi.spyOn(agentWorkspace,'modelEligibility'),save=vi.spyOn(agentWorkspace,'saveModelPolicy').mockResolvedValue(owner);
 const render=()=>view(owner,onSaved);
 const opener=find<Parameters<typeof Button>[0]>(field(render(),label),Button);
 expect(opener.props.disabled).toBe(false);opener.props.onClick?.({} as never);
 eligibility.mockClear();
 const chooser=modal(render(),'选择已配置模型');
 expect(chooser.props.open).toBe(true);expect(renderToStaticMarkup(chooser)).toContain(label+' · 当前模型用途');
 expect(eligibility.mock.calls.every(([,value])=>value===purpose)).toBe(true);
 const selected=models.find(model=>model.id==='model-'+purpose)!;
 const radio=find<Parameters<typeof Radio>[0]>(chooser,Radio,props=>props.label===selected.name);
 expect(radio.props.disabled).toBe(false);radio.props.onChange?.({} as ChangeEvent<HTMLInputElement>);
 expect(button(modal(render(),'选择已配置模型'),'应用所选模型').props.disabled).toBe(false);
 click(modal(render(),'选择已配置模型'),'应用所选模型');
 expect(modal(render(),'选择已配置模型').props.open).toBe(false);
 click(render(),'测试当前策略');await flush();
 expect(save).toHaveBeenCalledExactlyOnceWith(owner,{...policy,[key]:selected.id});
 expect(onSaved).toHaveBeenCalledExactlyOnceWith();expect(navigate).toHaveBeenCalledExactlyOnceWith('/testing?agent=agent-example');
 expect({owner,models}).toEqual(original);
});

it('renders translated limits while preserving actual option values, numeric fields and policy serialization input',async()=>{
 const {owner,policy}=setup(),original=structuredClone(owner),save=vi.spyOn(agentWorkspace,'saveModelPolicy').mockResolvedValue(owner);
 const render=()=>view(owner),html=renderToStaticMarkup(render());
 for(const text of ['最大输出词元数','每分钟请求数','每分钟词元数','最大上下文词元数','每日词元数','平台策略','智能体模型策略','部署覆盖','向量模型随知识索引版本锁定','用量 / 配额 / 费用策略'])expect(html).toContain(text);
 expect(html).toContain('priority.raw（虚构）');expect(html).toContain('1.2.3');
 expect(options(field(render(),'数据位置')).map(option=>option.props.value)).toEqual(['local','cloud']);
 expect(options(field(render(),'云端回退')).map(option=>option.props.value)).toEqual(['false','true']);
 select(render(),'数据位置','cloud');select(render(),'云端回退','true');
 input(render(),'每分钟请求数','120');input(render(),'每分钟词元数','24000');input(render(),'最大输出词元数','4096');input(render(),'最大上下文词元数','16000');input(render(),'每日词元数','50000');
 click(render(),'测试当前策略');await flush();
 const expected:AgentModelPolicy={...policy,dataLocation:'cloud',cloudFallback:true,rpm:120,tpm:24000,output:4096,context:16000,dailyTokens:50000};
 expect(save).toHaveBeenCalledExactlyOnceWith(owner,expected);expect(JSON.stringify(save.mock.calls[0][1])).toBe(JSON.stringify(expected));expect(owner).toEqual(original);
});

it('preserves Published readonly guards and the index-owned model reference',()=>{
 const {owner,knowledge}=setup('Published'),original=structuredClone({owner,knowledge}),tree=view(owner),html=renderToStaticMarkup(tree);
 expect(html).toContain('当前智能体版本不可变；新策略只能保存到新的智能体草稿。');
 for(const label of ['快速模型','推理模型','视觉模型','重排模型','备用模型'])expect(find<Parameters<typeof Button>[0]>(field(tree,label),Button).props.disabled).toBe(true);
 for(const label of ['在测试环境运行','发布新版本','测试当前策略'])expect(button(tree,label).props.disabled).toBe(true);
 for(const label of ['每分钟请求数','每分钟词元数','每日词元数'])expect(find<Parameters<typeof Input>[0]>(field(tree,label),Input).props.readOnly).toBe(true);
 for(const label of ['数据位置','云端回退'])expect(find<Parameters<typeof Select>[0]>(field(tree,label),Select).props.disabled).toBe(true);
 find<Parameters<typeof Button>[0]>(field(tree,'向量模型'),Button).props.onClick?.({} as never);
 const index=modal(view(owner),'向量模型与索引重建');expect(index.props.open).toBe(true);
 expect(renderToStaticMarkup(index)).toContain(knowledge.name+' / 4.5.6');expect(renderToStaticMarkup(index)).toContain('完成前禁止切换智能体知识绑定');
 expect(button(index,'开始索引切换').props.disabled).toBe(true);click(index,'前往模型配置');
 expect(navigate).toHaveBeenCalledExactlyOnceWith('/settings/models');expect({owner,knowledge}).toEqual(original);
});

it('retains invalid numeric input and refuses to save while showing the translated correction dialog',async()=>{
 const {owner}=setup(),save=vi.spyOn(agentWorkspace,'saveModelPolicy').mockResolvedValue(owner),render=()=>view(owner);
 input(render(),'每分钟请求数','0');click(render(),'测试当前策略');await flush();
 const invalid=modal(render(),'模型额度校验错误');expect(invalid.props.open).toBe(true);
 expect(renderToStaticMarkup(invalid)).toContain('原有效策略与智能体版本保持不变');
 expect(field(invalid,'每分钟请求数').props.error).toBe('每分钟请求数必须为正整数');
 expect(find<Parameters<typeof Input>[0]>(field(invalid,'每分钟请求数'),Input).props.value).toBe(0);
 expect(save).not.toHaveBeenCalled();expect(navigate).not.toHaveBeenCalled();
 click(invalid,'返回修正策略');expect(navigate).toHaveBeenCalledExactlyOnceWith('/agents/agent-example/model-policy');
});

function deployments(owner:RecordModel,policy:AgentModelPolicy) {
 const snapshot=JSON.stringify(captureReleaseSnapshot(owner,Object.values(h.rows).flat()));
 const rows=['TEST','PROD','constructor','__proto__','toString','future_environment'].map(environment=>record('deployments','deployment-'+environment,{agent:owner.id,version:owner.fields.version,environment,snapshot,model_policy_snapshot:JSON.stringify(policy),model_policy_override:'{"concurrency":1}'},'Published'));
 rows.push(record('deployments','wrong-version',{...rows[0].fields,version:'0.0.1'},'Published'));
 h.rows.deployments=rows;return rows;
}
it('translates effective deployment environments without changing IDs, snapshot selection, source records or navigation',()=>{
 const {owner,policy}=setup(),rows=deployments(owner,policy),original=structuredClone({owner,rows});h.location+='?effective=1';
 const render=()=>view(owner),tree=render(),selectField=field(tree,'部署快照'),choices=options(selectField),html=renderToStaticMarkup(tree);
 expect(find<Parameters<typeof Select>[0]>(selectField,Select).props.value).toBe('deployment-PROD');
 expect(choices.map(option=>option.props.value)).toEqual(rows.slice(0,-1).map(row=>row.id));
 expect(renderToStaticMarkup(choices[0])).toContain(rows[0].name+' / 测试环境');expect(renderToStaticMarkup(choices[1])).toContain(rows[1].name+' / 生产环境');
 for(const unknown of ['constructor','__proto__','toString','future_environment'])expect(renderToStaticMarkup(choices.find(option=>option.props.value==='deployment-'+unknown))).toContain(' / '+unknown);
 for(const text of [' / 生效策略','平台默认 → 智能体模型策略 → 部署覆盖','智能体策略','推理能力验证','只能收紧智能体限制','每日词元数','智能体版本锁定模型策略与依赖快照'])expect(html).toContain(text);
 click(render(),'验证生效策略');expect(renderToStaticMarkup(render())).toContain('核对通过；没有修改部署');
 select(render(),'部署快照','deployment-TEST');expect(find<Parameters<typeof Select>[0]>(field(render(),'部署快照'),Select).props.value).toBe('deployment-TEST');
 expect(renderToStaticMarkup(render())).not.toContain('核对通过；没有修改部署');
 click(render(),'编辑部署覆盖');const override=modal(render(),'部署覆盖与强制边界');expect(override.props.open).toBe(true);expect(renderToStaticMarkup(override)).toContain('部署覆盖需在对应部署草稿中验证');
 click(override,'查看对应部署');expect(navigate).toHaveBeenLastCalledWith('/releases?deployment=deployment-TEST&policy=1');
 click(render(),'查看模型停用影响');expect(navigate).toHaveBeenLastCalledWith('/resources/dependencies?asset=model-Chat');
 expect({owner,rows}).toEqual(original);
});

it('renders model location/environment labels and raw unknown values without changing qualification',()=>{
 const {owner,models}=setup();
 for(const unknown of ['constructor','__proto__','toString','future_location'])models.push(record('models','model-'+unknown,{location:unknown,environment:unknown,verified_capabilities:'["Chat"]'}));
 const original=structuredClone(models),render=()=>view(owner);
 find<Parameters<typeof Button>[0]>(field(render(),'快速模型'),Button).props.onClick?.({} as never);
 const chooser=modal(render(),'选择已配置模型'),html=renderToStaticMarkup(chooser);
 expect(html).toContain('本地 · 生产环境 · 所需用途已验证，可选择');
 expect(html).toContain('云端 · 生产环境 · 当前策略禁止出云');expect(html).toContain('本地 · 测试环境 · 当前环境不允许');
 for(const unknown of ['constructor','__proto__','toString','future_location'])expect(html).toContain(unknown+' · '+unknown+' · 当前策略禁止出云');
 for(const id of ['model-cloud','model-test','model-Reasoning','model-constructor','model-__proto__','model-toString','model-future_location'])expect(find<Parameters<typeof Radio>[0]>(chooser,Radio,props=>props.label===id+'（虚构）').props.disabled).toBe(true);
 expect(models).toEqual(original);
});
