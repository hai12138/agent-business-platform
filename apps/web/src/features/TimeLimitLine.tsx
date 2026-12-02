import { timeLimitText, type TimeLimitStatus } from '../data/time-limit';
import { formatDateTime } from '../ui/datetime';

/** Read-only handling limit of a task or an instance; no reminder, no action. */
export function timeLimitSentence(status: TimeLimitStatus, label = '办理时限'): string {
  return label + '：' + timeLimitText(status) + '，应于 ' + formatDateTime(status.due_at).slice(0, 16) + ' 前办结';
}

/** `process` labels the whole-process limit "流程时限"; task limits stay "办理时限". */
export function TimeLimitLine({ status, process = false }: { status?: TimeLimitStatus; process?: boolean }) {
  if (!status) return null;
  return <p className="muted time-limit">{timeLimitSentence(status, process ? '流程时限' : '办理时限')}{status.overdue && <> <strong className="status-tag overdue" role="status">已超时</strong></>}</p>;
}
