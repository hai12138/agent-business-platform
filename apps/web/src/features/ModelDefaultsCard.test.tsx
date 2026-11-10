import {Children,isValidElement,type ChangeEvent,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {DataError} from '../data/contracts';
import {ModelDefaultsClient,type ModelDefaultItem,type ModelDefaults} from '../data/model-defaults';
import type {MetadataRecord,ModelConfiguration} from '../data/model-governance';
import type {ModelConnectionStatus} from '../data/model-connection-status';
import {Button,Field,Select} from '../ui/components';
import {ModelDefaultsCard} from './ModelDefaultsCard';

const h=vi.hoisted(()=>({capture:false,cursor:0,readCursor:0,states:[] as unknown[],effects:[] as (()=>void)[],cleanups:[] as (()=>void)[],reads:[] as unknown[],reload:vi.fn()}));
vi.mock('react',async original=>{
 const actual=await original<typeof import('react')>();
 return {...actual,useCallback:(...args:Parameters<typeof actual.useCallback>)=>h.capture?args[0]:actual.useCallback(...args),
  useState:(initial:unknown)=>{if(!h.capture)return actual.useState(initial);const index=h.cursor++;if(!(index in h.states))h.states[index]=typeof initial==='function'?initial():initial;return [h.states[index],(next:unknown)=>{h.states[index]=typeof next==='function'?next(h.states[index]):next;}];},
  useSyncExternalStore:(...args:Parameters<typeof actual.useSyncExternalStore>)=>h.capture?args[1]():actual.useSyncExternalStore(...args),
  useEffect:(effect:()=>void|(()=>void),deps:unknown[])=>{if(!h.capture)return actual.useEffect(effect,deps);const index=h.cursor++,old=h.states[index] as unknown[]|undefined;if(!old||deps.some((value,i)=>!Object.is(value,old[i]))){h.states[index]=deps;h.effects.push(()=>{h.cleanups[index]?.();const cleanup=effect();h.cleanups[index]=cleanup??(()=>undefined);});}},
 };
});
vi.mock('./RuntimeInteraction',()=>({useRuntimeRead:()=>{const entry=h.reads[h.readCursor++];return entry&&typeof entry==='object'&&'__readError' in entry?{data:undefined,loading:false,error:String((entry as {__readError:unknown}).__readError),reload:h.reload}:{data:entry,loading:false,error:'',reload:h.reload};}}));

const modelA='a8870000-0000-4000-8000-00000000000a',modelB='a8870000-0000-4000-8000-00000000000b';
const item=(over:Partial<ModelDefaultItem>):ModelDefaultItem=>({purpose:'business_analysis',registry_id:modelA,model_name:'Chat（虚构）',type_required:'Chat',status:'set',revision:1,...over});
const defaults=(...items:ModelDefaultItem[]):ModelDefaults=>({items});
const full=()=>defaults(
 item({}),
 item({purpose:'agent_default',registry_id:null,model_name:null,type_required:'Chat',status:'unset',revision:0}),
 item({purpose:'knowledge_embedding',registry_id:modelB,model_name:'向量（虚构）',type_required:'Embedding'}),
 item({purpose:'knowledge_rerank',registry_id:null,model_name:null,type_required:'Reranker',status:'unset',revision:0}));
const registry=(id:string,type:'Chat'|'Embedding'|'Reranker',name:string)=>({id,revision:3,disabled:false,configuration:{name,provider:'synthetic',model_id:name,endpoint:'https://model.example.test/v1',type,location:'cloud',environment:'TEST',credential_reference:null}}) as unknown as MetadataRecord<ModelConfiguration>;
const models=[registry(modelA,'Chat','Chat（虚构）'),registry(modelB,'Embedding','向量（虚构）')];
const readError=(message:string)=>({__readError:message});
async function flush(){for(let i=0;i<20;i++)await Promise.resolve();}

function view(reads:unknown[],props?:{models?:typeof models;connections?:Record<string,ModelConnectionStatus>}){
 h.capture=true;h.cursor=0;h.readCursor=0;h.reads=reads;
 try{
  const outer=ModelDefaultsCard({models:props?.models??models,connections:props?.connections??{}});
  const node=(outer.type as (props:typeof outer.props)=>ReactElement)(outer.props);
  for(const effect of h.effects.splice(0))effect();
  return node;
 }finally{h.capture=false;}
}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...['children','actions'].flatMap(key=>elements(child.props[key] as ReactNode))]:[]);}
function find<T>(node:ReactNode,type:unknown,match:(props:T)=>boolean=()=>true):ReactElement<T>{const result=elements(node).find(item=>item.type===type&&match(item.props as T));if(!result)throw new Error('Expected control missing');return result as ReactElement<T>};
const field=(node:ReactNode,label:string)=>find<Parameters<typeof Field>[0]>(node,Field,p=>p.label===label);
const rowSelect=(node:ReactNode,label:string)=>find<Parameters<typeof Select>[0]>(field(node,label),Select);
const saveButtons=(node:ReactNode)=>elements(node).filter(item=>item.type===Button&&item.props.children==='保存') as ReactElement<{onClick?:(event?:unknown)=>void}>[];

beforeEach(()=>{h.capture=false;h.cursor=0;h.readCursor=0;h.states=[];h.effects=[];h.cleanups=[];h.reads=[];vi.clearAllMocks();});
afterEach(()=>{for(const cleanup of h.cleanups)cleanup?.();vi.restoreAllMocks();});

it('renders four purpose rows with current selections and connection status',()=>{
 const tree=view([full(),true],{connections:{[modelA]:{status:'passed',message:'连接已通过（虚构）'}}});
 const html=renderToStaticMarkup(tree);
 for(const label of ['业务分析','智能体默认模型（新建智能体默认使用）','知识库向量','知识库重排'])expect(html).toContain(label);
 expect(rowSelect(tree,'业务分析').props.value).toBe(modelA);
 expect(rowSelect(tree,'知识库向量').props.value).toBe(modelB);
 expect(rowSelect(tree,'智能体默认模型（新建智能体默认使用）').props.value).toBe('');
 expect(html).toContain('连接状态：连接已通过（虚构）');
 expect(html).not.toContain('当前账号只有查看权限');
});

it('saves a changed selection with the optimistic revision',async()=>{
 const save=vi.spyOn(ModelDefaultsClient.prototype,'save').mockResolvedValue(item({revision:2}));
 const data=full(),tree=view([data,true]);
 rowSelect(tree,'业务分析').props.onChange?.({target:{value:modelB}} as ChangeEvent<HTMLSelectElement>);
 saveButtons(view([data,true]))[0].props.onClick?.({} as never);await flush();
 expect(save).toHaveBeenCalledExactlyOnceWith('business_analysis',modelB,1);
});

it('shows the conflict notice and reloads on 409',async()=>{
 vi.spyOn(ModelDefaultsClient.prototype,'save').mockRejectedValue(new DataError('conflict','revision conflict'));
 const data=full(),tree=view([data,true]);
 rowSelect(tree,'业务分析').props.onChange?.({target:{value:modelB}} as ChangeEvent<HTMLSelectElement>);
 saveButtons(view([data,true]))[0].props.onClick?.({} as never);await flush();
 const html=renderToStaticMarkup(view([data,true]));
 expect(html).toContain('默认模型已被其他操作更新');
 expect(h.reload).toHaveBeenCalled();
});

it('marks an unavailable default in amber and keeps it selectable',()=>{
 const tree=view([defaults(item({status:'unavailable'}),item({purpose:'agent_default',registry_id:null,model_name:null,type_required:'Chat',status:'unset',revision:0}),item({purpose:'knowledge_embedding',registry_id:null,model_name:null,type_required:'Embedding',status:'unset',revision:0}),item({purpose:'knowledge_rerank',registry_id:null,model_name:null,type_required:'Reranker',status:'unset',revision:0})),true]);
 const html=renderToStaticMarkup(tree);
 expect(html).toContain('默认模型已不可用，请重新选择');
 expect(rowSelect(tree,'业务分析').props.value).toBe(modelA);
});

it('is read-only without the update grant',()=>{
 const tree=view([full(),false]);
 const html=renderToStaticMarkup(tree);
 expect(html).toContain('当前账号只有查看权限');
 expect(rowSelect(tree,'业务分析').props.disabled).toBe(true);
 expect(saveButtons(tree)).toHaveLength(0);
});

it('surfaces a defaults read failure inside the card only',()=>{
 const tree=view([readError('读取失败（虚构）'),true]);
 const html=renderToStaticMarkup(tree);
 expect(html).toContain('读取失败（虚构）');
});
