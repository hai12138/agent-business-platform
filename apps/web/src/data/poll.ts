import { DataError, HttpResponseError } from './contracts';
import type { RuntimeCommand } from './workflow-runtime-contract';

export type PollOutcome<T> = { kind: 'done'; value: T } | { kind: 'timeout' } | { kind: 'error'; reason: unknown } | { kind: 'cancelled' };
export interface PollOptions<T> {
  read: () => Promise<T>;
  done: (value: T) => boolean;
  /** Checked after every wait and read; false ends the poll without touching anything. */
  active: () => boolean;
  interval: (elapsed: number) => number;
  limit: number;
  /** 'continue' is an expected answer, 'transient' is given up after `maxErrors` in a row. */
  onError?: (reason: unknown) => 'continue' | 'transient' | 'stop';
  maxErrors?: number;
  wait?: (ms: number) => Promise<void>;
  /** Without a clock the elapsed time is the sum of the waits. */
  now?: () => number;
}

const sleep = (ms: number) => new Promise<void>(resolve => setTimeout(resolve, ms));

/** Reads until `done`, one read at a time, never writing. */
export async function pollUntil<T>({ read, done, active, interval, limit, onError = () => 'stop', maxErrors = 5, wait = sleep, now }: PollOptions<T>): Promise<PollOutcome<T>> {
  const started = now?.() ?? 0;
  let waited = 0, errors = 0;
  for (let elapsed = 0; elapsed < limit; elapsed = now ? now() - started : waited) {
    const pause = interval(elapsed);
    await wait(pause);
    waited += pause;
    if (!active()) return { kind: 'cancelled' };
    try {
      const value = await read();
      if (!active()) return { kind: 'cancelled' };
      errors = 0;
      if (done(value)) return { kind: 'done', value };
    } catch (reason) {
      if (!active()) return { kind: 'cancelled' };
      const verdict = onError(reason);
      if (verdict === 'stop' || verdict === 'transient' && ++errors >= maxErrors) return { kind: 'error', reason };
    }
  }
  return { kind: 'timeout' };
}

export const COMMAND_POLL_LIMIT_MS = 60000;
/** A task command usually ends within a second or two: look often at first, then less. */
export const commandPollInterval = (elapsed: number) => elapsed < 5000 ? 500 : 1500;
export const commandSettled = (command: RuntimeCommand) => command.state === 'succeeded' || command.state === 'failed' || command.state === 'outcome_unknown';
/** A read worth repeating: the network or the server hiccuped. Refusals (401, 403, …) are not. */
export const transientRead = (reason: unknown) => reason instanceof HttpResponseError ? reason.status >= 500 && reason.status < 600 : reason instanceof DataError && reason.code === 'network';
export interface PollClock { wait?: (ms: number) => Promise<void>; now?: () => number }

/** Re-reads something a task command changes until `done`, on the command cadence. */
export function followRuntime<T>(read: () => Promise<T>, done: (value: T) => boolean, active: () => boolean, { wait, now = Date.now }: PollClock = {}) {
  return pollUntil({ read, done, active, wait, now, interval: commandPollInterval, limit: COMMAND_POLL_LIMIT_MS, onError: reason => transientRead(reason) ? 'transient' : 'stop' });
}
