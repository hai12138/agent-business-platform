import {useCallback,useEffect,useRef,useState,useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import {accountName} from '../data/account-labels';
import {useAccountLabels} from '../ui/use-account-labels';
import {DataError,HttpResponseError} from '../data/contracts';
import {userError} from '../data/user-display';
import {runtimeClient} from '../data/runtime-client';
import type {RuntimeActionName,RuntimeCommand,RuntimeField,RuntimeValue,TaskInteraction} from '../data/workflow-runtime-contract';
import type {RuntimeSubmission} from '../data/workflow-runtime';
import {commandSettled,followRuntime} from '../data/poll';
import {Badge,Alert,Button,Card,Checkbox,ErrorState,Field,Input,Modal,Select,Skeleton,Status,Textarea} from '../ui/components';
import {RETURNED_LABEL,ReturnedAlert,taskStateLabel} from './ReturnedNotice';
import {runtimeLabel,runtimeRecoveryLabel} from './runtime-labels';
import {FileFieldInput} from './FileFieldInput';
import {referenceOptions} from '../data/data-spaces';
import {TaskKnowledgePanel} from './TaskKnowledgePanel';
import {TimeLimitLine} from './TimeLimitLine';

export const actionLabels:Record<RuntimeActionName,string>={claim:'认领',release:'释放',complete:'完成',submit:'提交',approve:'批准',reject:'驳回',return:'退回补录',transfer:'转交',delegate:'委派',add_participant:'加签',withdraw:'撤回',cancel:'取消实例'};
export const runtimeError=(reason:unknown)=>reason instanceof Error?userError(reason.message):'请求未完成，请重新读取';
export function useRuntimeRead<T>(read:()=>Promise<T>){
 const generation=useSyncExternalStore(accessToken.subscribe,accessToken.snapshot,accessToken.snapshot);
 const epoch=useSyncExternalStore(accessToken.subscribe,accessToken.availabilitySnapshot,accessToken.availabilitySnapshot);
 const [revision,setRevision]=useState(0),owner=useRef({generation,revision,read});
 if(owner.current.generation!==generation||owner.current.revision!==revision||owner.current.read!==read)owner.current={generation,revision,read};
 const scope=owner.current;
 const [state,setState]=useState<{scope?:typeof scope;epoch?:number;data?:T;error?:string;backgroundError?:string;loading:boolean}>({loading:true});
 const cached=useRef(state);cached.current=state;
 const available=useCallback(()=>{
  const current=()=>owner.current===scope&&accessToken.snapshot()===scope.generation&&accessToken.availabilitySnapshot()===epoch;
  return current()&&accessToken.checkAvailability()&&current()&&accessToken.isAvailable();
 },[scope,epoch]);
 const reload=useCallback(()=>{if(available())setRevision(r=>r+1);},[available]);
 useEffect(()=>{
  let active=true;const previous=cached.current,current=()=>active&&available();
  // Availability owns requests, not loaded forms. A distinct scope also fences target ABA.
  const recovering=previous.scope===scope&&previous.data!==undefined&&previous.epoch!==epoch;
  void Promise.resolve().then(async()=>{
   if(!current())return;const credential=accessToken.credentialSnapshot();
   try{const data=await scope.read();if(current())setState({scope,epoch,data,loading:false});}
   catch(reason){
    if(!current())return;
    const old401=reason instanceof HttpResponseError&&reason.status===401&&credential!==accessToken.credentialSnapshot();
    const transient=reason instanceof DataError&&reason.code==='network'||reason instanceof HttpResponseError&&reason.status>=500&&reason.status<600;
    if(recovering&&(transient||old401))setState({...previous,epoch,backgroundError:old401?'凭证已更新，本次后台核对未完成；输入已保留。':'后台核对暂未完成，输入已保留。',loading:false});
    else setState({scope,epoch,error:runtimeError(reason),loading:false});
   }
  });
  return()=>{active=false;};
 },[scope,epoch,available]);
 const mounted=useRef(true),latest=useRef(0);
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
 /** Re-reads behind the shown content: no skeleton, and a failure changes nothing. */
 const refresh=useCallback(async()=>{
  if(!mounted.current||!available())return;
  const turn=++latest.current,data=await scope.read();
  if(!mounted.current||turn!==latest.current||!available()||cached.current.scope!==scope)return;
  setState({scope,epoch,data,loading:false});
  return data;
 },[scope,epoch,available]);
 return {...(state.scope===scope?state:{data:undefined,error:undefined,backgroundError:undefined,loading:accessToken.isAvailable()}),reload,refresh};
}
function useRuntimeGuard(key:unknown){
 const generation=useSyncExternalStore(accessToken.subscribe,accessToken.snapshot,accessToken.snapshot);
 const epoch=useSyncExternalStore(accessToken.subscribe,accessToken.availabilitySnapshot,accessToken.availabilitySnapshot);
 const scope=useRef<{key:unknown;generation:number;epoch:number}|undefined>(undefined);
 if(!scope.current||scope.current.key!==key||scope.current.generation!==generation||scope.current.epoch!==epoch)scope.current={key,generation,epoch};
 const owner=scope.current,mounted=useRef(true);
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
 const current=()=>{
  const owns=()=>mounted.current&&scope.current===owner&&generation===accessToken.snapshot()&&epoch===accessToken.availabilitySnapshot();
  return owns()&&accessToken.checkAvailability()&&owns();
 };
 return {generation,epoch,current};
}
/** A read-only value as people read it: yes/no for a boolean, a dash for nothing. */
export const readOnlyText=(value:RuntimeValue|undefined)=>value===null||value===undefined||value===''?'—':typeof value==='boolean'?(value?'是':'否'):String(value);
export function RuntimeFields({fields,values,onChange,disabled=false,readOnly=false,instanceId}:{instanceId?:string;fields:RuntimeField[];values:Record<string,RuntimeValue>;onChange?:(id:string,value:RuntimeValue)=>void;disabled?:boolean;readOnly?:boolean}){
 return <div className="form-layout">{fields.map(field=>{
  const value=Object.hasOwn(values,field.id)?values[field.id]:field.value,readonly=field.readonly||!onChange,validation=field.validation;
  const change=(value:RuntimeValue)=>onChange?.(field.id,value);
  return <Field key={field.id} label={field.label} required={field.required} hint={field.section||undefined}>
   {field.field_type==='file'?(instanceId?<FileFieldInput fieldName={field.label} instanceId={instanceId} value={value===null||value===undefined?null:String(value)} disabled={disabled} readOnly={readonly} onChange={readonly?undefined:next=>change(next)}/>:<Input readOnly value={value?'已附加文件':'发起后在待办中上传'}/>):
   readonly?<Input readOnly value={readOnlyText(value)}/>:
    field.field_type==='boolean'?<Select disabled={disabled} value={value===null?'':String(value)} onChange={event=>change(event.target.value===''?null:event.target.value==='true')}><option value="">请选择</option><option value="true">是</option><option value="false">否</option></Select>:
    validation.reference?<ReferenceInput reference={validation.reference} disabled={disabled} value={value===null||value===undefined?'':String(value)} onChange={next=>change(next||null)}/>:
    field.field_type==='choice'?<Select disabled={disabled} value={String(value??'')} onChange={event=>change(event.target.value||null)}><option value="">请选择</option>{validation.choices.map(choice=><option key={choice}>{choice}</option>)}</Select>:
    <Input disabled={disabled&&!readOnly} readOnly={readOnly} type={field.field_type==='integer'||field.field_type==='decimal'?'number':field.field_type==='date'?'date':'text'} placeholder={field.field_type==='datetime'?'ISO 8601，含时区（Z 或 +08:00）':undefined} value={String(value??'')} min={validation.minimum??undefined} max={validation.maximum??undefined} minLength={validation.min_length??undefined} maxLength={validation.max_length??undefined} step={field.field_type==='integer'?1:'any'} onChange={event=>change(event.target.value===''?null:field.field_type==='integer'||field.field_type==='decimal'?Number(event.target.value):event.target.value)}/>}
  </Field>;
 })}</div>;
}
/** A form value that must be an active record of a data table (资料库): typed with suggestions from that table. */
function ReferenceInput({reference,value,disabled,onChange}:{reference:{table_id:string;field:string};value:string;disabled:boolean;onChange:(value:string)=>void}){
 const [options,setOptions]=useState<string[]>([]);const listId='ref-'+reference.table_id.slice(0,8)+'-'+reference.field;
 useEffect(()=>{let live=true;const timer=setTimeout(()=>{void referenceOptions(reference.table_id,reference.field,value).then(rows=>{if(live)setOptions(rows);},()=>undefined);},250);return()=>{live=false;clearTimeout(timer);};},[reference.table_id,reference.field,value]);
 return <><Input disabled={disabled} list={listId} value={value} placeholder="输入关键字，从资料库中选择" onChange={event=>onChange(event.target.value)}/><datalist id={listId}>{options.map(option=><option key={option} value={option}/>)}</datalist></>;
}
export function CommandReceipt({receipt,error,onRefresh,waiting=false}:{receipt?:RuntimeCommand;error?:string;onRefresh?:()=>void;waiting?:boolean}){
 return <div className="stack">{error&&<Alert tone="red">{error}</Alert>}{receipt&&<Alert tone={receipt.state==='succeeded'?'green':receipt.state==='failed'?'red':'amber'} title={receipt.state==='succeeded'?'操作已执行':receipt.state==='failed'?'操作未执行':waiting?'正在处理，请稍候':'命令已受理，等待核实'}><p>回执 {receipt.id} · {runtimeLabel(receipt.state)}</p>{receipt.failure&&<p>{userError(receipt.failure.code)} · 恢复建议：{runtimeRecoveryLabel(receipt.failure.recovery)}</p>}</Alert>}{onRefresh&&!waiting&&<Button variant="secondary" onClick={onRefresh}>重新查询结果</Button>}</div>;
}
function TaskConfirmation({view:initialView,action,onClose,onSucceeded}:{view:TaskInteraction;action:RuntimeActionName;onClose:()=>void;onSucceeded:(action:RuntimeActionName)=>void}){
 const [view,setView]=useState(initialView),[needsRefresh,setNeedsRefresh]=useState(false);
 const option=view.actions.find(a=>a.action===action);
 const [values,setValues]=useState<Record<string,RuntimeValue>>({}),[comment,setComment]=useState(''),[target,setTarget]=useState(''),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[receipt,setReceipt]=useState<RuntimeCommand>();
 const submission=useRef<RuntimeSubmission|undefined>(undefined);
 // the operation now waiting for its command's result: unlike a write, it may be abandoned
 const [waiting,setWaiting]=useState(false),polling=useRef<object|undefined>(undefined);
 const guard=useRuntimeGuard(initialView),initialGeneration=useRef(guard.generation);
 const expired=guard.generation!==initialGeneration.current,paused=expired||!accessToken.isAvailable();
 const operation=useRef<(typeof guard&{credential:number})|undefined>(undefined);
 useEffect(()=>{
  const stop=accessToken.subscribe(()=>{
   const running=operation.current;
   if(running&&(running.generation!==accessToken.snapshot()||running.epoch!==accessToken.availabilitySnapshot()||!accessToken.isAvailable())){
    operation.current=undefined;setBusy(false);setWaiting(false);
   }
  });
  return()=>{stop();operation.current=undefined;};
 },[]);
 const current=()=>!expired&&guard.current();
 const begin=()=>{
  if(operation.current||!current())return;
  const running={...guard,credential:accessToken.credentialSnapshot()};operation.current=running;setBusy(true);return running;
 };
 const owns=(running:NonNullable<typeof operation.current>)=>{
  if(operation.current!==running)return false;
  const available=running.current();return available&&operation.current===running;
 };
 const finish=(running:NonNullable<typeof operation.current>)=>{if(owns(running)){operation.current=undefined;setBusy(false);}};
 const old401=(reason:unknown,running:NonNullable<typeof operation.current>)=>reason instanceof HttpResponseError&&reason.status===401&&running.credential!==accessToken.credentialSnapshot();
 const staleMessage='凭证已更新，本次请求结果未确认；输入已保留，请核对已有任务，不要重复发起。';
 const close=()=>{if((!operation.current||operation.current===polling.current)&&guard.current()){operation.current=undefined;onClose();}};
 const targetIds=paused?[]:option?.eligible_target_ids??[];const labels=useAccountLabels(targetIds,targetIds.length>0);
 async function submit(){
  if(submission.current)return;const running=begin();if(!running)return;
  setError('');setReceipt(undefined);try{
   submission.current=runtimeClient.prepareTask(view,{action,confirmed,comment,target_user_id:target||null,fields:values});
   if(!owns(running))return;
   const result=await submission.current.submit();if(!owns(running))return;
   conclude(result);if(!commandSettled(result))await follow(running);
  }catch(reason){
   if(!owns(running))return;
   if(old401(reason,running)){setError(staleMessage);return;}
   if(reason instanceof HttpResponseError&&[400,401,403,404,409,422].includes(reason.status)){
    submission.current=undefined;setConfirmed(false);setNeedsRefresh(reason.status!==422&&reason.status!==400);setError(runtimeError(reason)+'；输入已保留，请核对后重新确认。');
   }else setError(runtimeError(reason)+(submission.current?'；输入已保留。未取得回执时请核对实例与服务端命令，不要重复发起。':''));
  }finally{finish(running);}
 }
 function conclude(result:RuntimeCommand){
  setReceipt(result);setError('');
  if(result.state==='succeeded')onSucceeded(action);
  // a failed command is over: the same input may be confirmed again against the reread task
  if(result.state==='failed'){submission.current=undefined;setConfirmed(false);setNeedsRefresh(true);}
 }
 async function follow(running:NonNullable<typeof operation.current>){
  const sent=submission.current;if(!sent)return;
  polling.current=running;setWaiting(true);
  const outcome=await followRuntime(()=>sent.refresh(),commandSettled,()=>owns(running));
  if(!owns(running))return;
  polling.current=undefined;setWaiting(false);
  if(outcome.kind==='done')conclude(outcome.value);
  else if(outcome.kind==='error')setError(old401(outcome.reason,running)?staleMessage:runtimeError(outcome.reason));
 }
 async function refresh(){
  if(!submission.current||!receipt)return;const running=begin();if(!running)return;
  try{const result=await submission.current.refresh();if(owns(running))conclude(result);}
  catch(reason){if(owns(running))setError(old401(reason,running)?staleMessage:runtimeError(reason));}
  finally{finish(running);}
 }
 async function refreshTask(){
  const running=begin();if(!running)return;
  try{const result=await runtimeClient.interaction(view.task.id);if(owns(running)){setView(result);setNeedsRefresh(false);setConfirmed(false);setError('');}}
  catch(reason){if(owns(running))setError(old401(reason,running)?staleMessage:runtimeError(reason));}
  finally{finish(running);}
 }
 return <Modal open title={actionLabels[action]+' · '+view.node_name} onClose={close}>
  <div className="stack"><p className="muted">{view.summary.business_name} · 任务修订 {view.task.revision} · 固定版本 {view.summary.version_id}</p>
  <RuntimeFields instanceId={view.task.instance_id} fields={view.fields} values={values} disabled={busy||!!submission.current||paused} readOnly={paused} onChange={(id,value)=>setValues({...values,[id]:value})}/>
  {!!option?.eligible_target_ids.length&&<Field label="处理人" required><Select disabled={busy||!!submission.current||paused} value={target} onChange={event=>setTarget(event.target.value)}><option value="">请选择当前允许的人员</option>{option.eligible_target_ids.map(id=><option key={id} value={id}>{accountName(id,labels)} · {id}</option>)}</Select></Field>}
  <Field label={option?.requires_reason?'处理原因':'处理意见'} required={option?.requires_reason}><Textarea value={comment} maxLength={500} readOnly={paused} disabled={!paused&&(busy||!!submission.current)} onChange={event=>setComment(event.target.value)}/></Field>

  <Checkbox label={'我已核对并确认'+actionLabels[action]} checked={confirmed} disabled={busy||!!submission.current||paused} onChange={event=>setConfirmed(event.target.checked)}/>
  {expired&&<Alert tone="amber">会话已变化，请关闭后重新读取任务；本次输入未提交。</Alert>}
  {needsRefresh&&<Button variant="secondary" busy={busy} onClick={()=>void refreshTask()}>刷新任务并保留输入</Button>}
  <CommandReceipt receipt={receipt} error={error} waiting={waiting} onRefresh={receipt&&!busy&&receipt.state!=='failed'?()=>void refresh():undefined}/>
  <footer className="modal-footer"><Button variant="secondary" disabled={busy&&!waiting||!accessToken.isAvailable()} onClick={close}>{receipt?'返回任务':'取消'}</Button><Button variant={action==='reject'||action==='cancel'?'danger':'primary'} busy={busy} disabled={!confirmed||!!submission.current||paused||needsRefresh||!option?.enabled} onClick={()=>void submit()}>{waiting?'正在处理…':'确认'+actionLabels[action]}</Button></footer></div>
 </Modal>;
}
export function RuntimeInteraction({taskId,onChanged}:{taskId:string;onChanged?:()=>void}){
 const read=useCallback(()=>runtimeClient.interaction(taskId),[taskId]),state=useRuntimeRead(read);
 const [selection,setSelection]=useState<{view:TaskInteraction;action:RuntimeActionName}>();
 const guard=useRuntimeGuard(taskId),selected=useRef(selection);
 const select=(next:NonNullable<typeof selection>)=>{if(guard.current()){selected.current=next;setSelection(next);setNotice(undefined);}};
 const [notice,setNotice]=useState<{taskId:string;text:string}>(),[stalled,setStalled]=useState<string>();
 const succeeded=(action:RuntimeActionName)=>{
  if(!guard.current()||selected.current!==selection)return;
  selected.current=undefined;setSelection(undefined);
  setNotice({taskId,text:'已'+actionLabels[action]+'，处理已生效'});
  void state.refresh().catch(()=>state.reload());
  onChanged?.();
 };
 // A command still running for this task (the dialog was closed, or it was loaded that way): wait for it quietly.
 const pending=state.data?.task.pending_command_id??null,dialogOpen=!!selection;
 useEffect(()=>{
  if(!pending||dialogOpen)return;
  let live=true;
  void followRuntime(()=>state.refresh(),view=>!!view&&!view.task.pending_command_id,()=>live&&guard.current())
   .then(outcome=>{if(live&&(outcome.kind==='timeout'||outcome.kind==='error'))setStalled(pending);});
  return()=>{live=false;};
 },[pending,dialogOpen,state.refresh]);
 const waitedFor=useRef<string|undefined>(undefined);
 useEffect(()=>{
  if(!state.data)return;
  const finished=waitedFor.current===taskId&&!pending;
  waitedFor.current=pending?taskId:undefined;
  if(finished&&!dialogOpen)onChanged?.();
 },[state.data,pending,taskId]);
 const close=()=>{
  if(!guard.current()||selected.current!==selection)return;
  selected.current=undefined;setSelection(undefined);
  if(guard.current()&&!selected.current)state.reload();
  if(guard.current()&&!selected.current)onChanged?.();
 };
 if(state.loading)return <Skeleton/>;
 if(state.error)return <ErrorState message={state.error} onRetry={state.reload}/>;
 const view=state.data;if(!view)return null;
 return <Card title={view.node_name} actions={taskStateLabel(view.task.state,view.returned)===RETURNED_LABEL?<Badge tone="amber">{RETURNED_LABEL}</Badge>:<Status value={runtimeLabel(view.task.state)}/>}><p className="muted">任务 {view.task.id} · 修订 {view.task.revision}</p><TimeLimitLine status={view.task.time_limit}/>{view.returned&&<ReturnedAlert returned={view.returned}/>}<RuntimeFields instanceId={view.task.instance_id} fields={view.fields} values={{}}/><TaskKnowledgePanel taskId={view.task.id} revision={view.task.revision}/>
  <div className="actions spaced">{view.actions.map(option=><Button key={option.action} variant={option.action==='reject'?'danger':'secondary'} disabled={!option?.enabled||!accessToken.isAvailable()} title={option.failure?userError(option.failure.code):undefined} onClick={()=>select({view,action:option.action})}>{actionLabels[option.action]}</Button>)}</div>
  {!pending&&!view.actions.some(a=>a.enabled)&&(view.task.state==='completed'||view.task.state==='cancelled'?<Alert>任务已结束，历史记录保留。</Alert>:<Alert tone="amber">当前没有可执行动作。请核对任务状态、归属与现有业务授权。</Alert>)}
  <div aria-live="polite">{state.backgroundError&&<Alert tone="amber">{state.backgroundError}</Alert>}
   {notice?.taskId===taskId&&<Alert tone="green">{notice.text}</Alert>}
   {pending&&!selection&&(stalled===pending?<><Alert tone="amber">暂时没有读到处理结果。</Alert><Button variant="secondary" onClick={()=>{setStalled(undefined);state.reload();}}>重新查询结果</Button></>:<Alert tone="amber">正在处理，请稍候</Alert>)}</div>
  {selection&&<TaskConfirmation view={selection.view} action={selection.action} onClose={close} onSucceeded={succeeded}/>}
 </Card>;
}
