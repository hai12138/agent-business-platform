import { describe, expect, it, vi } from 'vitest';
import { MemoryAccessToken } from './access';
import { AccountLabelClient, accountName, type AccountLabel } from './account-labels';
import { HttpResponseError } from './contracts';
import { HttpRepository } from './http';

const id = 'a9000000-0000-4000-8000-000000000001';
const other = 'a9000000-0000-4000-8000-000000000002';
const available = (platform_user_id = id, username = '用戶Admin'): AccountLabel =>
  ({ platform_user_id, username, status: 'available' });
const unavailable = { platform_user_id: other, username: null, status: 'unavailable' } as const;
function fixture(response: unknown = { items: [available()] }) {
  const now = { value: 0 };
  const token = new MemoryAccessToken(() => now.value);
  token.accept('synthetic-session', 60);
  const request = vi.fn<(...args: unknown[]) => Promise<unknown>>().mockResolvedValue(response);
  return { now, token, request, client: new AccountLabelClient({ request }, token) };
}
function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: unknown) => void;
  const promise = new Promise<T>((done, failed) => { resolve = done; reject = failed; });
  return { promise, resolve, reject };
}

describe('account label closed projection', () => {
  it('uses the existing authenticated GET boundary and preserves ordered IDs and names', async () => {
    const f = fixture();
    const rows = [unavailable, available()];
    const fetcher = vi.fn<typeof fetch>().mockResolvedValue(Response.json({ items: rows }));
    const client = new AccountLabelClient(new HttpRepository('/synthetic', fetcher, f.token), f.token);
    expect(await client.read([other, id])).toEqual(rows);
    expect(fetcher).toHaveBeenCalledExactlyOnceWith(
      '/synthetic/v1/platform-user-account-labels?user_id=' + other + '&user_id=' + id,
      expect.objectContaining({ method: 'GET', credentials: 'omit', redirect: 'error',
        headers: expect.objectContaining({ Authorization: 'Bearer synthetic-session' }) }),
    );
    expect(fetcher.mock.calls[0][1]?.body).toBeUndefined();
  });

  it.each([[], [id, id], [id.toUpperCase()], ['preview'], [id + ' '], [id + '\n'],
    new Array<string>(1),
    Array.from({ length: 11 }, (_, i) => id.slice(0, -2) + String(i).padStart(2, '0')),
  ].map(ids => ({ ids })))('rejects invalid input before transport: $ids', async ({ ids }) => {
    const f = fixture();
    await expect(f.client.read(ids)).rejects.toMatchObject({ code: 'validation' });
    expect(f.request).not.toHaveBeenCalled();
  });

  it('accepts ten IDs in their original order without merging equal usernames', async () => {
    const ids = Array.from({ length: 10 }, (_, i) => id.slice(0, -1) + i).reverse();
    const rows = ids.map(value => available(value));
    const f = fixture({ items: rows });
    expect(await f.client.read(ids)).toEqual(rows);
    expect(f.request).toHaveBeenCalledTimes(1);
  });

  it.each([
    null, [], {}, { items: [] }, { items: [available()], count: 1 },
    { items: [available(), available()] }, { items: [available(other)] },
    { items: [{ ...available(), extra: 'private' }] },
    { items: [{ ...available(), status: 'unknown' }] },
    { items: [{ ...available(), username: null }] },
    { items: [{ ...available(), username: 1 }] },
    { items: [{ ...available(), status: 'unavailable' }] },
    { items: [{ platform_user_id: id, status: 'unavailable' }] },
  ].map(response => ({ response })))('rejects malformed or nonclosed responses', async ({ response }) => {
    const f = fixture(response);
    await expect(f.client.read([id])).rejects.toMatchObject({ code: 'validation' });
    expect(f.request).toHaveBeenCalledTimes(1);
  });

  it('decodes a deleted person with the retained name and renders it with the deleted marker', async () => {
    const named = { platform_user_id: id, username: '已删除的姓名', status: 'deleted' };
    const f = fixture({ items: [named, { platform_user_id: other, username: null, status: 'deleted' }] });
    const labels = await f.client.read([id, other]);
    expect(labels).toEqual([named, { platform_user_id: other, username: null, status: 'deleted' }]);
    const map = new Map(labels.map(label => [label.platform_user_id, label]));
    expect(accountName(id, map)).toBe('已删除的姓名（已删除）');
    expect(accountName(other, map)).toBe('账号不可用 · ' + other.slice(0, 8) + '（已删除）');
    await expect(fixture({ items: [{ ...named, username: ' bad ' }] }).client.read([id])).rejects.toMatchObject({ code: 'validation' });
  });

  it('rejects reordered results and copies caller IDs before waiting', async () => {
    const f = fixture({ items: [available(other), available()] });
    await expect(f.client.read([id, other])).rejects.toMatchObject({ code: 'validation' });
    const pending = deferred<unknown>();
    f.request.mockReturnValue(pending.promise);
    const ids = [id], result = f.client.read(ids);
    ids[0] = other;
    pending.resolve({ items: [available()] });
    expect(await result).toEqual([available()]);
  });

  it.each(['A', '用戶Admin', 'e\u0301', '\u{10400}', '\u{1f600}'.repeat(256)])(
    'preserves valid Unicode scalar text', async username => {
      const f = fixture({ items: [available(id, username)] });
      expect((await f.client.read([id]))[0].username).toBe(username);
    },
  );

  it.each(['', ' leading', 'trailing ', '\u00a0name', 'name\n', 'x\u0000y',
    'x\u200dy', '\ud800', '\udc00', 'a'.repeat(257), '\u{1f600}'.repeat(257),
  ])('rejects invalid username without trimming or substituting', async username => {
    const f = fixture({ items: [available(id, username)] });
    await expect(f.client.read([id])).rejects.toMatchObject({ code: 'validation' });
  });
});

describe('account label session isolation', () => {
  it.each(['missing', 'expired'])('does not send for a %s bearer', async reason => {
    const f = fixture();
    if (reason === 'missing') f.token.clear();
    else f.now.value = 60000;
    await expect(f.client.read([id])).rejects.toMatchObject({ code: 'permission' });
    expect(f.request).not.toHaveBeenCalled();
  });

  it.each(['replacement', 'logout', 'recheck', 'expiry']) (
    'rejects both old success and old failure after %s', async change => {
      for (const success of [true, false]) {
        const f = fixture(), pending = deferred<unknown>();
        f.request.mockReturnValue(pending.promise);
        const result = f.client.read([id]);
        if (change === 'replacement') f.token.accept('replacement', 60);
        if (change === 'logout') f.token.clear();
        if (change === 'recheck') f.token.recheck();
        if (change === 'expiry') f.now.value = 60000;
        if (success) pending.resolve({ items: [available()] });
        else pending.reject(new HttpResponseError(403, 'permission', 'old refusal'));
        await expect(result).rejects.toMatchObject({ code: 'permission', message: '账号读取会话已变化或过期' });
        expect(f.request).toHaveBeenCalledTimes(1);
      }
    },
  );

  it('does not let an old HTTP 401 clear a replacement identity', async () => {
    const f = fixture(), pending = deferred<Response>();
    const fetcher = vi.fn<typeof fetch>().mockReturnValue(pending.promise);
    const client = new AccountLabelClient(new HttpRepository('/synthetic', fetcher, f.token), f.token);
    const result = client.read([id]);
    f.token.accept('replacement', 60);
    pending.resolve(new Response(null, { status: 401 }));
    await expect(result).rejects.toMatchObject({ code: 'permission', message: '账号读取会话已变化或过期' });
    expect(f.token.read()).toBe('replacement');
    expect(fetcher).toHaveBeenCalledTimes(1);
  });

  it('keeps a current permission denial without retrying or reading profiles', async () => {
    const f = fixture();
    const denied = new HttpResponseError(403, 'permission', 'current refusal');
    f.request.mockRejectedValue(denied);
    await expect(f.client.read([id])).rejects.toBe(denied);
    expect(f.request).toHaveBeenCalledExactlyOnceWith(
      '/platform-user-account-labels?user_id=' + id, 'GET', undefined, 'json', undefined,
    );
  });

  it('rejects an aborted caller through HttpRepository without cancelling the shared GET or retrying', async () => {
    const f = fixture(), controller = new AbortController();
    const fetcher = vi.fn<typeof fetch>().mockImplementation((_input, init) =>
      new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener('abort', () => reject(new Error('synthetic abort')));
      }),
    );
    const client = new AccountLabelClient(new HttpRepository('/synthetic', fetcher, f.token), f.token);
    const result = client.read([id], controller.signal);
    controller.abort();
    await expect(result).rejects.toMatchObject({ code: 'network' });
    expect(fetcher.mock.calls[0][1]?.signal?.aborted).toBe(false);
    expect(fetcher).toHaveBeenCalledTimes(1);
  });
});

it('formats only matching available labels and otherwise retains an honest short-ID fallback', () => {
  const labels = new Map<string, AccountLabel>([[id, available()], [other, unavailable]]);
  expect(accountName(id, labels)).toBe('用戶Admin');
  expect(accountName(other, labels)).toBe('账号不可用 · ' + other.slice(0, 8));
  expect(accountName(id, new Map())).toBe('账号不可用 · ' + id.slice(0, 8));
  expect(accountName(id, new Map([[id, available(other)]]))).toBe('账号不可用 · ' + id.slice(0, 8));
  expect([...labels.values()]).toEqual([available(), unavailable]);
});
