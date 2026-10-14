import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { accessToken } from '../data/access';
import type { AnalystConversation, AnalystMessage, AnalystProposal, AnalystResource, AnalystTurn } from '../data/analyst-contract';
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
    if (reason.status === 403) return '当前账号无权执行此操作（403），请联系管理员核对权限。';
    if (reason.status === 404) return '请求的模型或业务记录不存在（404），请重新读取当前状态。';
    if (reason.status === 409) return '当前状态与请求冲突（409），请重新读取当前状态。';
    if (reason.status === 429) return '当前请求受到调用限制（429），请核对调用条件。';
    return '请求未完成（HTTP ' + reason.status + '），请读取当前状态并检查服务。';
  }
  if (reason instanceof DataError && reason.code === 'permission') return '当前账号无权执行此操作，请联系管理员核对权限。';
}
const failure = (reason: unknown) => httpFailure(reason) ?? (reason instanceof Error ? reason.message : '分析请求失败，输入已保留');
function invocationFailure(reason: unknown): string {
  const status = httpFailure(reason);
  if (reason instanceof HttpResponseError && (reason.status >= 500 || reason.status === 408)) return '说明已保存，但尚未确认模型调用结果（HTTP ' + reason.status + '）。请读取分析状态；不会重复发送本轮调用。';
  if (status) return '说明已保存；' + status + '不会自动重发本轮调用，请读取分析状态。';
  if (reason instanceof DataError && ['conflict', 'validation', 'not_found'].includes(reason.code)) return '说明已保存；' + reason.message + '。不会自动重发本轮调用，请读取分析状态。';
  return '说明已保存，但尚未确认模型调用结果。请读取分析状态或检查模型配置；不会重复发送本轮调用。';
}

/** HTTP only accepts Human input; delivery is independently owned by the selected repository. */
export function useAnalystInterview() {
  const location = useLocation();
  const identifier = new URL(location, window.location.origin).searchParams.get('analyst');
  const generation=useSyncExternalStore(accessToken.subscribe,accessToken.snapshot,accessToken.snapshot);
  const api=platform.modeFor('businesses')==='api';
  const [models,setModels]=useState<MetadataRecord<ModelConfiguration>[]>([]);
  const [modelId,setModelId]=useState(()=>new URL(location,window.location.origin).searchParams.get('model')??'');
  const [modelQualification,setModelQualification]=useState<ModelQualification>();
  const [modelError,setModelError]=useState(''),[modelLoading,setModelLoading]=useState(api);
  const [dispatchIssue,setDispatchIssue]=useState(false);
  const model=models.find(row=>row.id===modelId);
  const modelTarget=model?model.id+':'+model.revision:'';
  const modelRef=useRef(modelTarget);modelRef.current=modelTarget;
  const mounted=useRef(true);
  const currentBusiness=(id:string|null)=>mounted.current&&accessToken.snapshot()===generation&&window.location.pathname==='/businesses/new'&&new URL(window.location.href).searchParams.get('analyst')===id;
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
  useEffect(()=>{
    if(!api)return;
    let active=true;setModels([]);setModelQualification(undefined);setModelError('');setModelLoading(true);
    void configured.models().then(rows=>{if(active)setModels(rows);}).catch(reason=>{if(active)setModelError(httpFailure(reason)??'无法读取可用模型，请确认当前账号的模型权限后刷新。');}).finally(()=>{if(active)setModelLoading(false);});
    return()=>{active=false;};
  },[api,generation]);
  useEffect(()=>{
    let active=true;setModelQualification(undefined);setModelError('');
    if(api&&model){setModelLoading(true);void configured.qualification(model).then(q=>{if(active)setModelQualification(q);}).catch(reason=>{if(active)setModelError(httpFailure(reason)??'未取得此模型的当前调用状态，请重新选择或到模型配置中检查。');}).finally(()=>{if(active)setModelLoading(false);});}
    return()=>{active=false;};
  },[api,generation,model?.id,model?.revision]);
  const [conversation, setConversation] = useState<AnalystConversation>();
  const [draft, setDraft] = useState<RecordModel>();
  const [messages, setMessages] = useState<AnalystMessage[]>([]);
  const [turn, setTurn] = useState<AnalystTurn>();
  const [proposal, setProposal] = useState<AnalystProposal>();
  const [roles, setRoles] = useState<AnalystResource[]>([]);
  const [readiness, setReadiness] = useState<BusinessReadiness>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(!!identifier);
  const startKey = useRef(crypto.randomUUID());
  const pendingInput = useRef<{ intent: string; key: string } | undefined>(undefined);
  const confirmation = useRef<{ intent: string; key: string } | undefined>(undefined);
  const sendLock=useRef(false);

  useEffect(() => {
    if (!conversation || conversation.id === identifier) return;
    setConversation(undefined);setDraft(undefined);setMessages([]);setTurn(undefined);setProposal(undefined);
    setRoles([]);setReadiness(undefined);setError('');setDispatchIssue(false);setBusy(false);
    setLoading(!!identifier);pendingInput.current=undefined;confirmation.current=undefined;
    sendLock.current=false;startKey.current=crypto.randomUUID();
  }, [identifier, conversation?.id]);

  useEffect(() => {
    let active = true;
    if (identifier && conversation?.id !== identifier) {
      void (async () => {
        try {
          const retained = await analyst.get(identifier);
          const [business, history] = await Promise.all([
            platform.get('businesses', retained.business_id), analyst.messages(retained),
          ]);
          const input = history.slice().reverse().find(message => message.role === 'user');
          const last = input ? await analyst.turn(retained, input.turn_id) : undefined;
          if (active) {
            setConversation(retained); setDraft(business); setMessages(history); setTurn(last);
            setError('');
          }
        } catch (reason) { if (active) setError(failure(reason)); }
        finally { if (active) setLoading(false); }
      })();
    }
    return () => { active = false; };
  }, [identifier, conversation?.id]);

  useEffect(() => {
    if (!conversation || !turn || dispatchIssue || !['accepted', 'generating'].includes(turn.status)) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    const refresh = async () => {
      try {
        const current = await analyst.turn(conversation, turn.id);
        const history = await analyst.messages(conversation);
        if (!active) return;
        setTurn(current); setMessages(history);
        if (current.status === 'accepted' || current.status === 'generating') timer = setTimeout(() => { void refresh(); }, 750);
      } catch (reason) { if (active) setError(failure(reason)); }
    };
    timer = setTimeout(() => { void refresh(); }, 250);
    return () => { active = false; clearTimeout(timer); };
  }, [conversation, turn?.id, turn?.status,dispatchIssue]);

  useEffect(() => {
    let active = true;
    if (conversation && turn?.proposal_id) {
      void analyst.proposal(conversation, turn).then(value => {
        if (active) setProposal(value);
      }).catch(reason => { if (active) setError(failure(reason)); });
    }
    return () => { active = false; };
  }, [conversation, turn?.id, turn?.proposal_id]);

  useEffect(() => {
    let active = true;
    if (conversation && draft) {
      setReadiness(undefined);
      void Promise.all([analyst.readiness(conversation), analyst.resources(conversation, 'business_role')]).then(([current, resources]) => {
        if (!active) return;
        const labels: Record<string, string> = { NeedsConfirmation: 'Needs Confirmation', MissingDependency: 'Missing Dependency', NotApplicable: 'Not Applicable' };
        const facts = current.facts.map(fact => ({ label: fact.key, state: labels[fact.state] ?? fact.state, detail: fact.detail }));
        setReadiness({ facts, confirmed: facts.filter(fact => ['Confirmed', 'Ready', 'Not Applicable'].includes(fact.state)).length, total: facts.length, design: current.design_ready, test: current.test_ready, production: current.production_ready });
        setRoles(resources.candidates);
      }).catch(reason => { if (active) setError(failure(reason)); });
    }
    return () => { active = false; };
  }, [conversation, draft?.revision]);

  async function send(name: string, text: string) {
    if (busy || sendLock.current || !text.trim()) return false;
    sendLock.current=true;
    setBusy(true); setError('');
    let activeId=identifier;
    const current=()=>currentBusiness(activeId)&&(!api||modelRef.current===modelTarget);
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
        navigate('/businesses/new?analyst=' + encodeURIComponent(retained.id)+(api?'&model='+encodeURIComponent(modelId):''), true);
        activeId=retained.id;
      }
      const intent = JSON.stringify([retained.id, retained.revision, business.revision, text]);
      if (pendingInput.current?.intent !== intent) pendingInput.current = { intent, key: crypto.randomUUID() };
      const accepted = await analyst.send(retained, business.revision, text, pendingInput.current.key);
      if(!current())return false;
      const history=await analyst.messages(retained);
      if(!current())return false;
      setTurn(accepted); setProposal(undefined);setDispatchIssue(false);setMessages(history);
      pendingInput.current = undefined;
      if(api&&model){
        try{await configured.invoke(model,retained,accepted,current);}
        catch(reason){if(current()){setDispatchIssue(true);setError(invocationFailure(reason));}}
      }
      return true;
    } catch (reason) { if(current())setError(failure(reason)); return false; }
    finally { sendLock.current=false;if(mounted.current)setBusy(false); }
  }

  async function readAnalysis(){
    if(busy||!conversation||!turn)return;
    setBusy(true);
    try{const retained=await analyst.turn(conversation,turn.id);if(!currentBusiness(conversation.id))return;const history=await analyst.messages(conversation);if(!currentBusiness(conversation.id))return;setTurn(retained);setMessages(history);if(retained.status!=='accepted'){setDispatchIssue(false);setError('');}}
    catch(reason){if(currentBusiness(conversation.id))setError(failure(reason));}finally{if(currentBusiness(conversation.id))setBusy(false);}
  }

  async function decide(accept: boolean) {
    if (busy || !conversation || !turn || !proposal || !draft) return false;
    setBusy(true); setError('');
    try {
      if (accept) {
        const intent = JSON.stringify([conversation.id, turn.id, proposal.id, draft.revision]);
        if (confirmation.current?.intent !== intent) confirmation.current = { intent, key: crypto.randomUUID() };
        await analyst.confirm(conversation, turn, proposal, draft.revision, confirmation.current.key);
        if(!currentBusiness(conversation.id))return false;
        const saved=await platform.get('businesses', conversation.business_id);
        if(!currentBusiness(conversation.id))return false;
        setDraft(saved);
        const confirmed=await analyst.proposal(conversation, turn);
        if(!currentBusiness(conversation.id))return false;
        setProposal(confirmed);
        confirmation.current = undefined;
      } else {
        const rejected=await analyst.reject(conversation, turn, proposal, draft.revision);
        if(!currentBusiness(conversation.id))return false;
        setProposal(rejected);
      }
      return true;
    } catch (reason) { if(currentBusiness(conversation.id))setError(failure(reason)); return false; }
    finally { if(currentBusiness(conversation.id))setBusy(false); }
  }

  async function bindRole(nodeId: string, resourceId: string) {
    if (busy || !conversation || !draft) return false;
    setBusy(true); setError('');
    try {
      const need = analystDraftDefinition(draft).requirements.find(item => item.source_node_id === nodeId && item.kind === 'business_role');
      const resource = roles.find(item => item.id === resourceId);
      if (!need || !resource) throw new Error('请重新读取当前节点的资源需求和角色候选');
      await analyst.bind(conversation, draft.revision, need.id, resource);
      if(!currentBusiness(conversation.id))return false;
      const saved=await platform.get('businesses', conversation.business_id);
      if(!currentBusiness(conversation.id))return false;
      setDraft(saved);
      return true;
    } catch (reason) { if(currentBusiness(conversation.id))setError(failure(reason)); return false; }
    finally { if(currentBusiness(conversation.id))setBusy(false); }
  }

  return { analyst, conversation, draft, setDraft, messages, turn, proposal, roles, readiness, error, busy, loading, send, decide, bindRole,
    api,models,modelId,setModelId,modelQualification,modelError,modelLoading,dispatchIssue,readAnalysis };
}
