import { formatDateTime } from '../ui/datetime';
import {useEffect,useRef,useState,useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import {DataError,HttpResponseError} from '../data/contracts';
import {credentialError,ModelCredentialsClient,readConnectionTest,type ConnectionTest,type CredentialState} from '../data/model-credentials';
import {failureLine} from '../data/model-connection-status';
import type {MetadataRecord,ModelConfiguration} from '../data/model-governance';
import {readProbeReadiness,readinessLabels,readinessMessages} from '../data/probe-readiness';
import {platform} from '../data/service';
import {modelExecutionMessage,readModelQualification,type ModelQualification} from '../data/model-execution';
import {Alert,Button} from '../ui/components';
import {readProbeQuote,type ProbeQuote} from './ManualModelProbe';
import { randomId } from '../data/webcrypto';

const credentials=new ModelCredentialsClient(platform.http);
const maxResultReads=25;
type Props={row:MetadataRecord<ModelConfiguration>;generation:number;dirty:boolean;active?:boolean;saving?:boolean;onSaveForTest?:()=>Promise<void>;autoTest?:boolean;onAutoTestDone?:()=>void;onMeasured?:(dimensions:number|undefined)=>void;onRevoked?:()=>Promise<void>;onCredentialState?:(saved:boolean)=>void;onChanged?:(status?:'pending'|'unknown'|'unavailable')=>void};
type AttemptPhase='inflight'|'unverified'|'rejected'|'result';
type AttemptRecord={scope:string;registryId:string;revision:number;generation:string;modelId:string;offerHash:string;idempotencyKey:string;phase:AttemptPhase;test?:ConnectionTest;error?:string};
const attempts=new Map<string,AttemptRecord>();
const attemptListeners=new Set<()=>void>();
function unfinished(test?:ConnectionTest){return !!test&&test.completed_at===null;}
function scopeOf(registryId:string,revision:number,generation:string){return accessToken.sessionSnapshot()+':'+registryId+':'+revision+':'+generation;}
function attemptFor(registryId:string,revision:number,generation?:string|null){return generation?attempts.get(scopeOf(registryId,revision,generation)):undefined;}
export function unresolvedModelConnection(qualification:ModelQualification):'pending'|'unknown'|undefined{
  const owned=attemptFor(qualification.registry_id,qualification.registry_revision,qualification.credential.generation);
  if(owned?.phase==='unverified')return 'unknown';
  if(owned?.phase==='inflight'||owned?.phase==='result'&&owned.test&&(owned.test.id!==qualification.test?.id||!!owned.test.completed_at&&unfinished(qualification.test??undefined)))return 'pending';
}
function publishAttempt(){for(const listener of attemptListeners)listener();}
function beginAttempt(next:AttemptRecord){
  const current=attempts.get(next.scope);
  if(current&&(current.phase==='inflight'||current.phase==='unverified'||current.phase==='result'&&unfinished(current.test)))return current;
  attempts.set(next.scope,next);publishAttempt();return next;
}
function settleAttempt(scope:string,idempotencyKey:string,patch:Pick<AttemptRecord,'phase'|'test'|'error'>){
  const current=attempts.get(scope);
  if(!current||current.idempotencyKey!==idempotencyKey)return;
  // A delayed in-progress read must not replace this attempt's terminal receipt.
  if(current.test?.completed_at&&patch.test?.completed_at===null)return;
  attempts.set(scope,{...current,...patch});publishAttempt();
}
function confirmationOutcome(error:unknown):'explicit'|'uncertain'{
  if(error instanceof HttpResponseError)return [400,401,403,404,405,409,422].includes(error.status)?'explicit':'uncertain';
  if(error instanceof DataError)return ['permission','conflict','not_found'].includes(error.code)?'explicit':'uncertain';
  return 'uncertain';
}
class UpdatedCredentialRead extends DataError{constructor(){super('permission','登录凭证已更新，请重新点击测试连接；不会自动重发测试。');}}
function readPermissionError(failure:unknown){
  if(failure instanceof UpdatedCredentialRead)return failure.message;
  if(failure instanceof HttpResponseError&&failure.status===401)return '当前会话已失效（401），请重新登录；不会自动重发测试。';
  if(failure instanceof HttpResponseError&&failure.status===403)return '当前会话无权读取模型测试状态（403）；不会自动重发测试。';
  if(failure instanceof DataError&&failure.code==='permission')return '当前会话或凭据权限不足；不会自动重发测试。';
  return undefined;
}
/** Test isolation only. Production attempts stay until the owning confirm settles. */
export function resetConnectionAttemptsForTests(){attempts.clear();}

export function ModelFormConnection({row,generation,dirty,active=true,saving=false,autoTest=false,onAutoTestDone,onMeasured,onSaveForTest,onRevoked,onCredentialState,onChanged}:Props){
  const availability=useSyncExternalStore(accessToken.subscribe,accessToken.availabilitySnapshot,accessToken.availabilitySnapshot);
  const [state,setState]=useState<CredentialState>(),[quote,setQuote]=useState<ProbeQuote>(),[result,setResult]=useState<ConnectionTest>(),[eligible,setEligible]=useState(false),[runtimeMessage,setRuntimeMessage]=useState(''),[diagnostic,setDiagnostic]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false),[polling,setPolling]=useState(false),[attemptTick,setAttemptTick]=useState(0),[qualifiedTarget,setQualifiedTarget]=useState('');
  const fresh=useRef<{state?:CredentialState;quote?:ProbeQuote}>({}),mounted=useRef(true),lock=useRef(false),runRef=useRef(0),timer=useRef<ReturnType<typeof setTimeout>|undefined>(undefined),follow=useRef<string|undefined>(undefined);
  const target=row.id+':'+row.revision+':'+generation+':'+availability,targetRef=useRef(target);targetRef.current=target;
  const activeRef=useRef(active),dirtyRef=useRef(dirty);activeRef.current=active;dirtyRef.current=dirty;
  const [revokeConfirm,setRevokeConfirm]=useState(false);
  const current=(run:number,allowDirty=false)=>{
    const owned=()=>mounted.current&&activeRef.current&&(allowDirty||!dirtyRef.current)&&accessToken.snapshot()===generation&&accessToken.availabilitySnapshot()===availability&&targetRef.current===target&&runRef.current===run;
    return owned()&&accessToken.checkAvailability()&&!!accessToken.read()&&owned();
  };
  const path='/model-registry/'+row.id+'/connection-tests';
  async function read(suffix:string){
    const credential=accessToken.credentialSnapshot();
    try{return await platform.http.request(path+suffix);}
    catch(failure){if(failure instanceof HttpResponseError&&failure.status===401&&credential!==accessToken.credentialSnapshot())throw new UpdatedCredentialRead();throw failure;}
  }
  const currentState=qualifiedTarget===target&&accessToken.isAvailable()?state:undefined;
  const held=attemptFor(row.id,row.revision,currentState?.generation);
  void attemptTick;
  function stopPolling(){if(timer.current)clearTimeout(timer.current);timer.current=undefined;}
  function scheduleRead(run:number,testId?:string,count=0){
    if(!current(run))return;
    stopPolling();
    if(count>=maxResultReads){setPolling(false);setError('本次结果仍待核对；重新打开配置只会读取状态，不会重新发送测试。');return;}
    setPolling(true);
    timer.current=setTimeout(()=>{
      timer.current=undefined;
      void refresh(run,testId,true,count).catch(failure=>{if(current(run)){const denied=readPermissionError(failure);if(denied){setQuote(undefined);setPolling(false);setError(denied);}else scheduleRead(run,testId,count+1);}});
    },Math.min(600+count*200,2000));
  }
  async function refresh(run:number,testId?:string,poll=false,count=0){
    if(!current(run))return;
    const stamp=follow.current;
    if(!poll){fresh.current={};setEligible(false);setRuntimeMessage('');setQuote(undefined);if(!attemptFor(row.id,row.revision,state?.generation)?.test)setResult(undefined);setDiagnostic('');setError('');}
    let qualification:ReturnType<typeof readModelQualification>;
    try{qualification=readModelQualification(await read('/qualification'),row);}
    catch(failure){if(current(run)&&follow.current===stamp)onChanged?.('unavailable');throw failure;}
    if(!current(run)||follow.current!==stamp)return;
    const value=qualification.credential;
    fresh.current.state=value;setState(value);setQualifiedTarget(target);onCredentialState?.(value.status==='available');
    if(!current(run)||follow.current!==stamp)return;
    const owned=attemptFor(row.id,row.revision,value.generation);
    const test=qualification.test&&value.generation?readConnectionTest(qualification.test,row.id,row.revision,value.generation):undefined;
    if(owned?.phase==='result'&&owned.test?.id===test?.id&&owned.test?.completed_at&&unfinished(test))return;
    const tracked=testId??(owned?.phase==='result'?owned.test?.id:undefined);
    if(tracked&&test?.id!==tracked){if(owned?.phase==='result'&&owned.test)setResult(owned.test);scheduleRead(run,tracked,count+1);return;}
    onChanged?.(owned?.phase==='inflight'?'pending':owned?.phase==='unverified'?'unknown':undefined);
    if(!current(run)||follow.current!==stamp)return;
    if(test){
      if(owned?.phase==='result'&&owned.test?.id===test.id)settleAttempt(owned.scope,owned.idempotencyKey,{phase:'result',test});
      if(!current(run)||follow.current!==stamp)return;
      setResult(test);
      onMeasured?.(test.status==='passed'?test.measured_dimensions:undefined);
      setEligible(qualification.runtime_eligible===true&&test.status==='passed'&&!!test.provider_completion_id);
      setRuntimeMessage(qualification.runtime_blocker?'连接测试已通过；'+modelExecutionMessage(qualification):modelExecutionMessage(qualification));
      const code=qualification.diagnostic_code;
      setDiagnostic(code==='invalid_key'?'供应商拒绝了 API 密钥，请在此更换。':code==='timeout'?'请求超时，结果未知；不会自动重试。':code==='provider_rejected'?'供应商拒绝了本次请求；请核对模型、账户状态和调用限制，不会自动重试。':code==='unknown'&&test.status==='unknown'?'结果未知；保留费用预留，不自动重试。':'');
      if(unfinished(test)&&(owned?.phase!=='inflight'&&owned?.phase!=='unverified'&&owned?.phase!=='rejected')){setQuote(undefined);scheduleRead(run,test.id,count+1);return;}
      stopPolling();setPolling(false);
    }else if(poll&&tracked){scheduleRead(run,tracked,count+1);return;}
    else setPolling(false);
    if(owned?.phase==='inflight'||owned?.phase==='unverified'){setQuote(undefined);return;}
    if(value.status==='available'&&!row.disabled){
      try{const next=readProbeQuote(await read('/offer'),row,value);if(current(run)&&follow.current===stamp){fresh.current.quote=next;setQuote(next);}}
      catch(failure){if(current(run)&&follow.current===stamp){const denied=readPermissionError(failure);if(denied){setQuote(undefined);setError(denied);}else await blockers(run,stamp);}}
    }else if(!row.disabled&&current(run)&&follow.current===stamp)await blockers(run,stamp);
  }
  async function blockers(run:number,stamp:string|undefined){
    if(!current(run)||follow.current!==stamp)return;
    try{
      const status=readProbeReadiness(await read('/readiness'),row.id,row.revision);
      if(current(run)&&follow.current===stamp)setError(status.checks.filter(c=>c.status!=='ready').map(c=>readinessLabels[c.key]+'：'+readinessMessages[c.code]).join('；')+'。保存配置不受影响，尚未发送测试。');
    }catch(failure){if(current(run)&&follow.current===stamp)setError(readPermissionError(failure)??'未取得可确认的测试条件。请先保存 API 密钥；服务器的型号、价格、调用额度与数据外发设置需由部署管理员配置。保存配置不受影响。');}
  }
  useEffect(()=>{
    mounted.current=true;let epoch=accessToken.availabilitySnapshot();
    const unsubscribe=accessToken.subscribe(()=>{
      const next=accessToken.availabilitySnapshot();if(next===epoch)return;epoch=next;
      runRef.current++;follow.current=undefined;stopPolling();setPolling(false);setBusy(false);
      setQualifiedTarget('');setState(undefined);setResult(undefined);setQuote(undefined);setEligible(false);setRuntimeMessage('');setDiagnostic('');setError('');setRevokeConfirm(false);
    });
    return()=>{unsubscribe();mounted.current=false;runRef.current++;stopPolling();};
  },[]);
  useEffect(()=>{const listener=()=>setAttemptTick(value=>value+1);attemptListeners.add(listener);return()=>{attemptListeners.delete(listener);};},[]);
  useEffect(()=>{
    const run=++runRef.current;follow.current=undefined;stopPolling();setPolling(false);setBusy(false);setQualifiedTarget('');setState(undefined);setResult(undefined);setQuote(undefined);setError('');
    if(!active||dirty){setEligible(false);setRuntimeMessage('');setQuote(undefined);setResult(undefined);setDiagnostic('');return()=>{runRef.current++;follow.current=undefined;stopPolling();};}
    void refresh(run).catch(failure=>{if(current(run))setError(readPermissionError(failure)??'无法读取当前凭据和测试状态，请重新打开配置。');});
    return()=>{runRef.current++;follow.current=undefined;stopPolling();};
  },[row.id,row.revision,generation,active,dirty,availability]);
  // A confirm can settle after its original editor closed. The current editor owns
  // the subsequent read, while the receipt remains tied to its original attempt.
  const heldTestId=held?.phase==='result'?held.test?.id:undefined;
  useEffect(()=>{
    if(!heldTestId||!active||dirty||follow.current===heldTestId)return;
    const run=runRef.current;
    if(!current(run))return;
    follow.current=heldTestId;
    scheduleRead(run,heldTestId);
  },[heldTestId,row.id,row.revision,generation,active,dirty,availability]);
  // Continues a click that had to save first: once the saved revision's preflight offer is read, the same
  // click confirms it. It never fires twice and never when no offer could be read.
  const autoRan=useRef(false);
  useEffect(()=>{
    if(!autoTest){autoRan.current=false;return;}
    if(autoRan.current||!active||dirty||saving||busy||qualifiedTarget!==target||!state)return;
    if(!quote){if(error||polling===false&&state.status!=='available'){autoRan.current=true;onAutoTestDone?.();}return;}
    autoRan.current=true;onAutoTestDone?.();void test();
  });
  async function test(){
    if(lock.current||!active||saving||row.disabled)return;
    const run=runRef.current;
    if(!current(run,true))return;
    if(dirty&&onSaveForTest){await onSaveForTest();return;}
    if(!current(run)||unfinished(result))return;
    let stateNow=currentState,quoteNow=quote;
    const usable=(offer?:ProbeQuote)=>!!offer&&Date.parse(offer.offer.expires_at)>Date.now();
    lock.current=true;setBusy(true);
    if(!stateNow||!usable(quoteNow)){
      // No unexpired offer: the same click runs the read-only preflight, then confirms exactly that offer.
      try{await refresh(run);}
      catch(failure){lock.current=false;if(current(run)){setBusy(false);setError(readPermissionError(failure)??'预检读取失败，尚未发送测试；请稍后重试。');}return;}
      if(!current(run)){lock.current=false;return;}
      stateNow=fresh.current.state;quoteNow=fresh.current.quote;
    }
    const generationId=stateNow?.generation;
    const existing=attemptFor(row.id,row.revision,generationId);
    if(!stateNow||!quoteNow||!generationId||existing?.phase==='inflight'||existing?.phase==='unverified'||stateNow.status!=='available'||!usable(quoteNow)){lock.current=false;if(current(run))setBusy(false);return;}
    setError('');
    const idempotencyKey=randomId();
    const record:AttemptRecord={scope:scopeOf(row.id,row.revision,generationId),registryId:row.id,revision:row.revision,generation:generationId,modelId:row.configuration.model_id,offerHash:quoteNow.offer_hash,idempotencyKey,phase:'inflight'};
    const identity=accessToken.sessionSnapshot(),epoch=accessToken.availabilitySnapshot(),stamp='pending:'+idempotencyKey;
    const sameAuth=()=>{const owned=()=>accessToken.sessionSnapshot()===identity&&accessToken.availabilitySnapshot()===epoch;return owned()&&accessToken.checkAvailability()&&!!accessToken.read()&&owned();};
    let dispatched=false;
    try{
      if(beginAttempt(record).idempotencyKey!==idempotencyKey)return;
      if(!current(run))throw new DataError('permission','会话已变化，尚未发送测试');
      follow.current=stamp;onChanged?.('pending');
      if(!current(run)||follow.current!==stamp)throw new DataError('permission','会话已变化，尚未发送测试');
      dispatched=true;
      const value=await platform.http.request(path+'/confirm','POST',{expected_revision:row.revision,credential_generation:generationId,idempotency_key:idempotencyKey,offer_hash:quoteNow.offer_hash,confirmed:true});
      let accepted:ConnectionTest;
      try{accepted=readConnectionTest(value,row.id,row.revision,generationId);}
      catch{settleAttempt(record.scope,idempotencyKey,{phase:'unverified',error:'确认结果无法核对；只能读取当前状态，不会再次发送测试。'});if(current(run)&&follow.current===stamp){follow.current=undefined;setError('确认结果无法核对；只能读取当前状态，不会再次发送测试。');onChanged?.('unknown');}return;}
      settleAttempt(record.scope,idempotencyKey,{phase:'result',test:accepted});
      if(!current(run)||follow.current!==stamp)return;
      onChanged?.('pending');
      if(!current(run)||follow.current!==stamp)return;
      follow.current=accepted.id;setResult(accepted);setEligible(false);setRuntimeMessage('');setDiagnostic('');
      if(unfinished(accepted))scheduleRead(run,accepted.id);
      else void refresh(run,accepted.id,true).catch(failure=>{if(current(run)&&follow.current===accepted.id)setError(readPermissionError(failure)??'测试已提交；读取结果暂不可用，重新打开配置只会读取状态。');});
    }catch(failure){
      const explicit=!dispatched||sameAuth()&&confirmationOutcome(failure)==='explicit';
      settleAttempt(record.scope,idempotencyKey,{phase:explicit?'rejected':'unverified',error:credentialError(failure).message});
      if(current(run)&&follow.current===stamp){follow.current=undefined;setError(explicit?'':credentialError(failure).message);onChanged?.(explicit?undefined:'unknown');if(explicit)scheduleRead(run);}
    }finally{lock.current=false;if(current(run))setBusy(false);}
  }
  async function revoke(){
    let run=runRef.current;
    if(lock.current||!current(run)||!currentState?.generation||!revokeConfirm||saving)return;
    lock.current=true;setBusy(true);setError('');
    try{await credentials.revoke(row,currentState,'Explicit credential removal',randomId());if(current(run)){run=++runRef.current;follow.current=undefined;stopPolling();setPolling(false);setEligible(false);setRuntimeMessage('');setResult(undefined);setQuote(undefined);setState({...currentState,status:'revoked'});onCredentialState?.(false);if(!current(run))return;setRevokeConfirm(false);setError('API 密钥已撤销并删除存储材料。');await onRevoked?.();}}
    catch(failure){if(current(run))setError(credentialError(failure).message);}
    finally{lock.current=false;if(current(run))setBusy(false);}
  }
  const unavailable=!accessToken.isAvailable();
  const visibleResult=dirty||!currentState?undefined:held?.phase==='result'&&held.test?held.test:result;
  const waiting=!!visibleResult&&unfinished(visibleResult);
  const heldOpen=held?.phase==='inflight'||held?.phase==='unverified';
  return <div className="stack" aria-label="模型连接测试">
    <p className="muted">{currentState?.storage==='encrypted_postgres'?(currentState.status==='available'?'API 密钥已加密持久保存，重启后可恢复；没有默认过期时间，留空保留。':'当前采用加密持久存储；密钥尚未可用，请保存或核对存储状态。'):(currentState?.status==='available'?`当前为临时存储，有效至 ${formatDateTime(currentState.expires_at)}；重启须重新输入。`:currentState?'API 密钥尚未可用，请核对当前凭据状态。':'正在核对凭据和测试状态。')} {currentState?.storage==='process_memory'&&'本服务尚未启用持久化，临时密钥最长 30 分钟。'}</p>
    <Button variant="secondary" disabled={unavailable||busy||saving||row.disabled||heldOpen||(!dirty&&waiting)} onClick={()=>void test()}>测试连接</Button>
    {dirty&&<p className="muted">当前输入尚未保存，旧测试结果不适用于本次输入。点击将先保存配置和 API 密钥；核对新版本的目标与费用后，再明确确认一次发送。</p>}
    {row.disabled&&<p className="muted">模型已停用，请先完成独立启用操作。</p>}
    {visibleResult&&<p role="status">{visibleResult.status==='passed'?(eligible?(visibleResult.evidence_kind==='real_provider'?'测试通过，此配置可用于业务分析。':'模拟测试通过，此配置仅用于模拟业务验证。'):runtimeMessage||'连接测试已通过；业务调用条件尚未就绪，请查看具体原因'):visibleResult.status==='accepted'||unfinished(visibleResult)?'测试已受理，正在自动读取本次结果。':visibleResult.status==='blocked'?failureLine(visibleResult.failure_code,'测试被当前权限或安全条件阻止。'):visibleResult.status==='failed'?failureLine(visibleResult.failure_code,'测试失败，请核对配置和 API 密钥。'):failureLine(visibleResult.failure_code,'结果未知；不会自动重试。')} {visibleResult.evidence_kind==='synthetic_transport'?'模拟证据，未连接真实供应商。':''}{visibleResult.status!=='passed'&&visibleResult.failure_detail?<small className="muted"> 厂商返回：{visibleResult.failure_detail}</small>:null}</p>}
    {!dirty&&polling&&<p className="muted">仅恢复读取，不重新调用模型。</p>}
    {!dirty&&currentState&&diagnostic&&<Alert tone="amber">{diagnostic}</Alert>}
    {heldOpen&&<Alert tone="amber">本次确认结果待核实。旧测试结果不能代替本次确认，不会自动重发，也不能再次发送。{held?.error} 重新打开配置只会读取状态。</Alert>}
    {held?.phase==='rejected'&&<Alert tone="amber">{held.error}。不会自动重发。</Alert>}
    {error&&<Alert tone="amber">{error}</Alert>}
    {currentState?.generation&&currentState.status!=='revoked'&&<details><summary>撤销并删除 API 密钥</summary><p>停止使用当前密钥并删除服务端存储材料，历史元信息保留；不会撤销供应商账户中的原始密钥。数据库历史备份仍可能保留密文。</p><label><input type="checkbox" checked={revokeConfirm} onChange={e=>setRevokeConfirm(e.target.checked)}/>确认撤销当前密钥</label><Button variant="secondary" disabled={unavailable||busy||saving||dirty||!revokeConfirm} onClick={()=>void revoke()}>确认撤销并删除</Button></details>}
  </div>;
}
