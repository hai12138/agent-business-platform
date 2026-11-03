import {Children,isValidElement,type ChangeEvent,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import type {InteractionSchema,Module,RecordModel} from '../data/contracts';
import * as conversation from '../data/conversation';
import * as operations from '../data/operations';
import {Button,Checkbox,Select,Textarea} from '../ui/components';
import {Conversation,DynamicInteraction,EndUserInstance,EndUserWork,H5Entry} from './EndUser';

const h=vi.hoisted(()=>({capture:false,cursor:0,lane:'main',states:{} as Record<string,unknown[]>,effects:[] as (()=>void)[],rows:{} as Partial<Record<Module,RecordModel[]>>,errors:{} as Partial<Record<Module,string>>,actor:'applicant',location:'/my-work',workspace:vi.fn()}));
vi.mock('react',async original=>{
 const actual=await original<typeof import('react')>();return {...actual,
  useState:(initial:unknown)=>{if(!h.capture)return actual.useState(initial);const states=h.states[h.lane]??= [],index=h.cursor++;if(!(index in states))states[index]=typeof initial==='function'?initial():initial;return [states[index],(next:unknown)=>{states[index]=typeof next==='function'?next(states[index]):next;}];},
  useRef:(initial:unknown)=>{if(!h.capture)return actual.useRef(initial);const states=h.states[h.lane]??= [],index=h.cursor++;if(!(index in states))states[index]={current:initial};return states[index];},
  useEffect:(effect:()=>void|(()=>void),deps:unknown[])=>{if(!h.capture)return actual.useEffect(effect,deps);const states=h.states[h.lane]??= [],index=h.cursor++,old=states[index] as unknown[]|undefined;if(!old||deps.some((value,i)=>value!==old[i])){states[index]=deps;h.effects.push(effect);}},
 };
});
vi.mock('../data/hooks',()=>({useRecords:(module:Module)=>({rows:h.rows[module]??[],loading:false,error:h.errors[module]??'',reload:vi.fn()})}));
vi.mock('../ui/session',()=>({usePreviewActorId:()=>h.actor}));
vi.mock('../ui/router',async original=>({...await original<typeof import('../ui/router')>(),useLocation:()=>h.location,navigate:vi.fn()}));
vi.mock('../data/user-workspace',async original=>({...await original<typeof import('../data/user-workspace')>(),userWorkspace:h.workspace}));

function record(module:Module,id:string,fields:RecordModel['fields']={},status='Draft',name='Original '+id+'（虚构）'):RecordModel{return {module,id,name,description:'Original description（虚构）',status,revision:3,updatedAt:'2026-10-18T00:00:00Z',source:'mock',fields,links:[]};}
const schema:InteractionSchema={title:'Original form（虚构）',actionLabel:'Confirm Original（虚构）',columns:[],rows:[],fields:[{key:'choice',label:'Original choice（虚构）',type:'select',options:['Draft','Original option（虚构）']},{key:'readonly',label:'Original readonly（虚构）',type:'text',readonly:true,value:'Original value（虚构）'}]};
const draft=()=>record('interactions','draft',{actor:'applicant',agent:'agent',agent_version:'raw-agent-v1',business_version:'raw-business-v1',schema:JSON.stringify(schema),values:JSON.stringify({choice:'Draft',readonly:'Original value（虚构）'})},'待确认');
function capture(render:()=>ReactElement,lane='main'){h.capture=true;h.cursor=0;h.lane=lane;try{return render();}finally{h.capture=false;}}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...['children','footer','actions'].flatMap(key=>elements(child.props[key] as ReactNode))]:[]);}
function find<T>(node:ReactNode,type:unknown,predicate:(props:T)=>boolean=()=>true):ReactElement<T>{const found=elements(node).find(element=>element.type===type&&predicate(element.props as T));if(!found)throw new Error('Expected component missing');return found as ReactElement<T>;}
function button(node:ReactNode,text:string){return find<Parameters<typeof Button>[0]>(node,Button,props=>props.children===text);}
function click(node:ReactNode,text:string){button(node,text).props.onClick?.({} as never);}
async function flush(){for(let i=0;i<12;i++)await Promise.resolve();}
async function mount(render:()=>ReactElement){render();for(const effect of h.effects.splice(0))effect();await flush();return render();}
function data(instances:RecordModel[],tasks:RecordModel[]=[],audit:RecordModel[]=[],traces:RecordModel[]=[]){return {actor:h.rows.users!.find(row=>row.id===h.actor)!,instances,tasks,roles:h.rows['business-roles']??[],agents:h.rows.agents??[],audit,traces,messages:[],interactions:[]};}
beforeEach(()=>{h.capture=false;h.cursor=0;h.lane='main';h.states={};h.effects=[];h.errors={};h.actor='applicant';h.location='/my-work';h.workspace.mockReset();h.rows={users:[record('users','applicant',{principal_kind:'human'},'enabled','verified'),record('users','reviewer',{principal_kind:'human'},'enabled')],agents:[record('agents','agent',{},'Published','Original Agent（虚构）')]};vi.stubGlobal('window',{location:{search:''}});});
afterEach(()=>{vi.restoreAllMocks();vi.unstubAllGlobals();});

it('localizes conversation and H5 boundaries without changing names, brand or read errors',()=>{
 let html=renderToStaticMarkup(capture(()=>Conversation({agentId:'agent'})));expect(html).toContain('当前智能体已装配的已发布业务能力');expect(html).toContain('本智能体的我的工作');expect(html).toContain('Original Agent（虚构）');expect(html).toContain('Agent业务产出平台');
 h.rows.agents=[];html=renderToStaticMarkup(H5Entry());expect(html).toContain('暂无可用智能体');expect(html).toContain('当前没有可进入的已发布智能体。');
 h.errors.agents='USER_READ_UNKNOWN';html=renderToStaticMarkup(H5Entry());expect(html).toContain('操作未完成，请核对当前状态（错误码：USER_READ_UNKNOWN）');expect(h.errors.agents).toBe('USER_READ_UNKNOWN');
});
it('localizes status options with explicit original values and filters the same raw facts',async()=>{
 const pending=record('instances','pending-instance',{agent:'agent',applicant:'applicant',reference:'RAW-PENDING'},'pending'),failed=record('instances','failed-instance',{agent:'agent',applicant:'applicant',reference:'RAW-FAILED'},'failed'),facts=data([pending,failed]),before=structuredClone(facts);h.workspace.mockResolvedValue(facts);
 const view=()=>capture(()=>EndUserWork({}));let tree=await mount(view),select=find<Parameters<typeof Select>[0]>(tree,Select,props=>props['aria-label']==='业务状态');
 expect(Children.toArray(select.props.children).filter(isValidElement<{value?:string;children:ReactNode}>).map(option=>[option.props.value,option.props.children])).toEqual([['','全部状态'],['pending','待处理'],['failed','失败']]);
 let html=renderToStaticMarkup(tree);expect(html).toContain('全局我的工作');expect(html).not.toContain('同一组运行时任务和业务实例');expect(html).toContain('badge tone-blue">待处理');expect(html).toContain('badge tone-red">失败');
 select.props.onChange?.({target:{value:'failed'}} as ChangeEvent<HTMLSelectElement>);tree=view();select=find(tree,Select,props=>props['aria-label']==='业务状态');expect(select.props.value).toBe('failed');html=renderToStaticMarkup(tree);expect(html).toContain('RAW-FAILED');expect(html).not.toContain('RAW-PENDING');expect(facts).toEqual(before);
});
it('maps workflow, integration and exact audit events only at display while retaining actors, trace names and descriptions',async()=>{
 const instance=record('instances','instance',{agent:'agent',applicant:'applicant',version:'raw-v3',workflow_state:'WAITING_RECONCILIATION',integration_status:'FAILED',workflow_snapshot:JSON.stringify([{id:'a',name:'Original step（虚构）',state:'active'},{id:'b',name:'constructor（虚构）',state:'constructor'}])},'complete');
 const audit=[record('audit','audit',{target:'instance',actor:'verified'},'success','work.approved'),record('audit','custom',{target:'instance',actor:'duplicate'},'success','Original event（虚构）')],traces=[record('traces','trace',{instance:'instance',verification:'verified'},'success','work.approved')],facts=data([instance],[],audit,traces),before=structuredClone(facts);h.workspace.mockResolvedValue(facts);
 const tree=await mount(()=>capture(()=>EndUserInstance({id:'instance'}))),html=renderToStaticMarkup(tree);
 for(const text of ['流程状态：待核实','集成状态：已失败','业务状态：已完成','业务版本 raw-v3','当前步骤','Original step（虚构）','审批通过','Original event（虚构）','Original description（虚构）','· verified','· duplicate','· 已验证','<strong>work.approved</strong>','<small>constructor</small>','badge tone-blue">已完成'])expect(html).toContain(text);
 expect(html).not.toContain('业务办理完成</');expect(facts).toEqual(before);
});
it('retains custom schema text, raw choices, readonly values and the explicit owner confirmation',async()=>{
 const current=draft(),before=structuredClone(current),save=vi.spyOn(conversation,'submitInteraction').mockResolvedValue({...current,status:'已提交',fields:{...current.fields,instance:'same-instance'}}),onSaved=vi.fn(),view=()=>capture(()=>DynamicInteraction({record:current,onSaved}));
 let tree=view();let html=renderToStaticMarkup(tree);for(const text of [schema.title,schema.actionLabel,'Original choice（虚构）','Original value（虚构）','Draft'])expect(html).toContain(text);expect(save).not.toHaveBeenCalled();expect(button(tree,schema.actionLabel).props.disabled).toBe(false);
 click(tree,'修改申请信息');tree=view();const edit=elements(tree).find(element=>typeof element.type==='function'&&element.props.record===current&&'onClose' in element.props)!;const editor=capture(()=>(edit.type as (props:typeof edit.props)=>ReactElement)(edit.props),'editor');
 const options=Children.toArray(find<Parameters<typeof Select>[0]>(editor,Select).props.children).filter(isValidElement<{children:ReactNode}>).map(option=>option.props.children);expect(options).toEqual(['请选择','Draft','Original option（虚构）']);expect(renderToStaticMarkup(editor)).toContain('readOnly');
 await button(tree,schema.actionLabel).props.onClick?.({} as never);expect(save).toHaveBeenCalledExactlyOnceWith(current,{choice:'Draft',readonly:'Original value（虚构）'},undefined,'applicant');expect(onSaved).toHaveBeenCalledOnce();html=renderToStaticMarkup(view());expect(html).toContain('固定智能体版本 raw-agent-v1 · 业务版本 raw-business-v1');expect(current).toEqual(before);
});
it('keeps another actor unable to confirm or edit a draft',()=>{
 h.actor='reviewer';const tree=capture(()=>DynamicInteraction({record:draft(),onSaved:vi.fn()}));expect(button(tree,schema.actionLabel).props.disabled).toBe(true);expect(button(tree,'修改申请信息').props.disabled).toBe(true);
});
it('keeps applicant read-only and requires the original approval confirmation with unchanged task and actor',async()=>{
 const instance=record('instances','instance',{agent:'agent',applicant:'applicant',business:'business',version:'v1',workflow_state:'WAITING_HUMAN'},'等待审批'),task=record('work','task',{instance:'instance',assignee:'reviewer',role_ref:'role',action_scope:'business',task_version:'v1'},'待处理');h.rows['business-roles']=[record('business-roles','role',{member_ids:'["reviewer"]'},'enabled')];h.workspace.mockResolvedValue(data([instance],[task]));
 const view=()=>capture(()=>EndUserInstance({id:'instance'}));let tree=await mount(view);expect(renderToStaticMarkup(tree)).toContain('申请人不能审批自己的申请');expect(renderToStaticMarkup(tree)).not.toContain('>审批通过</button>');
 h.actor='reviewer';h.workspace.mockResolvedValue(data([instance],[task]));tree=await mount(view);const taskElement=elements(tree).find(element=>typeof element.type==='function'&&element.props.task===task)!;const taskView=()=>capture(()=>(taskElement.type as (props:typeof taskElement.props)=>ReactElement)(taskElement.props),'task');
 find<Parameters<typeof Textarea>[0]>(taskView(),Textarea).props.onChange?.({target:{value:'Original approval（虚构）'}} as ChangeEvent<HTMLTextAreaElement>);click(taskView(),'审批通过');expect(button(taskView(),'确认提交').props.disabled).toBe(true);
 find<Parameters<typeof Checkbox>[0]>(taskView(),Checkbox).props.onChange?.({target:{checked:true}} as ChangeEvent<HTMLInputElement>);expect(button(taskView(),'确认提交').props.disabled).toBe(false);const decide=vi.spyOn(operations,'decideWork').mockResolvedValue(task);await button(taskView(),'确认提交').props.onClick?.({} as never);expect(decide).toHaveBeenCalledExactlyOnceWith(task,'approved','Original approval（虚构）',undefined,'reviewer');expect(instance.fields.workflow_state).toBe('WAITING_HUMAN');
});
