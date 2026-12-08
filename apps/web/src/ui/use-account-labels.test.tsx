import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { accessToken } from '../data/access';
import { DataError } from '../data/contracts';
import type { AccountLabel } from '../data/account-labels';
import { useAccountLabels } from './use-account-labels';

type Effect = () => void | (() => void);
const h = vi.hoisted(() => ({
  slots: [] as unknown[], cursor: 0, effects: new Map<number, () => void>(),
  cleanups: [] as (() => void)[], dirty: false, mounted: true, updates: 0,
  subscriptions: 0, notifications: 0, permittedRechecks: 0, rerender: () => {},
  ids: [] as readonly string[], enabled: true, output: new Map() as ReadonlyMap<string, AccountLabel>,
  read: vi.fn<(ids: readonly string[], signal?: AbortSignal) => Promise<AccountLabel[]>>(),
}));
vi.mock('react', async original => ({ ...await original<typeof import('react')>(),
  useState: (initial: unknown) => {
    const i = h.cursor++;
    if (!(i in h.slots)) h.slots[i] = typeof initial === 'function' ? initial() : initial;
    return [h.slots[i], (value: unknown) => {
      h.updates++; h.dirty = true;
      h.slots[i] = typeof value === 'function' ? value(h.slots[i]) : value;
    }];
  },
  useRef: (initial: unknown) => {
    const i = h.cursor++;
    if (!(i in h.slots)) h.slots[i] = { current: initial };
    return h.slots[i];
  },
  useEffect: (effect: Effect, deps: unknown[]) => {
    const i = h.cursor++, prior = h.slots[i] as unknown[] | undefined;
    if (!prior || prior.length !== deps.length || deps.some((value, j) => !Object.is(value, prior[j]))) {
      h.slots[i] = [...deps];
      h.effects.set(i, () => { h.cleanups[i]?.(); h.cleanups[i] = effect() ?? (() => {}); });
    }
  },
  useSyncExternalStore: (subscribe: (listener: () => void) => () => void, snapshot: () => string | number) => {
    const i = h.cursor++;
    if (!(i in h.slots)) {
      h.slots[i] = true; h.subscriptions++;
      const unsubscribe = subscribe(() => { h.notifications++; h.rerender(); });
      h.cleanups[i] = () => { unsubscribe(); h.subscriptions--; };
    }
    return snapshot();
  },
}));
vi.mock('../data/account-labels', () => ({ accountLabels: { read: h.read } }));
const id = (n: number) => 'a9010000-0000-4000-8000-' + String(n).padStart(12, '0');
const rows = (ids: readonly string[], username = '合成账号'): AccountLabel[] =>
  ids.map(platform_user_id => ({ platform_user_id, username, status: 'available' }));
function deferred() {
  let resolve!: (value: AccountLabel[]) => void, reject!: (reason: unknown) => void;
  const promise = new Promise<AccountLabel[]>((done, failed) => { resolve = done; reject = failed; });
  return { promise, resolve, reject };
}
function render(ids = h.ids, enabled = h.enabled) {
  h.ids = ids; h.enabled = enabled; h.cursor = 0; h.dirty = false;
  h.output = useAccountLabels(ids, enabled);
  return h.output;
}
async function flush() {
  for (let i = 0; i < 8; i++) { await Promise.resolve(); if (h.dirty && h.mounted) render(); }
}
async function effects() {
  const pending = [...h.effects.values()]; h.effects.clear();
  for (const effect of pending) effect();
  await flush();
}
function unmount() {
  h.mounted = false;
  for (const cleanup of h.cleanups) cleanup?.();
  h.cleanups = []; h.effects.clear();
}
function change(kind: string) {
  if (kind === 'logout') accessToken.clear();
  else if (kind === 'replacement') accessToken.accept('synthetic-replacement', 600);
  else { h.permittedRechecks++; accessToken.recheck(); }
}
beforeEach(() => {
  h.slots = []; h.cleanups = []; h.effects.clear(); h.cursor = 0; h.updates = 0;
  h.subscriptions = 0; h.notifications = 0; h.permittedRechecks = 0;
  h.mounted = true; h.dirty = false; h.ids = []; h.enabled = true; h.rerender = () => { render(); };
  h.read.mockReset().mockImplementation(async ids => rows(ids));
  accessToken.clear(); accessToken.accept('synthetic-current', 600);
  vi.spyOn(accessToken, 'recheck');
  vi.stubGlobal('fetch', vi.fn(() => { throw new Error('network forbidden'); }));
});
afterEach(() => {
  unmount();
  expect(h.subscriptions).toBe(0);
  expect(accessToken.recheck).toHaveBeenCalledTimes(h.permittedRechecks);
  expect(fetch).not.toHaveBeenCalled();
  vi.restoreAllMocks(); vi.unstubAllGlobals(); vi.useRealTimers(); accessToken.clear();
});

it.each(['disabled', 'empty', 'signed-out'])('does not read when %s', async condition => {
  if (condition === 'signed-out') accessToken.clear();
  render(condition === 'empty' ? [] : [id(1)], condition !== 'disabled'); await effects();
  expect(h.output.size).toBe(0); expect(h.read).not.toHaveBeenCalled();
});
it('uses one stable sorted set across duplicate IDs, arrays and Map-derived inputs', async () => {
  render([id(2), id(1), id(2)]); await effects();
  expect(h.read.mock.calls[0][0]).toEqual([id(1), id(2)]);
  expect([...h.output.keys()]).toEqual([id(1), id(2)]);
  render([...new Map([[id(2), true], [id(1), true]]).keys()]); await effects();
  render([id(1), id(2)]); await effects(); expect(h.read).toHaveBeenCalledTimes(1);
});
it('awaits each ten-ID batch and publishes only the completed whole set', async () => {
  const ids = Array.from({ length: 23 }, (_, i) => id(i + 1)), pending = [deferred(), deferred(), deferred()];
  pending.forEach(value => h.read.mockReturnValueOnce(value.promise));
  render(ids); await effects(); expect(h.read).toHaveBeenCalledTimes(1);
  for (let i = 0; i < 3; i++) {
    expect(h.output.size).toBe(0);
    expect(h.read.mock.calls[i][0]).toEqual(ids.slice(i * 10, i * 10 + 10));
    pending[i].resolve(rows(h.read.mock.calls[i][0])); await flush();
    expect(h.read).toHaveBeenCalledTimes(Math.min(i + 2, 3));
  }
  expect([...h.output.entries()]).toEqual(rows(ids).map(row => [row.platform_user_id, row]));
  expect(new Set(h.read.mock.calls.map(call => call[1])).size).toBe(1);
  expect(h.read.mock.calls[0][1]).toBeInstanceOf(AbortSignal);
});
it.each([0, 1])('stops after failure in batch %i without retries or individual probes', async failed => {
  vi.useFakeTimers();
  const ids = Array.from({ length: 21 }, (_, i) => id(i)), pending = deferred();
  if (failed) h.read.mockResolvedValueOnce(rows(ids.slice(0, 10)));
  h.read.mockReturnValueOnce(pending.promise);
  render(ids); await effects(); pending.reject(new Error('private refusal')); await flush();
  expect(h.output.size).toBe(0);
  for (let i = 0; i < 3; i++) { render([...ids]); await effects(); }
  await vi.advanceTimersByTimeAsync(60000);
  expect(h.read).toHaveBeenCalledTimes(failed + 1); expect(vi.getTimerCount()).toBe(0);
});
it.each(['logout', 'replacement', 'recheck', 'disable'])('hides old labels immediately on %s', async kind => {
  render([id(1)]); await effects(); expect(h.output.size).toBe(1);
  const notifications = h.notifications;
  if (kind === 'disable') render([id(1)], false);
  else { change(kind); expect(h.notifications).toBe(notifications + 1); }
  expect(h.output.size).toBe(0); // No passive effect has run since the invalidation.
  expect(h.read).toHaveBeenCalledTimes(1);
});
it.each([true, false])('does not revive an old A after A to B to A (success=%s)', async success => {
  const old = deferred(), middle = deferred(), current = deferred();
  h.read.mockReturnValueOnce(old.promise).mockReturnValueOnce(middle.promise).mockReturnValueOnce(current.promise);
  render([id(1)]); await effects(); render([id(2)]); await effects(); render([id(1)]); await effects();
  current.resolve(rows([id(1)], '当前A')); await flush();
  if (success) old.resolve(rows([id(1)], '旧A')); else old.reject(new Error('old failure'));
  middle.resolve(rows([id(2)], '旧B')); await flush();
  expect([...h.output.values()]).toEqual(rows([id(1)], '当前A'));
  expect(h.read).toHaveBeenCalledTimes(3); expect(h.read.mock.calls[0][1]?.aborted).toBe(true);
});
it.each(['replacement', 'recheck'])('isolates late success and failure after %s', async kind => {
  for (const success of [true, false]) {
    const old = deferred(), current = deferred();
    h.read.mockReturnValueOnce(old.promise).mockReturnValueOnce(current.promise);
    render([id(success ? 1 : 2)]); await effects(); change(kind); await effects();
    current.resolve(rows(h.ids, '当前账号')); await flush();
    if (success) old.resolve(rows(h.ids, '旧账号')); else old.reject(new Error('old failure'));
    await flush(); expect([...h.output.values()]).toEqual(rows(h.ids, '当前账号'));
  }
  expect(h.read).toHaveBeenCalledTimes(4);
});
it.each(['IDs', 'enabled'])('rejects old A after %s changes away and back before cleanup', async kind => {
  const pending = deferred(); h.read.mockReturnValueOnce(pending.promise);
  render([id(1)]); await effects(); const updates = h.updates;
  if (kind === 'IDs') render([id(2)]); else render([id(1)], false);
  render([id(1)], true);
  pending.resolve(rows([id(1)], '旧A')); await flush();
  expect(h.output.size).toBe(0); expect(h.updates).toBe(updates);
  await effects(); expect(h.read).toHaveBeenCalledTimes(2);
  expect([...h.output.values()]).toEqual(rows([id(1)]));
});
it('hides naturally expired labels on render without waiting for a generation change', async () => {
  const now = { value: 0 };
  vi.spyOn(accessToken as unknown as { now: () => number }, 'now').mockImplementation(() => now.value);
  accessToken.accept('synthetic-expiry', 1); render([id(1)]); await effects();
  expect(h.output.size).toBe(1); const generation = accessToken.snapshot();
  now.value = 1000; render();
  expect(accessToken.snapshot()).toBe(generation); expect(h.output.size).toBe(0);
  await effects(); expect(h.read).toHaveBeenCalledTimes(1);
});
it('cannot continue an old batch between a permission notification and cleanup', async () => {
  const pending = deferred(), ids = Array.from({ length: 11 }, (_, i) => id(i));
  h.read.mockReturnValueOnce(pending.promise); render(ids); await effects();
  change('recheck'); pending.resolve(rows(ids.slice(0, 10))); await flush();
  expect(h.output.size).toBe(0); expect(h.read).toHaveBeenCalledTimes(1);
});
it('does not reuse completed labels from an earlier mount', async () => {
  render([id(1)]); await effects(); expect(h.output.size).toBe(1); unmount();
  h.slots = []; h.mounted = true;
  const pending = deferred(); h.read.mockReturnValueOnce(pending.promise);
  render([id(1)]); expect(h.output.size).toBe(0); await effects();
  expect(h.read).toHaveBeenCalledTimes(2);
  pending.resolve(rows([id(1)], '重新读取')); await flush();
  expect([...h.output.values()]).toEqual(rows([id(1)], '重新读取'));
});
it('survives StrictMode effect setup-cleanup-setup without publishing the abandoned read', async () => {
  const old = deferred(), current = deferred();
  h.read.mockReturnValueOnce(old.promise).mockReturnValueOnce(current.promise); render([id(1)]);
  const setup = [...h.effects.values()][0]; h.effects.clear(); setup(); setup(); await flush();
  const updates = h.updates;
  expect(h.read).toHaveBeenCalledTimes(2);
  expect(h.read.mock.calls[0][1]?.aborted).toBe(true);
  expect(h.read.mock.calls[1][1]?.aborted).toBe(false);
  old.resolve(rows([id(1)], '已丢弃')); await flush();
  expect(h.output.size).toBe(0); expect(h.updates).toBe(updates);
  current.resolve(rows([id(1)], '当前读取')); await flush();
  expect([...h.output.values()]).toEqual(rows([id(1)], '当前读取'));
});
it('aborts and unsubscribes on unmount, ignoring completion without starting another batch', async () => {
  const pending = deferred(), ids = Array.from({ length: 11 }, (_, i) => id(i));
  h.read.mockReturnValueOnce(pending.promise); render(ids); await effects();
  const updates = h.updates, notifications = h.notifications; unmount();
  expect(h.subscriptions).toBe(0); expect(h.read.mock.calls[0][1]?.aborted).toBe(true);
  change('replacement'); pending.resolve(rows(ids.slice(0, 10))); await flush();
  expect(h.updates).toBe(updates); expect(h.notifications).toBe(notifications);
  expect(h.read).toHaveBeenCalledTimes(1);
});

function renewalClock() {
  const now = { value: 0 };
  vi.spyOn(accessToken as unknown as { now: () => number }, 'now').mockImplementation(() => now.value);
  accessToken.accept('synthetic-expiring', 1);
  return { elapse: () => { now.value = 1000; },
    expire: () => { now.value = 1000; accessToken.checkAvailability(); },
    recover: () => accessToken.rotate('synthetic-renewed', 600, accessToken.credentialSnapshot()) };
}
it('clears labels before effects and rejects the old scope on the first recovery frame with one subscription', async () => {
  const clock = renewalClock(); render([id(1)]); await effects();
  const generation = accessToken.snapshot(), notifications = h.notifications;
  clock.expire(); expect(h.output.size).toBe(0); expect(h.notifications).toBe(notifications + 1);
  expect(clock.recover()).toBe(true); expect(h.output.size).toBe(0);
  expect(accessToken.snapshot()).toBe(generation); expect(h.subscriptions).toBe(1);
  expect(h.read).toHaveBeenCalledTimes(1); await effects();
  expect(h.read).toHaveBeenCalledTimes(2); expect(h.output.size).toBe(1);
});
it.each([true, false])('aborts old batches before cleanup and ignores recovered late labels (success=%s)', async success => {
  const clock = renewalClock(), old = deferred(), ids = Array.from({ length: 11 }, (_, i) => id(i));
  h.read.mockReturnValueOnce(old.promise); render(ids); await effects(); const updates = h.updates;
  clock.expire(); expect(h.read.mock.calls[0][1]?.aborted).toBe(true);
  expect(clock.recover()).toBe(true);
  if (success) old.resolve(rows(ids.slice(0, 10), '旧账号')); else old.reject(Error('old failure'));
  await flush(); expect(h.updates).toBe(updates); expect(h.read).toHaveBeenCalledTimes(1);
  await effects(); expect(h.read).toHaveBeenCalledTimes(3); expect([...h.output.values()]).toEqual(rows(ids));
});
it.each(['entry', 'completion'] as const)('rechecks label ownership after synchronous expiry recovery at %s', async phase => {
  const clock = renewalClock(), old = deferred();
  if (phase === 'completion') h.read.mockReturnValueOnce(old.promise);
  const stop = accessToken.subscribe(() => { if (!accessToken.isAvailable()) clock.recover(); });
  try {
    render([id(1)]); if (phase === 'completion') await effects();
    clock.elapse(); const updates = h.updates;
    if (phase === 'entry') await effects(); else { old.resolve(rows([id(1)], '旧账号')); await flush(); }
    expect(h.updates).toBe(updates); expect(h.output.size).toBe(0);
    expect(h.read).toHaveBeenCalledTimes(phase === 'entry' ? 0 : 1);
    await effects(); expect(h.output.size).toBe(1);
  } finally { stop(); }
});
it('keeps completed labels through a healthy rotation without notification or another read', async () => {
  render([id(1)]); await effects(); const labels = h.output, notifications = h.notifications;
  expect(accessToken.rotate('synthetic-healthy', 600, accessToken.credentialSnapshot())).toBe(true);
  render(); await effects(); expect(h.output).toBe(labels); expect(h.notifications).toBe(notifications);
  expect(h.subscriptions).toBe(1); expect(h.read).toHaveBeenCalledTimes(1);
});
it('rejects completed labels when loss and recovery were batched before the next render', async () => {
  const clock = renewalClock(); render([id(1)]); await effects(); h.rerender = () => {};
  clock.expire(); clock.recover(); expect(render().size).toBe(0);
  h.rerender = () => { render(); }; await effects(); expect(h.output.size).toBe(1);
});

it('reads a batch with one denied person one by one: allowed names show, the denied one keeps the fallback', async () => {
  const [a, b, c] = [id(1), id(2), id(3)];
  h.read.mockReset().mockImplementation(async ids => {
    if (ids.length > 1 || ids[0] === b) throw new DataError('permission', '服务请求失败（403）');
    return rows(ids, ids[0] === a ? '甲' : '丙');
  });
  render([a, b, c]); await effects();
  expect(h.output.get(a)?.username).toBe('甲'); expect(h.output.get(c)?.username).toBe('丙');
  expect(h.output.has(b)).toBe(false); // the denied id keeps the existing fallback text
  expect(h.read).toHaveBeenCalledTimes(1 + 3);
  render([a, b, c]); await effects(); render([c, b, a]); await effects();
  expect(h.read).toHaveBeenCalledTimes(1 + 3); // an unchanged set is not requested again
});
it('keeps today\'s behaviour for a non-permission batch failure (no individual probes)', async () => {
  h.read.mockReset().mockRejectedValue(new DataError('network', '服务暂不可用'));
  render([id(1), id(2)]); await effects();
  expect(h.output.size).toBe(0); expect(h.read).toHaveBeenCalledTimes(1);
});
it('does not probe a single denied id again and ends when everything is denied', async () => {
  h.read.mockReset().mockRejectedValue(new DataError('permission', '服务请求失败（403）'));
  render([id(1)]); await effects();
  expect(h.output.size).toBe(0); expect(h.read).toHaveBeenCalledTimes(1);
  render([id(1), id(2)]); await effects();
  expect(h.read).toHaveBeenCalledTimes(1 + 1 + 2);
});
