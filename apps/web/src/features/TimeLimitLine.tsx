import { timeLimitText, type TimeLimitStatus } from '../data/time-limit';
import { formatDateTime } from '../ui/datetime';

/** Read-only handling limit of a task or an instance; no reminder, no action. */
export function timeLimitSentence(status: TimeLimitStatus): string {
  return '办理时限：' + timeLimitText(status) + '，应于 ' + formatDateTime(status.due_at).slice(0, 16) + ' 前办结';
}

export function TimeLimitLine({ status }: { status?: TimeLimitStatus }) {
  if (!status) return null;
  return <p className="muted time-limit">{timeLimitSentence(status)}{status.overdue && <> <strong className="status-tag overdue" role="status">已超时</strong></>}</p>;
}
