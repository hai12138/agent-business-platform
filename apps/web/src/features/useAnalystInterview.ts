import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { accessToken } from '../data/access';
import type { AnalystConversation, AnalystExecutionStatus, AnalystMessage, AnalystProposal, AnalystResource, AnalystTurn } from '../data/analyst-contract';
import { analystDraftDefinition, createAnalystWorkspace } from '../data/analyst-workspace';
import type { BusinessReadiness } from '../data/business-workspace';
import { DataError, HttpResponseError, type RecordModel } from '../data/contracts';
import { platform } from '../data/service';
import { navigate, useLocation } from '../ui/router';
import { ConfiguredAnalystClient, modelExecutionMessage, type ModelQualification } from '../data/model-execution';
import type { MetadataRecord, ModelConfiguration } from '../data/model-governance';

const analyst = createAnalystWorkspace(platform);
const configured = new ConfiguredAnalystClient(platform.http);
function httpFailure(reason: unknown): string | undefined {
  if (reason instanceof HttpResponseError) {
    if (reason.status === 401) return '当前会话已失效（401），请重新登录。';
    if (reason.status === 403) {
      if(reason.reasonCode==='analyst_scope_denied')return '本次请求不在已开放的测试范围内（403），请核对当前业务和测试范围。';
      if(reason.reasonCode==='access_denied')return '当前账号无权执行此操作（403），请联系管理员核对权限。';
      return '当前请求被拒绝（403），请核对访问与调用条件。';
    }
    if (reason.status === 404) return '请求的模型或业务记录不存在（404），请重新读取当前状态。';
    if (reason.status === 409) return '当前状态暂未就绪或已经变化（409），请重新读取当前状态。';
    if (reason.status === 429) return '当前请求受到调用限制（429），请核对调用条件。';
    return '请求未完成（状态码：' + reason.status + '），请读取当前状态并检查服务。';
  }
  if (reason instanceof DataError && reason.code === 'permission') return '当前账号无权执行此操作，请联系管理员核对权限。';
}
const pendingTurn=(turn:AnalystTurn)=>turn.status==='accepted'||turn.status==='generating';
const stopsPolling=(value:AnalystExecutionStatus|undefined)=>!!value&&['unknown','blocked','result_pending'].includes(value.execution_state);
// Cancelling the Turn ends the dialogue lifecycle, never the retained provider receipt.
const unresolvedTurn=(turn:AnalystTurn|undefined,value:AnalystExecutionStatus|undefined)=>turn?.status!=='cancelled'&&stopsPolling(value);
function readResult(turn:AnalystTurn,evidence:AnalystExecutionStatus|undefined,proposal:AnalystProposal|undefined){
  if(evidence?.execution_state==='unknown')return '本次调用结果未知，不会自动重试。';
  if(evidence?.execution_state==='blocked')return '本次调用未完成，不会自动重试。';
  if(evidence?.execution_state==='result_pending')return '调用回执已取得，但业务结果仍待核实。';
  if(turn.status==='accepted')return '说明已保存，等待开始分析。';
  if(turn.status==='generating')return '本轮仍在处理中，尚未取得最终结果。';
  if(turn.status==='questions')return '已取得分析问题，请继续补充说明。';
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
  const observation=useRef<{key:string;deadline:number;reads:number;maxReads:number;maxDelayMs:number;paused:boolean}|undefined>(undefined);
  const [scopeGeneration,setScopeGeneration]=useState(generation),[readVersion,setReadVersion]=useState(0);
  const queryModelId=new URL(location,window.location.origin).searchParams.get('model')??'';
  useEffect(()=>{setModelId(queryModelId);},[identifier,queryModelId,generation]);
  const model=models.find(row=>row.id===modelId);
  const modelTarget=model?model.id+':'+model.revision:'';
  const modelRef=useRef(modelTarget);modelRef.current=modelTarget;
  const mounted=useRef(true);
  const currentBusiness=(id:string|null,epoch=routeEpoch)=>routeScope.current.epoch===epoch&&mounted.current&&accessToken.snapshot()===generation&&window.location.pathname==='/businesses/new'&&new URL(window.location.href).searchParams.get('analyst')===id;
  const readOwner=(id:string|null)=>currentBusiness(id)&&(!api||accessToken.availabilitySnapshot()===availability);
  const currentRead=(id:string|null)=>readOwner(id)&&(!api||accessToken.checkAvailability()&&readOwner(id)&&accessToken.isAvailable()&&!!accessToken.read());
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
  useEffect(()=>{
    if(!api)return;
    let active=true;const current=()=>active&&currentRead(identifier);
    if(!current()){if(readOwner(identifier)){setModelQualification(undefined);setModelLoading(false);}return;}
    if(routeNeedsRestore||scopeGeneration!==generation)setModels([]);
    setModelQualification(undefined);setModelError('');setModelLoading(true);
    void configured.models().then(rows=>{if(current())setModels(rows);}).catch(reason=>{if(current())setModelError(httpFailure(reason)??'无法读取可用模型，请确认当前账号的模型权限后刷新。');}).finally(()=>{if(current())setModelLoading(false);});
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
  const startKey = useRef(crypto.randomUUID());
  const pendingInput = useRef<{ intent: string; key: string } | undefined>(undefined);
  const confirmation = useRef<{ intent: string; key: string } | undefined>(undefined);
  const sendLock=useRef(false),sendOperation=useRef<symbol|undefined>(undefined);

  useEffect(() => {
    if (retainedEpoch.current===routeEpoch&&scopeGeneration===generation&&(!conversation||conversation.id===identifier)) return;
    retainedEpoch.current=routeEpoch;
    setScopeGeneration(generation);
    setConversation(undefined);setDraft(undefined);setMessages([]);setTurn(undefined);setProposal(undefined);
    setRoles([]);setRolesError('');setRolesLoading(false);setReadiness(undefined);setError('');setDispatchIssue(false);setReadIssue(false);setInvocationSent(false);setNotDispatched(false);setExecutionStatus(undefined);setPollingPaused(false);observation.current=undefined;setBusy(false);
    setLoading(!!identifier);setEndRequested(false);setReleasedHistoricalTurn(undefined);setReading(false);setReadFeedback(undefined);readSequence.current=0;pendingInput.current=undefined;confirmation.current=undefined;
    sendLock.current=false;sendOperation.current=undefined;startKey.current=crypto.randomUUID();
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
            // A successful background read is not proof that an outstanding write completed.
            if(!pendingInput.current&&!confirmation.current&&!dispatchIssue&&!endRequested){setReadIssue(false);setError('');}
            if(last?.execution_kind==='provider_execution'){
              try{const evidence=await analyst.executionStatus(retained,last);if(current()){setExecutionStatus(evidence);setPollingPaused(stopsPolling(evidence)||!!observation.current?.paused);}}
              catch(reason){if(current()){setPollingPaused(true);setReadIssue(true);setError(failure(reason));}}
            }
          }
        } catch (reason) { if (current()){setReadIssue(true);setError(failure(reason));} }
        finally { if (current()) setLoading(false); }
      })();
    }
    return () => { active = false; };
  }, [identifier,generation,readVersion,routeEpoch,availability]);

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
        const retained=await analyst.turn(conversation,turn.id);
        if(!valid())return;
        const evidence=retained.execution_kind==='provider_execution'?await analyst.executionStatus(conversation,retained):undefined;
        if(!valid())return;
        if(stopsPolling(evidence)){setTurn(retained);setExecutionStatus(evidence);pause();return;}
        const history=!pendingTurn(retained)?await analyst.messages(conversation):undefined;
        if(!valid())return;
        setReadIssue(false);setTurn(retained);setExecutionStatus(evidence);if(history)setMessages(history);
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
        if (currentReadResult()) setProposal(value);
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
    if (unresolvedCurrentTurn||endRequested||conversation?.status==='archived'||busy||loading||sendLock.current||scopeGeneration!==generation||identifier&&!conversation||dispatchIssue||readIssue||turn&&['accepted','generating'].includes(turn.status)||!text.trim()) return false;
    const operation=Symbol('analyst-send');sendOperation.current=operation;sendLock.current=true;
    let recorded=false;
    setBusy(true); setError('');
    let activeId=identifier,activeEpoch=routeEpoch;
    const current=()=>currentBusiness(activeId,activeEpoch)&&(!api||modelRef.current===modelTarget);
    try {
      if(api){
        if(!model)throw new Error('请先选择已经完成连接测试的业务分析模型。');
        const q=await configured.qualification(model);
        if(!current())return false;
        setModelQualification(q);
        if(!q.runtime_eligible)throw new Error(modelExecutionMessage(q));
      }
      const retained = conversation ?? await analyst.start({ name, goal: text, channel: 'web', idempotency_key: startKey.current });
      const business = draft ?? await platform.get('businesses', retained.business_id);
      if(!current())return false;
      setConversation(retained); setDraft(business);
      if (!conversation) {
        const target='/businesses/new?analyst='+encodeURIComponent(retained.id)+(api?'&model='+encodeURIComponent(modelId):'');
        // This navigation belongs to this start operation; external navigation always advances the epoch.
        activeEpoch=routeScope.current.epoch+1;
        routeScope.current={key:generation+':'+target,epoch:activeEpoch};retainedEpoch.current=activeEpoch;
        activeId=retained.id;navigate(target,true);
      }
      const intent = JSON.stringify([retained.id, retained.revision, business.revision, text]);
      if (pendingInput.current?.intent !== intent) pendingInput.current = { intent, key: crypto.randomUUID() };
      const accepted = await analyst.send(retained, business.revision, text, pendingInput.current.key);
      if(!current())return false;
      recorded=true;setTurn(accepted);setProposal(undefined);setDispatchIssue(false);setReadIssue(false);setInvocationSent(false);setNotDispatched(false);setReleasedHistoricalTurn(undefined);setExecutionStatus(undefined);setPollingPaused(false);observation.current=undefined;
      const history=await analyst.messages(retained);
      if(!current())return false;
      setMessages(history);
      pendingInput.current = undefined;
      if(api&&model){
        let submitted=false;
        try{await configured.invoke(model,retained,accepted,current,()=>{submitted=true;});if(current())setInvocationSent(true);}
        catch(reason){if(current()){setNotDispatched(explicitInvokeRefusal(submitted,reason));if(submitted)setDispatchIssue(true);else setReadIssue(true);setError(submitted?invocationFailure(reason):'尚未开始本轮调用；'+failure(reason));}}
      }
      return current();
    } catch (reason) { if(current()){setError(failure(reason));if(recorded)setReadIssue(true);}return false; }
    finally { if(sendOperation.current===operation){sendOperation.current=undefined;sendLock.current=false;if(currentBusiness(activeId,activeEpoch))setBusy(false);} }
  }

  async function readAnalysis(){
    if(busy||sendLock.current)return;
    if(!conversation||!turn){setReadVersion(value=>value+1);return;}
    const operation=Symbol('analyst-read');sendOperation.current=operation;sendLock.current=true;
    const sequence=++readSequence.current;
    setBusy(true);setReading(true);setReadFeedback(undefined);setPollingPaused(true);if(observation.current)observation.current.paused=true;
    try{
      const retained=await analyst.turn(conversation,turn.id);
      if(!currentBusiness(conversation.id))return;
      const evidence=retained.execution_kind==='provider_execution'?await analyst.executionStatus(conversation,retained):undefined;
      if(!currentBusiness(conversation.id))return;
      const [history,business,nextProposal]=await Promise.all([
        analyst.messages(conversation),platform.get('businesses',conversation.business_id),
        retained.proposal_id?analyst.proposal(conversation,retained):Promise.resolve(undefined),
      ]);
      if(!currentBusiness(conversation.id))return;
      requireMatchingDraft(conversation,retained,business,nextProposal);
      setTurn(retained);setExecutionStatus(evidence);setMessages(history);setDraft(business);setProposal(nextProposal);setReadIssue(false);setError('');
      setReadFeedback({turnId:retained.id,sequence,message:readResult(retained,evidence,nextProposal)});
      if(retained.status==='cancelled')setEndRequested(false);
      if(nextProposal?.status==='confirmed')confirmation.current=undefined;
      if(!pendingTurn(retained)&&!stopsPolling(evidence))setPollingPaused(false);
      if(notDispatched&&retained.status==='accepted'&&retained.execution_kind===undefined&&retained.job===null){setDispatchIssue(false);setNotDispatched(false);setInvocationSent(false);}
      else if(retained.status!=='accepted')setDispatchIssue(false);
    }catch(reason){if(currentBusiness(conversation.id)){const message=failure(reason);setReadIssue(true);setError(message);setReadFeedback({turnId:turn.id,sequence,message:'读取未完成：'+message});}}
    finally{if(sendOperation.current===operation){sendOperation.current=undefined;sendLock.current=false;if(currentBusiness(conversation.id)){setBusy(false);setReading(false);}}}
  }

  async function endCurrentTurn(){
    if(!canEndTurn||sendLock.current||!conversation||!turn)return false;
    const operation=Symbol('analyst-end');sendOperation.current=operation;sendLock.current=true;
    setBusy(true);setEndRequested(true);setError('');setPollingPaused(true);if(observation.current)observation.current.paused=true;
    try{
      await analyst.cancel(conversation,turn);
      if(!currentBusiness(conversation.id))return false;
      const retained=await analyst.turn(conversation,turn.id);
      if(!currentBusiness(conversation.id))return false;
      if(retained.id!==turn.id||retained.status!=='cancelled'||retained.revision<=turn.revision)throw new DataError('conflict','尚未确认本轮已经结束；请读取分析状态，不会重复提交结束请求。');
      const evidence=retained.execution_kind==='provider_execution'?await analyst.executionStatus(conversation,retained):undefined;
      if(!currentBusiness(conversation.id))return false;
      setTurn(retained);setExecutionStatus(evidence);setEndRequested(false);setReadIssue(false);setDispatchIssue(false);setError('');
      return true;
    }catch(reason){if(currentBusiness(conversation.id)){setReadIssue(true);setError('尚未确认本轮已经结束；'+failure(reason)+' 请读取分析状态，不会重复提交结束请求。');}return false;}
    finally{if(sendOperation.current===operation){sendOperation.current=undefined;sendLock.current=false;if(currentBusiness(conversation.id))setBusy(false);}}
  }

  async function startNewRound(){
    if(!canStartNewRound||sendLock.current||!conversation||!turn)return false;
    const operation=Symbol('analyst-new-round');sendOperation.current=operation;sendLock.current=true;setBusy(true);setError('');
    try{
      const retained=await analyst.turn(conversation,turn.id);
      if(!currentBusiness(conversation.id))return false;
      if(retained.id!==turn.id||retained.revision!==turn.revision||retained.status!=='failed'||retained.execution_kind!=='provider_execution')throw new DataError('conflict','旧轮状态已经变化，请读取分析状态。');
      const evidence=await analyst.executionStatus(conversation,retained);
      if(!currentBusiness(conversation.id))return false;
      if(evidence.turn_id!==retained.id||evidence.turn_revision!==retained.revision||evidence.execution_state!=='unknown'||!evidence.completed_at)throw new DataError('conflict','尚未确认旧轮的未知回执，请读取分析状态。');
      // This Human acknowledgement changes only the composer gate, never the Turn or ledger.
      setTurn(retained);setExecutionStatus(evidence);setReleasedHistoricalTurn({id:retained.id,revision:retained.revision});setDispatchIssue(false);setReadIssue(false);setPollingPaused(true);setError('');
      return true;
    }catch(reason){if(currentBusiness(conversation.id)){setReadIssue(true);setError(failure(reason));}return false;}
    finally{if(sendOperation.current===operation){sendOperation.current=undefined;sendLock.current=false;if(currentBusiness(conversation.id))setBusy(false);}}
  }

  async function continueAnalysis(){
    if(busy||sendLock.current||!api||!model||!modelQualification?.runtime_eligible||!conversation||conversation.status!=='active'||turn?.status!=='accepted'||dispatchIssue||readIssue||invocationSent)return;
    const operation=Symbol('analyst-continue');sendOperation.current=operation;sendLock.current=true;setNotDispatched(false);setBusy(true);setError('');
    const current=()=>currentBusiness(conversation.id)&&modelRef.current===modelTarget;
    let submitted=false;
    try{await configured.continueAccepted(model,conversation,turn,current,()=>{submitted=true;});if(current()){setInvocationSent(true);setReadIssue(false);observation.current=undefined;setPollingPaused(false);}}
    catch(reason){if(current()){setNotDispatched(explicitInvokeRefusal(submitted,reason));if(submitted)setDispatchIssue(true);else setReadIssue(true);setError(submitted?invocationFailure(reason):'尚未开始本轮调用；'+failure(reason));}}
    finally{if(sendOperation.current===operation){sendOperation.current=undefined;sendLock.current=false;if(currentBusiness(conversation.id))setBusy(false);}}
  }

  async function decide(accept: boolean) {
    if (busy || readIssue || !conversation || !turn || !proposal || !draft) return false;
    setBusy(true); setError('');
    try {
      if (accept) {
        const intent = JSON.stringify([conversation.id, turn.id, proposal.id, draft.revision]);
        if (confirmation.current?.intent !== intent) confirmation.current = { intent, key: crypto.randomUUID() };
        await analyst.confirm(conversation, turn, proposal, draft.revision, confirmation.current.key);
        if(!currentBusiness(conversation.id))return false;
        const saved=await platform.get('businesses', conversation.business_id);
        if(!currentBusiness(conversation.id))return false;
        const confirmed=await analyst.proposal(conversation, turn);
        if(!currentBusiness(conversation.id))return false;
        requireMatchingDraft(conversation,turn,saved,confirmed);
        setDraft(saved);setProposal(confirmed);
        confirmation.current = undefined;
      } else {
        const rejected=await analyst.reject(conversation, turn, proposal, draft.revision);
        if(!currentBusiness(conversation.id))return false;
        setProposal(rejected);
      }
      return true;
    } catch (reason) { if(currentBusiness(conversation.id)){setReadIssue(true);setError(failure(reason)+' 请读取分析状态以核对提案和草稿；不会自动重复确认。');} return false; }
    finally { if(currentBusiness(conversation.id))setBusy(false); }
  }

  async function bindRole(nodeId: string, resourceId: string) {
    if (busy || !conversation || conversation.status!=='active' || !draft) return false;
    setBusy(true); setError('');
    try {
      const need = analystDraftDefinition(draft).requirements.find(item => item.source_node_id === nodeId && item.kind === 'business_role');
      const resource = roles.find(item => item.id === resourceId);
      if (!need || !resource?.usable || !analystDraftDefinition(draft).workflow?.nodes.some(node=>node.id===nodeId)) throw new Error('请重新读取当前节点的资源需求和角色候选');
      await analyst.bind(conversation, draft.revision, need.id, resource);
      if(!currentBusiness(conversation.id))return false;
      const saved=await platform.get('businesses', conversation.business_id);
      if(!currentBusiness(conversation.id))return false;
      setDraft(saved);
      return true;
    } catch (reason) { if(currentBusiness(conversation.id))setError(failure(reason)); return false; }
    finally { if(currentBusiness(conversation.id))setBusy(false); }
  }

  const scoped=!routeNeedsRestore&&scopeGeneration===generation&&(!conversation||conversation.id===identifier);
  const historicalRoundReleased=!!(scoped&&turn?.status==='failed'&&executionStatus?.execution_state==='unknown'&&releasedHistoricalTurn?.id===turn.id&&releasedHistoricalTurn.revision===turn.revision);
  const unresolvedCurrentTurn=unresolvedTurn(turn,executionStatus)&&!historicalRoundReleased;
  const waiting=scoped&&!!turn&&(pendingTurn(turn)||unresolvedCurrentTurn);
  const canEndTurn=scoped&&conversation?.status==='active'&&turn?.status==='generating'&&turn.execution_kind==='provider_execution'&&executionStatus?.turn_id===turn.id&&executionStatus.turn_revision===turn.revision&&executionStatus.execution_state==='unknown'&&!!executionStatus.completed_at&&!busy&&!loading&&!readIssue&&!endRequested;
  const canStartNewRound=scoped&&conversation?.status==='active'&&turn?.status==='failed'&&turn.execution_kind==='provider_execution'&&executionStatus?.turn_id===turn.id&&executionStatus.turn_revision===turn.revision&&executionStatus.execution_state==='unknown'&&!!executionStatus.completed_at&&!busy&&!loading&&!readIssue&&!historicalRoundReleased;
  const canContinue=scoped&&conversation?.status==='active'&&api&&turn?.status==='accepted'&&!busy&&!dispatchIssue&&!readIssue&&!invocationSent;
  return {analyst,conversation:scoped?conversation:undefined,draft:scoped?draft:undefined,setDraft,messages:scoped?messages:[],turn:scoped?turn:undefined,proposal:scoped?proposal:undefined,roles:scoped?roles:[],readiness:scoped?readiness:undefined,error:scoped?error:'',busy,loading:loading||!scoped,send,decide,bindRole,
    sessionKey:accessToken.sessionSnapshot()+':'+(identifier??''),api,models,modelId,setModelId,modelQualification,modelError,modelLoading,dispatchIssue,readIssue,pollingPaused:scoped&&pollingPaused,executionStatus:scoped&&executionStatus?.turn_id===turn?.id?executionStatus:undefined,reading:scoped&&reading,readFeedback:scoped&&readFeedback?.turnId===turn?.id?readFeedback:undefined,readAnalysis,waiting,canContinue,continueAnalysis,canEndTurn,endCurrentTurn,canStartNewRound,startNewRound,historicalRoundReleased,rolesLoading,rolesError,
    inputBlocked:conversation?.status==='archived'||busy||loading||!scoped||!!identifier&&!conversation,
    sendBlocked:unresolvedCurrentTurn||endRequested||conversation?.status==='archived'||busy||loading||!scoped||waiting||dispatchIssue||readIssue||!!identifier&&!conversation};
}
