import {Children,isValidElement,type ChangeEvent,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {accessToken} from '../data/access';
import type {AccountLabel} from '../data/account-labels';
import {HttpResponseError} from '../data/contracts';
import {HttpRepository} from '../data/http';
import {RealWorkItems} from './RealRuntime';
import type {RuntimeCommand,RuntimeFailure,RuntimeField,TaskInteraction} from '../data/workflow-runtime-contract';
import {Alert,Button,Checkbox,Field,Input,Modal,Select,Textarea} from '../ui/components';
import {CommandReceipt,RuntimeFields,RuntimeInteraction,runtimeError,readOnlyText} from './RuntimeInteraction';
import {ReturnedAlert,taskStateLabel} from './ReturnedNotice';

const h=vi.hoisted(()=>({capture:false,cursor:0,clock:0,cleanups:new Set<()=>void>(),lane:'main',states:{} as Record<string,unknown[]>,effects:[] as (()=>void)[],request:vi.fn<(path:string,method?:string,body?:unknown)=>Promise<unknown>>(),view:undefined as TaskInteraction|undefined,writeError:undefined as Error|undefined,receiptState:'outcome_unknown' as RuntimeCommand['state'],lastKey:'',labels:vi.fn<(ids:readonly string[],enabled:boolean)=>ReadonlyMap<string,AccountLabel>>()}));
vi.mock('../data/access',async original=>{const actual=await original<typeof import('../data/access')>();return {...actual,accessToken:new actual.MemoryAccessToken(()=>h.clock)};});
vi.mock('../ui/use-account-labels',()=>({useAccountLabels:h.labels}));
vi.mock('../data/service',()=>({platform:{http:{request:h.request}}}));
vi.mock('react',async original=>{
 const actual=await original<typeof import('react')>();return {...actual,
  useState:(initial:unknown)=>{if(!h.capture)return actual.useState(initial);const states=h.states[h.lane]??=[],index=h.cursor++;if(!(index in states))states[index]=typeof initial==='function'?initial():initial;return [states[index],(next:unknown)=>{states[index]=typeof next==='function'?next(states[index]):next;}];},
  useRef:(initial:unknown)=>{if(!h.capture)return actual.useRef(initial);const states=h.states[h.lane]??=[],index=h.cursor++;if(!(index in states))states[index]={current:initial};return states[index];},
  useCallback:(callback:()=>unknown,deps:unknown[])=>{if(!h.capture)return actual.useCallback(callback,deps);const states=h.states[h.lane]??=[],index=h.cursor++,old=states[index] as {deps:unknown[];callback:()=>unknown}|undefined;if(!old||deps.some((value,i)=>value!==old.deps[i]))states[index]={deps,callback};return (states[index] as {callback:()=>unknown}).callback;},
  useSyncExternalStore:(...args:Parameters<typeof actual.useSyncExternalStore>)=>h.capture?args[1]():actual.useSyncExternalStore(...args),
  useEffect:(effect:()=>void|(()=>void),deps:unknown[])=>{if(!h.capture)return actual.useEffect(effect,deps);const states=h.states[h.lane]??=[],index=h.cursor++,old=states[index] as {deps:unknown[];cleanup?:()=>void}|undefined;if(!old||deps.some((value,i)=>value!==old.deps[i])){const entry={deps,cleanup:undefined as (()=>void)|undefined};states[index]=entry;h.effects.push(()=>{old?.cleanup?.();if(old?.cleanup)h.cleanups.delete(old.cleanup);const cleanup=effect();if(cleanup){entry.cleanup=cleanup;h.cleanups.add(cleanup);}});}},
 };
});
const id=(digit:string)=>'a1100000-0000-4000-8000-00000000000'+digit;
const now='2026-10-18T00:00:00Z';
const failure:RuntimeFailure={code:'runtime_observation_unknown',category:'reconciliation_needed',recovery:'reconcile',automatic_write_retry:false};
const validation={minimum:null,maximum:null,min_length:null,max_length:null,choices:[]};
const fields:RuntimeField[]=[
 {id:id('5'),label:'Original choice（虚构）',section:'Original section（虚构）',field_type:'choice',required:true,readonly:false,validation:{...validation,choices:['succeeded','Original choice value（虚构）']},value:'succeeded'},
 {id:id('6'),label:'Original boolean（虚构）',section:'',field_type:'boolean',required:false,readonly:false,validation,value:true},
 {id:id('7'),label:'Original readonly（虚构）',section:'',field_type:'text',required:false,readonly:true,validation,value:'Original raw value（虚构）'},
];
function interaction():TaskInteraction{return {
 task:{id:id('1'),instance_id:id('2'),engine_task_id:'original-engine-id',node_id:'original-node',state:'unclaimed',participants:[],candidate_ids:[id('8')],pending_command_id:null,revision:7,error_code:null,created_at:now,updated_at:now},
 summary:{id:id('2'),business_id:id('3'),version_id:id('4'),deployment_id:id('4'),business_name:'Original business（虚构）',business_status_id:id('5'),business_status_label:'succeeded',workflow_state:'running',integration_status:'outcome_unknown',applicant_id:id('8'),revision:3,updated_at:now},
 node_name:'Original node（虚构）',fields:structuredClone(fields),actions:[{action:'transfer',enabled:true,confirmation:true,requires_reason:true,requires_input:true,eligible_target_ids:[id('8')],failure:null}],
};}
function receipt(state:RuntimeCommand['state']='outcome_unknown'):RuntimeCommand{return {id:id('9'),target_id:id('1'),business_id:id('3'),version_id:id('4'),actor_id:id('8'),kind:'task',key:h.lastKey,request_hash:'a'.repeat(64),state,revision:1,error_code:null,trace_id:id('9'),created_at:now,updated_at:now,failure:null};}
const html=(node:ReactNode)=>renderToStaticMarkup(node);
function capture(render:()=>ReactNode,lane='main'){h.capture=true;h.cursor=0;h.lane=lane;try{return render();}finally{h.capture=false;}}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...['children','actions','footer'].flatMap(key=>elements(child.props[key] as ReactNode))]:[]);}
function find<T>(node:ReactNode,type:unknown,predicate:(props:T)=>boolean=()=>true):ReactElement<T>{const found=elements(node).find(element=>element.type===type&&predicate(element.props as T));if(!found)throw new Error('Expected actual runtime component missing');return found as ReactElement<T>;}
function button(node:ReactNode,text:string){return find<Parameters<typeof Button>[0]>(node,Button,props=>Children.toArray(props.children).join('')===text);}
function click(node:ReactNode,text:string){const control=button(node,text);expect(control.props.disabled).not.toBe(true);control.props.onClick?.({} as never);}
async function settle(view:()=>ReactNode){for(let round=0;round<3;round++){view();for(const effect of h.effects.splice(0))effect();for(let i=0;i<20;i++)await Promise.resolve();}return view();}
async function open(){const main=()=>capture(()=>RuntimeInteraction({taskId:id('1')}));await settle(main);click(main(),'转交');const dialog=elements(main()).find(element=>typeof element.type==='function'&&element.props.action==='transfer')!;return ()=>capture(()=>(dialog.type as (props:typeof dialog.props)=>ReactNode)(dialog.props),'confirmation');}
function check(view:()=>ReactNode){find<Parameters<typeof Checkbox>[0]>(view(),Checkbox).props.onChange?.({target:{checked:true}} as ChangeEvent<HTMLInputElement>);}
function fill(view:()=>ReactNode){
 const form=()=>RuntimeFields(find<Parameters<typeof RuntimeFields>[0]>(view(),RuntimeFields).props);
 const choice=find<Parameters<typeof Field>[0]>(form(),Field,props=>props.label===fields[0].label);
 find<Parameters<typeof Select>[0]>(choice,Select).props.onChange?.({target:{value:'succeeded'}} as ChangeEvent<HTMLSelectElement>);
 const boolean=find<Parameters<typeof Field>[0]>(form(),Field,props=>props.label===fields[1].label);
 find<Parameters<typeof Select>[0]>(boolean,Select).props.onChange?.({target:{value:'false'}} as ChangeEvent<HTMLSelectElement>);
 find<Parameters<typeof Select>[0]>(view(),Select).props.onChange?.({target:{value:id('8')}} as ChangeEvent<HTMLSelectElement>);
 find<Parameters<typeof Textarea>[0]>(view(),Textarea).props.onChange?.({target:{value:'Original comment（虚构）'}} as ChangeEvent<HTMLTextAreaElement>);
}
const posts=()=>h.request.mock.calls.filter(call=>call[1]==='POST');
beforeEach(()=>{
 h.clock=0;h.capture=false;h.cursor=0;h.states={};h.effects=[];h.view=interaction();h.writeError=undefined;h.receiptState='outcome_unknown';h.lastKey='';h.labels.mockReset().mockReturnValue(new Map());accessToken.clear();accessToken.accept('synthetic-runtime-a',60);
 h.request.mockReset().mockImplementation(async(path,method,body)=>{
  if(path==='/human-tasks/'+id('1')+'/interaction')return h.view;
  if(path==='/human-tasks')return {items:[h.view!.task],next_cursor:null};
  if(path==='/human-tasks/'+id('1')+'/actions'&&method==='POST'){h.lastKey=(body as {idempotency_key:string}).idempotency_key;if(h.writeError)throw h.writeError;return receipt(h.receiptState);}
  if(path==='/runtime-commands/'+id('9'))return receipt(h.receiptState);
  throw new Error('Unexpected fixture request '+path);
 });
});

afterEach(()=>{for(const cleanup of h.cleanups)cleanup();h.cleanups.clear();accessToken.clear();});

it.each(['RUNTIME_READ_UNKNOWN','invalid resource','old failure','当前没有权限。'])('explains only a pure error message while retaining the Error and HTTP details: %s',message=>{
 const error=new HttpResponseError(403,'permission',message);expect(runtimeError(error)).toBe(message==='RUNTIME_READ_UNKNOWN'?'操作未完成，请核对当前状态（错误码：RUNTIME_READ_UNKNOWN）':message);expect(error).toMatchObject({message,status:403,code:'permission'});expect(runtimeError({message})).toBe('请求未完成，请重新读取');
});
it.each([
 ['pending','amber','等待处理','reread','重新读取'],['dispatching','amber','正在核实','correct_input','修正输入'],['succeeded','green','已确认','refresh_and_confirm','刷新后重新确认'],['failed','red','失败','repair_required','需要修复'],['outcome_unknown','amber','结果待核实','reconcile','核对已有执行结果'],
] as const)('keeps %s receipt tone and explains its recovery without claiming business completion',(state,tone,label,recovery,recoveryLabel)=>{
 const command={...receipt(state),failure:{...failure,recovery}},before=structuredClone(command),refresh=vi.fn(),tree=CommandReceipt({receipt:command,onRefresh:refresh}),html=renderToStaticMarkup(tree);
 expect(html).toContain('alert tone-'+tone);expect(html).toContain('回执 '+command.id+' · '+label);expect(html).toContain('操作未完成，请核对当前状态（错误码：'+failure.code+'） · 恢复建议：'+recoveryLabel);expect(html).not.toContain('动作结果不等于业务终态；以重新读取的业务事实为准。');expect(refresh).not.toHaveBeenCalled();click(tree,'重新查询结果');expect(refresh).toHaveBeenCalledOnce();expect(command).toEqual(before);
});
it('explains a disabled action and retains the original Status label chain and custom field contents',async()=>{
 h.view!.actions[0]={...h.view!.actions[0],enabled:false,failure};const before=structuredClone(h.view),view=()=>capture(()=>RuntimeInteraction({taskId:id('1')}));let tree=await settle(view),html=renderToStaticMarkup(tree);
 expect(button(tree,'转交').props).toMatchObject({disabled:true,title:'操作未完成，请核对当前状态（错误码：'+failure.code+'）'});expect(html).toContain('badge tone-amber">待认领');for(const text of [h.view!.node_name,fields[0].label,'succeeded',String(fields[2].value),id('1')])expect(html).toContain(text);expect(posts()).toHaveLength(0);expect(h.view).toEqual(before);
 h.states={};h.effects=[];h.view!.task.state='completed';tree=await settle(view);html=renderToStaticMarkup(tree);expect(html).toContain('badge tone-green">已完成');expect(html).toContain("任务已结束，历史记录保留。");
});
it('keeps raw choices, target IDs and explicit confirmation, then reads an unknown receipt without resending',async()=>{
 const before=structuredClone(h.view),view=await open();let html=renderToStaticMarkup(view());expect(html).toContain('请选择当前允许的人员');expect(html).toContain(h.view!.summary.business_name);expect(html).toContain('任务修订 7 · 固定版本 '+id('4'));
 const form=RuntimeFields(find<Parameters<typeof RuntimeFields>[0]>(view(),RuntimeFields).props),choice=find<Parameters<typeof Field>[0]>(form,Field,props=>props.label===fields[0].label);
 expect(Children.toArray(find<Parameters<typeof Select>[0]>(choice,Select).props.children).filter(isValidElement<{children:ReactNode}>).map(option=>option.props.children)).toEqual(['请选择','succeeded','Original choice value（虚构）']);
 expect(find<Parameters<typeof Input>[0]>(form,Input,props=>props.readOnly===true).props.value).toBe(fields[2].value);expect(button(view(),'确认转交').props.disabled).toBe(true);fill(view);expect(posts()).toHaveLength(0);check(view);click(view(),'确认转交');let tree=await settle(view);
 expect(posts()).toHaveLength(1);expect(posts()[0][2]).toEqual({action:'transfer',confirmed:true,comment:'Original comment（虚构）',target_user_id:id('8'),fields:{[id('5')]:'succeeded',[id('6')]:false},expected_revision:7,idempotency_key:expect.any(String)});expect(button(tree,'确认转交').props.disabled).toBe(true);expect(find<Parameters<typeof RuntimeFields>[0]>(tree,RuntimeFields).props.disabled).toBe(true);button(tree,'确认转交').props.onClick?.({} as never);await settle(view);expect(posts()).toHaveLength(1);
 const receiptView=CommandReceipt(find<Parameters<typeof CommandReceipt>[0]>(tree,CommandReceipt).props);expect(h.request.mock.calls.filter(call=>call[0].startsWith('/runtime-commands/'))).toHaveLength(0);click(receiptView,'重新查询结果');tree=await settle(view);expect(h.request.mock.calls.filter(call=>call[0].startsWith('/runtime-commands/'))).toEqual([['/runtime-commands/'+id('9')]]);expect(posts()).toHaveLength(1);html=renderToStaticMarkup(tree);expect(html).toContain('结果待核实');expect(h.view).toEqual(before);
});
it('keeps a lost response locked without resubmitting or inventing a receipt',async()=>{
 h.writeError=new Error('RUNTIME_TRANSPORT_UNKNOWN');const view=await open();fill(view);check(view);click(view(),'确认转交');const tree=await settle(view),html=renderToStaticMarkup(tree);
 expect(html).toContain('操作未完成，请核对当前状态（错误码：RUNTIME_TRANSPORT_UNKNOWN）');expect(html).toContain('未取得回执时请核对实例与服务端命令，不要重复发起。');expect(html).not.toContain('重新查询结果');expect(button(tree,'确认转交').props.disabled).toBe(true);button(tree,'确认转交').props.onClick?.({} as never);await settle(view);expect(posts()).toHaveLength(1);expect(h.writeError.message).toBe('RUNTIME_TRANSPORT_UNKNOWN');
});
it.each([422,409])('preserves the %s correction branch, inputs and reconfirmation without an automatic write',async status=>{
 h.writeError=new HttpResponseError(status,'validation','runtime_input_changed');const view=await open();fill(view);check(view);click(view(),'确认转交');let tree=await settle(view);expect(posts()).toHaveLength(1);expect(find<Parameters<typeof Textarea>[0]>(tree,Textarea).props.value).toBe('Original comment（虚构）');expect(find<Parameters<typeof RuntimeFields>[0]>(tree,RuntimeFields).props.values).toEqual({[id('5')]:'succeeded',[id('6')]:false});expect(find<Parameters<typeof Checkbox>[0]>(tree,Checkbox).props.checked).toBe(false);expect(button(tree,'确认转交').props.disabled).toBe(true);expect(renderToStaticMarkup(tree)).toContain('操作未完成，请核对当前状态（错误码：runtime_input_changed）；输入已保留，请核对后重新确认。');
 if(status===409){h.view!.task.revision=8;click(tree,'刷新任务并保留输入');tree=await settle(view);expect(posts()).toHaveLength(1);expect(find<Parameters<typeof Checkbox>[0]>(tree,Checkbox).props.checked).toBe(false);}else expect(renderToStaticMarkup(tree)).not.toContain('刷新任务并保留输入');
 h.writeError=undefined;check(view);click(view(),'确认转交');await settle(view);expect(posts()).toHaveLength(2);expect(posts()[1][2]).toMatchObject({expected_revision:status===409?8:7,fields:{[id('5')]:'succeeded',[id('6')]:false},comment:'Original comment（虚构）',target_user_id:id('8'),confirmed:true});
});
it('keeps identity replacement from submitting the previously confirmed inputs',async()=>{
 const view=await open();fill(view);check(view);accessToken.clear();const tree=view();expect(renderToStaticMarkup(tree)).toContain('会话已变化，请关闭后重新读取任务；本次输入未提交。');expect(button(tree,'确认转交').props.disabled).toBe(true);button(tree,'确认转交').props.onClick?.({} as never);await settle(view);expect(posts()).toHaveLength(0);
});

it.each([true,false])('labels only eligible targets while submitting the original UUID (available=%s)',async available=>{
 const username='Synthetic target',expected=available?username:'账号不可用 · '+id('8').slice(0,8);
 if(available)h.labels.mockReturnValue(new Map([[id('8'),{platform_user_id:id('8'),status:'available',username}]]));
 const before=structuredClone(h.view),view=await open(),tree=view(),select=find<Parameters<typeof Select>[0]>(tree,Select);
 const options=Children.toArray(select.props.children).filter(isValidElement<{value:string;children:ReactNode}>);
 expect(options.map(option=>option.props.value)).toEqual(['',id('8')]);expect(renderToStaticMarkup(options[1])).toContain(expected);expect(renderToStaticMarkup(options[1])).toContain(id('8'));
 expect(h.labels).toHaveBeenLastCalledWith([id('8')],true);expect(posts()).toHaveLength(0);
 fill(view);check(view);click(view(),'确认转交');await settle(view);
 expect(posts()).toHaveLength(1);expect(posts()[0][2]).toMatchObject({action:'transfer',target_user_id:id('8'),expected_revision:7,confirmed:true});expect(h.view).toEqual(before);
 accessToken.clear();view();expect(h.labels).toHaveBeenLastCalledWith([],false);
});

it.each(['network','503','old401','403'] as const)('keeps the real work-items parent and unknown submission through recovery %s only when allowed',async failure=>{
 const parent=()=>capture(()=>RealWorkItems({}),'parent');await settle(parent);
 const child=()=>find<Parameters<typeof RuntimeInteraction>[0]>(parent(),RuntimeInteraction);
 const originalChild=child(),main=()=>{const props=child().props;return capture(()=>RuntimeInteraction(props));};await settle(main);click(main(),'转交');
 const dialog=()=>elements(main()).find(element=>typeof element.type==='function'&&element.props.action==='transfer')!;
 const originalDialog=dialog(),view=()=>{const row=dialog();return capture(()=>(row.type as (props:typeof originalDialog.props)=>ReactNode)(row.props),'confirmation');};
 fill(view);check(view);click(view(),'确认转交');await settle(view);expect(posts()).toHaveLength(1);
 const restore=()=>{expect(child().key).toBe(originalChild.key);expect(child().type).toBe(originalChild.type);expect(child().props.taskId).toBe(id('1'));expect(dialog().type).toBe(originalDialog.type);expect(dialog().props.view).toBe(originalDialog.props.view);expect(find<Parameters<typeof Textarea>[0]>(view(),Textarea).props.value).toBe('Original comment（虚构）');expect(find<Parameters<typeof RuntimeFields>[0]>(view(),RuntimeFields).props.values).toEqual({[id('5')]:'succeeded',[id('6')]:false});expect(button(view(),'确认转交').props.disabled).toBe(true);};
 h.clock=60000;expect(accessToken.checkAvailability()).toBe(false);restore();await settle(parent);await settle(main);restore();
 const replies:((response:Response)=>void)[]=[],transport=vi.fn<typeof fetch>(()=>new Promise<Response>((resolve,reject)=>{if(failure==='network')reject(new TypeError('synthetic offline'));else if(failure==='old401')replies.push(resolve);else resolve(new Response(null,{status:Number(failure)}));}));
 const http=new HttpRepository('/api',transport,accessToken),fallback=h.request.getMockImplementation()!;
 h.request.mockImplementation((path,method,body)=>!method||method==='GET'?http.request(path,method,body):fallback(path,method,body));
 expect(accessToken.rotate('synthetic-runtime-b',60,accessToken.credentialSnapshot())).toBe(true);restore();await settle(parent);
 if(failure!=='403')await settle(main);
 if(failure==='old401'){expect(replies).toHaveLength(2);expect(accessToken.rotate('synthetic-runtime-c',60,accessToken.credentialSnapshot())).toBe(true);for(const reply of replies)reply(new Response(null,{status:401}));await settle(parent);await settle(main);expect(accessToken.isAvailable()).toBe(true);}
 if(failure==='403'){expect(elements(parent()).filter(element=>element.type===RuntimeInteraction)).toHaveLength(0);expect(transport).toHaveBeenCalledTimes(2);}
 else{restore();const notice=find<{children:ReactNode}>(main(),'div',props=>elements(props.children).some(element=>element.type===Alert));expect(renderToStaticMarkup(notice)).toContain(failure==='old401'?'凭证已更新':'后台核对暂未完成');button(view(),'确认转交').props.onClick?.({} as never);await settle(view);expect(transport).toHaveBeenCalledTimes(2);}
 expect(posts()).toHaveLength(1);
});

function deferred<T=unknown>(){
 let resolve!:(value:T)=>void,reject!:(reason:unknown)=>void;
 const promise=new Promise<T>((done,failed)=>{resolve=done;reject=failed;});return {promise,resolve,reject};
}
function lose(){h.clock+=60000;expect(accessToken.checkAvailability()).toBe(false);}
function recover(){expect(accessToken.rotate('synthetic-runtime-recovered',60,accessToken.credentialSnapshot())).toBe(true);}
it.each(['success','401','403','network'])('keeps unknown task intent and copyable ordinary input after loss with late %s',async outcome=>{
 h.view!.fields.push({id:id('0'),label:'Synthetic ordinary text',section:'',field_type:'text',required:false,readonly:false,validation,value:''});
 const pending=deferred(),fallback=h.request.getMockImplementation()!;
 h.request.mockImplementation((path,method,body)=>method==='POST'?pending.promise:fallback(path,method,body));
 const view=await open();fill(view);check(view);
 const field=find<Parameters<typeof RuntimeFields>[0]>(view(),RuntimeFields);
 field.props.onChange?.(id('0'),'Synthetic draft');
 const submit=button(view(),'确认转交').props.onClick;submit?.({} as never);submit?.({} as never);
 await settle(view);expect(posts()).toHaveLength(1);lose();
 let tree=view();expect(button(tree,'确认转交').props.busy).toBe(false);
 expect(find<Parameters<typeof Textarea>[0]>(tree,Textarea).props).toMatchObject({value:'Original comment（虚构）',readOnly:true,disabled:false});
 const form=RuntimeFields(find<Parameters<typeof RuntimeFields>[0]>(tree,RuntimeFields).props);
 expect(find<Parameters<typeof Input>[0]>(form,Input,props=>props.value==='Synthetic draft').props).toMatchObject({readOnly:true,disabled:false});
 expect(find<Parameters<typeof Select>[0]>(tree,Select).props.disabled).toBe(true);
 expect(find<Parameters<typeof Checkbox>[0]>(tree,Checkbox).props.checked).toBe(true);
 recover();await settle(view);
 if(outcome==='success')pending.resolve(receipt());else pending.reject(outcome==='network'?new Error('synthetic loss'):new HttpResponseError(Number(outcome),'permission','synthetic refusal'));
 tree=await settle(view);expect(find<Parameters<typeof CommandReceipt>[0]>(tree,CommandReceipt).props.receipt).toBeUndefined();
 expect(find<Parameters<typeof Checkbox>[0]>(tree,Checkbox).props.checked).toBe(true);
 expect(button(tree,'确认转交').props.disabled).toBe(true);button(tree,'确认转交').props.onClick?.({} as never);
 await settle(view);expect(posts()).toHaveLength(1);expect(h.request.mock.calls.some(([path])=>path.startsWith('/runtime-commands/'))).toBe(false);
});
it.each(['rotate-401','rotate-403','rotate-200','current-401','current-403'])('retains real runtime HTTP authority for %s',async outcome=>{
 const pending=deferred<Response>(),transport=vi.fn<typeof fetch>().mockReturnValue(pending.promise);
 const http=new HttpRepository('/api',transport,accessToken),fallback=h.request.getMockImplementation()!;
 h.request.mockImplementation((path,method,body)=>{
  if(method!=='POST')return fallback(path,method,body);
  h.lastKey=(body as {idempotency_key:string}).idempotency_key;return http.request(path,method,body);
 });
 const view=await open();fill(view);check(view);click(view(),'确认转交');await settle(view);
 if(outcome.startsWith('rotate'))expect(accessToken.rotate('synthetic-runtime-rotated',60,accessToken.credentialSnapshot())).toBe(true);
 pending.resolve(outcome.endsWith('200')?Response.json(receipt()):new Response(null,{status:Number(outcome.slice(-3))}));
 const tree=await settle(view),rejected=outcome.endsWith('403');
 expect(find<Parameters<typeof Checkbox>[0]>(tree,Checkbox).props.checked).toBe(!rejected);
 expect(find<Parameters<typeof CommandReceipt>[0]>(tree,CommandReceipt).props.receipt!==undefined).toBe(outcome.endsWith('200'));
 expect(find<Parameters<typeof Textarea>[0]>(tree,Textarea).props.value).toBe('Original comment（虚构）');
 expect(accessToken.isAvailable()).toBe(outcome!=='current-401');
 expect(renderToStaticMarkup(tree).includes('刷新任务并保留输入')).toBe(rejected);
 button(tree,'确认转交').props.onClick?.({} as never);await settle(view);expect(transport).toHaveBeenCalledTimes(1);
});
it.each([['receipt',true],['receipt',false],['task',true],['task',false]] as const)('isolates late %s read and finally from a recovered read (success=%s)',async(kind,success)=>{
 if(kind==='task')h.writeError=new HttpResponseError(409,'conflict','synthetic conflict');
 const view=await open();fill(view);check(view);click(view(),'确认转交');await settle(view);
 const old=deferred(),next=deferred(),fallback=h.request.getMockImplementation()!;
 const path=kind==='receipt'?'/runtime-commands/'+id('9'):'/human-tasks/'+id('1')+'/interaction';
 let reads=0;h.request.mockImplementation((url,method,body)=>url===path?(++reads===1?old.promise:next.promise):fallback(url,method,body));
 const refresh=()=>kind==='receipt'?find<Parameters<typeof CommandReceipt>[0]>(view(),CommandReceipt).props.onRefresh!():click(view(),'刷新任务并保留输入');
 refresh();await settle(view);lose();recover();await settle(view);refresh();await settle(view);expect(reads).toBe(2);
 if(success)old.resolve(kind==='receipt'?receipt('succeeded'):{...h.view!,task:{...h.view!.task,revision:99}});else old.reject(new Error('synthetic late read'));
 let tree=await settle(view);expect(button(tree,'确认转交').props.busy).toBe(true);
 expect(find<Parameters<typeof CommandReceipt>[0]>(tree,CommandReceipt).props.receipt?.state).not.toBe('succeeded');
 next.resolve(kind==='receipt'?receipt('failed'):{...h.view!,task:{...h.view!.task,revision:8}});
 tree=await settle(view);expect(button(tree,'确认转交').props.busy).toBe(false);
 expect(find<Parameters<typeof Textarea>[0]>(tree,Textarea).props.value).toBe('Original comment（虚构）');
 expect(posts()).toHaveLength(1);
});
it('rejects submit and close captured before synchronous expiry recovery',async()=>{
 const view=await open();fill(view);check(view);await settle(view);
 const submit=button(view(),'确认转交').props.onClick,close=find<Parameters<typeof Modal>[0]>(view(),Modal).props.onClose;
 const stop=accessToken.subscribe(()=>{if(!accessToken.isAvailable())recover();});
 try{h.clock=60000;submit?.({} as never);close();await settle(view);expect(posts()).toHaveLength(0);}
 finally{stop();}
});
it('fences old selection and close callbacks while preserving a current healthy close',async()=>{
 const changed=vi.fn(),main=()=>capture(()=>RuntimeInteraction({taskId:id('1'),onChanged:changed}));
 await settle(main);const oldSelect=button(main(),'转交').props.onClick;lose();recover();oldSelect?.({} as never);
 expect(elements(main()).some(element=>typeof element.type==='function'&&element.props.action==='transfer')).toBe(false);
 await settle(main);click(main(),'转交');
 const dialog=()=>elements(main()).find(element=>typeof element.type==='function'&&element.props.action==='transfer')!;
 const old=dialog(),oldClose=old.props.onClose as ()=>void;
 const confirmation=()=>{const row=dialog();return capture(()=>(row.type as (props:typeof row.props)=>ReactNode)(row.props),'confirmation');};
 await settle(confirmation);const oldModalClose=find<Parameters<typeof Modal>[0]>(confirmation(),Modal).props.onClose;
 const oldCancel=button(confirmation(),'取消').props.onClick;
 lose();recover();await settle(main);oldClose();oldModalClose();oldCancel?.({} as never);
 expect(dialog()).toBeDefined();expect(changed).not.toHaveBeenCalled();
 const currentClose=dialog().props.onClose as ()=>void;
 expect(accessToken.rotate('synthetic-healthy-close',60,accessToken.credentialSnapshot())).toBe(true);
 currentClose();expect(changed).toHaveBeenCalledOnce();expect(dialog()).toBeUndefined();
});
it('allows the current close after policy recheck while rejecting old close callbacks',async()=>{
 const changed=vi.fn(),main=()=>capture(()=>RuntimeInteraction({taskId:id('1'),onChanged:changed}));
 await settle(main);click(main(),'转交');
 const dialog=()=>elements(main()).find(element=>typeof element.type==='function'&&element.props.action==='transfer')!;
 const view=()=>{const row=dialog();return capture(()=>(row.type as (props:typeof row.props)=>ReactNode)(row.props),'confirmation');};
 await settle(view);const oldClose=find<Parameters<typeof Modal>[0]>(view(),Modal).props.onClose;
 const oldCancel=button(view(),'取消').props.onClick;
 accessToken.recheck();await settle(main);await settle(view);oldClose();oldCancel?.({} as never);
 expect(changed).not.toHaveBeenCalled();expect(dialog()).toBeDefined();
 expect(renderToStaticMarkup(view())).toContain('会话已变化，请关闭后重新读取任务');
 expect(button(view(),'取消').props.disabled).toBe(false);
 find<Parameters<typeof Modal>[0]>(view(),Modal).props.onClose();expect(changed).toHaveBeenCalledOnce();expect(dialog()).toBeUndefined();
});

const fileField=(value:string|null,readonly=false):RuntimeField=>({id:id('f'),label:'简历附件',section:'',field_type:'file',required:true,readonly,validation:{minimum:null,maximum:null,min_length:null,max_length:null,choices:[]},value}) as RuntimeField;

it('start forms show a hint for file fields instead of the old approved-capability text',()=>{
 const markup=renderToStaticMarkup(<RuntimeFields fields={[fileField(null)]} values={{}} onChange={()=>undefined}/>);
 expect(markup).toContain('发起后在待办中上传');
 expect(markup).not.toContain('需要已批准的附件能力');
});

it('task forms give an editable file field a select of this instance and an upload input',()=>{
 const markup=renderToStaticMarkup(<RuntimeFields instanceId={id('1')} fields={[fileField(null)]} values={{}} onChange={()=>undefined}/>);
 expect(markup).toContain('请选择本流程已有附件');
 expect(markup).toContain('type="file"');
 expect(markup).toContain('上传文件 简历附件');
});

it('read-only file fields never print the attachment id',()=>{
 const attachment=id('a');
 const markup=renderToStaticMarkup(<RuntimeFields instanceId={id('1')} fields={[fileField(attachment,true)]} values={{}}/>);
 expect(markup).toContain('已附加文件');
 expect(markup).not.toContain(attachment);
});

it('the task dialog passes its task instance to the fields',async()=>{
 const view=await open();
 expect(find<Parameters<typeof RuntimeFields>[0]>(view(),RuntimeFields).props.instanceId).toBe(id('2'));
});

it('shows read-only values as people read them',()=>{
  expect(readOnlyText(true)).toBe('是');
  expect(readOnlyText(false)).toBe('否');
  expect(readOnlyText(null)).toBe('—');
  expect(readOnlyText('')).toBe('—');
  expect(readOnlyText(0)).toBe('0');
  expect(readOnlyText('采购笔记本')).toBe('采购笔记本');
});

const returned={node_id:'approve',node_name:'方案部审批',action:'reject' as const,outcome:'rejected',items:[{handler_name:'王经理',comment:'利率太少',at:now}]};
it('shows why a task came back above its fields, and the returned badge only while it is open',async()=>{
 const render=async(state:'assigned'|'completed')=>{
  h.states={};h.effects=[];h.view={...interaction(),task:{...interaction().task,state},returned};
  return settle(()=>capture(()=>RuntimeInteraction({taskId:id('1')})));
 };
 const open=await render('assigned');
 const openCard=open as ReactElement<{actions:ReactElement;children:ReactNode}>;
 expect(html(openCard.props.actions)).toContain('被退回，待处理');
 const markup=html(find<Parameters<typeof ReturnedAlert>[0]>(open,ReturnedAlert));
 for(const text of ['alert tone-amber','已被退回：方案部审批','王经理 · ','退回原因：利率太少','处理结果：rejected'])expect(markup).toContain(text);
 const order=elements(open).map(element=>element.type);
 expect(order.indexOf(ReturnedAlert)).toBeGreaterThan(-1);
 expect(order.indexOf(ReturnedAlert)).toBeLessThan(order.indexOf(RuntimeFields));
 const finished=await render('completed') as ReactElement<{actions:ReactElement;children:ReactNode}>;
 expect(html(finished.props.actions)).not.toContain('被退回');
 expect(elements(finished).some(element=>element.type===ReturnedAlert)).toBe(true);
 h.states={};h.effects=[];h.view=interaction();
 expect(elements(await settle(()=>capture(()=>RuntimeInteraction({taskId:id('1')})))).some(element=>element.type===ReturnedAlert)).toBe(false);
});
it('names the state of an open returned task and keeps the ordinary label otherwise',()=>{
 for(const state of ['unclaimed','assigned','in_progress'] as const)expect(taskStateLabel(state,returned)).toBe('被退回，待处理');
 expect(taskStateLabel('completed',returned)).not.toContain('退回');
 expect(taskStateLabel('assigned',undefined)).not.toContain('退回');
 expect(taskStateLabel('assigned',false)).not.toContain('退回');
});

/** Opens the dialog of a command the server has accepted but not finished, and confirms it. */
async function confirmPending(changed=vi.fn()){
 vi.useFakeTimers();h.receiptState='pending';
 const main=()=>capture(()=>RuntimeInteraction({taskId:id('1'),onChanged:changed}));
 await settle(main);click(main(),'转交');
 const dialog=()=>elements(main()).find(element=>typeof element.type==='function'&&element.props.action==='transfer');
 const view=()=>{const row=dialog()!;return capture(()=>(row.type as (props:typeof row.props)=>ReactNode)(row.props),'confirmation');};
 await settle(view);fill(view);check(view);click(view(),'确认转交');await settle(view);
 return {main,dialog,view,changed};
}
const commandReads=()=>h.request.mock.calls.filter(call=>call[0].startsWith('/runtime-commands/'));
const receiptProps=(tree:ReactNode)=>find<Parameters<typeof CommandReceipt>[0]>(tree,CommandReceipt).props;
const tick=async(ms:number,view:()=>ReactNode)=>{await vi.advanceTimersByTimeAsync(ms);return settle(view);};

it('follows a pending command by itself, then closes the dialog, rereads the task and says it took effect',async()=>{
 try{
  const {main,dialog,view,changed}=await confirmPending();
  const waiting=view();
  expect(receiptProps(waiting)).toMatchObject({waiting:true,onRefresh:undefined});
  expect(renderToStaticMarkup(waiting)).toContain('正在处理，请稍候');
  expect(button(waiting,'正在处理…').props.busy).toBe(true);
  expect(button(waiting,'返回任务').props.disabled).toBe(false);
  h.receiptState='succeeded';h.view={...h.view!,task:{...h.view!.task,revision:8}};
  await vi.advanceTimersByTimeAsync(500);const tree=await settle(main);
  expect(dialog()).toBeUndefined();expect(changed).toHaveBeenCalledOnce();expect(posts()).toHaveLength(1);expect(commandReads()).toHaveLength(1);
  const markup=renderToStaticMarkup(tree);
  expect(markup).toContain('已转交，处理已生效');expect(markup).toContain('修订 8');expect(markup).not.toContain('skeleton');
  await tick(5000,main);expect(commandReads()).toHaveLength(1);
 }finally{vi.useRealTimers();}
});
it('keeps a failed command open with its input, and lets the reread task be confirmed again',async()=>{
 try{
  const {dialog,view,changed}=await confirmPending();
  h.receiptState='failed';let tree:ReactNode=await tick(500,view);
  expect(dialog()).toBeDefined();expect(changed).not.toHaveBeenCalled();
  expect(find<Parameters<typeof Textarea>[0]>(tree,Textarea).props.value).toBe('Original comment（虚构）');
  expect(receiptProps(tree).receipt?.state).toBe('failed');expect(receiptProps(tree).onRefresh).toBeUndefined();
  expect(button(tree,'确认转交').props.disabled).toBe(true);
  click(tree,'刷新任务并保留输入');await settle(view);check(view);tree=view();
  expect(button(tree,'确认转交').props.disabled).toBe(false);expect(posts()).toHaveLength(1);
  await tick(5000,view);expect(commandReads()).toHaveLength(1);
 }finally{vi.useRealTimers();}
});
it('offers a manual reread after sixty seconds without a result, and that read finishes the dialog',async()=>{
 try{
  const {main,dialog,view,changed}=await confirmPending();
  let tree=await tick(61500,view);
  expect(receiptProps(tree).waiting).toBe(false);expect(receiptProps(tree).onRefresh).toBeDefined();
  expect(renderToStaticMarkup(CommandReceipt(receiptProps(tree)))).toContain('重新查询结果');
  expect(button(tree,'确认转交').props.disabled).toBe(true);
  const read=commandReads().length;tree=await tick(10000,view);expect(commandReads()).toHaveLength(read);
  h.receiptState='succeeded';receiptProps(tree).onRefresh!();await settle(main);await settle(main);
  expect(dialog()).toBeUndefined();expect(changed).toHaveBeenCalledOnce();expect(posts()).toHaveLength(1);
 }finally{vi.useRealTimers();}
});
it('stops following when the session changes mid-wait',async()=>{
 try{
  const {main,view,changed}=await confirmPending();
  await tick(500,view);expect(commandReads()).toHaveLength(1);
  accessToken.recheck();h.receiptState='succeeded';
  await settle(main);const tree=await tick(10000,view);
  expect(commandReads()).toHaveLength(1);expect(changed).not.toHaveBeenCalled();expect(posts()).toHaveLength(1);
  expect(receiptProps(tree).waiting).toBe(false);
 }finally{vi.useRealTimers();}
});
it('may be closed while waiting: the dialog stops reading and the card still converges once',async()=>{
 try{
  const {main,dialog,view,changed}=await confirmPending();
  h.view={...h.view!,task:{...h.view!.task,pending_command_id:id('9')}};
  click(view(),'返回任务');expect(dialog()).toBeUndefined();expect(changed).toHaveBeenCalledOnce();
  let tree=await tick(100,main);expect(renderToStaticMarkup(tree)).toContain('正在处理，请稍候');
  h.view={...h.view!,task:{...h.view!.task,pending_command_id:null,revision:9}};
  await vi.advanceTimersByTimeAsync(500);await settle(main);tree=await settle(main);
  expect(commandReads()).toHaveLength(0);expect(changed).toHaveBeenCalledTimes(2);
  expect(renderToStaticMarkup(tree)).toContain('修订 9');expect(renderToStaticMarkup(tree)).not.toContain('正在处理');
  await tick(5000,main);expect(changed).toHaveBeenCalledTimes(2);
 }finally{vi.useRealTimers();}
});
it('waits quietly for a command already running on a loaded task, without a skeleton, and reports it once',async()=>{
 vi.useFakeTimers();
 try{
  const changed=vi.fn(),main=()=>capture(()=>RuntimeInteraction({taskId:id('1'),onChanged:changed}));
  h.view={...h.view!,task:{...h.view!.task,pending_command_id:id('9')}};
  let tree=await settle(main);
  for(let i=0;i<3;i++){tree=await tick(500,main);expect(renderToStaticMarkup(tree)).toContain('正在处理，请稍候');expect(renderToStaticMarkup(tree)).not.toContain('skeleton');}
  expect(changed).not.toHaveBeenCalled();
  h.view={...h.view!,task:{...h.view!.task,pending_command_id:null}};
  await vi.advanceTimersByTimeAsync(500);await settle(main);tree=await settle(main);
  expect(changed).toHaveBeenCalledOnce();expect(renderToStaticMarkup(tree)).not.toContain('正在处理');
  const loads=h.request.mock.calls.length;await tick(5000,main);expect(h.request.mock.calls).toHaveLength(loads);
  expect(posts()).toHaveLength(0);
 }finally{vi.useRealTimers();}
});
