import { Children, isValidElement, type ChangeEvent, type ReactElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { beforeEach, expect, it, vi } from 'vitest';
import { runtimeClient } from '../data/runtime-client';
import type { AccountLabel } from '../data/account-labels';
import type { RuntimeDetail, RuntimeEvent, RuntimeSummary, RuntimeTask, RuntimeTimeline as Timeline } from '../data/workflow-runtime-contract';
import { Button, ErrorState, Input, PageHeader, Pagination, Select, Table, Tabs } from '../ui/components';
import { RuntimeInteraction } from './RuntimeInteraction';
import { TerminateTestInstance } from './TerminateTestInstances';
import { RealRuntimeDetail, RealRuntimeList, RealWorkItems, RuntimeStateCards, RuntimeTimeline } from './RealRuntime';

const h=vi.hoisted(()=>({capture:false,cursor:0,slots:[] as unknown[],data:undefined as unknown,error:undefined as string|undefined,loading:false,reads:[] as (()=>Promise<unknown>)[],reload:vi.fn(),timeline:{instance_id:'instance-synthetic',events:[],diagnostics:[]},labels:vi.fn<(ids:readonly string[],enabled:boolean)=>ReadonlyMap<string,AccountLabel>>()}));
vi.mock('../ui/use-account-labels',()=>({useAccountLabels:h.labels}));
vi.mock('react',async original=>{
 const actual=await original<typeof import('react')>();
 return {...actual,useState:(initial:unknown)=>{
  if(!h.capture)return actual.useState(initial);const index=h.cursor++;
  if(!(index in h.slots))h.slots[index]=typeof initial==='function'?initial():initial;
  return [h.slots[index],(value:unknown)=>{h.slots[index]=typeof value==='function'?value(h.slots[index]):value;}];
 },useCallback:(callback:unknown,deps:unknown[])=>h.capture?callback:actual.useCallback(callback as never,deps)};
});
vi.mock('./RuntimeInteraction',()=>({RuntimeFields:()=>null,RuntimeInteraction:()=>null,useRuntimeRead:(read:()=>Promise<unknown>)=>{
 if(h.capture)h.reads.push(read);return {data:h.capture?h.data:h.timeline,error:h.capture?h.error:undefined,loading:h.capture?h.loading:false,reload:h.reload};
}}));
vi.mock('./InstanceAttachments',()=>({InstanceAttachments:()=>null}));
const time='2026-10-18T00:00:00Z';
const summary:RuntimeSummary={id:'instance-synthetic',business_id:'business-synthetic',version_id:'version-synthetic',deployment_id:'deployment-synthetic',business_name:'Agent Business 名称（虚构）',business_status_id:'custom-status',business_status_label:'succeeded',workflow_state:'completed',integration_status:'succeeded',applicant_id:'human-synthetic',revision:8,updated_at:time};
const task=(state:RuntimeTask['state'],index=0):RuntimeTask=>({id:'task-'+index,instance_id:summary.id,engine_task_id:'engine-task-'+index,node_id:'node-'+index,state,participants:[{id:'participant-synthetic',user_id:'human-synthetic',placement:'original',state:'completed',delegate_id:null,delegated_outcome:'succeeded',outcome:'approve',order:0}],candidate_ids:['human-synthetic'],pending_command_id:null,revision:3,error_code:null,created_at:time,updated_at:time});
const event=(event_type:string,index:number,source:RuntimeEvent['source']='human',outcome:string|null=null):RuntimeEvent=>({id:'event-'+index,aggregate_id:'aggregate-synthetic',instance_id:summary.id,business_id:summary.business_id,version_id:summary.version_id,actor_id:source==='human'?'human-synthetic':null,event_type,revision:index,command_id:null,trace_id:'trace-synthetic',occurred_at:time,source,node_id:'node-0',outcome,cause_event_id:null,engine_occurrence_id:null,from_status_id:null,to_status_id:'custom-status',error_code:null});
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
function find<T>(node:ReactNode,type:unknown,match:(props:T)=>boolean=()=>true):ReactElement<T>{const found=elements(node).find(element=>element.type===type&&match(element.props as T));if(!found)throw new Error('Expected actual component was not rendered');return found as ReactElement<T>;}
function view(render:()=>ReactNode){h.capture=true;h.cursor=0;try{return render();}finally{h.capture=false;}}
const html=(node:ReactNode)=>renderToStaticMarkup(node);
beforeEach(()=>{h.capture=false;h.cursor=0;h.slots=[];h.data=undefined;h.error=undefined;h.loading=false;h.reads=[];h.reload.mockReset();vi.restoreAllMocks();h.labels.mockReset().mockReturnValue(new Map());});

it('localizes platform events and all diagnostic recovery labels while preserving business outcomes and error codes',()=>{
 const value:Timeline={instance_id:summary.id,events:[event('task.delegated',1,'human','approve'),event('task.delegation_resolved',2,'engine','succeeded'),event('custom.event（虚构）',3,'system','instance.completed'),{...event('constructor',4),error_code:'ENGINE_UNCERTAIN'}],diagnostics:['reread','correct_input','refresh_and_confirm','repair_required','reconcile'].map((recovery,index)=>({id:'diagnostic-'+index,instance_id:summary.id,scope:(['workflow_observation','task_observation','timer_execution'] as const)[index%3],revision:1,failure:{code:'DIAGNOSTIC_'+index,category:'reconciliation_needed',recovery:recovery as NonNullable<Timeline['diagnostics'][number]['failure']>['recovery'],automatic_write_retry:false},event_id:'event-'+index,created_at:time}))};
 const before=structuredClone(value),markup=html(<RuntimeTimeline value={value}/>);
 for(const text of ['任务已委派','委派结果已返回原处理人','人员操作','引擎事实','平台事实','结果 approve','结果 succeeded','结果 instance.completed','custom.event（虚构）','constructor','业务状态标识 custom-status','工作流状态观察','任务状态观察','定时器执行','重新读取','修正输入','刷新后重新确认','需要修复','核对已有执行结果','此诊断不是业务结论。'])expect(markup).toContain(text);
 expect(markup).toContain('操作未完成，请核对当前状态（错误码：ENGINE_UNCERTAIN）');for(let i=0;i<5;i++)expect(markup).toContain('操作未完成，请核对当前状态（错误码：DIAGNOSTIC_'+i+'）');
 expect(markup.match(/alert tone-amber/g)).toHaveLength(5);expect(value).toEqual(before);
});

it('localizes detail descriptions and node kinds without translating business labels, names or task facts',async()=>{
 const kinds=['start','end','human_task','capability','gateway','timer','constructor'];
 const detail:RuntimeDetail={summary:structuredClone(summary),fields:[],workflow_nodes:kinds.map((kind,index)=>({id:'node-'+index,name:kind+' 名称（虚构）',kind})),tasks:[task('unclaimed'),task('completed',1),task('cancelled',2)],next_task_cursor:null};
 const before=structuredClone(detail);h.data=detail;const read=vi.spyOn(runtimeClient,'detail').mockResolvedValue(detail);
 const render=()=>view(()=>RealRuntimeDetail({id:summary.id,endUser:true,mobile:true}));let tree=render();await h.reads.at(-1)!();expect(read).toHaveBeenCalledExactlyOnceWith(summary.id);
 expect(html(tree)).toContain('固定版本 '+summary.version_id);expect(html(tree)).toContain(summary.business_name);expect(html(tree)).not.toContain('当前人员、任务关系');expect(html(tree)).toContain('/my-work?view=tasks&amp;channel=h5');
 expect(elements(tree).filter(element=>element.type===RuntimeInteraction).map(element=>element.props.taskId)).toEqual(['task-0']);
 find<Parameters<typeof Tabs>[0]>(tree,Tabs).props.onChange('workflow');tree=render();const workflow=html(tree);
 for(const label of ['开始','结束','人工任务','企业能力','网关','定时等待'])expect(workflow).toContain(label+' · ');
 for(const kind of kinds)expect(workflow).toContain(kind+' 名称（虚构）');expect(workflow).toContain('constructor · ');
 find<Parameters<typeof Tabs>[0]>(tree,Tabs).props.onChange('tasks');const tasksHtml=html(render());expect(tasksHtml).toContain('badge tone-amber">待认领');expect(tasksHtml).toContain('badge tone-green">已完成');expect(tasksHtml).toContain('badge tone-blue">已取消');
 find<Parameters<typeof Tabs>[0]>(render(),Tabs).props.onChange('records');const records=html(render());expect(records).toContain('部署');expect(records).not.toContain('技术跟踪和审计需要独立授权');expect(records).toContain(summary.deployment_id);expect(detail).toEqual(before);
});

it('retains six raw task filter values, pagination, searches and the independently authorized read',async()=>{
 const states:RuntimeTask['state'][]=['unclaimed','assigned','in_progress','completed','cancelled','intervention_required'];
 const tasks=[...states.map((state,index)=>task(state,index)),...Array.from({length:4},(_,index)=>task('assigned',index+6))],before=structuredClone(tasks);h.data=tasks;
 const read=vi.spyOn(runtimeClient,'tasks').mockResolvedValue(tasks),render=()=>view(()=>RealWorkItems({businessId:summary.business_id,endUser:true,mobile:true}));let tree=render();await h.reads.at(-1)!();expect(read).toHaveBeenCalledExactlyOnceWith({businessId:summary.business_id});
 const select=find<Parameters<typeof Select>[0]>(tree,Select);expect(elements(select.props.children).map(option=>[option.props.value,option.props.children])).toEqual([['','全部状态'],['unclaimed','待认领'],['assigned','已分配'],['in_progress','处理中'],['completed','已完成'],['cancelled','已取消'],['intervention_required','需要介入']]);
 const markup=html(tree);for(const text of ['业务时间线','工作事项','活动任务','任务状态'])expect(markup).toContain(text);
 find<Parameters<typeof Pagination>[0]>(tree,Pagination).props.onChange(2);tree=render();expect(find<Parameters<typeof Table<RuntimeTask>>[0]>(tree,Table).props.rows.map(row=>row.id)).toEqual(['task-8','task-9']);
 find<Parameters<typeof Select>[0]>(tree,Select).props.onChange?.({target:{value:'completed'}} as ChangeEvent<HTMLSelectElement>);tree=render();expect(find<Parameters<typeof Pagination>[0]>(tree,Pagination).props.page).toBe(1);expect(find<Parameters<typeof Table<RuntimeTask>>[0]>(tree,Table).props.rows.map(row=>row.state)).toEqual(['completed']);
 find<Parameters<typeof Select>[0]>(tree,Select).props.onChange?.({target:{value:''}} as ChangeEvent<HTMLSelectElement>);find<Parameters<typeof Input>[0]>(tree,Input).props.onChange?.({target:{value:'node-9'}} as ChangeEvent<HTMLInputElement>);tree=render();expect(find<Parameters<typeof Table<RuntimeTask>>[0]>(tree,Table).props.rows.map(row=>row.id)).toEqual(['task-9']);expect(html(tree)).toContain('/h5/instances/'+summary.id);expect(tasks).toEqual(before);
});

it('keeps business status text separate and excludes terminal tasks from the active view',()=>{
 const tasks=[task('completed'),task('cancelled',1),task('assigned',2)],before=structuredClone(tasks);
 const markup=html(<RuntimeStateCards summary={summary} tasks={tasks}/>);expect(markup).toContain('badge tone-blue">succeeded');expect(markup).toContain('已完成');expect(markup).toContain('已确认');expect(markup).toContain('已分配');
 h.data=tasks;const tree=view(()=>RealWorkItems({activeOnly:true}));expect(find<Parameters<typeof Table<RuntimeTask>>[0]>(tree,Table).props.rows.map(row=>row.id)).toEqual(['task-2']);expect(tasks).toEqual(before);
});

it('explains opaque read errors but preserves existing diagnostics and reload-only recovery',()=>{
 for(const message of ['SOURCE_CHANGED','constructor','已有中文说明','unchanged diagnostic text']){
  h.error=message;
  for(const render of [()=>RealRuntimeDetail({id:summary.id}),()=>RealRuntimeList(),()=>RealWorkItems({})]){
   h.slots=[];const tree=view(render),error=find<Parameters<typeof ErrorState>[0]>(tree,ErrorState);
   expect(error.props.message).toBe(message==='SOURCE_CHANGED'||message==='constructor'?'操作未完成，请核对当前状态（错误码：'+message+'）':message);expect(error.props.onRetry).toBe(h.reload);expect(h.error).toBe(message);
  }
 }
 expect(h.reload).not.toHaveBeenCalled();
});

it('keeps instance names, version facts and route IDs unchanged in the Chinese list',async()=>{
 h.data=[summary];const readInstances=vi.fn().mockResolvedValue([summary]);const tree=view(()=>RealRuntimeList({readInstances,endUser:true,mobile:true}));await h.reads.at(-1)!();expect(readInstances).toHaveBeenCalledExactlyOnceWith();
 const markup=html(tree);expect(markup).toContain("业务实例");expect(markup).toContain(summary.business_name);expect(markup).toContain('badge tone-blue">succeeded');expect(markup).toContain('/h5/instances/'+summary.id);
 find<Parameters<typeof Button>[0]>(find<Parameters<typeof PageHeader>[0]>(tree,PageHeader).props.actions,Button).props.onClick?.({} as never);expect(h.reload).toHaveBeenCalledOnce();expect(h.data).toEqual([summary]);
});

it.each([true,false])('shows only the read applicant account while retaining source IDs (available=%s)',available=>{
 const applicant='a8550000-0000-4000-8000-000000000001',name=available?'Synthetic applicant':'账号不可用 · '+applicant.slice(0,8);
 const detail:RuntimeDetail={summary:{...summary,applicant_id:applicant},fields:[],workflow_nodes:[],tasks:[],next_task_cursor:null};h.data=detail;
 if(available)h.labels.mockReturnValue(new Map([[applicant,{platform_user_id:applicant,status:'available',username:name}]]));
 const tree=view(()=>RealRuntimeDetail({id:summary.id})),markup=html(tree);
 expect(markup).toContain(name);expect(markup).toContain(applicant);expect(markup).toContain(summary.version_id);expect(h.labels).toHaveBeenCalledExactlyOnceWith([applicant],true);
 expect(h.reads).toHaveLength(1);expect(detail.summary.applicant_id).toBe(applicant);
});
it('does not query applicant labels before a successful detail read or for timeline actors',()=>{
 for(const state of ['loading','error','empty']){
  h.loading=state==='loading';h.error=state==='error'?'denied':undefined;h.data=state==='empty'?undefined:{summary};
  view(()=>RealRuntimeDetail({id:summary.id}));expect(h.labels).toHaveBeenLastCalledWith([],false);
 }
 h.labels.mockClear();html(<RuntimeTimeline value={{instance_id:summary.id,events:[event('custom',1,'system'),event('custom',2,'human')],diagnostics:[]}}/>);expect(h.labels).not.toHaveBeenCalled();
});

it('offers 终止测试流程 on the instance card only for non-ended instances',()=>{
 for(const [state,visible] of [['running',true],['intervention_required',true],['starting',true],['completed',false],['cancelled',false]] as const){
  const current={...summary,workflow_state:state};
  h.data={summary:current,fields:[],workflow_nodes:[],tasks:[],next_task_cursor:null} satisfies RuntimeDetail;
  const tree=view(()=>RealRuntimeDetail({id:summary.id}));
  const header=find<Parameters<typeof PageHeader>[0]>(tree,PageHeader);
  const control=find<Parameters<typeof TerminateTestInstance>[0]>(header.props.actions,TerminateTestInstance);
  expect(control.props.instance.id).toBe(summary.id);
  expect(control.props.instance.workflow_state).toBe(state);
  expect(renderToStaticMarkup(<TerminateTestInstance instance={current}/>).includes('终止测试流程')).toBe(visible);
 }
});

it('shows the handling comment and the handler name of a timeline event when they are known',()=>{
 const actor='a1100000-0000-4000-8000-000000000099';
 const value:Timeline={instance_id:summary.id,events:[{...event('task.action_executed',1,'human','accepted'),actor_id:actor,comment:'同意，请总经理审批'}],diagnostics:[]};
 const markup=html(<RuntimeTimeline value={value} actorNames={new Map([[actor,'王经理']])}/>);
 expect(markup).toContain('处理意见：同意，请总经理审批');expect(markup).toContain('处理人 王经理');
 expect(html(<RuntimeTimeline value={{...value,events:[{...value.events[0],comment:undefined}]}}/>)).not.toContain('处理意见');
});
