import { Markdown } from '../ui/markdown';
import { dataQaToolError, isDataQaTool } from '../data/data-qa';
import { useEffect, useRef, useState } from 'react';
import { userError } from '../data/user-display';
import type { ConversationRuntimeClient, OfferContext, SessionItem, SessionOffer, SessionTurnView } from '../data/conversation-runtime';
import { readOnlyText } from './RuntimeInteraction';
import { ReturnedAlert } from './ReturnedNotice';
import { HttpResponseError } from '../data/contracts';
import { pollUntil } from '../data/poll';
import { Alert, Button, Card } from '../ui/components';
import { BrowserStepCard, isBrowserTool } from './BrowserStepCard';
import { PendingBrowserCard } from './PendingBrowserCard';
import { TakeoverCard } from './TakeoverCard';
import { BrowserPlanCard } from './BrowserPlanCard';
import { ScheduleProposalCard } from './ScheduleProposalCard';
import { DataProposalCard, DataTableQueryCard } from './DataTableCards';
import { ProcessChartCard, ProcessMetricsCard } from './ProcessAnalytics';

export const RECEIPT_POLL_MS = 2000, RECEIPT_POLL_LIMIT_MS = 60000;
export type OfferExecution = 'pending' | 'succeeded' | 'failed' | 'outcome_unknown' | 'timeout' | 'unreadable';
export const executionLabels: Record<OfferExecution, string> = {
  pending: '执行中',
  succeeded: '已完成',
  failed: '执行失败',
  outcome_unknown: '结果待核实',
  timeout: '执行中，暂未得到结果，请稍后刷新查看',
  unreadable: '执行状态暂时无法读取，请稍后刷新查看',
};
/** Polls the confirmed action's receipt; 404/409 mean it has not been executed yet. */
export async function followReceipt(
  runtime: Pick<ConversationRuntimeClient, 'receipt'>, invocationId: string, publish: (state: OfferExecution) => void, active: () => boolean,
  wait?: (ms: number) => Promise<void>,
): Promise<void> {
  publish('pending');
  const outcome = await pollUntil({
    read: () => runtime.receipt(invocationId), active, wait, interval: () => RECEIPT_POLL_MS, limit: RECEIPT_POLL_LIMIT_MS,
    done: receipt => receipt.state === 'succeeded' || receipt.state === 'failed' || receipt.state === 'outcome_unknown',
    onError: reason => reason instanceof HttpResponseError && [404, 409].includes(reason.status) ? 'continue' : 'stop',
  });
  if (outcome.kind === 'done') publish(outcome.value.state as OfferExecution);
  else if (outcome.kind === 'timeout') publish('timeout');
  else if (outcome.kind === 'error') publish('unreadable');
}
const messageOf = (reason: unknown) => reason instanceof Error ? userError(reason.message) : '操作未完成，请重试';
const errorLabels: Record<string, string> = {
  analytics_field_not_visible: '该字段不在你的数据权限内，无法用于统计',
  analytics_access_denied: '你没有查看该业务流程数据的权限',
  analytics_result_too_large: '结果行数过多，请缩小范围或减少分组',
  analytics_not_ready: '该业务的流程数据尚未同步',
  analytics_call_limit: '本轮分析次数已达上限',
  session_tool_input_invalid: '智能体给出的办理信息不符合要求，未生成提议',
  session_tool_target_unavailable: '所选办理对象当前不可用，未生成提议',
  action_offer_source_conflict: '业务状态已变化，未生成提议，请重新说明需求',
  action_task_revision_conflict: '任务已被更新，未生成提议，请重新说明需求',
  session_result_egress_unconfigured: '查询结果暂不允许发送给模型',
};

export const SESSION_FAILED = '本轮回复失败，不会自动重试模型调用';
export const SESSION_FAILURE_REASONS: Record<string, string> = {
  agent_session_host_idle_timeout: '模型响应时间过长，会话连接已中断；可能已保存部分回复，请重新发送',
  agent_session_timeout: '本轮处理超时，请重新发送',
  provider_response_too_large: '模型回复过长，超过单步回复上限；请缩小问题范围（例如只问一条记录）后重试',
  provider_output_truncated: '模型输出被截断；请缩小问题范围后重试',
  provider_timeout: '模型响应超时，请重新发送',
  provider_connect_failed: '连接模型服务失败，请求未发出，请重新发送',
};

/** Ordered agent text, query result cards and pending-action cards of one DSH session turn. */
export function SessionTurnCards({ view, runtime, busy, canCancel, onCancel, onConfirmed, onExecuted, onContinue, plain = false }: {
  onContinue?(key: string, text: string): void; plain?: boolean; view: SessionTurnView; runtime: ConversationRuntimeClient; busy: boolean; canCancel: boolean;
  onCancel(): void; onConfirmed(invocationId: string): void; onExecuted?(): void;
}) {
  return <div className="session-turn">
    {view.items.map((item, index) => <SessionItemCard key={index} item={item} runtime={runtime} busy={busy} onConfirmed={onConfirmed} onExecuted={onExecuted} onContinue={onContinue} plain={plain} />)}
    {view.runStatus === 'running' && !plain && <Alert><p>智能体正在处理本轮…</p>{canCancel && <Button variant="secondary" disabled={busy} onClick={onCancel}>取消本轮</Button>}</Alert>}
    {view.runStatus === 'cancelled' && <Alert tone="amber">本轮已取消；不撤销已提交的业务事实</Alert>}
    {view.runStatus === 'failed' && <Alert tone="amber">{SESSION_FAILED}{view.errorCode && SESSION_FAILURE_REASONS[view.errorCode] ? '（' + SESSION_FAILURE_REASONS[view.errorCode] + '）' : ''}</Alert>}
  </div>;
}

function SessionItemCard({ item, runtime, busy, onConfirmed, onExecuted, onContinue, plain }: { onExecuted?(): void; onContinue?(key: string, text: string): void; plain: boolean; item: SessionItem; runtime: ConversationRuntimeClient; busy: boolean; onConfirmed(id: string): void }) {
  if (item.kind === 'text') return plain ? <div className="published-agent-message"><Markdown text={item.text} /></div> : <div className="user-message"><strong>智能体</strong><p>{item.text}</p></div>;
  if (item.toolName === 'browser_handoff' && typeof (item.result as { takeover_id?: unknown } | undefined)?.takeover_id === 'string') return <TakeoverCard takeoverId={(item.result as { takeover_id: string }).takeover_id} onContinue={onContinue} />;
  if (item.toolName === 'schedule_task_propose' && typeof (item.result as { proposal_id?: unknown } | undefined)?.proposal_id === 'string') return <ScheduleProposalCard taskId={(item.result as { proposal_id: string }).proposal_id} />;
  if (item.toolName === 'data_table_query') return <DataTableQueryCard status={item.status} result={item.result} errorCode={item.errorCode} />;
  if (item.toolName === 'data_table_propose_rows' || item.toolName === 'data_table_propose_table') return <DataProposalCard proposalId={(item.result as { proposal_id?: string } | undefined)?.proposal_id} status={item.status} errorCode={item.errorCode} />;
  if (item.toolName === 'browser_plan' && typeof (item.result as { plan_id?: unknown } | undefined)?.plan_id === 'string') return <BrowserPlanCard planId={(item.result as { plan_id: string }).plan_id} onContinue={onContinue} />;
  if ((item.toolName === 'browser_act' || item.toolName === 'browser_ask_user') && typeof (item.result as { pending_id?: unknown } | undefined)?.pending_id === 'string') return <PendingBrowserCard pendingId={(item.result as { pending_id: string }).pending_id} onContinue={onContinue} />;
  if (isBrowserTool(item.toolName)) return <BrowserStepCard toolName={item.toolName} status={item.status} result={item.result} errorCode={item.errorCode} />;
  if (isDataQaTool(item.toolName)) return <Card title="问数">
    {item.status !== 'ok' ? <Alert tone="amber">{dataQaToolError(item.errorCode)}</Alert> : <ProcessMetricsCard resultId={(item.result as { result_id?: unknown } | undefined)?.result_id} />}
  </Card>;
  if (item.toolName === 'query_process_metrics' || item.toolName === 'show_chart') return <Card title={item.toolName === 'show_chart' ? '图表' : '流程数据分析'}>
    {item.status !== 'ok' ? <Alert tone="amber">{errorLabels[item.errorCode ?? ''] ?? '分析未完成：' + (item.errorCode ?? '等待结果')}</Alert>
      : item.toolName === 'show_chart' ? <ProcessChartCard spec={item.result} /> : <ProcessMetricsCard resultId={(item.result as { result_id?: unknown } | undefined)?.result_id} />}
  </Card>;
  if (item.toolKind === 'Query') return <Card title={'查询结果：' + item.capabilityName}>
    {item.status === 'ok' ? <QueryResult result={item.result} /> : <Alert tone="amber">{errorLabels[item.errorCode ?? ''] ?? '查询未完成：' + (item.errorCode ?? '等待结果')}</Alert>}
  </Card>;
  return <Card title={'待确认的操作：' + item.capabilityName}>
    {item.offerId ? <OfferCard offerId={item.offerId} state={item.offerState} runtime={runtime} busy={busy} onConfirmed={onConfirmed} onExecuted={onExecuted} />
      : item.status === 'error' ? <Alert tone="amber">{errorLabels[item.errorCode ?? ''] ?? '未能生成操作提议：' + (item.errorCode ?? '')}</Alert>
      : <p className="muted">正在生成待确认的操作…</p>}
  </Card>;
}

function QueryResult({ result }: { result: unknown }) {
  const data = (result && typeof result === 'object' ? result : {}) as { fields?: { id: string; label: string; value: unknown }[]; withheld?: string[] };
  const rows = Array.isArray(data.fields) ? data.fields : [];
  return <div>
    {rows.length > 0 ? <dl>{rows.map(field => <div key={field.id}><dt>{field.label}</dt><dd>{field.value === null || field.value === undefined ? '—' : String(field.value)}</dd></div>)}</dl> : <pre>{JSON.stringify(result, null, 1)}</pre>}
    {!!data.withheld?.length && <p className="muted">已屏蔽字段：{data.withheld.join('、')}</p>}
  </div>;
}

/** 申请人 and 申请内容 above the values an offer submits; a failed read never blocks confirming. */
export function OfferContextView({ context, failed }: { context: OfferContext | undefined; failed: boolean }) {
  if (failed) return <p className="muted">申请内容暂时无法读取，请到待办页查看。</p>;
  if (!context || (!context.applicantName && context.fields.length === 0 && !context.returned)) return null;
  return <>
    {context.returned && <ReturnedAlert returned={context.returned} />}
    {context.applicantName && <p>申请人：{context.applicantName}</p>}
    {context.fields.length > 0 && <><p>申请内容</p><dl>{context.fields.map(field => <div key={field.id}><dt>{field.label}</dt><dd>{field.isFile ? field.fileName ?? '已附加文件' : readOnlyText(field.value)}</dd></div>)}</dl><p>本次提交</p></>}
  </>;
}

function OfferCard({ offerId, state, runtime, busy, onConfirmed, onExecuted }: { onExecuted?(): void; offerId: string; state?: 'pending_confirmation' | 'confirmed'; runtime: ConversationRuntimeClient; busy: boolean; onConfirmed(id: string): void }) {
  const [offer, setOffer] = useState<SessionOffer>();
  const [display, setDisplay] = useState<Record<string, { label: string | null; fileName: string | null }>>({});
  const [error, setError] = useState('');
  const [working, setWorking] = useState(false);
  const [done, setDone] = useState(state === 'confirmed');
  const [invocationId, setInvocationId] = useState<string>();
  const [execution, setExecution] = useState<OfferExecution>();
  const [context, setContext] = useState<OfferContext>();
  const executed = useRef(onExecuted);
  executed.current = onExecuted;
  const [contextFailed, setContextFailed] = useState(false);
  useEffect(() => {
    if (!invocationId) return undefined;
    let valid = true;
    void followReceipt(runtime, invocationId, state => { setExecution(state); if (state === 'succeeded') executed.current?.(); }, () => valid);
    return () => { valid = false; };
  }, [runtime, invocationId]);
  useEffect(() => {
    let valid = true;
    void runtime.sessionOffer(offerId).then(value => { if (valid) setOffer(value); }, reason => { if (valid) setError(messageOf(reason)); });
    void runtime.sessionOfferDisplay(offerId).then(value => { if (valid) setDisplay(value); }, () => undefined);
    void runtime.sessionOfferContext(offerId).then(value => { if (valid) setContext(value); }, () => { if (valid) setContextFailed(true); });
    return () => { valid = false; };
  }, [runtime, offerId]);
  async function confirm() {
    if (!offer || working || done) return; setWorking(true); setError('');
    try {
      const invocation = await runtime.confirm(offer.id, { offerHash: offer.integrityHash, expectedConversationRevision: offer.conversationRevision, idempotencyKey: 'confirm-' + offer.id + '-' + offer.integrityHash });
      setDone(true); setInvocationId(invocation.id); onConfirmed(invocation.id);
    } catch (reason) { setError(messageOf(reason)); } finally { setWorking(false); }
  }
  return <div>
    <p>智能体已生成待确认的操作，需你在此确认后才会执行。</p>
    <OfferContextView context={context} failed={contextFailed} />
    {offer && <dl>{Object.entries(offer.fields).map(([id, value]) => <div key={id}><dt>{display[id]?.label ?? id}</dt><dd>{value === null ? '—' : display[id]?.fileName ?? String(value)}</dd></div>)}</dl>}
    {offer?.comment && <p>处理意见：{offer.comment}</p>}
    {error && <Alert tone="red">{error}</Alert>}
    {execution && <Alert tone={execution === 'succeeded' ? 'green' : execution === 'failed' ? 'red' : 'amber'}>{executionLabels[execution]}</Alert>}
    <Button disabled={!offer || busy || working || done} onClick={() => void confirm()}>{done ? '已确认' : '确认办理'}</Button>
  </div>;
}
