import {Children,isValidElement,type ChangeEvent,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {ModelGovernanceClient,type PolicyConfiguration} from '../data/model-governance';
import {Button,Field,Input,Select,Textarea} from '../ui/components';
import {RealModelPolicy} from './RealModelPolicy';

const h=vi.hoisted(()=>({capture:false,cursor:0,readCursor:0,states:[] as unknown[],reads:[] as unknown[]}));
vi.mock('react',async original=>{
 const actual=await original<typeof import('react')>();
 return {...actual,useCallback:(...args:Parameters<typeof actual.useCallback>)=>h.capture?args[0]:actual.useCallback(...args),useState:(initial:unknown)=>{
  if(!h.capture)return actual.useState(initial);const index=h.cursor++;if(!(index in h.states))h.states[index]=typeof initial==='function'?initial():initial;
  return [h.states[index],(next:unknown)=>{h.states[index]=typeof next==='function'?next(h.states[index]):next;}];
 },useSyncExternalStore:(...args:Parameters<typeof actual.useSyncExternalStore>)=>h.capture?args[1]():actual.useSyncExternalStore(...args)};
});
vi.mock('./RuntimeInteraction',()=>({useRuntimeRead:()=>({data:h.reads[h.readCursor++],loading:false,error:'',reload:vi.fn()})}));
vi.mock('./BusinessAgentShared',()=>({AgentTabs:()=>null}));
function view(agentId?:string){h.capture=true;h.cursor=0;h.readCursor=0;try{const outer=RealModelPolicy({agentId});return (outer.type as (props:typeof outer.props)=>ReactElement)(outer.props);}finally{h.capture=false;}}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...['children','actions'].flatMap(key=>elements(child.props[key] as ReactNode))]:[]);}
function find<T>(node:ReactNode,type:unknown,match:(props:T)=>boolean=()=>true):ReactElement<T>{const result=elements(node).find(item=>item.type===type&&match(item.props as T));if(!result)throw new Error('Expected control missing');return result as ReactElement<T>;}
const field=(node:ReactNode,label:string)=>find<Parameters<typeof Field>[0]>(node,Field,p=>p.label===label);
function optionPairs(node:ReactNode){return Children.toArray(find<Parameters<typeof Select>[0]>(node,Select).props.children).filter(isValidElement<{value:string;children:ReactNode}>).map(option=>[option.props.value,option.props.children]);}
beforeEach(()=>{h.capture=false;h.cursor=0;h.readCursor=0;h.states=[];h.reads=[{models:[],policies:[]},undefined,[]];});
afterEach(()=>vi.restoreAllMocks());

it('translates pool, environment and money labels while saving the original keys, units and values',async()=>{
 const save=vi.spyOn(ModelGovernanceClient.prototype,'save').mockResolvedValue({id:'policy-raw',revision:1} as never);
 expect(optionPairs(field(view(),'资源池'))).toEqual([['platform_ai','平台人工智能资源池'],['agent_runtime','智能体运行资源池']]);
 expect(optionPairs(field(view(),'运行环境'))).toEqual([['TEST','测试环境'],['PROD','生产环境']]);
 find<Parameters<typeof Select>[0]>(field(view(),'运行环境'),Select).props.onChange?.({target:{value:'PROD'}} as ChangeEvent<HTMLSelectElement>);
 for(const [label,value] of [['每日金额预算 金额','0.125000'],['每日金额预算 币种','cny']] as const)find<Parameters<typeof Input>[0]>(view(),Input,p=>p['aria-label']===label).props.onChange?.({target:{value}} as ChangeEvent<HTMLInputElement>);
 find<Parameters<typeof Textarea>[0]>(field(view(),'修订说明'),Textarea).props.onChange?.({target:{value:'显示回归（虚构）'}} as ChangeEvent<HTMLTextAreaElement>);
 const tree=view(),html=renderToStaticMarkup(tree);for(const text of ['每分钟词元','输出词元上限','上下文词元上限','每日词元上限','平台 → 智能体 → 部署 / 渠道'])expect(html).toContain(text);
 await find<Parameters<typeof Button>[0]>(tree,Button,p=>p.children==='保存平台策略').props.onClick?.({} as never);
 expect(save).toHaveBeenCalledExactlyOnceWith('model-policies',{name:'平台模型策略',scope:'platform',pool:'platform_ai',environment:'PROD',agent_id:null,parent_policy:null,bindings:{},limits:{daily_money:{amount:'0.125000',currency:'CNY'}},data_location:'cloud',cloud_fallback:false},'显示回归（虚构）',undefined);
});

it('keeps stored custom names and exact model and parent references through translated Agent controls',()=>{
 const agentId='agent-raw',config:PolicyConfiguration={name:'Custom Agent policy（虚构）',scope:'agent',pool:'agent_runtime',environment:'TEST',agent_id:agentId,parent_policy:{resource_id:'parent-raw',version:'3'},bindings:{fast:{resource_id:'model-raw',version:'7'}},limits:{},data_location:'cloud',cloud_fallback:false};
 const policy={id:'policy-raw',revision:4,configuration:config};h.reads=[{agent:{configuration:{name:'Custom Agent（虚构）',model_policy:{resource_id:'assembly-raw',version:'2'}}},models:[{id:'model-raw',revision:7,configuration:{name:'Custom Chat（虚构）',environment:'TEST'},disabled:false}],policies:[policy,{id:'parent-raw',revision:3,configuration:{name:'Parent policy（虚构）',scope:'platform',pool:'agent_runtime',environment:'TEST',agent_id:null}}]},undefined,[]];
 const before=structuredClone(h.reads),save=vi.spyOn(ModelGovernanceClient.prototype,'save').mockResolvedValue({id:'policy-raw',revision:5} as never),tree=view(agentId),html=renderToStaticMarkup(tree);
 expect(html).toContain('智能体模型路由');expect(html).toContain('智能体当前装配引用：assembly-raw@2');expect(html).toContain('Custom Agent（虚构）');
 expect(optionPairs(field(tree,'快速模型')).map(([value])=>value)).toEqual(['','model-raw@7']);expect(find<Parameters<typeof Select>[0]>(field(tree,'精确平台父策略'),Select).props.value).toBe('parent-raw@3');
 find<Parameters<typeof Textarea>[0]>(field(tree,'修订说明'),Textarea).props.onChange?.({target:{value:'原值验证（虚构）'}} as ChangeEvent<HTMLTextAreaElement>);
 find<Parameters<typeof Button>[0]>(view(agentId),Button,p=>p.children==='保存策略').props.onClick?.({} as never);
 expect(save).toHaveBeenCalledExactlyOnceWith('model-policies',config,'原值验证（虚构）',policy);expect(h.reads).toEqual(before);
});

it('renders bounded constraint explanations with own-property fallback and preserves projection codes',()=>{
 h.reads=[{models:[],policies:[]},{revision:2,parent_policy:null,limits:{daily_tokens:99,daily_money:{amount:'1.50',currency:'CNY'}},reasons:['limits_incomplete','future_constraint','constructor','__proto__']},[]];
 const before=structuredClone(h.reads),html=renderToStaticMarkup(view());
 for(const text of ['超时或每日词元上限未配置','每日词元上限','1.50 CNY','尚未满足的配置条件（错误码：future_constraint）','尚未满足的配置条件（错误码：constructor）','尚未满足的配置条件（错误码：__proto__）'])expect(html).toContain(text);
 expect(h.reads).toEqual(before);
});

const agentDefault=(status='set',registryId:string|null='model-raw')=>({items:[
 {purpose:'business_analysis',registry_id:null,model_name:null,type_required:'Chat',status:'unset',revision:0},
 {purpose:'agent_default',registry_id:registryId,model_name:registryId?'Chat（虚构）':null,type_required:'Chat',status,revision:registryId?1:0},
 {purpose:'knowledge_embedding',registry_id:null,model_name:null,type_required:'Embedding',status:'unset',revision:0},
 {purpose:'knowledge_rerank',registry_id:null,model_name:null,type_required:'Reranker',status:'unset',revision:0}]});
const agentChat={id:'model-raw',revision:7,configuration:{name:'Chat（虚构）',environment:'TEST',type:'Chat'},disabled:false};
const agentRead=(defaults:unknown,model:unknown=agentChat)=>({agent:{configuration:{name:'Agent（虚构）'}},models:[model],policies:[],defaults});

it('prefills the fast binding from an eligible agent default on a new agent policy',()=>{
 h.reads=[agentRead(agentDefault()),undefined,[]];
 const tree=view('agent-raw');
 expect(find<Parameters<typeof Select>[0]>(field(tree,'快速模型'),Select).props.value).toBe('model-raw@7');
});

it.each([
 ['absent defaults',undefined,agentChat],
 ['unset default',agentDefault('unset',null),agentChat],
 ['unavailable default',agentDefault('unavailable'),agentChat],
 ['disabled model',agentDefault(),{...agentChat,disabled:true}],
 ['non-chat model',agentDefault(),{...agentChat,configuration:{...agentChat.configuration,type:'Embedding'}}],
 ['non-test model',agentDefault(),{...agentChat,configuration:{...agentChat.configuration,environment:'PROD'}}],
] as const)('keeps the fast binding empty when the agent default is %s',(_label,defaults,model)=>{
 h.reads=[agentRead(defaults,model??agentChat),undefined,[]];
 const tree=view('agent-raw');
 expect(find<Parameters<typeof Select>[0]>(field(tree,'快速模型'),Select).props.value).toBe('');
});
