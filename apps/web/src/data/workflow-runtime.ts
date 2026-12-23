import {platformId} from './access';
import {DataError} from './contracts';
import {decodeTimeLimitStatus} from './time-limit';
import type {RuntimePage,RuntimeTask,RuntimeSummary,SummaryItem,TaskSummary,ReturnInfo,RuntimeFailure,RuntimeField,TaskInteraction,RuntimeCommand,TaskInput,TaskCommandInput,RuntimeValue,RuntimeDetail,RuntimeTimeline,RuntimeDeployment,RuntimeStart,RuntimeEvent} from './workflow-runtime-contract';
import { randomId } from './webcrypto';

export interface RuntimeTransport {request(path:string,method?:string,body?:unknown):Promise<unknown>}
export interface WorkFilter {businessId?:string;instanceId?:string}
export interface WorkflowDeploymentRead {id:string;business_id:string;version_id:string;environment:'TEST';snapshot_hash:string;artifact_hash:string;engine_deployment_id:string|null;definition_id:string|null}
export interface WorkflowExecutableCheck {business_id:string;revision:number;executable:boolean;problem:string|null}
function invalid():never{throw new DataError('validation','运行时响应无效，请重新读取');}
function object(value:unknown):Record<string,unknown>{if(!value||typeof value!=='object'||Array.isArray(value))return invalid();return value as Record<string,unknown>;}
function headerText(value:unknown):string|null{return value===undefined||value===null?null:text(value);}
function text(value:unknown):string{if(typeof value!=='string')return invalid();return value;}
function optionalText(value:unknown):string|null{return value===null?null:text(value);}
function id(value:unknown):string{return platformId(value);}
function optionalId(value:unknown):string|null{return value===null?null:id(value);}
function integer(value:unknown,min=0):number{if(typeof value!=='number'||!Number.isSafeInteger(value)||value<min)return invalid();return value;}
function choice<T extends string>(value:unknown,allowed:readonly T[]):T{if(typeof value!=='string'||!allowed.includes(value as T))return invalid();return value as T;}
function array<T>(value:unknown,decode:(v:unknown)=>T):T[]{if(!Array.isArray(value))return invalid();return value.map(decode);}
function boolean(value:unknown):boolean{if(typeof value!=='boolean')return invalid();return value;}
function numeric(value:unknown):number|null{if(value===null)return null;if(typeof value!=='number'||!Number.isFinite(value))return invalid();return value;}
function scalar(value:unknown):RuntimeValue{if(value===null||typeof value==='string'||typeof value==='boolean')return value;return numeric(value);}
function failure(value:unknown):RuntimeFailure|null{if(value===null)return null;const row=object(value);if(row.automatic_write_retry!==false||!/^[a-z][a-z0-9_]{0,100}$/.test(text(row.code)))return invalid();return {code:text(row.code),category:choice(row.category,['retryable','non_retryable','conflict','intervention_required','reconciliation_needed']),recovery:choice(row.recovery,['reread','correct_input','refresh_and_confirm','repair_required','reconcile']),automatic_write_retry:false};}
function limit(value:unknown):{time_limit?:import('./time-limit').TimeLimitStatus}{try{const status=decodeTimeLimitStatus(value);return status?{time_limit:status}:{};}catch{return invalid();}}
function summaryItems(value:unknown):SummaryItem[]{return array(value,item=>{const row=object(item);return {id:id(row.id),label:text(row.label),value:text(row.value)};});}
function taskSummary(value:unknown):{summary?:TaskSummary}{if(value===undefined||value===null)return {};const row=object(value);return {summary:{applicant_name:headerText(row.applicant_name),items:summaryItems(row.items??[]),...(row.returned===undefined?{}:{returned:boolean(row.returned)})}};}
/** Absent (an older server, or a task that was not sent back) stays absent. */
export function returnInfo(value:unknown):{returned?:ReturnInfo}{if(value===undefined||value===null)return {};const row=object(value),items=array(row.items,item=>{const i=object(item);return {handler_name:headerText(i.handler_name),comment:text(i.comment),at:text(i.at)};});if(!items.length)return invalid();return {returned:{node_id:text(row.node_id),node_name:text(row.node_name),action:choice(row.action,['reject','return']),outcome:headerText(row.outcome),items}};}
function summary(value:unknown):RuntimeSummary{const row=object(value);return {id:id(row.id),business_id:id(row.business_id),version_id:id(row.version_id),deployment_id:id(row.deployment_id),business_name:text(row.business_name),business_status_id:id(row.business_status_id),business_status_label:text(row.business_status_label),workflow_state:choice(row.workflow_state,['starting','running','completed','cancelled','intervention_required']),integration_status:choice(row.integration_status,['pending','succeeded','failed','outcome_unknown']),applicant_id:id(row.applicant_id),...(row.applicant_name===undefined?{}:{applicant_name:headerText(row.applicant_name)}),...(row.current_node_name===undefined?{}:{current_node_name:headerText(row.current_node_name)}),revision:integer(row.revision,1),...(row.created_at===undefined||row.created_at===null?{}:{created_at:text(row.created_at)}),updated_at:text(row.updated_at),...limit(row.time_limit),...(row.summary_items===undefined||row.summary_items===null?{}:{summary_items:summaryItems(row.summary_items)})};}
function field(value:unknown):RuntimeField{const row=object(value),validation=object(row.validation);return {id:id(row.id),label:text(row.label),section:text(row.section),field_type:choice(row.field_type,['text','integer','decimal','boolean','date','datetime','choice','file']),required:boolean(row.required),readonly:boolean(row.readonly),validation:{minimum:numeric(validation.minimum),maximum:numeric(validation.maximum),min_length:numeric(validation.min_length),max_length:numeric(validation.max_length),choices:array(validation.choices,text),...fieldReference(validation.reference)},value:scalar(row.value)};}
function fieldReference(value:unknown):{reference?:{table_id:string;field:string}}{if(!value||typeof value!=='object')return {};const row=value as Record<string,unknown>;return typeof row.table_id==='string'&&typeof row.field==='string'&&/^f[1-9][0-9]{0,2}$/.test(row.field)?{reference:{table_id:id(row.table_id),field:row.field}}:{};}
/** Shared S3 field contract decoder for ordinary Conversation projections. */
export function decodeRuntimeField(value:unknown):RuntimeField{return field(value);}
export type RuntimeProjection =
 | {kind:'instances';value:RuntimePage<RuntimeSummary>}
 | {kind:'instance';value:RuntimeDetail}
 | {kind:'task';value:TaskInteraction}
 | {kind:'start';value:RuntimeStart};
/** Reuse the S3 projection contracts without guessing a target from model prose. */
export function decodeRuntimeProjection(value:unknown):RuntimeProjection{
 const row=object(value);
 const shapes=['items','tasks','task','deployment'].filter(key=>Object.hasOwn(row,key));
 if(shapes.length!==1)return invalid();
 switch(shapes[0]){
  case 'items':return {kind:'instances',value:page(value,summary)};
  case 'tasks':return {kind:'instance',value:detail(value)};
  case 'task':return {kind:'task',value:interaction(value)};
  case 'deployment':return {kind:'start',value:start(value)};
  default:return invalid();
 }
}
function interaction(value:unknown):TaskInteraction{
 const row=object(value),result={task:task(row.task),summary:summary(row.summary),node_name:text(row.node_name),fields:array(row.fields,field),actions:array(row.actions,value=>{
  const a=object(value);if(a.confirmation!==true)return invalid();return {action:choice(a.action,['claim','release','complete','submit','approve','reject','return','transfer','delegate','add_participant','withdraw','cancel']),enabled:boolean(a.enabled),confirmation:true as const,requires_reason:boolean(a.requires_reason),requires_input:boolean(a.requires_input),eligible_target_ids:array(a.eligible_target_ids,id),failure:failure(a.failure)};
 }),...returnInfo(row.returned)};
 if(result.task.instance_id!==result.summary.id)return invalid();return result;
}
function command(value:unknown):RuntimeCommand{const row=object(value);return {id:id(row.id),target_id:id(row.target_id),business_id:id(row.business_id),version_id:id(row.version_id),actor_id:id(row.actor_id),kind:choice(row.kind,['deploy','start','task','terminate']),key:text(row.key),request_hash:text(row.request_hash),state:choice(row.state,['pending','dispatching','succeeded','failed','outcome_unknown']),revision:integer(row.revision,1),error_code:optionalText(row.error_code),trace_id:id(row.trace_id),created_at:text(row.created_at),updated_at:text(row.updated_at),failure:failure(row.failure)};}
function detail(value:unknown):RuntimeDetail{const row=object(value);return {summary:summary(row.summary),fields:array(row.fields,field),workflow_nodes:array(row.workflow_nodes,value=>{const n=object(value);return {id:text(n.id),name:text(n.name),kind:text(n.kind)};}),tasks:array(row.tasks,task),next_task_cursor:optionalId(row.next_task_cursor)};}
function event(value:unknown):RuntimeEvent{const row=object(value);return {id:id(row.id),aggregate_id:id(row.aggregate_id),instance_id:optionalId(row.instance_id),business_id:id(row.business_id),version_id:id(row.version_id),actor_id:optionalId(row.actor_id),event_type:text(row.event_type),revision:integer(row.revision,1),command_id:optionalId(row.command_id),trace_id:id(row.trace_id),occurred_at:text(row.occurred_at),source:choice(row.source,['human','engine','system']),node_id:optionalText(row.node_id),outcome:optionalText(row.outcome),cause_event_id:optionalId(row.cause_event_id),engine_occurrence_id:optionalText(row.engine_occurrence_id),from_status_id:optionalId(row.from_status_id),to_status_id:optionalId(row.to_status_id),error_code:optionalText(row.error_code),...(row.comment===undefined||row.comment===null?{}:{comment:text(row.comment)})};}
function timeline(value:unknown):RuntimeTimeline{const row=object(value);return {instance_id:id(row.instance_id),events:array(row.events,event),diagnostics:array(row.diagnostics,value=>{const d=object(value);return {id:id(d.id),instance_id:id(d.instance_id),scope:choice(d.scope,['workflow_observation','task_observation','timer_execution']),revision:integer(d.revision,1),failure:failure(d.failure),event_id:id(d.event_id),created_at:text(d.created_at)};})};}
function deployment(value:unknown):RuntimeDeployment{const row=object(value);return {id:id(row.id),business_id:id(row.business_id),version_id:id(row.version_id),business_name:text(row.business_name),environment:choice(row.environment,['TEST']),ready:boolean(row.ready)};}
function start(value:unknown):RuntimeStart{const row=object(value);if(row.confirmation!==true)return invalid();return {deployment:deployment(row.deployment),fields:array(row.fields,field),sources:array(row.sources,value=>choice(value,['api','admin_test'])),confirmation:true};}
function task(value:unknown):RuntimeTask{
 const row=object(value);
 return {id:id(row.id),instance_id:id(row.instance_id),engine_task_id:text(row.engine_task_id),node_id:text(row.node_id),
  state:choice(row.state,['unclaimed','assigned','in_progress','completed','cancelled','intervention_required']),
  participants:array(row.participants,value=>{const p=object(value);return {id:id(p.id),user_id:id(p.user_id),placement:choice(p.placement,['original','before','after','parallel']),state:choice(p.state,['active','waiting','delegated','awaiting_confirmation','completed','closed']),delegate_id:optionalId(p.delegate_id),delegated_outcome:optionalText(p.delegated_outcome),outcome:optionalText(p.outcome),order:integer(p.order)};}),
  candidate_ids:array(row.candidate_ids,id),pending_command_id:optionalId(row.pending_command_id),revision:integer(row.revision,1),error_code:optionalText(row.error_code),created_at:text(row.created_at),updated_at:text(row.updated_at),...limit(row.time_limit),...taskSummary(row.summary)};
}
function page<T>(value:unknown,decode:(v:unknown)=>T):RuntimePage<T>{const row=object(value);return {items:array(row.items,decode),next_cursor:optionalId(row.next_cursor)};}
/** Agent My Work retains the shared S3 page DTOs; never decode a second task model. */
export const decodeRuntimeTaskPage=(value:unknown)=>page(value,task);
export const decodeRuntimeInstancePage=(value:unknown)=>page(value,summary);
function query(filter:WorkFilter,after?:string):string{
 const result=new URLSearchParams();if(filter.businessId)result.set('business_id',id(filter.businessId));if(filter.instanceId)result.set('instance_id',id(filter.instanceId));if(after)result.set('after_id',id(after));return result.size?'?'+result:'';
}
export class RuntimeRepository {
 constructor(readonly transport:RuntimeTransport){}
 async tasks(filter:WorkFilter={},after?:string){return page(await this.transport.request('/human-tasks'+query(filter,after)),task);}
 async interaction(taskId:string){const result=interaction(await this.transport.request('/human-tasks/'+id(taskId)+'/interaction'));if(result.task.id!==taskId)return invalid();return result;}
 async action(taskId:string,body:TaskCommandInput){const result=command(await this.transport.request('/human-tasks/'+id(taskId)+'/actions','POST',body));if(result.target_id!==taskId||result.kind!=='task'||result.key!==body.idempotency_key)return invalid();return result;}
 async receipt(commandId:string){const result=command(await this.transport.request('/runtime-commands/'+id(commandId)));if(result.id!==commandId)return invalid();return result;}
 async instances(businessId?:string,after?:string){return page(await this.transport.request('/business-instances'+query({businessId},after)),summary);}
 async detail(instanceId:string){const result=detail(await this.transport.request('/business-instances/'+id(instanceId)+'/detail'));if(result.summary.id!==instanceId||result.tasks.some(t=>t.instance_id!==instanceId))return invalid();return result;}
 async timeline(instanceId:string){const result=timeline(await this.transport.request('/business-instances/'+id(instanceId)+'/timeline'));if(result.instance_id!==instanceId||result.events.some(e=>e.instance_id!==instanceId)||result.diagnostics.some(d=>d.instance_id!==instanceId))return invalid();return result;}
 async deployments(businessId?:string,after?:string){return page(await this.transport.request('/workflow-deployments'+query({businessId},after)),deployment);}
 async deploy(businessId:string,versionId:string,key:string){const result=command(await this.transport.request('/workflow-deployments','POST',{business_id:id(businessId),version_id:id(versionId),environment:'TEST',idempotency_key:key}));if(result.kind!=='deploy'||result.key!==key||result.business_id!==businessId||result.version_id!==versionId)return invalid();return result;}
 async deployment(deploymentId:string):Promise<WorkflowDeploymentRead>{const row=object(await this.transport.request('/workflow-deployments/'+id(deploymentId)));const result={id:id(row.id),business_id:id(row.business_id),version_id:id(row.version_id),environment:choice(row.environment,['TEST']),snapshot_hash:text(row.snapshot_hash),artifact_hash:text(row.artifact_hash),engine_deployment_id:optionalText(row.engine_deployment_id),definition_id:optionalText(row.definition_id)};if(result.id!==deploymentId||![result.snapshot_hash,result.artifact_hash].every(value=>/^[a-f0-9]{64}$/.test(value))||[result.engine_deployment_id,result.definition_id].some(value=>value!==null&&!value.trim()))return invalid();return result;}
 async executableCheck(businessId:string):Promise<WorkflowExecutableCheck>{const row=object(await this.transport.request('/businesses/'+id(businessId)+'/executable-check'));const result={business_id:id(row.business_id),revision:integer(row.revision,1),executable:boolean(row.executable),problem:optionalText(row.problem)};if(result.business_id!==businessId||result.executable&&result.problem!==null)return invalid();return result;}
 async startInteraction(deploymentId:string){const result=start(await this.transport.request('/workflow-deployments/'+id(deploymentId)+'/start-interaction'));if(result.deployment.id!==deploymentId)return invalid();return result;}
 async start(deploymentId:string,fields:Record<string,RuntimeValue>,key:string){const result=command(await this.transport.request('/business-instances','POST',{deployment_id:id(deploymentId),source:'admin_test',idempotency_key:key,fields}));if(result.kind!=='start'||result.key!==key)return invalid();return result;}
}
/** One explicitly confirmed intent. Repeated clicks share one request, including a lost response. */
export class RuntimeSubmission {
 private pending:Promise<RuntimeCommand>|undefined;
 private result:RuntimeCommand|undefined;
 constructor(private readonly write:()=>Promise<RuntimeCommand>,private readonly read:(id:string)=>Promise<RuntimeCommand>){}
 submit():Promise<RuntimeCommand>{this.pending??=this.write().then(result=>{this.result=result;return result;});return this.pending;}
 async refresh():Promise<RuntimeCommand>{if(!this.result)throw new DataError('conflict','尚无可验证回执，请核对实例与服务端命令；不要重复发起');const result=await this.read(this.result.id);this.result=result;return result;}
}
export class RuntimeService {
 constructor(readonly repository:RuntimeRepository){}
 async tasks(filter:WorkFilter={}):Promise<RuntimeTask[]>{return this.collect(after=>this.repository.tasks(filter,after));}
 interaction(taskId:string){return this.repository.interaction(taskId);}
 instances(businessId?:string){return this.collect(after=>this.repository.instances(businessId,after));}
 async detail(instanceId:string){const result=await this.repository.detail(instanceId);return result.next_task_cursor?{...result,tasks:await this.tasks({instanceId}),next_task_cursor:null}:result;}
 timeline(instanceId:string){return this.repository.timeline(instanceId);}
 deployments(businessId?:string){return this.collect(after=>this.repository.deployments(businessId,after));}
 startInteraction(deploymentId:string){return this.repository.startInteraction(deploymentId);}
 prepareStart(view:RuntimeStart,fields:Record<string,RuntimeValue>,confirmed:boolean,key:string=randomId()):RuntimeSubmission{
  if(!confirmed||!view.deployment.ready||!view.sources.includes('admin_test'))throw new DataError('validation','请确认可执行的部署');
  for(const name of Object.keys(fields))if(!view.fields.some(f=>f.id===name&&!f.readonly))throw new DataError('validation','字段不属于可提交范围');
  const values={...fields},deploymentId=view.deployment.id,businessId=view.deployment.business_id,versionId=view.deployment.version_id;
  return new RuntimeSubmission(async()=>{const result=await this.repository.start(deploymentId,values,key);if(result.business_id!==businessId||result.version_id!==versionId)return invalid();return result;},id=>this.repository.receipt(id));
 }
 prepareTask(view:TaskInteraction,input:TaskInput,key:string=randomId()):RuntimeSubmission{
  const option=view.actions.find(a=>a.action===input.action);
  if(!input.confirmed||!option?.enabled||view.task.pending_command_id)throw new DataError('permission','请确认当前可用动作与任务修订');
  if(option.requires_reason&&!input.comment.trim())throw new DataError('validation','请填写处理原因');
  const target=input.target_user_id??null;
  if(['transfer','delegate','add_participant'].includes(input.action)?!target||!option.eligible_target_ids.includes(target):target!==null)throw new DataError('validation','请选择当前允许的处理人');
  for(const name of Object.keys(input.fields))if(!view.fields.some(f=>f.id===name&&!f.readonly))throw new DataError('validation','字段不属于本节点可编辑范围');
  const body:TaskCommandInput={action:input.action,expected_revision:view.task.revision,idempotency_key:key,confirmed:true,comment:input.comment,target_user_id:target,fields:{...input.fields}};
  const taskId=view.task.id,businessId=view.summary.business_id,versionId=view.summary.version_id;
  return new RuntimeSubmission(async()=>{const result=await this.repository.action(taskId,body);if(result.business_id!==businessId||result.version_id!==versionId)return invalid();return result;},id=>this.repository.receipt(id));
 }
 private async collect<T extends {id:string}>(read:(after?:string)=>Promise<RuntimePage<T>>):Promise<T[]>{
  const rows=new Map<string,T>(),seen=new Set<string>();let after:string|undefined;
  for(let count=0;count<1000;count++){
   const result=await read(after);for(const item of result.items)rows.set(item.id,item);
   if(result.next_cursor===null)return [...rows.values()];
   if(seen.has(result.next_cursor))throw new DataError('validation','运行时分页游标重复');
   seen.add(result.next_cursor);after=result.next_cursor;
  }
  throw new DataError('validation','运行时分页超过安全上限，请缩小业务范围');
 }
}

export const decodeRuntimeCommand=command;
