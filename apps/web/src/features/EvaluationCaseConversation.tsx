import { useCallback, useEffect, useRef, useState } from 'react';
import { Alert, Button, Field, Input, Modal } from '../ui/components';
import { ProgressBlock } from '../ui/Progress';
import type { CaseConversationItem, EvaluationOutcome, EvaluationResult, RoutingEvaluationClient } from '../data/routing-evaluation';
import { BACKGROUND_TIMEOUT_MS } from '../data/http';

const OUTCOME_TEXT: Record<EvaluationOutcome, string> = { single_match: '唯一匹配', ambiguous: '匹配多个能力', no_match: '没有匹配', clarification_required: '要求补充信息' };
const KIND_TEXT = { initial: '首轮', follow_up: '补充', chat: '继续对话' } as const;
const POLL_MS = 2000;
const newKey = () => 'chat-' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);

/** One case conversation: read-only history, continue with one model call per message, manual judgement. */
export function EvaluationCaseConversation({ client, runId, caseIndex, utterance, result, onClose, onChanged }: {
  client: RoutingEvaluationClient; runId: string; caseIndex: number; utterance: string; result: EvaluationResult; onClose: () => void; onChanged: () => void;
}) {
  const [items, setItems] = useState<CaseConversationItem[]>([]);
  const [text, setText] = useState('');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const mounted = useRef(true);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const effective = result.verdictEffective ?? result.verdict;
  const canPass = (result.verdict === 'failed' || result.verdict === 'error') && effective !== 'manual_passed';
  const canRevoke = effective === 'manual_passed';
  const pending = items.some(item => item.state === 'pending');

  const load = useCallback(async () => {
    try {
      const next = await client.conversation(runId, caseIndex, { timeoutMs: BACKGROUND_TIMEOUT_MS });
      if (!mounted.current) return;
      setItems(next);
      if (next.some(item => item.state === 'pending')) timer.current = setTimeout(() => void load(), POLL_MS);
    } catch (reason2) { if (mounted.current) setError(reason2 instanceof Error ? reason2.message : '读取对话失败'); }
  }, [client, runId, caseIndex]);

  useEffect(() => { mounted.current = true; void load(); return () => { mounted.current = false; clearTimeout(timer.current); }; }, [load]);

  const send = async () => {
    setBusy(true); setError('');
    try { await client.postMessage(runId, caseIndex, text, newKey()); setText(''); clearTimeout(timer.current); await load(); }
    catch (reason2) { setError(reason2 instanceof Error ? reason2.message : '发送失败'); }
    finally { if (mounted.current) setBusy(false); }
  };
  const judge = async (action: 'pass' | 'revoke') => {
    setBusy(true); setError('');
    try { await client.override(runId, caseIndex, action, action === 'pass' ? reason : '撤销人工判定', newKey()); setReason(''); onChanged(); }
    catch (reason2) { setError(reason2 instanceof Error ? reason2.message : '保存判定失败'); }
    finally { if (mounted.current) setBusy(false); }
  };

  return <Modal open title={'用例 ' + (caseIndex + 1) + ' 的对话'} width={720} onClose={onClose} scrollBody>
    <div className="stack">
      <p>用户话术：{utterance}</p>
      {items.map(item => <div key={item.turnId} className="stack" aria-label={KIND_TEXT[item.kind] + '回合'}>
        <p><strong>用户（{KIND_TEXT[item.kind]}）：</strong>{item.userText}</p>
        {item.state === 'completed'
          ? <p><strong>智能体：</strong>{item.responseText}（{item.outcome ? OUTCOME_TEXT[item.outcome] : '—'}{item.selectedNames.length ? '：' + item.selectedNames.join('、') : ''}）{item.clarification && <> 追问：{item.clarification}</>}</p>
          : <p>{item.state === 'pending' ? '智能体正在识别…' : '本回合未完成（' + (item.state === 'failed' ? '出错' : '已取消') + '）'}</p>}
      </div>)}
      {pending && <ProgressBlock stage="智能体正在识别" />}
      <Field label="继续发送一条消息">
        <Input aria-label="继续对话" value={text} maxLength={2000} onChange={event => setText(event.target.value)} />
      </Field>
      <p className="muted">每条消息调用一次模型，只做意图识别，不执行任何业务操作，也不会自动改变判定。</p>
      <Button disabled={busy || pending || !text.trim()} onClick={() => void send()}>发送</Button>
      {canPass && <div className="stack">
        <Field label="人工判定理由（必填，≤500 字）"><Input aria-label="人工判定理由" value={reason} maxLength={500} onChange={event => setReason(event.target.value)} /></Field>
        <Button variant="secondary" disabled={busy || !reason.trim()} onClick={() => void judge('pass')}>人工判定通过</Button>
      </div>}
      {canRevoke && <div className="stack">
        {result.override && <p>已人工判定通过：{result.override.reason}（{result.override.createdAt}）</p>}
        <Button variant="secondary" disabled={busy} onClick={() => void judge('revoke')}>撤销人工判定</Button>
      </div>}
      {error && <Alert tone="red">{error}</Alert>}
    </div>
  </Modal>;
}
