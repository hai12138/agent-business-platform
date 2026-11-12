import { afterEach, describe, expect, it, vi } from 'vitest';
import { BACKGROUND_TIMEOUT_MS, HttpRepository, INTERACTIVE_TIMEOUT_MS, SLOW_NOTICE_MS } from './http';

const hanging = () => vi.fn<typeof fetch>((_input, init) => new Promise((_resolve, reject) => {
  const fail = () => reject(new DOMException('timed out', 'TimeoutError'));
  if (init?.signal?.aborted) fail(); else init?.signal?.addEventListener('abort', fail);
}));
afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); });

describe('request timeout policy', () => {
  it('gives interactive requests 60 s instead of the old 15 s', async () => {
    const budgets: number[] = [];
    const original = AbortSignal.timeout.bind(AbortSignal);
    vi.spyOn(AbortSignal, 'timeout').mockImplementation(ms => { budgets.push(ms); return original(ms); });
    const http = new HttpRepository('/api', vi.fn<typeof fetch>().mockResolvedValue(Response.json([])));
    await http.request('/businesses');
    expect(budgets).toEqual([60000]);
    expect(INTERACTIVE_TIMEOUT_MS).toBe(60000);
  });

  it('background polling asks for 120 s and a hit on the budget reads as a timeout, not a connection failure', async () => {
    const budgets: number[] = [];
    vi.spyOn(AbortSignal, 'timeout').mockImplementation(ms => { budgets.push(ms); return AbortSignal.abort(new DOMException('timed out', 'TimeoutError')); });
    const http = new HttpRepository('/api', hanging());
    const error: Error = await http.request('/routing-evaluations/x', 'GET', undefined, 'json', undefined, { timeoutMs: BACKGROUND_TIMEOUT_MS }).then(() => new Error('resolved'), (reason: unknown) => reason as Error);
    expect(budgets).toEqual([120000]);
    expect(error.message).toBe('请求超时，平台服务可能正忙，请稍后重试');
    expect(BACKGROUND_TIMEOUT_MS).toBe(120000);
  });

  it('calls the soft slow hook once after 15 s while the request keeps waiting', async () => {
    vi.useFakeTimers();
    let release: (response: Response) => void = () => undefined;
    const http = new HttpRepository('/api', vi.fn<typeof fetch>(() => new Promise<Response>(resolve => { release = resolve; })));
    const slow = vi.fn();
    let result: unknown;
    void http.request('/x', 'GET', undefined, 'json', undefined, { timeoutMs: BACKGROUND_TIMEOUT_MS, onSlow: slow }).then(value => { result = value; });
    await vi.advanceTimersByTimeAsync(SLOW_NOTICE_MS - 1);
    expect(slow).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(2);
    expect(slow).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(40000);
    expect(result).toBeUndefined();
    release(Response.json({ ok: true }));
    await vi.advanceTimersByTimeAsync(0);
    expect(result).toEqual({ ok: true });
    await vi.advanceTimersByTimeAsync(60000);
    expect(slow).toHaveBeenCalledTimes(1);
  });

  it('does not call the slow hook for a fast reply', async () => {
    vi.useFakeTimers();
    const http = new HttpRepository('/api', vi.fn<typeof fetch>().mockResolvedValue(Response.json([])));
    const slow = vi.fn();
    await http.request('/x', 'GET', undefined, 'json', undefined, { onSlow: slow });
    await vi.advanceTimersByTimeAsync(60000);
    expect(slow).not.toHaveBeenCalled();
  });
});
