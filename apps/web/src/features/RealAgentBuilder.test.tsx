import { Children, isValidElement, type ChangeEvent, type ReactElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { accessToken } from '../data/access';
import { AgentAssemblyClient, type AgentBusinessCapability, type AgentBusinessGroup, type AgentDraft, type FrozenAgentVersion } from '../data/agent-assembly';
import { Button, Checkbox, Modal } from '../ui/components';
import { navigate } from '../ui/router';
import { RealAgentBuilder } from './RealAgentBuilder';

const h=vi.hoisted(()=>({capture:false,cursor:0,slots:[] as unknown[],effects:[] as (()=>void|(()=>void))[]}));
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
const uuid=(index:number)=>'a5310000-0000-4000-8000-'+String(index).padStart(12,'0');
const id=uuid(1),actor=uuid(2),digest='ab'.repeat(32);
function capability(index:number,kind:AgentBusinessCapability['kind']):AgentBusinessCapability{return {publicationId:uuid(index),candidateId:uuid(index+100),capabilityId:uuid(index+200),name:kind+' 用户能力（虚构）',kind,version:'cap.raw.'+index,operation:kind==='Query'?'instances':'start',semantics:'原语义（虚构）',sideEffects:'原副作用（虚构）',inputFields:[uuid(900)],outputFields:[uuid(901)],selectable:true};}
function group(index:number,caps:AgentBusinessCapability[],selectable=true):AgentBusinessGroup{const businessId=uuid(index),versionId=uuid(index+10);return {key:businessId+':'+versionId,businessId,versionId,hash:digest,revision:4,name:'Business '+index+'（虚构）',purpose:'原用途（虚构）',selectable,capabilities:caps};}
function fixture(){
 const groups=[group(10,[capability(1000,'Query'),capability(1001,'Action')]),group(11,[capability(1002,'Query')]),group(12,[capability(1003,'Action')],false)];
 const draft:AgentDraft={id,revision:7,created_by:actor,created_at:'2026-10-17T00:00:00Z',updated_at:'2026-10-17T01:00:00Z',configuration:{name:'Agent 用户名称（虚构）',description:'原描述（虚构）',instruction:'Do not translate this instruction（虚构）',model_policy:{resource_id:uuid(30),version:'policy.raw.1'},publication_ids:groups[0].capabilities.map(cap=>cap.publicationId),extra_knowledge:[{resource_id:uuid(31),version:'knowledge.raw.2'}],channel_intent:['web','h5'],router:{mode:'authorized_intent',ambiguous:'clarify',no_match:'clarify'}}};
 return {draft,groups};
}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...['children','footer','actions'].flatMap(key=>elements(child.props[key] as ReactNode))]:[]);}
function find<T>(node:ReactNode,type:unknown,match:(props:T)=>boolean=()=>true):ReactElement<T>{const found=elements(node).find(element=>element.type===type&&match(element.props as T));if(!found)throw new Error('Expected actual component was not rendered');return found as ReactElement<T>;}
function view(){h.capture=true;h.cursor=0;h.effects=[];try{const session=RealAgentBuilder({id}) as ReactElement<{id:string;generation:number}>;return (session.type as (props:typeof session.props)=>ReactNode)(session.props);}finally{h.capture=false;}}
const button=(node:ReactNode,label:string)=>find<Parameters<typeof Button>[0]>(node,Button,props=>props.children===label);
const dialog=(node:ReactNode)=>find<Parameters<typeof Modal>[0]>(node,Modal,props=>props.title==='选择业务与版本');
function click(node:ReactNode,label:string){button(node,label).props.onClick?.({} as never);}
function check(node:ReactNode,group:AgentBusinessGroup,checked:boolean){find<Parameters<typeof Checkbox>[0]>(node,Checkbox,props=>props.label===group.name+' / '+group.versionId+' · '+group.capabilities.length+' 项能力').props.onChange?.({target:{checked}} as ChangeEvent<HTMLInputElement>);}
async function flush(){for(let index=0;index<12;index++)await Promise.resolve();}
function deferred<T>(){let resolve!:(value:T)=>void;return {promise:new Promise<T>(done=>{resolve=done;}),resolve:(value:T)=>resolve(value)};}
async function loaded(draft:AgentDraft,groups:AgentBusinessGroup[]){vi.spyOn(AgentAssemblyClient.prototype,'get').mockResolvedValue(draft);vi.spyOn(AgentAssemblyClient.prototype,'businesses').mockResolvedValue(groups);vi.spyOn(AgentAssemblyClient.prototype,'exactBusinesses').mockImplementation(async exact=>[...exact]);view();h.effects.forEach(effect=>effect());await flush();return view();}
beforeEach(()=>{h.capture=false;h.cursor=0;h.slots=[];h.effects=[];vi.mocked(navigate).mockClear();accessToken.accept('synthetic-builder-only',600);vi.stubGlobal('location',{search:''});});
afterEach(()=>{vi.restoreAllMocks();vi.unstubAllGlobals();accessToken.clear();});

it('renders translated assembly facts and capability kinds while preserving user instructions and exact source values',async()=>{
 const {draft,groups}=fixture(),original=structuredClone({draft,groups}),html=renderToStaticMarkup(await loaded(draft,groups));
 for(const expected of ['装配已发布业务与知识。','业务 / 能力选择','冻结用于测试','知识与模型','交互指令','选择知识库','选择模型','补充知识需通过版本与访问验证','装配检查','业务必需知识由源业务管理','草稿修订','个业务版本'])expect(html).toContain(expected);
 for(const capability of groups[0].capabilities)expect(html).toContain(capability.name+' · '+(capability.kind==='Query'?'查询':'操作'));
 for(const raw of [draft.configuration.name,draft.configuration.instruction,groups[0].versionId,])expect(html).toContain(raw);
 for(const gone of ['模型策略 ID','知识资源 ID','交互与固定引用'])expect(html).not.toContain(gone);
 expect({draft,groups}).toEqual(original);
});

it('cancels without saving and applies original group keys, publication IDs and revision from real translated controls',async()=>{
 const {draft,groups}=fixture(),original=structuredClone({draft,groups});await loaded(draft,groups);
 const choose=vi.spyOn(AgentAssemblyClient.prototype,'selectBusinesses'),save=vi.spyOn(AgentAssemblyClient.prototype,'save').mockImplementation(async(_id,_revision,configuration)=>({...draft,revision:8,configuration}));
 click(view(),'添加已有业务');let chooser=dialog(view());expect(chooser.props.open).toBe(true);
 expect(renderToStaticMarkup(chooser)).toContain("选择已发布业务与版本。");
 expect(find<Parameters<typeof Checkbox>[0]>(chooser,Checkbox,props=>props.label.startsWith(groups[2].name)).props.disabled).toBe(true);
 check(chooser,groups[0],false);check(dialog(view()),groups[1],true);click(dialog(view()),'取消');expect(save).not.toHaveBeenCalled();expect(choose).not.toHaveBeenCalled();
 click(view(),'添加已有业务');chooser=dialog(view());expect(find<Parameters<typeof Checkbox>[0]>(chooser,Checkbox,props=>props.label.startsWith(groups[0].name)).props.checked).toBe(true);
 check(chooser,groups[0],false);check(dialog(view()),groups[1],true);click(dialog(view()),'应用业务选择');await flush();
 expect(choose).toHaveBeenCalledExactlyOnceWith(draft.configuration,groups,[groups[1].key]);
 expect(save).toHaveBeenCalledExactlyOnceWith(id,7,{...draft.configuration,publication_ids:[groups[1].capabilities[0].publicationId]});
 expect(dialog(view()).props.open).toBe(false);expect(renderToStaticMarkup(view())).toContain('已保存当前修订');expect({draft,groups}).toEqual(original);
});

it('preserves unknown references and blocks changing the assembly until the complete catalogue is read',async()=>{
 const {draft,groups}=fixture();draft.configuration.publication_ids.push(uuid(999));const original=structuredClone(draft);
 const save=vi.spyOn(AgentAssemblyClient.prototype,'save').mockResolvedValue({...draft,revision:8});await loaded(draft,groups);click(view(),'添加已有业务');
 expect(button(dialog(view()),'应用业务选择').props.disabled).toBe(true);click(dialog(view()),'应用业务选择');await flush();
 expect(save).not.toHaveBeenCalled();expect(renderToStaticMarkup(view())).toContain('不会静默移除未知引用');
 click(dialog(view()),'取消');click(view(),'保存草稿');await flush();expect(save).toHaveBeenCalledExactlyOnceWith(id,7,draft.configuration);expect(draft).toEqual(original);
});

it.each(['publications','model','channel'] as const)('retains the %s freeze prerequisite with a translated action',async missing=>{
 const {draft,groups}=fixture();
 // no target at all: no business, 问数 model, data space or knowledge base (a knowledge-only agent is valid)
 if(missing==='publications'){draft.configuration.publication_ids=[];draft.configuration.extra_knowledge=[];}
 if(missing==='model')draft.configuration.model_policy=null;
 if(missing==='channel')draft.configuration.channel_intent=[];
 const freeze=vi.spyOn(AgentAssemblyClient.prototype,'freeze');const tree=await loaded(draft,groups);
 expect(button(tree,'冻结用于测试').props.disabled).toBe(true);expect(freeze).not.toHaveBeenCalled();
 if(missing==='publications')expect(renderToStaticMarkup(tree)).toContain('选择已发布业务与明确版本');
});

it('keeps freeze single-flight and navigates only with the original saved version ID',async()=>{
 const {draft,groups}=fixture(),original=structuredClone(draft),pending=deferred<FrozenAgentVersion>();
 const freeze=vi.spyOn(AgentAssemblyClient.prototype,'freeze').mockReturnValue(pending.promise);await loaded(draft,groups);
 expect(button(view(),'冻结用于测试').props.disabled).toBe(false);click(view(),'测试草稿');expect(navigate).toHaveBeenLastCalledWith('/agents/'+id+'/testing?revision=7');
 click(view(),'冻结用于测试');click(view(),'冻结用于测试');expect(freeze).toHaveBeenCalledExactlyOnceWith(id,7);
 expect(button(view(),'冻结用于测试').props.busy).toBe(true);expect(button(view(),'测试草稿').props.disabled).toBe(true);
 pending.resolve({id:uuid(50),agent_id:id,revision:7,configuration:draft.configuration,capabilities:[],integrity_hash:digest,actor_id:actor,trace_id:uuid(51),frozen_at:'2026-10-17T02:00:00Z'});await flush();
 expect(navigate).toHaveBeenLastCalledWith('/agents/'+id+'/testing?version='+uuid(50));expect(draft).toEqual(original);
});

it('discards a completed freeze after the current identity changes',async()=>{
 const {draft,groups}=fixture(),pending=deferred<FrozenAgentVersion>();vi.spyOn(AgentAssemblyClient.prototype,'freeze').mockReturnValue(pending.promise);await loaded(draft,groups);
 click(view(),'冻结用于测试');accessToken.accept('synthetic-builder-replacement-only',600);
 pending.resolve({id:uuid(50),agent_id:id,revision:7,configuration:draft.configuration,capabilities:[],integrity_hash:digest,actor_id:actor,trace_id:uuid(51),frozen_at:'2026-10-17T02:00:00Z'});await flush();expect(navigate).not.toHaveBeenCalled();
});

it.each(['constructor','__proto__','toString','future_kind'])('preserves an unknown displayed capability kind %s without rewriting the source',async unknown=>{
 const {draft,groups}=fixture();groups[0].capabilities[0].kind=unknown as AgentBusinessCapability['kind'];const original=structuredClone({draft,groups});
 const html=renderToStaticMarkup(await loaded(draft,groups));expect(html).toContain(groups[0].capabilities[0].name+' · '+unknown);expect({draft,groups}).toEqual(original);
});

it('keeps directory paging and deduplication on raw group keys',async()=>{
 const {draft,groups}=fixture();await loaded(draft,groups);const next=group(13,[capability(1004,'Action')]);
 vi.mocked(AgentAssemblyClient.prototype.businesses).mockResolvedValueOnce([groups[1],next]);click(view(),'继续读取目录');await flush();
 expect(AgentAssemblyClient.prototype.businesses).toHaveBeenLastCalledWith(100,100);click(view(),'添加已有业务');
 const labels=elements(dialog(view())).filter(element=>element.type===Checkbox).map(element=>element.props.label);
 expect(labels.filter(label=>String(label).startsWith(groups[1].name))).toHaveLength(1);expect(labels).toContain(next.name+' / '+next.versionId+' · 1 项能力');
});
