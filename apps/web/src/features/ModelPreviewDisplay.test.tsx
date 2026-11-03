import { Children, isValidElement, type ChangeEvent, type ReactElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import type { Module, RecordModel } from '../data/contracts';
import { platform } from '../data/service';
import * as system from '../data/system-admin';
import { Button, Field, Input, Pagination, Select, Table } from '../ui/components';
import { ModelDraftVerification } from './ModelDraftVerification';
import { ModelGatewayStatus } from './ModelGatewayStatus';
import { ModelRegistryView } from './ModelRegistryView';
import { ModelVerification } from './ModelVerification';
import { ModelCredentialPicker } from './ModelCredentialPicker';
import { Models, ModelPolicy } from './System';

const h=vi.hoisted(()=>({capture:false,cursor:0,states:[] as unknown[],rows:{} as Partial<Record<Module,RecordModel[]>>}));
vi.mock('react',async original=>{
 const actual=await original<typeof import('react')>();
 return {...actual,useEffect:(...args:Parameters<typeof actual.useEffect>)=>{if(!h.capture)actual.useEffect(...args);},useState:(initial:unknown)=>{
  if(!h.capture)return actual.useState(initial);
  const index=h.cursor++;if(!(index in h.states))h.states[index]=typeof initial==='function'?initial():initial;
  return [h.states[index],(next:unknown)=>{h.states[index]=typeof next==='function'?next(h.states[index]):next;}];
 }};
});
vi.mock('../data/hooks',()=>({useRecords:(module:Module)=>({rows:h.rows[module]??[],loading:false,error:'',reload:vi.fn()})}));
vi.mock('../ui/router',async original=>({...await original<typeof import('../ui/router')>(),useLocation:()=>'/settings/models'}));
function record(module:Module,id:string,fields:RecordModel['fields']={},status='enabled'):RecordModel{return {module,id,name:id+'（虚构）',description:'模型显示回归（虚构）',status,revision:2,updatedAt:'2026-10-18T00:00:00Z',source:'mock',fields,links:[]};}
function model(id='model-example'){return record('models',id,{type:'Chat',provider:'OpenAI-compatible',model_id:'custom-model-id',endpoint:'https://adapter.example.test/v1',credential_ref:'credential://demo/custom',environment:'TEST',location:'local',context:8192,health:'healthy',verified_capabilities:'["Chat","Embedding","Rerank"]'});}
function capture(render:()=>ReactElement){h.capture=true;h.cursor=0;try{return render();}finally{h.capture=false;}}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...['children','footer','actions'].flatMap(key=>elements(child.props[key] as ReactNode))]:[]);}
function find<T>(node:ReactNode,type:unknown,match:(props:T)=>boolean=()=>true):ReactElement<T>{const result=elements(node).find(element=>element.type===type&&match(element.props as T));if(!result)throw new Error('Expected actual component was not rendered');return result as ReactElement<T>;}
const field=(node:ReactNode,label:string)=>find<Parameters<typeof Field>[0]>(node,Field,props=>props.label===label);
const button=(node:ReactNode,label:string)=>find<Parameters<typeof Button>[0]>(node,Button,props=>props.children===label);
function click(node:ReactNode,label:string){return button(node,label).props.onClick?.({} as never);}
function preview(){return capture(()=>{const outer=Models({actorId:'u1'});return (outer.type as (props:typeof outer.props)=>ReactElement)(outer.props);});}
function policy(){return capture(()=>{const outer=ModelPolicy();return (outer.type as (props:typeof outer.props)=>ReactElement)(outer.props);});}
function options(node:ReactNode){return Children.toArray(find<Parameters<typeof Select>[0]>(node,Select).props.children).filter(isValidElement<{value:string;children:ReactNode}>);}
beforeEach(()=>{h.capture=false;h.cursor=0;h.states=[];h.rows={};vi.spyOn(platform,'modeFor').mockReturnValue('mock');});
afterEach(()=>vi.restoreAllMocks());

it('localizes the model editor while preserving raw option values, custom fields and saved draft input',async()=>{
 const row=model(),original=structuredClone(row);h.rows.models=[row];const save=vi.spyOn(system,'saveModelDraft').mockResolvedValue(row);
 click(preview(),'新增模型');let tree=preview();
 expect(options(field(tree,'模型类型')).map(option=>[option.props.value,option.props.children])).toEqual([['Chat','对话 / 推理'],['Embedding','文本向量'],['Vision','多模态 / 视觉'],['Reranker','检索重排']]);
 expect(options(field(tree,'运行环境')).map(option=>option.props.value)).toEqual(['TEST','PROD']);expect(options(field(tree,'部署位置')).map(option=>option.props.value)).toEqual(['local','cloud']);
 expect(options(field(tree,'服务提供方 / 兼容协议')).map(option=>option.props.children)).toEqual(['OpenAI-compatible']);
 for(const [label,value] of [['显示名称','Custom Chat（虚构）'],['模型 ID','raw-Chat'],['基础地址','https://custom.example.test/v1']] as const)find<Parameters<typeof Input>[0]>(field(preview(),label),Input).props.onChange?.({target:{value}} as ChangeEvent<HTMLInputElement>);
 find<Parameters<typeof Select>[0]>(field(preview(),'模型类型'),Select).props.onChange?.({target:{value:'Embedding'}} as ChangeEvent<HTMLSelectElement>);
 tree=preview();expect(renderToStaticMarkup(tree)).toContain('API 密钥');await click(tree,'保存到模型列表');
 expect(save).toHaveBeenCalledExactlyOnceWith({name:'Custom Chat（虚构）',fields:{type:'Embedding',provider:'OpenAI-compatible',location:'local',environment:'TEST',claimed_capabilities:'[]',model_id:'raw-Chat',endpoint:'https://custom.example.test/v1'}},undefined,platform,'u1');expect(row).toEqual(original);
});

it('keeps model capability search, filters, pagination, metrics and exact row selection unchanged',()=>{
 const rows=Array.from({length:12},(_,index)=>({...model('model-'+index),fields:{...model().fields,type:index===11?'Embedding':'Chat'}})),original=structuredClone(rows),onSelect=vi.fn();
 const props={records:rows,loading:false,error:'',onReload:vi.fn(),selected:rows[0],onSelect,onTest:vi.fn(),onEdit:vi.fn(),onImpact:vi.fn(),onSynchronize:vi.fn(),busy:false};
 h.states=['','','',1,{},false,''];const view=()=>capture(()=>ModelRegistryView(props));let tree=view();
 const table=()=>find<Parameters<typeof Table<RecordModel>>[0]>(view(),Table),pagination=()=>find<Parameters<typeof Pagination>[0]>(view(),Pagination);
 const html=renderToStaticMarkup(tree);for(const text of ['模型 ID','基础地址','凭据标识（掩码）','大语言模型','8,192 词元','对话生成 / 文本向量 / 检索重排'])expect(html).toContain(text);
 expect(table().props.rows).toEqual(rows.slice(0,10));expect(pagination().props.count).toBe(12);pagination().props.onChange(2);expect(table().props.rows).toEqual(rows.slice(10));
 find<Parameters<typeof Input>[0]>(tree,Input,props=>props['aria-label']==='搜索模型').props.onChange?.({target:{value:'文本向量'}} as ChangeEvent<HTMLInputElement>);expect(pagination().props.page).toBe(1);expect(pagination().props.count).toBe(12);
 tree=view();const types=find<Parameters<typeof Select>[0]>(tree,Select,props=>props['aria-label']==='模型类型');expect(Children.toArray(types.props.children).filter(isValidElement<{value:string}>).map(option=>option.props.value)).toEqual(['','Chat','Embedding','Vision','Reranker']);types.props.onChange?.({target:{value:'Embedding'}} as ChangeEvent<HTMLSelectElement>);
 expect(table().props.rows).toEqual([rows[11]]);table().props.onRowSelect?.(rows[11]);expect(onSelect).toHaveBeenCalledExactlyOnceWith(rows[11].id);expect(rows).toEqual(original);
});

it('renders reference lifecycle and unknown display values without changing claims or reference identity',()=>{
 const row=model(),reference=record('agents','custom-Agent',{},'Published');row.fields.verified_capabilities='[]';row.fields.claimed_capabilities='["Vision","constructor","__proto__"]';row.fields.location='future-location';row.fields.environment='future-environment';const original=structuredClone({row,reference});
 h.states=['','','',1,{[row.id]:[reference]},false,''];const html=renderToStaticMarkup(capture(()=>ModelRegistryView({records:[row],loading:false,error:'',onReload:vi.fn(),selected:row,onSelect:vi.fn(),onTest:vi.fn(),onEdit:vi.fn(),onImpact:vi.fn(),onSynchronize:vi.fn(),busy:false})));
 for(const text of ['声明：视觉理解 / constructor / __proto__','没有已验证能力','future-location / future-environment','custom-Agent（虚构）','已发布','/agents/custom-Agent/model-policy'])expect(html).toContain(text);expect({row,reference}).toEqual(original);
});

it('shows translated verification evidence while retaining the original capability and environment values',()=>{
 const row=model(),original=structuredClone(row);h.states=[row,'passed',false,''];const saved=renderToStaticMarkup(capture(()=>ModelVerification({model:row,actorId:'u1',onClose:vi.fn(),onSaved:vi.fn()})));
 for(const text of ['服务提供方 / 兼容协议','测试环境','本地','对话生成 · 通过','文本向量 · 通过','检索重排 · 通过','凭据引用'])expect(saved).toContain(text);
 const input={name:row.name,fields:row.fields},result:system.ModelConnectionPreview={input,health:'healthy',capabilities:['Chat','Embedding'],evidence:[{stage:'能力探测',status:'passed',detail:'仅合成证据'}],evidenceKind:'synthetic-preview',checkedAt:row.updatedAt};
 h.states=[result,'',0,false];const draft=renderToStaticMarkup(capture(()=>ModelDraftVerification({input,actorId:'u1',onReturn:vi.fn()})));for(const text of ['用途能力：对话生成 / 文本向量','证据来源：合成预览','>通过</span>','未创建模型记录'])expect(draft).toContain(text);expect(result.capabilities).toEqual(['Chat','Embedding']);expect(row).toEqual(original);
});

it('translates platform policy option descriptions without changing task keys, capability eligibility or selected IDs',()=>{
 const row=model();row.fields.verified_capabilities=JSON.stringify(['Reasoning','StructuredOutput','Vision']);h.rows.models=[row];h.rows.policies=[record('policies','policy',{scope:'platform',...Object.fromEntries(system.modelTasks.map(([key])=>[key,row.id]))})];
 const original=structuredClone(h.rows),tree=policy(),html=renderToStaticMarkup(tree);for(const text of ['选择已验证 推理 模型','选择已验证 结构化输出 模型','本地 / 测试环境','平台 → 环境 → 业务 / 智能体 → 部署 / 渠道','选择已验证的模型'])expect(html).toContain(text);
 for(const [,label] of system.modelTasks)expect(options(field(tree,label)).map(option=>option.props.value)).toEqual(['',row.id]);expect(h.rows).toEqual(original);
});

it('localizes gateway preview state and credential help without altering retained synchronization or credential references',()=>{
 const row=model(),history=record('revisions','sync-raw',{kind:'gateway-synchronization',count:1},'Previewed');h.rows={models:[row],revisions:[history]};const original=structuredClone(h.rows);
 expect(renderToStaticMarkup(<ModelGatewayStatus/>)).toContain('已预览');expect(renderToStaticMarkup(<ModelGatewayStatus/>)).toContain('模型注册表');
 const html=renderToStaticMarkup(<ModelCredentialPicker name={row.name} provider="OpenAI-compatible" environment="TEST" actorId="u1" currentReference="credential://demo/custom" onCancel={vi.fn()} onSelect={vi.fn()}/>);expect(html).toContain('选择已有凭据引用');expect(html).not.toContain('仅保存凭据 ID 与引用');expect(h.rows).toEqual(original);
});
