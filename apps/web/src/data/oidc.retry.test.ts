import { describe, expect, it } from 'vitest';
import { AccessHttpError } from './access';
import { DataError } from './contracts';
import { onLoginRetry, retryTransient, transientSessionFailure } from './oidc';

const waits: number[] = [];
const wait = async (ms: number) => { waits.push(ms); };

describe('login retry of failures that happened before any answer', () => {
  it('retries with 1, 2, 4 and 8 second backoff and announces the wait', async () => {
    waits.length = 0;
    const events: boolean[] = [];
    const off = onLoginRetry(value => events.push(value));
    let calls = 0;
    const value = await retryTransient(async () => { calls += 1; if (calls < 4) throw new TypeError('network'); return 'ok'; }, error => error instanceof TypeError, [1000, 2000, 4000, 8000], wait);
    off();
    expect(value).toBe('ok');
    expect(calls).toBe(4);
    expect(waits).toEqual([1000, 2000, 4000]);
    expect(events).toEqual([true, true, true, false]);
  });
  it('gives up after the last delay and rethrows the original error', async () => {
    waits.length = 0;
    const error = new TypeError('down');
    await expect(retryTransient(async () => { throw error; }, () => true, [1000, 2000, 4000, 8000], wait)).rejects.toBe(error);
    expect(waits).toEqual([1000, 2000, 4000, 8000]);
  });
  it('never retries a failure that is not transient, such as an answered rejection', async () => {
    waits.length = 0;
    let calls = 0;
    await expect(retryTransient(async () => { calls += 1; throw new AccessHttpError(401, 'permission', 'x'); }, transientSessionFailure, [1000], wait)).rejects.toBeInstanceOf(AccessHttpError);
    expect(calls).toBe(1);
    expect(waits).toEqual([]);
  });
  it('treats network errors and 502/503/504 as transient but not 401, 403 or 500', () => {
    expect(transientSessionFailure(new DataError('network', 'x'))).toBe(true);
    for (const status of [502, 503, 504]) expect(transientSessionFailure(new AccessHttpError(status, 'network', 'x'))).toBe(true);
    for (const status of [401, 403, 500]) expect(transientSessionFailure(new AccessHttpError(status, 'permission', 'x'))).toBe(false);
    expect(transientSessionFailure(new TypeError('x'))).toBe(false);
  });
});
