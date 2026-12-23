import { afterEach, describe, expect, it, vi } from 'vitest';
import { DataError, HttpResponseError } from './contracts';
import { createFollowUp } from './follow-up';
import { commandPollInterval, commandSettled, followRuntime, transientRead } from './poll';

/** A clock that only moves when the poll waits. */
function clock() {
  let time = 1000;
  const waits: number[] = [];
  return { waits, now: () => time, wait: async (ms: number) => { waits.push(ms); time += ms; } };
}
const reads = <T,>(...answers: (T | Error)[]) => vi.fn(async () => {
  const next = answers.length > 1 ? answers.shift()! : answers[0];
  if (next instanceof Error) throw next;
  return next;
});
const always = () => true;
const offline = () => new DataError('network', 'offline');

describe('following a task command', () => {
  it('reads every 500 ms for five seconds, then every 1.5 s, and gives up at 60 s', async () => {
    const time = clock(), read = reads('pending');
    expect(await followRuntime(read, () => false, always, time)).toEqual({ kind: 'timeout' });
    expect(time.waits.slice(0, 10)).toEqual(Array(10).fill(500));
    expect(new Set(time.waits.slice(10))).toEqual(new Set([1500]));
    expect(time.waits.reduce((a, b) => a + b, 0)).toBeGreaterThanOrEqual(60000);
    expect(time.waits.reduce((a, b) => a + b, 0)).toBeLessThan(61500);
    expect(read).toHaveBeenCalledTimes(time.waits.length);
    expect([commandPollInterval(0), commandPollInterval(4999), commandPollInterval(5000)]).toEqual([500, 500, 1500]);
  });
  it('ends at the first terminal state', async () => {
    for (const state of ['succeeded', 'failed', 'outcome_unknown'] as const) {
      const outcome = await followRuntime(reads({ state: 'pending' }, { state: 'dispatching' }, { state }), value => commandSettled(value as never), always, clock());
      expect(outcome).toEqual({ kind: 'done', value: { state } });
    }
  });
  it('keeps going through network and server hiccups and gives up after five in a row', async () => {
    const some = reads<string>(offline(), new HttpResponseError(503, 'network', 'x'), offline(), offline(), 'pending', offline(), 'done');
    expect(await followRuntime(some, value => value === 'done', always, clock())).toEqual({ kind: 'done', value: 'done' });
    const dead = reads<string>(offline());
    expect((await followRuntime(dead, () => false, always, clock())).kind).toBe('error');
    expect(dead).toHaveBeenCalledTimes(5);
    expect(transientRead(new HttpResponseError(502, 'network', 'x'))).toBe(true);
  });
  it.each([401, 403, 404])('stops at once on a %s', async status => {
    const reason = new HttpResponseError(status, 'permission', 'x'), read = reads<string>(reason);
    expect(await followRuntime(read, () => false, always, clock())).toEqual({ kind: 'error', reason });
    expect(read).toHaveBeenCalledOnce();
  });
  it('stops without reading once its owner is gone, and drops a read that returns too late', async () => {
    const read = reads('done');
    expect(await followRuntime(read, () => true, () => false, clock())).toEqual({ kind: 'cancelled' });
    expect(read).not.toHaveBeenCalled();
    let alive = true;
    expect(await followRuntime(async () => { alive = false; return 'done'; }, () => true, () => alive, clock())).toEqual({ kind: 'cancelled' });
  });
  it('never starts a read before the previous one has returned', async () => {
    let open = 0, most = 0, count = 0;
    await followRuntime(async () => { most = Math.max(most, ++open); await Promise.resolve(); await Promise.resolve(); open--; return ++count; }, value => value === 4, always, clock());
    expect(most).toBe(1);
  });
});

describe('the second reread after work changes', () => {
  afterEach(() => vi.useRealTimers());
  it('runs once after the delay, is replaced by a newer change and is cancelled on leaving', async () => {
    vi.useFakeTimers();
    const run = vi.fn(), followUp = createFollowUp(run, 2500);
    followUp.schedule();
    await vi.advanceTimersByTimeAsync(2000);
    followUp.schedule();
    await vi.advanceTimersByTimeAsync(2499);
    expect(run).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(1);
    expect(run).toHaveBeenCalledOnce();
    followUp.schedule(); followUp.cancel();
    await vi.advanceTimersByTimeAsync(5000);
    expect(run).toHaveBeenCalledOnce();
  });
});
