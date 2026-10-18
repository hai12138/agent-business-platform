import type { OrdinaryInteraction, PreparedActionOffer } from '../data/conversation-runtime';
import type { RuntimeValue } from '../data/workflow-runtime-contract';
import { accountName } from '../data/account-labels';
import { Button, Card, Field, Select, Textarea } from '../ui/components';
import { useAccountLabels } from '../ui/use-account-labels';
import { actionLabels, RuntimeFields } from './RuntimeInteraction';

interface Props {
  view: OrdinaryInteraction; values: Record<string, RuntimeValue>; comment: string; target: string;
  offer?: PreparedActionOffer; busy: boolean; confirmationStarted: boolean;
  onChange(id: string, value: RuntimeValue): void; onComment(value: string): void; onTarget(value: string): void;
  onPrepare(): void; onEdit(): void;
}

/** Formal shared dynamic fields; prepared input is an immutable confirmation, not an editor. */
export function ConversationActionPanel({ view, values, comment, target, offer, busy, confirmationStarted, onChange, onComment, onTarget, onPrepare, onEdit }: Props) {
  const action = view.action;
  const ids = offer ? [] : action?.eligible_target_ids ?? [];
  const labels = useAccountLabels(ids, ids.length > 0);
  return <Card className="user-summary" title={view.kind === 'start' ? '发起前核对' : (action ? actionLabels[action.action] : '任务') + '前核对'} description={offer ? '请核对服务端保留的本次输入；确认前不执行业务动作。' : '字段来自当前业务版本与节点声明。'}>
    {view.taskId && <p className="muted">人工任务 {view.taskId} · 修订 {view.expectedTaskRevision}</p>}
    <RuntimeFields fields={view.fields} values={offer?.request.fields ?? values} disabled={busy} onChange={offer ? undefined : onChange} />
    {!!action?.eligible_target_ids.length && (offer ? <p>处理人：{offer.request.target_user_id ?? '—'}</p> : <Field label="处理人" required><Select aria-label="处理人" disabled={busy} value={target} onChange={event => onTarget(event.target.value)}><option value="">请选择当前允许的人员</option>{action.eligible_target_ids.map(id => <option key={id} value={id}>{accountName(id, labels)} · {id}</option>)}</Select></Field>)}
    {view.kind === 'task' && (offer ? <p>处理意见：{offer.request.comment || '—'}</p> : <Field label={action?.requires_reason ? '处理原因' : '处理意见'} required={action?.requires_reason}><Textarea aria-label={action?.requires_reason ? '处理原因' : '处理意见'} disabled={busy} maxLength={500} value={comment} onChange={event => onComment(event.target.value)} /></Field>)}
    <div className="user-confirm-actions">{offer ? <Button type="button" variant="secondary" disabled={busy || confirmationStarted} onClick={onEdit}>修改申请信息</Button> : <Button type="button" variant="secondary" disabled={busy || view.kind === 'task' && !action?.enabled} onClick={onPrepare}>生成动作确认</Button>}</div>
  </Card>;
}
