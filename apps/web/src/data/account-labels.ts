import { accessToken, type MemoryAccessToken } from './access';
import { DataError } from './contracts';
import { HttpRepository } from './http';

export type AccountLabel = { platform_user_id: string } & (
  { status: 'available'; username: string } | { status: 'unavailable'; username: null } | { status: 'deleted'; username: string | null }
);
const canonicalId = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const invalid = () => new DataError('validation', '账号标签请求或响应无效');

function closed(value: unknown, keys: readonly string[]): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)
    || Object.keys(value).length !== keys.length || keys.some(key => !Object.hasOwn(value, key))) {
    throw invalid();
  }
  return value as Record<string, unknown>;
}

function validUsername(value: unknown): value is string {
  return typeof value === 'string' && value.length > 0 && value.length <= 512
    && [...value].length <= 256 && value.trim() === value && !/[\p{Cc}\p{Cf}\p{Cs}]/u.test(value);
}

function decode(value: unknown, ids: readonly string[]): AccountLabel[] {
  const { items } = closed(value, ['items']);
  if (!Array.isArray(items) || items.length !== ids.length) throw invalid();
  return items.map((item, index) => {
    const row = closed(item, ['platform_user_id', 'username', 'status']);
    if (row.platform_user_id !== ids[index]) throw invalid();
    if (row.status === 'unavailable' && row.username === null) {
      return { platform_user_id: ids[index], username: null, status: 'unavailable' };
    }
    if (row.status === 'available' && validUsername(row.username)) {
      return { platform_user_id: ids[index], username: row.username, status: 'available' };
    }
    if (row.status === 'deleted' && (row.username === null || validUsername(row.username))) {
      return { platform_user_id: ids[index], username: row.username, status: 'deleted' };
    }
    throw invalid();
  });
}

/** Read only already-needed Human IDs; current authorization remains the server's decision. */
export class AccountLabelClient {
  private readonly http: Pick<HttpRepository, 'request'>;

  constructor(http?: Pick<HttpRepository, 'request'>, private readonly token: MemoryAccessToken = accessToken) {
    this.http = http ?? new HttpRepository(import.meta.env.VITE_API_BASE_URL ?? '/api', undefined, token);
  }

  async read(ids: readonly string[], signal?: AbortSignal): Promise<AccountLabel[]> {
    if (!Array.isArray(ids) || ids.length < 1 || ids.length > 10) throw invalid();
    const requested = [...ids];
    if (requested.some(id => typeof id !== 'string' || id.length !== 36 || !canonicalId.test(id))
      || new Set(requested).size !== requested.length) throw invalid();
    const generation = this.token.snapshot(), bearer = this.token.read();
    const current = () => {
      if (!bearer || this.token.snapshot() !== generation || this.token.read() !== bearer) {
        throw new DataError('permission', '账号读取会话已变化或过期');
      }
    };
    current();
    let response: unknown;
    try {
      response = await this.http.request(
        '/platform-user-account-labels?' + requested.map(id => 'user_id=' + id).join('&'),
        'GET', undefined, 'json', signal,
      );
    } catch (error) {
      current();
      throw error;
    }
    current();
    return decode(response, requested);
  }
}

export const accountLabels = new AccountLabelClient();

/** Display only: callers retain the full stable ID for routes, options and commands. */
export function accountName(id: string, labels: ReadonlyMap<string, AccountLabel>): string {
  const label = labels.get(id);
  if (label?.platform_user_id === id && label.status === 'deleted') return (label.username ?? '账号不可用 · ' + id.slice(0, 8)) + '（已删除）';
  return label?.platform_user_id === id && label.status === 'available'
    ? label.username : '账号不可用 · ' + id.slice(0, 8);
}
