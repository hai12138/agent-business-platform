import { Children, isValidElement, type ChangeEvent, type ReactElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import type { RecordModel } from '../data/contracts';
import { businessReadModel, type BusinessCapabilityDetail } from '../data/business-read-model';
import { businessWorkspace } from '../data/business-workspace';
import { Button, Input, Select } from '../ui/components';
import { BusinessCapabilityEditor } from './BusinessCapabilityEditor';
import { BusinessCapabilityView } from './BusinessCapabilityView';
import * as display from './business-display';

const h=vi.hoisted(()=>({capture:false,cursor:0,states:[] as unknown[],effects:[] as (()=>()=>void)[]}));
vi.mock('react',async importOriginal=>{
 const actual=await importOriginal<typeof import('react')>();
 return {...actual,useState:(initial:unknown)=>{
  if(!h.capture)return actual.useState(initial);
  const index=h.cursor++;
  if(!(index in h.states))h.states[index]=typeof initial==='function'?initial():initial;
  return [h.states[index],(next:unknown)=>{h.states[index]=typeof next==='function'?next(h.states[index]):next;}];
 },useEffect:(effect:()=>()=>void,deps:unknown[])=>{
  if(!h.capture)return actual.useEffect(effect,deps);
  h.effects.push(effect);
 }};
});

function record(id:string,fields:RecordModel['fields']={},status='Published'):RecordModel {
 return {id,module:'capabilities',name:id+'（虚构）',status,description:'合成契约（虚构）',revision:1,updatedAt:'2026-10-17T00:00:00Z',source:'mock',fields:{version:'1.2.3',...fields},links:[]};
}
const business={...record('business',{version:'1.2.3'},'Draft'),module:'businesses' as const};
const bindings=[record('enterprise-query',{scope:'enterprise',kind:'Query'}),record('enterprise-action',{scope:'enterprise',kind:'Action'}),record('enterprise-event',{scope:'enterprise',kind:'Event'}),record('enterprise-draft',{scope:'enterprise',kind:'Action'},'Draft'),record('business-only',{scope:'business',kind:'Action'})];
function capability(status='Draft') {
 return record('business-capability',{scope:'business',business:business.id,code:'request.submit',kind:'Action',execution_binding:'enterprise-action',input:'requestId: string; amount: number; payload: object',input_schema_source:'requestId: string; amount: number; payload: object',input_schema:'[{"code":"requestId","type":"string"}]',output:'resultId: string',permission:'permission.reference',precondition:'request.ready'},status);
}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[] {
 return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...['children','footer','actions'].flatMap(key=>elements(child.props[key] as ReactNode))]:[]);
}
function find<T>(node:ReactNode,type:unknown,match:(props:T)=>boolean=()=>true):ReactElement<T> {
 const result=elements(node).find(element=>element.type===type&&match(element.props as T));
 if(!result)throw new Error('Expected actual component was not rendered');
 return result as ReactElement<T>;
}
function render<T>(component:()=>T):T {
 h.capture=true;h.cursor=0;h.effects=[];
 try{return component();}finally{h.capture=false;}
}
function options(tree:ReactNode) {
 return Children.toArray(find<Parameters<typeof Select>[0]>(tree,Select).props.children).filter(isValidElement<{value:string;disabled?:boolean;children:ReactNode}>);
}
async function flush(){for(let i=0;i<10;i++)await Promise.resolve();}
beforeEach(()=>{h.capture=false;h.cursor=0;h.states=[];h.effects=[];});
afterEach(()=>vi.restoreAllMocks());

it.each([['Query','查询'],['Action','操作'],['Event','事件']])('saves the original %s kind and binding from an actual translated option',async(kind,label)=>{
 const selected=bindings.find(row=>row.fields.kind===kind)!,original=structuredClone(bindings),onSaved=vi.fn();
 const saved=capability(),save=vi.spyOn(businessWorkspace,'declareCapability').mockResolvedValue(saved),revise=vi.spyOn(businessWorkspace,'reviseCapability');
 const view=()=>render(()=>BusinessCapabilityEditor({business,capabilities:bindings,onClose:vi.fn(),onSaved}));
 const option=options(view()).find(row=>row.props.value===selected.id)!;
 expect(renderToStaticMarkup(option)).toContain(selected.name+' / 1.2.3 / '+label+' / 已发布');
 expect(option.props.value).toBe(selected.id);expect(option.props.disabled).toBe(false);
 expect(options(view()).some(row=>row.props.value==='business-only')).toBe(false);
 find<Parameters<typeof Select>[0]>(view(),Select).props.onChange?.({target:{value:option.props.value}} as ChangeEvent<HTMLSelectElement>);
 find<Parameters<typeof Button>[0]>(view(),Button,props=>props.children==='保存能力草稿').props.onClick?.({} as never);
 await flush();
 expect(save).toHaveBeenCalledExactlyOnceWith(business,{name:'',code:'',version:'1.2.4-draft',kind,input:'',output:'',permission:'',precondition:'',executionBinding:selected.id},undefined);
 expect(revise).not.toHaveBeenCalled();expect(onSaved).toHaveBeenCalledExactlyOnceWith(saved);expect(bindings).toEqual(original);
});

it('preserves published revision routing, readonly code and kind/lifecycle/busy guards',async()=>{
 const owner={...business,status:'Published'},current=capability('Published'),onSaved=vi.fn(),original=structuredClone(current);
 let complete!:(value:RecordModel)=>void;
 const revise=vi.spyOn(businessWorkspace,'reviseCapability').mockImplementation(()=>new Promise(resolve=>{complete=resolve;}));
 const declare=vi.spyOn(businessWorkspace,'declareCapability');
 const view=()=>render(()=>BusinessCapabilityEditor({business:owner,current,capabilities:bindings,onClose:vi.fn(),onSaved}));
 const tree=view(),choices=options(tree);
 expect(choices.filter(row=>row.props.value).map(row=>[row.props.value,row.props.disabled])).toEqual([['enterprise-query',true],['enterprise-action',false],['enterprise-event',true],['enterprise-draft',true]]);
 expect(find<Parameters<typeof Input>[0]>(tree,Input,props=>props.value==='request.submit').props.readOnly).toBe(true);
 expect(renderToStaticMarkup(tree)).toContain('创建业务能力新版本');
 find<Parameters<typeof Button>[0]>(tree,Button,props=>props.children==='保存能力草稿').props.onClick?.({} as never);
 const busy=view();
 expect(find<Parameters<typeof Button>[0]>(busy,Button,props=>props.children==='取消').props.disabled).toBe(true);
 expect(renderToStaticMarkup(find<Parameters<typeof Button>[0]>(busy,Button,props=>props.children==='保存能力草稿'))).toContain('disabled=""');
 expect(revise).toHaveBeenCalledExactlyOnceWith(owner,{name:current.name,code:'request.submit',version:'1.2.4-draft',kind:'Action',input:current.fields.input,output:'resultId: string',permission:'permission.reference',precondition:'request.ready',executionBinding:'enterprise-action'});
 expect(declare).not.toHaveBeenCalled();expect(onSaved).not.toHaveBeenCalled();
 complete(current);await flush();
 expect(find<Parameters<typeof Button>[0]>(view(),Button,props=>props.children==='保存能力草稿').props.busy).toBe(false);
 expect(current).toEqual(original);expect(onSaved).toHaveBeenCalledExactlyOnceWith(current);
});

it('passes an existing Draft unchanged to the declaration command',async()=>{
 const current=capability(),save=vi.spyOn(businessWorkspace,'declareCapability').mockResolvedValue(current);
 const tree=render(()=>BusinessCapabilityEditor({business,current,capabilities:bindings,onClose:vi.fn(),onSaved:vi.fn()}));
 expect(renderToStaticMarkup(tree)).toContain('编辑业务能力草稿');
 find<Parameters<typeof Button>[0]>(tree,Button,props=>props.children==='保存能力草稿').props.onClick?.({} as never);await flush();
 expect(save).toHaveBeenCalledExactlyOnceWith(business,expect.objectContaining({version:'1.2.3',kind:'Action',executionBinding:'enterprise-action'}),current);
});

function detail(kind='Action',type='future_type',status='Published'):BusinessCapabilityDetail {
 return {business,capability:capability(status),inputs:[{code:'requestId',type:'string',required:true,meaning:'请求标识（虚构）'},{code:'amount',type:'number',required:false,meaning:'金额（虚构）'},{code:'payload',type:'object',required:null,meaning:'载荷（虚构）'},{code:'original.field',type,required:null,meaning:'原始字段（虚构）'}],roles:[],bindings:[record('bound',{kind,provider:'provider.raw'},'Published')],knowledge:[],runtimeEntry:'runtime.start',successCondition:'result.success',events:['RequestCreated','request.completed'],exceptionPolicy:'contract.failure',agentCount:2,deploymentCount:1,evidenceSource:'formal-fixture-v1'};
}
async function loadedView(value:BusinessCapabilityDetail,onSelect=vi.fn()) {
 vi.spyOn(businessReadModel,'capability').mockResolvedValue(value);
 const view=()=>render(()=>BusinessCapabilityView({business,capability:value.capability,capabilities:[value.capability,record('another-capability')],onSelect}));
 view();h.effects.forEach(effect=>effect());await flush();return view();
}

it('localizes contract display while preserving schema keys, events, raw selection and source records',async()=>{
 const value=detail(),original=structuredClone(value),onSelect=vi.fn(),tree=await loadedView(value,onSelect),html=renderToStaticMarkup(tree);
 for(const expected of ['<span class="badge tone-amber">操作</span>','文本 / 必填','数字 / 选填','对象 / 必填性待声明','future_type / 必填性待声明','1.2.3 · 只读','企业能力 v1.2.3','提供方绑定: provider.raw · 已发布','2 个智能体'])expect(html).toContain(expected);
 for(const raw of ['request.submit','requestId','amount','payload','original.field','resultId: string','runtime.start','result.success','RequestCreated / request.completed','contract.failure','formal-fixture-v1'])expect(html).toContain(raw);
 const select=find<Parameters<typeof Select>[0]>(tree,Select);expect(select.props.value).toBe(value.capability.id);
 select.props.onChange?.({target:{value:'another-capability'}} as ChangeEvent<HTMLSelectElement>);
 expect(onSelect).toHaveBeenCalledExactlyOnceWith('another-capability');
 expect(businessReadModel.capability).toHaveBeenCalledExactlyOnceWith(business.id,value.capability.id);
 expect(value).toEqual(original);expect(value.capability.fields.input_schema_source).toBe(original.capability.fields.input_schema_source);expect(value.capability.fields.input_schema).toBe(original.capability.fields.input_schema);
});

it.each(['toString','__proto__','constructor','future_state'])('preserves unknown and prototype display values %s without mutating details',async unknown=>{
 const value=detail(unknown,unknown,'Draft');value.capability.fields.kind=unknown;value.bindings[0].status=unknown;
 const original=structuredClone(value),html=renderToStaticMarkup(await loadedView(value));
 expect(html).toContain('<span class="badge tone-amber">'+unknown+'</span>');expect(html).toContain(unknown+' / 必填性待声明');expect(html).toContain('provider.raw · '+unknown);expect(html).toContain('1.2.3 · 草稿');
 for(const fn of [display.displayBusinessCapabilityKind,display.displayBusinessTestState,display.displayBusinessCommandState,display.displayBusinessFieldType,display.displayBusinessState])expect(fn(unknown)).toBe(unknown);
 expect(value).toEqual(original);
});
