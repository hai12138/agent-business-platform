import {Children,isValidElement,type ReactElement,type ReactNode,type ChangeEvent} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {beforeEach,expect,it,vi} from 'vitest';
import {Catalog,FieldControl,RecordEditor} from './Catalog';
import {catalogFor} from './catalog-config';
import {Login} from './System';
import {Button,Input,Select,Table} from '../ui/components';
import {PlatformService} from '../data/service';
import {MockRepository} from '../data/mock';
import {HttpRepository} from '../data/http';
import type {Module,RecordModel} from '../data/contracts';
const h=vi.hoisted(()=>({capture:false,cursor:0,slots:[] as unknown[],records:{} as Partial<Record<Module,RecordModel[]>>,save:vi.fn(),create:vi.fn(),audit:vi.fn()}));
vi.mock('react',async original=>{const actual=await original<typeof import('react')>();return {...actual,useEffect:(...args:Parameters<typeof actual.useEffect>)=>{if(!h.capture)return actual.useEffect(...args);},useState:(initial:unknown)=>{if(!h.capture)return actual.useState(initial);const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(value:unknown)=>{h.slots[i]=value;}];}};});
vi.mock('../data/hooks',()=>({useRecords:(module:Module)=>({rows:h.records[module]??[],loading:false,error:'',reload:vi.fn()})}));
vi.mock('../data/service',async original=>({...await original<typeof import('../data/service')>(),platform:{save:h.save,create:h.create,audit:h.audit}}));
vi.mock('../data/feedback',()=>({previewFeedback:{show:vi.fn()}}));
const html=(node:ReactNode)=>renderToStaticMarkup(node);
function capture<T>(fn:()=>T):T{h.cursor=0;h.capture=true;try{return fn();}finally{h.capture=false;}}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode),...elements(child.props.actions as ReactNode),...elements(child.props.footer as ReactNode)]:[]);}
function find<T>(node:ReactNode,type:unknown,match:(props:T)=>boolean=()=>true):ReactElement<T>{const found=elements(node).find(element=>element.type===type&&match(element.props as T));if(!found)throw Error('Expected public component');return found as ReactElement<T>;}
const button=(node:ReactNode,label:string)=>find<Parameters<typeof Button>[0]>(node,Button,p=>html(p.children)===label);
const choices=(select:ReactElement<Parameters<typeof Select>[0]>)=>elements(select.props.children).filter(e=>e.type==='option').map(e=>[e.props.value,e.props.children]);
const setup=()=>new PlatformService(new MockRepository(),new HttpRepository());
beforeEach(async()=>{h.capture=false;h.cursor=0;h.slots=[];h.records={};h.save.mockReset();h.create.mockReset();h.audit.mockReset();const service=setup();for(const module of ['capabilities','channels','agents','users'] as const)h.records[module]=await service.list(module);});
it('keeps raw catalog option values and form payloads while showing contextual Chinese labels',()=>{
 for(const [module,key,value,label] of [['capabilities','kind','Action','操作'],['capabilities','scope','business','业务'],['channels','type','Web','网页'],['data-sources','environment','TEST','测试环境'],['businesses','readiness','Ready','就绪'],['models','type','Embedding','文本向量']] as const){const config=catalogFor(module),spec=config.fields.find(f=>f.key===key)!;const changed=vi.fn();const tree=FieldControl({module,spec,value,onChange:changed});const select=find<Parameters<typeof Select>[0]>(tree,Select);expect(choices(select)).toContainEqual([value,label]);select.props.onChange?.({target:{value}} as ChangeEvent<HTMLSelectElement>);expect(changed).toHaveBeenCalledExactlyOnceWith(value);expect(spec.options).toContain(value);}
});
it('preserves catalog statuses, published edit locks, identifiers and arbitrary fields',()=>{
 const selected=h.records.capabilities!.find(r=>r.id==='cap1')!;selected.name='Published User Text（虚构）';selected.fields.input='Action Schema（虚构）';const original=structuredClone(selected);h.slots=['','',1,null,'',selected];const render=()=>capture(()=>Catalog({config:catalogFor('capabilities')}));let tree=render();expect(html(tree)).toContain('已发布');expect(html(tree)).toContain('Published User Text（虚构）');expect(html(tree)).toContain('Action Schema（虚构）');expect(html(tree)).toContain('badge tone-green');const select=find<Parameters<typeof Select>[0]>(tree,Select);expect(choices(select)).toContainEqual(['Published','已发布']);select.props.onChange?.({target:{value:'Published'}} as ChangeEvent<HTMLSelectElement>);tree=render();const table=find<{rows:RecordModel[];columns:{key:string;render:(r:RecordModel)=>ReactNode}[]}>(tree,Table);expect(table.props.rows.every(r=>r.status==='Published')).toBe(true);const controls=table.props.columns.find(c=>c.key==='actions')!.render(selected);expect(button(controls,'编辑').props.disabled).toBe(true);expect(selected).toEqual(original);
});
it('submits unchanged record fields and revision while showing a Chinese editor title',async()=>{
 const record=h.records.agents![1],saved={...record,revision:record.revision+1};h.save.mockResolvedValue(saved);const done=vi.fn();h.slots=[record.name,record.description,record.fields,'',false];const tree=capture(()=>RecordEditor({config:catalogFor('agents'),record,onClose:vi.fn(),onSaved:done}));expect(html(tree)).toContain('编辑智能体中心');await find<{onSubmit:(e:unknown)=>Promise<void>}>(tree,'form').props.onSubmit({preventDefault:vi.fn()});expect(h.save).toHaveBeenCalledExactlyOnceWith(record);expect(h.create).not.toHaveBeenCalled();expect(done).toHaveBeenCalledWith(saved);expect(h.audit).toHaveBeenCalledExactlyOnceWith('更新智能体中心',record.id);
});
it('retains branded preview login, disabled users and bounded error codes',()=>{
 h.slots=['','LOGIN_DENIED'];const text=html(capture(()=>Login()));expect(text).toContain('Agent业务产出平台');expect(text).toContain('不收集密码或令牌');expect(text).toContain('错误码：LOGIN_DENIED');expect(text).toContain('disabled');
});

it('localizes readonly principal display without rewriting editable names or field values',()=>{
 const config=catalogFor('users'),spec=config.fields.find(f=>f.key==='principal_kind')!,change=vi.fn();const tree=FieldControl({module:'users',spec,value:'human',onChange:change});const input=find<Parameters<typeof Input>[0]>(tree,Input);expect(input.props.value).toBe('人员');expect(input.props.readOnly).toBe(true);expect(change).not.toHaveBeenCalled();
 const editable=FieldControl({module:'users',spec:{key:'name',label:'名称'},value:'Human Agent（虚构）',onChange:change});expect(find<Parameters<typeof Input>[0]>(editable,Input).props.value).toBe('Human Agent（虚构）');
});
