import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { accessToken } from '../data/access';
import type { AnalystConversation, AnalystExecutionStatus, AnalystMessage, AnalystProposal, AnalystResource, AnalystTurn } from '../data/analyst-contract';
import { isAnalystReply } from '../data/analyst-question-answers';
import { analystDraftDefinition, createAnalystWorkspace } from '../data/analyst-workspace';
import type { BusinessReadiness } from '../data/business-workspace';
import { DataError, HttpResponseError, type RecordModel } from '../data/contracts';
import { platform } from '../data/service';
import { navigate, useLocation } from '../ui/router';
import { ConfiguredAnalystClient, modelExecutionMessage, type ModelQualification } from '../data/model-execution';
import { ModelDefaultsClient, preferredModelDefault } from '../data/model-defaults';
import type { MetadataRecord, ModelConfiguration } from '../data/model-governance';
import { randomId } from '../data/webcrypto';

const analyst = createAnalystWorkspace(platform);
const configured = new ConfiguredAnalystClient(platform.http);
const modelDefaults = new ModelDefaultsClient(platform.http);
export function httpFailure(reason: unknown): string | undefined {
  if (reason instanceof HttpResponseError) {
    if (reason.status === 401) return '当前会话已失效（401），请重新登录。';
    if (reason.status === 403) {
      if(reason.reasonCode==='analyst_scope_denied')return '本次请求不在已开放的测试范围内（403），请核对当前业务和测试范围。';
      if(reason.reasonCode==='provider_egress_denied')return '外发策略不允许把本次内容发送到该模型地址（403），请在“数据外发”中核对平台和本业务的外发规则。';
      if(reason.reasonCode==='access_denied')return '当前账号无权执行此操作（403），请联系管理员核对权限。';
      return '当前请求被拒绝（403），请核对访问与调用条件。';
    }
    if (reason.status === 404) return '请求的模型或业务记录不存在（404），请重新读取当前状态。';
    if (reason.status === 409) {
      if(reason.reasonCode==='connection_test_busy')return '已有测试正在进行，请稍后再试';
      if(reason.reasonCode==='tenant_selection_required'||reason.reasonCode==='cross_tenant_reference')return reason.message;
      return '当前状态暂未就绪或已经变化（409），请重新读取当前状态。';
    }
    if (reason.status === 429) return '当前请求受到调用限制（429），请核对调用条件。';
    return '请求未完成（状态码：' + reason.status + '），请读取当前状态并检查服务。';
  }
  if (reason instanceof DataError && reason.code === 'permission') return '当前账号无权执行此操作，请联系管理员核对权限。';
}
const REPAIR_KEY_PREFIX='analyst-repair:';
const REPAIR_LOOKUP_DELAYS_MS=[500,1000,2000,3000,4000,4500];
const isRepairTurn=(turn:AnalystTurn)=>(turn.request as {idempotency_key?:string}|undefined)?.idempotency_key?.startsWith(REPAIR_KEY_PREFIX)===true;
const repairableFailure=(turn:AnalystTurn|undefined)=>!!turn&&turn.status==='failed'&&turn.execution_kind==='provider_execution'&&!!turn.failure&&turn.failure.code!=='analyst_output_truncated'&&!isRepairTurn(turn);
const pendingTurn=(turn:AnalystTurn)=>turn.status==='accepted'||turn.status==='generating';
const stopsPolling=(value:AnalystExecutionStatus|undefined)=>!!value&&['unknown','blocked','result_pending'].includes(value.execution_state);
// Cancelling the Turn ends the dialogue lifecycle, never the retained provider receipt.
const unresolvedTurn=(turn:AnalystTurn|undefined,value:AnalystExecutionStatus|undefined)=>turn?.status!=='cancelled'&&stopsPolling(value);
// A failed Turn whose outcome is unknown, or that was blocked before dispatch, can be released by the Human.
const releasable=(value:AnalystExecutionStatus|undefined)=>value?.execution_state==='unknown'||value?.execution_state==='blocked';
function readResult(turn:AnalystTurn,evidence:AnalystExecutionStatus|undefined,proposal:AnalystProposal|undefined){
  if(evidence?.execution_state==='unknown')return '本次调用结果未知，不会自动重试。';
  if(evidence?.execution_state==='blocked')return '本次调用未完成，不会自动重试。';
  if(evidence?.execution_state==='result_pending')return '调用回执已取得，但业务结果仍待核实。';
  if(turn.status==='accepted')return '说明已保存，等待开始分析。';
  if(turn.status==='generating')return '本轮仍在处理中，尚未取得最终结果。';
  if(turn.status==='questions')return isAnalystReply(turn)?'助手已回复，请继续描述你要做的业务。':'已取得分析问题，请继续补充说明。';
  if(turn.status==='cancelled')return '本轮已结束，输入和历史已保留。';
  if(turn.status==='failed')return '本次分析未完成，输入和历史已保留；不会自动重试。';
  if(proposal?.status==='confirmed')return '提案已确认，已读到保存后的草稿。';
  if(proposal?.status==='rejected')return '提案已拒绝，可以继续补充说明。';
  return '已取得业务变更提案，等待你查看并确认。';
}
const explicitInvokeRefusal=(submitted:boolean,reason:unknown)=>submitted&&reason instanceof HttpResponseError&&reason.status===403;
function requireMatchingDraft(conversation:AnalystConversation,turn:AnalystTurn,business:RecordModel,proposal:AnalystProposal|undefined){
  if(business.id!==conversation.business_id||business.module!=='businesses'||proposal&&(proposal.business_id!==conversation.business_id||proposal.id!==turn.proposal_id))throw new DataError('conflict','提案和草稿身份不一致，请重新读取。');
  if(proposal?.status==='confirmed'&&business.revision<=proposal.base_revision)throw new DataError('conflict','提案已确认，但尚未读到确认后的草稿版本；请重新读取。');
}
const failure = (reason: unknown) => httpFailure(reason) ?? (reason instanceof Error ? reason.message : '分析请求失败，输入已保留');
function invocationFailure(reason: unknown): string {
  const status = httpFailure(reason);
  if (reason instanceof HttpResponseError && (reason.status >= 500 || reason.status === 408)) return '说明已保存，但尚未确认模型调用结果（状态码：' + reason.status + '）。请读取分析状态；不会重复发送本轮调用。';
  if (status) return '说明已保存；' + status + '不会自动重发本轮调用，请读取分析状态。';
  if (reason instanceof DataError && ['conflict', 'validation', 'not_found'].includes(reason.code)) return '说明已保存；' + reason.message + '。不会自动重发本轮调用，请读取分析状态。';
  return '说明已保存，但尚未确认模型调用结果。请读取分析状态或检查模型配置；不会重复发送本轮调用。';
}

type AnalystOperation={id:string|null;epoch:number;availability:number;generation:number};
type AnalystWrite={kind:'start'|'send'|'confirm'|'invoke';conversation?:string;business?:string;turn?:string;proposal?:string;base?:number;revision?:number;key?:string};

/** HTTP only accepts Human input; delivery is independently owned by the selected repository. */
export function useAnalystInterview() {
  const location = useLocation();
  const identifier = new URL(location, window.location.origin).searchParams.get('analyst');
  const generation=useSyncExternalStore(accessToken.subscribe,accessToken.snapshot,accessToken.snapshot);
  const availability=useSyncExternalStore(accessToken.subscribe,accessToken.availabilitySnapshot,accessToken.availabilitySnapshot);
  const routeKey=generation+':'+location;
  const routeScope=useRef({key:routeKey,epoch:0});
  if(routeScope.current.key!==routeKey)routeScope.current={key:routeKey,epoch:routeScope.current.epoch+1};
  const routeEpoch=routeScope.current.epoch;
  const retainedEpoch=useRef(routeEpoch);
  const routeNeedsRestore=retainedEpoch.current!==routeEpoch;
  const api=platform.modeFor('businesses')==='api';
  const [models,setModels]=useState<MetadataRecord<ModelConfiguration>[]>([]);
  const [modelId,setModelId]=useState(()=>new URL(location,window.location.origin).searchParams.get('model')??'');
  const [modelQualification,setModelQualification]=useState<ModelQualification>();
  const [modelError,setModelError]=useState(''),[modelLoading,setModelLoading]=useState(api);
  const [dispatchIssue,setDispatchIssue]=useState(false),[readIssue,setReadIssue]=useState(false),[invocationSent,setInvocationSent]=useState(false);
  const [notDispatched,setNotDispatched]=useState(false);
  const [endRequested,setEndRequested]=useState(false);
  const [releasedHistoricalTurn,setReleasedHistoricalTurn]=useState<{id:string;revision:number}>();
  const [executionStatus,setExecutionStatus]=useState<AnalystExecutionStatus>();
  const [pollingPaused,setPollingPaused]=useState(false);
  const [reading,setReading]=useState(false);
  const [readFeedback,setReadFeedback]=useState<{turnId:string;sequence:number;message:string}>();
  const readSequence=useRef(0);
  const [repairLookup,setRepairLookup]=useState<{turnId:string;state:'waiting'|'notfound'}>();
  const repairLookedUp=useRef<string|undefined>(undefined);
  const sawPending=useRef(new Set<string>());
  const observation=useRef<{key:string;deadline:number;reads:number;maxReads:number;maxDelayMs:number;paused:boolean}|undefined>(undefined);
  const [scopeGeneration,setScopeGeneration]=useState(generation),[readVersion,setReadVersion]=useState(0);
  const queryModelId=new URL(location,window.location.origin).searchParams.get('model')??'';
  useEffect(()=>{setModelId(queryModelId);},[identifier,queryModelId,generation]);
  const model=models.find(row=>row.id===modelId);
  const modelTarget=model?model.id+':'+model.revision:'';
  const modelRef=useRef(modelTarget);modelRef.current=modelTarget;
  const mounted=useRef(true);
  const currentBusiness=(id:string|null,epoch=routeEpoch)=>routeScope.current.epoch===epoch&&mounted.current&&accessToken.snapshot()===generation&&window.location.pathname==='/businesses/new'&&new URL(window.location.href).searchParams.get('analyst')===id;
  const readOwner=(id:string|null,epoch=routeEpoch)=>currentBusiness(id,epoch)&&(!api||accessToken.availabilitySnapshot()===availability);
  const currentRead=(id:string|null,epoch=routeEpoch)=>readOwner(id,epoch)&&(!api||accessToken.checkAvailability()&&readOwner(id,epoch)&&accessToken.isAvailable()&&!!accessToken.read());
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
  useEffect(()=>{
    if(!api)return;
    let active=true;const current=()=>active&&currentRead(identifier);
    if(!current()){if(readOwner(identifier)){setModelQualification(undefined);setModelLoading(false);}return;}
    if(routeNeedsRestore||scopeGeneration!==generation)setModels([]);
    setModelQualification(undefined);setModelError('');setModelLoading(true);
    void configured.models().then(async rows=>{
      if(!current())return;
      setModels(rows);
      try{
        const defaults=await modelDefaults.defaults();
        const target=preferredModelDefault(defaults,'business_analysis',registryId=>rows.some(row=>row.id===registryId));
        if(current()&&target)setModelId(currentId=>currentId||target);
      }catch{/* 默认模型不可用时沿用当前选择行为 */}
    }).catch(reason=>{if(current())setModelError(httpFailure(reason)??'无法读取可用模型，请确认当前账号的模型权限后刷新。');}).finally(()=>{if(current())setModelLoading(false);});
    return()=>{active=false;};
  },[api,generation,routeEpoch,availability]);
  useEffect(()=>{
    let active=true;const current=()=>active&&currentRead(identifier)&&modelRef.current===modelTarget;
    if(!current()){if(readOwner(identifier)){setModelQualification(undefined);setModelLoading(false);}return;}
    setModelQualification(undefined);setModelError('');
    if(api&&model){setModelLoading(true);void configured.qualification(model).then(q=>{if(current())setModelQualification(q);}).catch(reason=>{if(current())setModelError(httpFailure(reason)??'未取得此模型的当前调用状态，请重新选择或到模型配置中检查。');}).finally(()=>{if(current())setModelLoading(false);});}
    return()=>{active=false;};
  },[api,generation,model?.id,model?.revision,routeEpoch,availability]);
  const [conversation, setConversation] = useState<AnalystConversation>();
  const [draft, setDraft] = useState<RecordModel>();
  const [messages, setMessages] = useState<AnalystMessage[]>([]);
  const [turn, setTurn] = useState<AnalystTurn>();
  const [proposal, setProposal] = useState<AnalystProposal>();
  const [roles, setRoles] = useState<AnalystResource[]>([]);
  const [rolesLoading,setRolesLoading]=useState(false),[rolesError,setRolesError]=useState('');
  const [readiness, setReadiness] = useState<BusinessReadiness>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(!!identifier);
  const startKey = useRef(randomId());
  const pendingInput = useRef<{ intent: string; key: string } | undefined>(undefined);
  const confirmation = useRef<{ intent: string; key: string } | undefined>(undefined);
  const [acceptedInput,setAcceptedInput]=useState<{text:string;sequence:number}>();
  const sendLock=useRef(false),sendOperation=useRef<AnalystOperation|undefined>(undefined);
  const pendingWrite=useRef<AnalystWrite|undefined>(undefined);
  const beginOperation=()=>{const operation={id:identifier,epoch:routeEpoch,availability,generation};sendOperation.current=operation;sendLock.current=true;return operation;};
  const currentOperation=(operation:AnalystOperation)=>sendOperation.current===operation&&currentRead(operation.id,operation.epoch)&&sendOperation.current===operation;
  const finishOperation=(operation:AnalystOperation)=>{if(currentOperation(operation)){sendOperation.current=undefined;sendLock.current=false;setBusy(false);setReading(false);}};
  useEffect(()=>{
    const pause=()=>{const operation=sendOperation.current;if(operation&&(operation.availability!==accessToken.availabilitySnapshot()||operation.generation!==accessToken.snapshot()||!accessToken.isAvailable())){
      sendOperation.current=undefined;sendLock.current=false;setBusy(false);setReading(false);if(pendingWrite.current)setReadIssue(true);
    }};
    const unsubscribe=accessToken.subscribe(pause);pause();return unsubscribe;
  },[]);
  function reconcileWrite(retained:AnalystConversation,last:AnalystTurn|undefined,business:RecordModel,nextProposal?:AnalystProposal,_evidence?:AnalystExecutionStatus){
    void _evidence; // kept for callers: a terminal turn settles the write whatever the evidence says
    const write=pendingWrite.current;if(!write||!last||write.conversation!==retained.id||write.business!==business.id||last.conversation_id!==retained.id||last.business_id!==business.id||last.owner_id!==retained.owner_id)return false;
    if(write.kind==='send'){if(last.request?.idempotency_key!==write.key)return false;pendingInput.current=undefined;}
    else if(write.kind==='confirm'){
      if(last.id!==write.turn||!nextProposal||nextProposal.id!==write.proposal||nextProposal.base_revision!==write.base||nextProposal.status!=='confirmed'||business.revision<=(write.revision??Infinity))return false;
      requireMatchingDraft(retained,last,business,nextProposal);confirmation.current=undefined;
    }else if(write.kind==='invoke'){
      // A terminal turn settles the invocation whatever the evidence says; nothing is re-sent.
      if(last.id!==write.turn||pendingTurn(last))return false;
    }else return false;
    pendingWrite.current=undefined;return true;
  }
  const explicitWriteRefusal=(reason:unknown,credential:number)=>reason instanceof HttpResponseError&&[400,401,403,404,409,422].includes(reason.status)&&(reason.status!==401||credential===accessToken.credentialSnapshot());

  useEffect(() => {
    if (retainedEpoch.current===routeEpoch&&scopeGeneration===generation&&(!conversation||conversation.id===identifier)) return;
    retainedEpoch.current=routeEpoch;
    setScopeGeneration(generation);
    setConversation(undefined);setDraft(undefined);setMessages([]);setTurn(undefined);setProposal(undefined);
    setRoles([]);setRolesError('');setRolesLoading(false);setReadiness(undefined);setError('');setDispatchIssue(false);setReadIssue(false);setInvocationSent(false);setNotDispatched(false);setExecutionStatus(undefined);setPollingPaused(false);observation.current=undefined;setBusy(false);
    setLoading(!!identifier);setEndRequested(false);setReleasedHistoricalTurn(undefined);setReading(false);setReadFeedback(undefined);readSequence.current=0;pendingInput.current=undefined;confirmation.current=undefined;
    sendLock.current=false;sendOperation.current=undefined;pendingWrite.current=undefined;startKey.current=randomId();
  }, [identifier, conversation?.id,generation,scopeGeneration,routeEpoch]);

  const restoreAvailability=useRef(availability);
  useEffect(() => {
    let active=true;const current=()=>active&&currentRead(identifier);
    const recovering=restoreAvailability.current!==availability;restoreAvailability.current=availability;
    const loaded=!routeNeedsRestore&&scopeGeneration===generation&&conversation?.id===identifier&&!!draft;
    if(!current()){if(readOwner(identifier)&&loaded)setLoading(false);return;}
    if (identifier && (routeNeedsRestore||conversation?.id!==identifier||scopeGeneration!==generation||readVersion>0||api&&recovering)) {
      if(!loaded){setLoading(true);setError('');}
      void (async () => {
        try {
          const retained = await analyst.get(identifier);
          if(!current())return;
          const [business, history] = await Promise.all([
            platform.get('businesses', retained.business_id), analyst.messages(retained),
          ]);
          if(!current())return;
          const input = history.slice().reverse().find(message => message.role === 'user');
          const last = input ? await analyst.turn(retained, input.turn_id) : undefined;
          if (current()) {
            setScopeGeneration(generation);setConversation(retained);setDraft(business);setMessages(history);setTurn(last);
            reconcileWrite(retained,last,business);
            // A successful background read is not proof that an outstanding write completed.
            if(!pendingWrite.current&&!pendingInput.current&&!confirmation.current&&!dispatchIssue&&!endRequested){setReadIssue(false);setError('');}
            if(last?.execution_kind==='provider_execution'){
              try{const evidence=await analyst.executionStatus(retained,last);if(current()){if(reconcileWrite(retained,last,business,undefined,evidence))setReadIssue(false);setExecutionStatus(evidence);setPollingPaused(stopsPolling(evidence)||!!observation.current?.paused);}}
              catch(reason){if(current()){setPollingPaused(true);setReadIssue(true);setError(failure(reason));}}
            }
          }
        } catch (reason) { if (current()){setReadIssue(true);setError(failure(reason));} }
        finally { if (current()) setLoading(false); }
      })();
    }
    return () => { active = false; };
  }, [identifier,generation,readVersion,routeEpoch,availability]);

  if(turn&&pendingTurn(turn))sawPending.current.add(turn.id);
  useEffect(() => {
    if(!api||!conversation||!turn||!repairableFailure(turn)||loading||!currentRead(identifier)||scopeGeneration!==generation||conversation.id!==identifier||repairLookedUp.current===turn.id||!sawPending.current.has(turn.id))return;
    repairLookedUp.current=turn.id;
    const failed=turn,owner=conversation;let active=true;
    setRepairLookup({turnId:failed.id,state:'waiting'});
    void (async()=>{
      for(const delay of REPAIR_LOOKUP_DELAYS_MS){
        await new Promise<void>(resolve=>{setTimeout(resolve,delay);});
        if(!active)return;
        try{
          const history=await analyst.messages(owner);
          const index=history.findIndex(message=>message.id===failed.message_id);
          const repair=index<0?undefined:history.slice(index+1).find(message=>message.role==='user'&&message.turn_id!==failed.id);
          if(repair){
            const next=await analyst.turn(owner,repair.turn_id);
            if(!active)return;
            setMessages(history);setTurn(next);setPollingPaused(false);return;
          }
        }catch{/* retried inside the bounded window */}
      }
      if(active)setRepairLookup({turnId:failed.id,state:'notfound'});
    })();
    return()=>{active=false;};
  }, [conversation?.id,turn?.id,turn?.status,loading,api,generation,identifier,scopeGeneration]);

  useEffect(() => {
    if (!currentRead(identifier)||loading||api&&modelLoading||scopeGeneration!==generation||conversation?.id!==identifier||!conversation||!turn||dispatchIssue||readIssue||pollingPaused||!pendingTurn(turn)) return;
    // Qualification starts in another effect; its loading state may not have rendered yet.
    const qualificationCurrent=modelQualification?.registry_id===model?.id&&modelQualification?.registry_revision===model?.revision;
    if(api&&model&&!qualificationCurrent&&!modelError)return;
    const key=generation+':'+routeEpoch+':'+conversation.id+':'+turn.id;
    if(observation.current?.key!==key){
      const maximum=qualificationCurrent&&modelQualification?.analyst_execution_profile==='business-analyst-max/1';
      observation.current={key,deadline:performance.now()+(maximum?600000:60000),reads:0,maxReads:maximum?80:12,maxDelayMs:maximum?10000:8000,paused:false};
    }
    const budget=observation.current;
    const nextDelay=()=>Math.min(2000*2**Math.min(budget.reads-1,3),budget.maxDelayMs);
    let active=true;
    let timer:ReturnType<typeof setTimeout>|undefined;
    const current=()=>active&&currentRead(conversation.id)&&observation.current===budget;
    const pause=()=>{if(current()){budget.paused=true;setPollingPaused(true);if(timer)clearTimeout(timer);}};
    if(budget.paused||performance.now()>=budget.deadline){pause();return;}
    const deadlineTimer=setTimeout(pause,Math.max(0,budget.deadline-performance.now()));
    const valid=()=>{if(!current()||budget.paused)return false;if(performance.now()>=budget.deadline){pause();return false;}return true;};
    const refresh=async()=>{
      if(!valid())return;
      if(budget.reads>=budget.maxReads){pause();return;}
      budget.reads++;
      try{
        let retained=await analyst.turn(conversation,turn.id);
        if(!valid())return;
        let evidence:AnalystExecutionStatus|undefined;
        if(retained.execution_kind==='provider_execution'){
          // The turn changes revision more than once now (routing job, analysis job, result): evidence read
          // against a newer revision than the turn just read is re-read once against the current turn.
          try{evidence=await analyst.executionStatus(conversation,retained);}
          catch{
            if(!valid())return;
            retained=await analyst.turn(conversation,turn.id);
            if(!valid())return;
            evidence=retained.execution_kind==='provider_execution'?await analyst.executionStatus(conversation,retained):undefined;
          }
        }
        if(!valid())return;
        if(stopsPolling(evidence)){
          const history=!pendingTurn(retained)?await analyst.messages(conversation):undefined;
          if(!valid())return;
          setTurn(retained);setExecutionStatus(evidence);if(history)setMessages(history);pause();return;
        }
        const history=!pendingTurn(retained)?await analyst.messages(conversation):undefined;
        if(!valid())return;
        if(draft)reconcileWrite(conversation,retained,draft,undefined,evidence);
        if(!pendingWrite.current)setReadIssue(false);setTurn(retained);setExecutionStatus(evidence);if(history)setMessages(history);
        if(pendingTurn(retained))timer=setTimeout(()=>{void refresh();},nextDelay());
        else {clearTimeout(deadlineTimer);setPollingPaused(false);}
      }catch(reason){if(current()){pause();setReadIssue(true);setError(failure(reason));}}
    };
    timer=setTimeout(()=>{void refresh();},budget.reads?nextDelay():250);
    const stop=()=>{active=false;if(timer)clearTimeout(timer);clearTimeout(deadlineTimer);};
    const unsubscribe=api?accessToken.subscribe(()=>{if(accessToken.availabilitySnapshot()!==availability||!accessToken.isAvailable()||accessToken.snapshot()!==generation)stop();}):()=>undefined;
    return()=>{stop();unsubscribe();};
  }, [conversation,turn?.id,turn?.status,dispatchIssue,readIssue,invocationSent,pollingPaused,loading,api,model?.id,model?.revision,modelLoading,modelError,modelQualification,generation,identifier,routeEpoch,availability]);

  useEffect(() => {
    let active=true;const currentReadResult=()=>active&&currentRead(identifier);
    if (currentReadResult()&&scopeGeneration===generation&&conversation?.id===identifier&&conversation&&turn?.proposal_id) {
      void analyst.proposal(conversation, turn).then(value => {
        if (currentReadResult()){if(draft&&reconcileWrite(conversation,turn,draft,value,executionStatus))setReadIssue(false);setProposal(value);}
      }).catch(reason => { if (currentReadResult()){setReadIssue(true);setError(failure(reason));} });
    }
    return () => { active = false; };
  }, [conversation, turn?.id, turn?.proposal_id,generation,identifier,readVersion,availability,routeEpoch]);

  useEffect(() => {
    let active=true;const currentReadResult=()=>active&&currentRead(identifier);
    if (currentReadResult()&&scopeGeneration===generation&&conversation?.id===identifier&&conversation&&draft) {
      setReadiness(undefined);setRolesLoading(true);setRolesError('');
      void Promise.all([analyst.readiness(conversation), analyst.resources(conversation, 'business_role')]).then(([current, resources]) => {
        if (!currentReadResult()) return;
        const labels: Record<string, string> = { NeedsConfirmation: 'Needs Confirmation', MissingDependency: 'Missing Dependency', NotApplicable: 'Not Applicable' };
        const facts = current.facts.map(fact => ({ label: fact.key, state: labels[fact.state] ?? fact.state, detail: fact.detail }));
        setReadiness({ facts, confirmed: facts.filter(fact => ['Confirmed', 'Ready', 'Not Applicable'].includes(fact.state)).length, total: facts.length, design: current.design_ready, test: current.test_ready, production: current.production_ready });
        setRoles(resources.candidates);
      }).catch(reason => { if (currentReadResult()){setRoles([]);setRolesError(failure(reason));} }).finally(()=>{if(currentReadResult())setRolesLoading(false);});
    }
    else if(readOwner(identifier))setRolesLoading(false);
    return () => { active = false; };
  }, [conversation,draft?.revision,generation,identifier,readVersion,availability,routeEpoch]);

  async function send(name: string, text: string) {
    if (!currentRead(identifier)||pendingWrite.current||repairing||endRequested||conversation?.status==='archived'||busy||loading||sendLock.current||scopeGeneration!==generation||identifier&&!conversation||turn&&['accepted','generating'].includes(turn.status)||!text.trim()) return false;
    const operation=beginOperation();let recorded=false;
    setBusy(true);setError('');
    const current=()=>currentOperation(operation)&&(!api||modelRef.current===modelTarget);
    try {
      if(api){
        if(!model)throw new Error('请先选择已经完成连接测试的业务分析模型。');
        const q=await configured.qualification(model);if(!current())return false;setModelQualification(q);
        if(!q.runtime_eligible)throw new Error(modelExecutionMessage(q));
      }
      let retained=conversation;
      if(!retained){
        pendingWrite.current={kind:'start',key:startKey.current};const credential=accessToken.credentialSnapshot();
        try{retained=await analyst.start({name,goal:text,channel:'web',idempotency_key:startKey.current});}
        catch(reason){if(current()&&explicitWriteRefusal(reason,credential))pendingWrite.current=undefined;throw reason;}
        if(!current())return false;pendingWrite.current=undefined;setConversation(retained);
        const target='/businesses/new?analyst='+encodeURIComponent(retained.id)+(api?'&model='+encodeURIComponent(modelId):'');
        operation.epoch=routeScope.current.epoch+1;operation.id=retained.id;
        routeScope.current={key:generation+':'+target,epoch:operation.epoch};retainedEpoch.current=operation.epoch;navigate(target,true);
      }
      const business=draft??await platform.get('businesses',retained.business_id);if(!current())return false;setDraft(business);
      const intent=JSON.stringify([retained.id,retained.revision,business.revision,text]);
      if(pendingInput.current?.intent!==intent)pendingInput.current={intent,key:randomId()};
      pendingWrite.current={kind:'send',conversation:retained.id,business:business.id,key:pendingInput.current.key};
      let accepted:AnalystTurn;const credential=accessToken.credentialSnapshot();
      try{accepted=await analyst.send(retained,business.revision,text,pendingInput.current.key);}
      catch(reason){if(current()&&explicitWriteRefusal(reason,credential))pendingWrite.current=undefined;throw reason;}
      if(!current())return false;pendingWrite.current=undefined;
      recorded=true;setAcceptedInput(previous=>({text,sequence:(previous?.sequence??0)+1}));setTurn(accepted);setProposal(undefined);setDispatchIssue(false);setReadIssue(false);setInvocationSent(false);setNotDispatched(false);setReleasedHistoricalTurn(undefined);setExecutionStatus(undefined);setPollingPaused(false);observation.current=undefined;
      const history=await analyst.messages(retained);if(!current())return false;setMessages(history);pendingInput.current=undefined;
      if(api&&model){
        let submitted=false;
        try{
          await configured.invoke(model,retained,accepted,current,()=>{
            if(!current())throw new DataError('permission','会话已变化，本次调用未发出');
            submitted=true;pendingWrite.current={kind:'invoke',conversation:retained.id,business:business.id,turn:accepted.id};setInvocationSent(true);
          });
          if(current()){pendingWrite.current=undefined;setInvocationSent(true);}
        }catch(reason){if(current()){
          const refused=explicitInvokeRefusal(submitted,reason);if(refused)pendingWrite.current=undefined;
          setNotDispatched(refused);if(submitted)setDispatchIssue(true);else setReadIssue(true);setError(submitted?invocationFailure(reason):'尚未开始本轮调用；'+failure(reason));
        }}
      }
      return current();
    }catch(reason){if(current()){setError(failure(reason));if(recorded||pendingWrite.current)setReadIssue(true);}return false;}
    finally{finishOperation(operation);}
  }

  async function readAnalysis(){
    if(!currentRead(identifier)||busy||sendLock.current)return;
    if(!conversation||!turn){setReadVersion(value=>value+1);return;}
    const operation=beginOperation();
    const sequence=++readSequence.current;
    setBusy(true);setReading(true);setReadFeedback(undefined);setPollingPaused(true);if(observation.current)observation.current.paused=true;
    try{
      let selected=turn.id;
      if(pendingWrite.current?.kind==='send'){
        const history=await analyst.messages(conversation);if(!currentOperation(operation))return;
        selected=history.slice().reverse().find(message=>message.role==='user')?.turn_id??selected;
      }
      const retained=await analyst.turn(conversation,selected);
      if(!currentOperation(operation))return;
      const evidence=retained.execution_kind==='provider_execution'?await analyst.executionStatus(conversation,retained):undefined;
      if(!currentOperation(operation))return;
      const [history,business,nextProposal]=await Promise.all([
        analyst.messages(conversation),platform.get('businesses',conversation.business_id),
        retained.proposal_id?analyst.proposal(conversation,retained):Promise.resolve(undefined),
      ]);
      if(!currentOperation(operation))return;
      requireMatchingDraft(conversation,retained,business,nextProposal);
      reconcileWrite(conversation,retained,business,nextProposal,evidence);
      setTurn(retained);setExecutionStatus(evidence);setMessages(history);setDraft(business);setProposal(nextProposal);setReadIssue(false);setError('');
      setReadFeedback({turnId:retained.id,sequence,message:readResult(retained,evidence,nextProposal)});
      if(retained.status==='cancelled')setEndRequested(false);
      if(!pendingWrite.current&&nextProposal?.status==='confirmed')confirmation.current=undefined;
      if(!pendingTurn(retained)&&!stopsPolling(evidence))setPollingPaused(false);
      if(notDispatched&&retained.status==='accepted'&&retained.execution_kind===undefined&&retained.job===null){setDispatchIssue(false);setNotDispatched(false);setInvocationSent(false);}
      else if(retained.status!=='accepted')setDispatchIssue(false);
    }catch(reason){if(currentOperation(operation)){const message=failure(reason);setReadIssue(true);setError(message);setReadFeedback({turnId:turn.id,sequence,message:'读取未完成：'+message});}}
    finally{finishOperation(operation);}
  }

  async function endCurrentTurn(){
    if(!currentRead(identifier)||pendingWrite.current&&pendingWrite.current.kind!=='invoke'||!(canEndTurn||canStop)||!conversation||!turn)return false;
    if(canEndTurn&&sendLock.current)return false;
    const operation=beginOperation();
    setBusy(true);setEndRequested(true);setError('');setPollingPaused(true);if(observation.current)observation.current.paused=true;
    try{
      await analyst.cancel(conversation,turn);
      if(!currentOperation(operation))return false;
      const retained=await analyst.turn(conversation,turn.id);
      if(!currentOperation(operation))return false;
      if(retained.id!==turn.id||retained.status!=='cancelled'||retained.revision<=turn.revision)throw new DataError('conflict','尚未确认本轮已经结束；请读取分析状态，不会重复提交结束请求。');
      const evidence=retained.execution_kind==='provider_execution'?await analyst.executionStatus(conversation,retained):undefined;
      if(!currentOperation(operation))return false;
      if(draft)reconcileWrite(conversation,retained,draft,undefined,evidence);
      setTurn(retained);setExecutionStatus(evidence);setEndRequested(false);setReadIssue(false);setDispatchIssue(false);setError('');
      return true;
    }catch(reason){if(currentOperation(operation)){setReadIssue(true);setError('尚未确认本轮已经结束；'+failure(reason)+' 请读取分析状态，不会重复提交结束请求。');}return false;}
    finally{finishOperation(operation);}
  }

  async function startNewRound(){
    if(!currentRead(identifier)||pendingWrite.current&&pendingWrite.current.kind!=='invoke'||!canStartNewRound||sendLock.current||!conversation||!turn)return false;
    const operation=beginOperation();setBusy(true);setError('');
    try{
      const retained=await analyst.turn(conversation,turn.id);
      if(!currentOperation(operation))return false;
      if(retained.id!==turn.id||retained.revision!==turn.revision||retained.status!=='failed'||retained.execution_kind!=='provider_execution')throw new DataError('conflict','旧轮状态已经变化，请读取分析状态。');
      const evidence=await analyst.executionStatus(conversation,retained);
      if(!currentOperation(operation))return false;
      if(evidence.turn_id!==retained.id||evidence.turn_revision!==retained.revision||!releasable(evidence)||!evidence.completed_at)throw new DataError('conflict','尚未确认旧轮的未知回执，请读取分析状态。');
      if(pendingWrite.current?.kind==='invoke'&&pendingWrite.current.turn===retained.id)pendingWrite.current=undefined;
      // This Human acknowledgement changes only the composer gate, never the Turn or ledger.
      setTurn(retained);setExecutionStatus(evidence);setReleasedHistoricalTurn({id:retained.id,revision:retained.revision});setDispatchIssue(false);setReadIssue(false);setPollingPaused(true);setError('');
      return true;
    }catch(reason){if(currentOperation(operation)){setReadIssue(true);setError(failure(reason));}return false;}
    finally{finishOperation(operation);}
  }

  async function continueAnalysis(){
    if(!currentRead(identifier)||pendingWrite.current||busy||sendLock.current||!api||!model||!modelQualification?.runtime_eligible||!conversation||conversation.status!=='active'||turn?.status!=='accepted'||dispatchIssue||readIssue||invocationSent)return;
    const operation=beginOperation();setNotDispatched(false);setBusy(true);setError('');
    const current=()=>currentOperation(operation)&&modelRef.current===modelTarget;
    let submitted=false;
    try{await configured.continueAccepted(model,conversation,turn,current,()=>{
      if(!current())throw new DataError('permission','会话已变化，本次调用未发出');
      submitted=true;pendingWrite.current={kind:'invoke',conversation:conversation.id,business:conversation.business_id,turn:turn.id};setInvocationSent(true);
    });if(current()){pendingWrite.current=undefined;setInvocationSent(true);setReadIssue(false);observation.current=undefined;setPollingPaused(false);}}
    catch(reason){if(current()){const refused=explicitInvokeRefusal(submitted,reason);if(refused)pendingWrite.current=undefined;setNotDispatched(refused);if(submitted)setDispatchIssue(true);else setReadIssue(true);setError(submitted?invocationFailure(reason):'尚未开始本轮调用；'+failure(reason));}}
    finally{finishOperation(operation);}
  }

  async function decide(accept: boolean) {
    if (!currentRead(identifier)||pendingWrite.current||sendLock.current||busy || readIssue || !conversation || !turn || !proposal || !draft) return false;
    const operation=beginOperation();setBusy(true);setError('');
    try {
      if (accept) {
        const intent = JSON.stringify([conversation.id, turn.id, proposal.id, draft.revision]);
        if (confirmation.current?.intent !== intent) confirmation.current = { intent, key: randomId() };
        pendingWrite.current={kind:'confirm',conversation:conversation.id,business:draft.id,turn:turn.id,proposal:proposal.id,base:proposal.base_revision,revision:draft.revision,key:confirmation.current.key};const credential=accessToken.credentialSnapshot();
        try{await analyst.confirm(conversation,turn,proposal,draft.revision,confirmation.current.key);}
        catch(reason){if(currentOperation(operation)&&explicitWriteRefusal(reason,credential)){pendingWrite.current=undefined;confirmation.current=undefined;}throw reason;}
        if(!currentOperation(operation))return false;
        const saved=await platform.get('businesses', conversation.business_id);
        if(!currentOperation(operation))return false;
        const confirmed=await analyst.proposal(conversation, turn);
        if(!currentOperation(operation))return false;
        requireMatchingDraft(conversation,turn,saved,confirmed);
        if(!reconcileWrite(conversation,turn,saved,confirmed))throw new DataError('conflict','尚未读到本次确认对应的提案和草稿，请重新读取');
        setDraft(saved);setProposal(confirmed);
      } else {
        const rejected=await analyst.reject(conversation, turn, proposal, draft.revision);
        if(!currentOperation(operation))return false;
        setProposal(rejected);
      }
      return true;
    } catch (reason) { if(currentOperation(operation)){setReadIssue(true);setError(failure(reason)+' 请读取分析状态以核对提案和草稿；不会自动重复确认。');} return false; }
    finally{finishOperation(operation);}
  }

  async function bindRole(nodeId: string, resourceId: string) {
    if (!currentRead(identifier)||pendingWrite.current||sendLock.current||busy || !conversation || conversation.status!=='active' || !draft) return false;
    const operation=beginOperation();setBusy(true);setError('');
    try {
      const need = analystDraftDefinition(draft).requirements.find(item => item.source_node_id === nodeId && item.kind === 'business_role');
      const resource = roles.find(item => item.id === resourceId);
      if (!need || !resource?.usable || !analystDraftDefinition(draft).workflow?.nodes.some(node=>node.id===nodeId)) throw new Error('请重新读取当前节点的资源需求和角色候选');
      await analyst.bind(conversation, draft.revision, need.id, resource);
      if(!currentOperation(operation))return false;
      const saved=await platform.get('businesses', conversation.business_id);
      if(!currentOperation(operation))return false;
      setDraft(saved);
      return true;
    } catch (reason) { if(currentOperation(operation))setError(failure(reason)); return false; }
    finally{finishOperation(operation);}
  }

  const scoped=!routeNeedsRestore&&scopeGeneration===generation&&(!conversation||conversation.id===identifier);
  const historicalRoundReleased=!!(scoped&&turn?.status==='failed'&&releasable(executionStatus)&&releasedHistoricalTurn?.id===turn.id&&releasedHistoricalTurn.revision===turn.revision);
  const unresolvedCurrentTurn=unresolvedTurn(turn,executionStatus)&&!historicalRoundReleased;
  const waiting=scoped&&!!turn&&(pendingTurn(turn)||unresolvedCurrentTurn);
  const operational=!api||accessToken.isAvailable()&&!!accessToken.read();
  const canEndTurn=operational&&scoped&&conversation?.status==='active'&&turn?.status==='generating'&&turn.execution_kind==='provider_execution'&&executionStatus?.turn_id===turn.id&&executionStatus.turn_revision===turn.revision&&executionStatus.execution_state==='unknown'&&!!executionStatus.completed_at&&!busy&&!loading&&!readIssue&&!endRequested;
  // 终止: a turn that is accepted or generating can be ended by its owner at any time; the server stops the provider call.
  const canStop=operational&&scoped&&conversation?.status==='active'&&(turn?.status==='accepted'||turn?.status==='generating')&&!loading&&!endRequested;
  const canStartNewRound=operational&&scoped&&conversation?.status==='active'&&turn?.status==='failed'&&turn.execution_kind==='provider_execution'&&executionStatus?.turn_id===turn.id&&executionStatus.turn_revision===turn.revision&&releasable(executionStatus)&&!!executionStatus.completed_at&&!busy&&!loading&&!readIssue&&!historicalRoundReleased;
  const repairing=scoped&&api&&repairableFailure(turn)&&!!turn&&sawPending.current.has(turn.id)&&!(repairLookup?.turnId===turn?.id&&repairLookup?.state==='notfound');
  const secondFailure=scoped&&!!turn&&turn.status==='failed'&&isRepairTurn(turn);
  const repairCancelled=scoped&&!!turn&&turn.status==='cancelled'&&isRepairTurn(turn);
  const canContinue=operational&&!pendingWrite.current&&scoped&&conversation?.status==='active'&&api&&turn?.status==='accepted'&&!busy&&!dispatchIssue&&!readIssue&&!invocationSent;
  return {acceptedInput,analyst,conversation:scoped?conversation:undefined,draft:scoped?draft:undefined,setDraft:(value:Parameters<typeof setDraft>[0])=>{if(currentRead(identifier))setDraft(value);},messages:scoped?messages:[],turn:scoped?turn:undefined,proposal:scoped?proposal:undefined,roles:scoped?roles:[],readiness:scoped?readiness:undefined,error:scoped?error:'',busy,loading:loading||!scoped,send,decide,bindRole,
    sessionKey:accessToken.sessionSnapshot()+':'+(identifier??''),api,models,modelId,setModelId,modelQualification,modelError,modelLoading,dispatchIssue,readIssue,pollingPaused:scoped&&pollingPaused,executionStatus:scoped&&executionStatus?.turn_id===turn?.id?executionStatus:undefined,reading:scoped&&reading,readFeedback:scoped&&readFeedback?.turnId===turn?.id?readFeedback:undefined,readAnalysis,waiting,repairing,secondFailure,repairCancelled,canContinue,continueAnalysis,canEndTurn,canStop,endCurrentTurn,canStartNewRound,startNewRound,historicalRoundReleased,rolesLoading,rolesError,
    inputBlocked:conversation?.status==='archived'||busy||loading||!scoped||!!identifier&&!conversation,
    // Sending waits only for a running turn (终止 is offered), a write whose outcome is still open, an
    // ending in progress, a repair round about to start, or a conversation that is not loaded.
    sendBlocked:!operational||repairing||!!pendingWrite.current||endRequested||conversation?.status==='archived'||busy||loading||!scoped||scoped&&!!turn&&pendingTurn(turn)||!!identifier&&!conversation};
}
