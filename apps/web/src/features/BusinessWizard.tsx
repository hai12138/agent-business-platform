import { useEffect, useMemo, useRef, useState, type Dispatch, type RefObject, type SetStateAction } from 'react';
import { submitOnEnter } from '../ui/submit-on-enter';
import { adminError } from '../data/admin-display';
import { analystDraftDefinition, createAnalystWorkspace } from '../data/analyst-workspace';
import { platform } from '../data/service';
import type { BusinessVersion, Readiness } from '../data/business-modeling-contract';
import { businessWorkspace, existingDraftDesignerPath } from '../data/business-workspace';
import { useBusinessRecords } from '../data/hooks';
import { modelExecutionMessage } from '../data/model-execution';
import { useCurrentSubjectId } from '../data/use-current-subject';
import { Alert, Button, Card, Field, Input, Modal, PageHeader, Select, Skeleton, Textarea } from '../ui/components';
import { AnalystStopButton } from './AnalystStopButton';
import { callFailureText } from '../data/model-connection-status';
import { TenantChoiceNotice, useTenantChoiceNeeded } from '../ui/TenantChoiceNotice';
import { navigate } from '../ui/router';
import { AnalystQuestionCard } from './AnalystQuestionCard';
import { useAnalystInterview } from './useAnalystInterview';
import { useAnalystQuestions } from './useAnalystQuestions';
import { useInterviewActions } from './BusinessWorkspace';
import {
  WIZARD_STEPS, WIZARD_STEP_INDEX, derivedWizardStep, frozenVersionFor, wizardProgress, wizardStepEnabled,
  type WizardStepId,
} from '../data/business-wizard';
import { CapabilitiesStep, CompleteStep, ProcessStep, ResourcesStep, type WizardContext } from './BusinessWizardSteps';
import { isAnalystReply } from '../data/analyst-question-answers';
import './business-interview.css';
import './business-wizard.css';

type Interview = ReturnType<typeof useAnalystInterview>;
type UiActions = ReturnType<typeof useInterviewActions>;

/** Raw contract Readiness for the wizard; the interview hook only exposes the mapped summary. */
function useRawReadiness(interview: Interview) {
  const conversation = interview.conversation, draft = interview.draft;
  const [tick, setTick] = useState(0);
  const key = conversation && draft ? conversation.id + ':' + draft.id + ':' + draft.revision + ':' + tick : '';
  const [state, setState] = useState<{ key: string; value?: Readiness; error: string }>();
  useEffect(() => {
    if (!conversation || !draft) return;
    let active = true;
    setState({ key, error: '' });
    interview.analyst.readiness(conversation)
      .then(value => { if (active) setState({ key, value, error: '' }); })
      .catch(reason => { if (active) setState({ key, error: adminError(reason instanceof Error ? reason.message : String(reason)) }); });
    return () => { active = false; };
  }, [key]);
  return {
    readiness: state?.key === key ? state.value : undefined,
    error: state?.key === key ? state.error : '',
    refresh: () => setTick(value => value + 1),
  };
}

/** A test version already generated for the current draft revision, so returning to the wizard opens 完成. */
function useFrozenVersion(businessId: string | undefined, revision: number | undefined) {
  const key = businessId !== undefined && revision !== undefined ? businessId + ':' + revision : '';
  const [state, setState] = useState<{ key: string; version?: BusinessVersion }>();
  useEffect(() => {
    if (!key || platform.modeFor('businesses') !== 'api') return;
    let active = true;
    platform.http.businesses.versions(businessId as string)
      .then(rows => { if (active) setState({ key, version: frozenVersionFor(rows, revision as number) }); })
      .catch(() => { if (active) setState({ key }); });
    return () => { active = false; };
  }, [key]);
  return state?.key === key ? state.version : undefined;
}

export function BusinessWizard() {
  const interview = useAnalystInterview();
  const subjectId = useCurrentSubjectId(interview.api);
  const readOnly = interview.api && !!interview.conversation && !!interview.conversation.owner_id && interview.conversation.owner_id !== subjectId;
  const ui = useInterviewActions(interview.sessionKey, interview.api);
  const [input, setInput] = useState('');
  const [stepChoice, setStepChoice] = useState<WizardStepId>();
  const scroll = useRef<HTMLDivElement>(null);

  const draft = interview.draft;
  const definition = useMemo(() => {
    if (!draft) return undefined;
    try { return analystDraftDefinition(draft); } catch { return undefined; }
  }, [draft]);
  const blueprint = useMemo(() => {
    if (!draft) return undefined;
    try { return businessWorkspace.blueprint(draft); } catch { return undefined; }
  }, [draft]);
  const roles = useBusinessRecords('business-roles', draft?.id, draft?.revision);
  const capabilities = useBusinessRecords('capabilities', draft?.id, draft?.revision);
  const rawReadiness = useRawReadiness(interview);
  const frozenVersion = useFrozenVersion(draft?.id, draft?.revision);

  const processNodes = (definition?.workflow?.nodes ?? []).filter(node => node.kind !== 'start' && node.kind !== 'end').length;
  const progress = wizardProgress({
    draft: !!draft, workflowNodes: processNodes,
    pendingProposal: interview.proposal?.status === 'pending',
    requirements: definition?.requirements ?? [], bindings: definition?.bindings ?? [],
    capabilities: definition?.capabilities ?? [],
  });
  const derived = derivedWizardStep(progress);
  const step = stepChoice ?? (frozenVersion ? 'complete' : derived);
  const stepIndex = WIZARD_STEP_INDEX[step];
  const goStep = (target: WizardStepId) => { if (wizardStepEnabled(progress, WIZARD_STEP_INDEX[target])) setStepChoice(target); };
  const describeDone = progress.pendingProposal || progress.hasWorkflow;

  useEffect(() => { const pane = scroll.current; if (pane) pane.scrollTop = pane.scrollHeight; }, [interview.messages.length, interview.turn?.status, interview.proposal?.id]);

  const ctx: WizardContext | undefined = draft && definition ? {
    interview, draft, definition, blueprint, roles: roles.rows, capabilities: capabilities.rows,
    readOnly, ui, readiness: rawReadiness.readiness, readinessError: rawReadiness.error,
    refreshReadiness: rawReadiness.refresh, goStep, input, setInput, frozenVersion,
  } : undefined;

  if (interview.loading) return <Skeleton />;

  return <div className="formal-workspace business-wizard-page">
    <PageHeader title="构建业务" description="描述业务、确认流程、确认处理人和资源，最后生成可装配的能力列表。" actions={
      <>
        {draft && <Button variant="secondary" onClick={() => navigate(existingDraftDesignerPath(draft.id))}>业务设计器</Button>}
        {ctx && <Button variant="secondary" disabled={!wizardStepEnabled(progress, WIZARD_STEP_INDEX.complete)} onClick={() => goStep('complete')}>完成检查</Button>}
      </>
    } />
    {interview.error && <Alert tone="red">{interview.error}</Alert>}
    {readOnly && <Alert tone="blue">此分析由其他人员创建，你可以查看，只有创建人可以继续构建。</Alert>}
    {!interview.api && <Alert tone="blue">当前为模拟模式，构建向导仅在真实业务接口模式下完整可用。</Alert>}

    <nav className="business-wizard-steps" aria-label="构建步骤">
      {WIZARD_STEPS.map((item, index) => {
        const enabled = wizardStepEnabled(progress, index);
        const current = index === stepIndex;
        return <button key={item.id} type="button" className={'business-wizard-step' + (current ? ' current' : '') + (index < stepIndex ? ' done' : '')} disabled={!enabled} aria-current={current ? 'step' : undefined} onClick={() => goStep(item.id)}>{item.label}</button>;
      })}
    </nav>

    {step === 'describe'
      ? <DescribeStep interview={interview} readOnly={readOnly} ui={ui} input={input} setInput={setInput} goStep={goStep} scroll={scroll} />
      : ctx
        ? step === 'process' ? <ProcessStep ctx={ctx} />
          : step === 'resources' ? <ResourcesStep ctx={ctx} />
            : step === 'capabilities' ? <CapabilitiesStep ctx={ctx} />
              : <CompleteStep ctx={ctx} />
        : <Card><p className="muted" role="status">正在读取业务草稿…</p></Card>}

    <div className="business-wizard-nav">
      <Button variant="secondary" disabled={stepIndex === 0} onClick={() => goStep(WIZARD_STEPS[stepIndex - 1].id)}>上一步</Button>
      <span className="muted">{WIZARD_STEPS[stepIndex].label}</span>
      {step !== 'complete' && <Button disabled={step === 'describe' && !describeDone} onClick={() => goStep(WIZARD_STEPS[stepIndex + 1].id)}>下一步</Button>}
    </div>
  </div>;
}

/** Business detail entry: jump back into the wizard at the latest retained analysis conversation. */
export function ContinueWizardButton({ businessId }: { businessId: string }) {
  const api = platform.modeFor('businesses') === 'api';
  const [target, setTarget] = useState('');
  useEffect(() => {
    if (!api) return;
    let active = true;
    void createAnalystWorkspace(platform).list(businessId)
      .then(rows => {
        if (!active) return;
        const row = rows.find(item => item.status === 'active') ?? rows[0];
        if (row) setTarget('/businesses/new?analyst=' + encodeURIComponent(row.id));
      })
      .catch(() => { /* The resume panel already surfaces read failures. */ });
    return () => { active = false; };
  }, [businessId, api]);
  if (!api || !target) return null;
  return <Button variant="secondary" onClick={() => navigate(target)}>继续构建向导</Button>;
}

/* ---------------------------------- step 1 · 描述业务 ---------------------------------- */

export function DescribeStep({ interview, readOnly, ui, input, setInput, goStep, scroll }: {
  interview: Interview; readOnly: boolean; ui: UiActions;
  input: string; setInput: Dispatch<SetStateAction<string>>;
  goStep: (step: WizardStepId) => void; scroll: RefObject<HTMLDivElement | null>;
}) {
  const [name, setName] = useState('');
  const [endDialog, setEndDialog] = useState(false);
  const [newRoundDialog, setNewRoundDialog] = useState(false);
  const questions = useAnalystQuestions(interview.sessionKey, interview.turn);
  useEffect(() => { setName(''); setEndDialog(false); setNewRoundDialog(false); }, [interview.sessionKey]);

  const executionState = interview.executionStatus?.execution_state;
  const executionNotice = executionState === 'unknown' ? (interview.historicalRoundReleased ? '旧轮记录和未知回执已保留，不会重发旧调用。可补充说明并手动提交新一轮。' : interview.turn?.status === 'cancelled' ? '本轮已结束，调用结果仍未知；历史记录保留，不会重发旧调用。可补充说明并手动开始新一轮。' : '本次调用结果未知，已停止自动查询；不会自动重试。') : executionState === 'blocked' ? (interview.historicalRoundReleased ? '旧轮记录已保留，不会重发旧调用。可补充说明并手动提交新一轮。' : '本次调用未完成，已停止自动查询；不会自动重试。可保留记录并开始新一轮。') : executionState === 'result_pending' ? '调用回执已取得，但业务结果仍待核实；已停止自动查询，不会自动重试。' : '';
  const diagnosticLabels: Record<string, string> = { invalid_key: '模型鉴权未通过。', timeout: '调用超时。', provider_rejected: '供应商拒绝了本次请求。', unknown: '具体原因尚未确认。' };
  const diagnostic = interview.executionStatus?.diagnostic_code;
  const callFailure = callFailureText(interview.executionStatus?.failure_code, interview.executionStatus?.failure_detail);
  const automaticQueryStopped = interview.pollingPaused || interview.readIssue || interview.dispatchIssue || !!executionNotice;
  const tenantChoice = useTenantChoiceNeeded() && !interview.draft;
  const send = () => ui.run(() => interview.send(name, input), () => setInput(''));
  const accepted = interview.acceptedInput;
  useEffect(() => { if (accepted) setInput(current => current === accepted.text ? '' : current); }, [accepted?.sequence]);
  const questionSendBlocked = readOnly || !ui.available || interview.sendBlocked || interview.conversation?.status === 'archived' || interview.api && (interview.modelLoading || !interview.modelQualification?.runtime_eligible);
  const sendAnswers = () => {
    const message = questions.message;
    if (questionSendBlocked || !questions.current() || !message?.ok) return;
    void ui.run(() => interview.send(name, message.text));
  };
  const hasPendingProposal = interview.proposal?.status === 'pending';

  return <Card className="business-analyst-panel" title="业务分析助手">
    <div className="formal-chat">
      <div className="business-interview-messages" ref={scroll} role="log" aria-label="业务分析对话" aria-live="polite">
        <div className="formal-chat-bubble"><strong>业务分析助手</strong><p>请描述业务的目标和主要步骤。我会结合已配置资源，标出待确认项与能力缺口。</p></div>
        {interview.messages.map(message => <div className={'formal-chat-bubble' + (message.role === 'user' ? ' user' : '')} key={message.id}><strong>{message.role === 'user' ? '你' : '业务分析助手'}</strong><p>{message.text}</p></div>)}
        {interview.busy && !interview.turn && <p className="business-analysis-progress" role="status"><span className="spinner" aria-hidden="true" />正在保存你的说明…</p>}
        {interview.turn?.status === 'accepted' && !automaticQueryStopped && <p className="business-analysis-progress" role="status">说明已保存，等待开始分析。</p>}
        {interview.turn?.status === 'generating' && !automaticQueryStopped && <p className="business-analysis-progress" role="status"><span className="spinner" aria-hidden="true" />{interview.executionStatus?.phase === 'routing' ? '正在理解你的消息…' : '业务分析助手正在分析…'}</p>}
        {executionNotice && <p className="business-analysis-progress" role="status">{executionNotice}{diagnostic && diagnosticLabels[diagnostic]}</p>}
        {interview.pollingPaused && !executionNotice && !interview.readIssue && !interview.dispatchIssue && interview.waiting && <p className="business-analysis-progress" role="status">已暂停自动查询，后台结果待核实。可手动读取状态。</p>}
        <AnalystStopButton visible={!readOnly && interview.canStop} busy={interview.busy} onStop={() => ui.run(() => interview.endCurrentTurn())} />
        {interview.turn?.status === 'questions' && !isAnalystReply(interview.turn) && <p className="muted">请继续补充说明，业务分析助手会结合前面的对话继续分析。</p>}
        {(interview.turn?.status === 'failed' || interview.repairCancelled) && !executionNotice && (interview.repairing ? <Alert tone="blue">平台校验未通过，正在自动修正…</Alert> : <Alert tone="red">{interview.secondFailure ? '已自动修正一次仍未通过，请按以上问题补充说明后重新发送。' : '本次分析未完成，输入和历史已保留；不会自动重试。'}</Alert>)}
        {callFailure && <Alert tone="red">{callFailure}</Alert>}
        {interview.turn?.status === 'cancelled' && !interview.repairCancelled && !executionNotice && <Alert tone="amber">本轮分析已取消，输入和历史已保留。</Alert>}
        {interview.proposal && <div className="formal-chat-bubble"><strong>业务分析助手</strong><p>{interview.proposal.status === 'pending' ? '已形成业务变更建议。' : interview.proposal.status === 'confirmed' ? '变更已确认并保存到草稿。' : '变更已退回，可以继续补充说明。'}</p>{hasPendingProposal && <Button variant="secondary" onClick={() => { if (ui.current()) goStep('process'); }}>查看本次变更</Button>}</div>}
        {questions.draft && <AnalystQuestionCard draft={questions.draft} catalogRoles={interview.roles.map(role => role.name)} readOnly={!ui.available || interview.busy} submitBlocked={questionSendBlocked} busy={interview.busy && !interview.reading} onAnswer={questions.answer} onShow={questions.show} onSubmit={sendAnswers} />}
      </div>
      <form className="business-dialogue-form" onSubmit={event => { event.preventDefault(); if (input.trim() && !interview.sendBlocked && !readOnly && !tenantChoice) void send(); }}>
        {interview.api && <details className="business-model-selection" open={!interview.modelId || !!interview.modelError}><summary>{interview.models.find(model => model.id === interview.modelId)?.configuration.name ?? '选择业务分析模型'}</summary><Field label="业务分析模型"><Select value={interview.modelId} disabled={readOnly || interview.busy || interview.modelLoading || interview.turn?.status === 'generating'} onChange={event => interview.setModelId(event.target.value)}><option value="">选择已配置的模型</option>{interview.models.map(model => <option key={model.id} value={model.id}>{model.configuration.name} · {model.configuration.model_id}</option>)}</Select></Field>{interview.modelError && <Alert tone="amber">{interview.modelError}</Alert>}{interview.modelQualification && <p className="muted">{modelExecutionMessage(interview.modelQualification)}</p>}<a href="/settings/models">配置和测试模型</a></details>}
        {interview.modelQualification?.analyst_execution_profile === 'business-analyst-max/1' && <p className="muted">{interview.modelQualification.analyst_reasoning === false ? '该模型不支持推理，业务分析的产出质量可能下降。调用不受智能体调用额度策略限制，仍会产生实际费用。' : interview.modelQualification.analyst_reasoning === true ? '当前业务分析助手使用最高推理配置，不受智能体调用额度策略限制；调用仍会产生实际费用。' : '调用不受智能体调用额度策略限制，仍会产生实际费用。'}</p>}
        {!interview.draft && <TenantChoiceNotice />}
        {!interview.draft && <Field label="业务名称" required><Input value={name} onChange={event => setName(event.target.value)} required /></Field>}
        <div className="business-dialogue-composer"><Textarea aria-label="补充说明" onKeyDown={submitOnEnter} title="回车发送，Shift+Enter 换行" value={input} onChange={event => setInput(event.target.value)} placeholder="输入业务描述或补充说明…（回车发送，Shift+Enter 换行）" required readOnly={!ui.available || readOnly} disabled={readOnly || (ui.available && interview.inputBlocked)} /><div className="business-dialogue-actions"><span className="muted">{interview.api ? '调用会产生实际费用' : '模拟业务分析'}</span><Button type="submit" variant="ghost" busy={interview.busy && !interview.reading} disabled={readOnly || tenantChoice || !input.trim() || interview.sendBlocked || interview.conversation?.status === 'archived' || interview.api && (interview.modelLoading || !interview.modelQualification?.runtime_eligible)}>发送 ↗</Button></div></div>
        {interview.sendBlocked && !interview.inputBlocked && !interview.waiting && <p className="muted">结果待核实，暂不能发送。可先在本页整理补充说明。</p>}
        {!readOnly && interview.canContinue && <><p className="muted">{!interview.modelId ? '请选择当前业务分析模型，再明确继续这一轮。' : '本轮说明尚未开始分析；继续将调用所选模型，不会重新提交说明。'}</p><Button type="button" disabled={!interview.modelQualification?.runtime_eligible || interview.modelLoading || interview.busy} onClick={() => void interview.continueAnalysis()}>继续本轮分析</Button></>}
        {!readOnly && interview.canStartNewRound && <Button variant="secondary" type="button" onClick={() => { if (ui.current()) setNewRoundDialog(true); }}>保留记录，开始新一轮</Button>}
        {!readOnly && interview.canEndTurn && <Button variant="secondary" type="button" onClick={() => { if (ui.current()) setEndDialog(true); }}>结束本轮，保留记录</Button>}
        {(interview.dispatchIssue || interview.readIssue || interview.pollingPaused || !!executionNotice) && <Button variant="secondary" type="button" disabled={interview.busy} busy={interview.reading} onClick={() => void interview.readAnalysis()}>{interview.reading ? '正在读取分析状态…' : '读取分析状态'}</Button>}
        {interview.readFeedback && <p className="business-analysis-progress" role="status">第 {interview.readFeedback.sequence} 次读取：{interview.readFeedback.message}</p>}
      </form>
    </div>
    {newRoundDialog && <Modal open={newRoundDialog} title="保留记录，开始新一轮" onClose={() => { if (ui.current()) setNewRoundDialog(false); }} footer={<><Button variant="secondary" disabled={interview.busy} onClick={() => setNewRoundDialog(false)}>继续保留当前状态</Button><Button disabled={!interview.canStartNewRound} busy={interview.busy} onClick={() => void ui.run(() => interview.startNewRound(), () => setNewRoundDialog(false))}>确认准备新一轮</Button></>}><p>旧轮已经结束，但调用结果仍未知。系统将再次读取并核对状态，保留原记录和可能已发生的费用，不会取消或重发旧请求。</p><p>核对通过后，你仍需填写说明并点击发送，才会创建新一轮并调用模型。</p></Modal>}
    {endDialog && <Modal open={endDialog} title="结束本轮分析" onClose={() => { if (ui.current()) setEndDialog(false); }} footer={<><Button variant="secondary" disabled={interview.busy} onClick={() => setEndDialog(false)}>继续保留本轮</Button><Button disabled={!interview.canEndTurn} busy={interview.busy} onClick={() => void ui.run(() => interview.endCurrentTurn(), () => setEndDialog(false))}>确认结束本轮</Button></>}><p>本次调用结果仍未知。结束后保留原说明和调用记录，不会重发旧请求，也不会撤销可能已经发生的费用。</p><p>服务器确认本轮已结束后，你可以在同一业务中补充说明，手动开始新一轮分析。</p></Modal>}
  </Card>;
}
