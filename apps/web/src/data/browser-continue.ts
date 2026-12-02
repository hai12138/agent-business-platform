import type { PendingBrowserAction } from './browser-actions';

export interface ContinueMessage { key: string; text: string }
export type ContinueHandler = (key: string, text: string) => void;

export const planContinue = (planId: string): ContinueMessage => ({ key: 'browser-plan-' + planId, text: '（已确认任务计划，请按计划继续）' });
export const takeoverContinue = (takeoverId: string): ContinueMessage => ({ key: 'browser-takeover-' + takeoverId, text: '（我已完成接管并交还，请继续）' });

/** The fixed message after the user's own decision on a pending action settled; nothing for a history item the user did not act on. */
export function pendingContinue(action: Pick<PendingBrowserAction, 'id' | 'kind' | 'state'>, userActed: boolean): ContinueMessage | undefined {
  if (!userActed) return undefined;
  if (action.kind === 'ask_user') return action.state === 'executed' ? { key: 'browser-input-' + action.id, text: '（已输入，请继续）' } : undefined;
  const key = 'browser-action-' + action.id;
  if (action.state === 'executed') return { key, text: '（已确认的操作已执行，请继续）' };
  if (action.state === 'failed' || action.state === 'invalidated') return { key, text: '（已确认的操作未能执行，请重新读取页面后继续）' };
  return undefined;
}

/** Messages waiting for the host to become idle: FIFO, a key is kept once. */
export class ContinueQueue {
  private readonly items: ContinueMessage[] = [];
  private readonly seen = new Set<string>();
  offer(key: string, text: string): void {
    if (this.seen.has(key)) return;
    this.seen.add(key);
    this.items.push({ key, text });
  }
  take(): ContinueMessage | undefined { return this.items.shift(); }
  get size(): number { return this.items.length; }
}
