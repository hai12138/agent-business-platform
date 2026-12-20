/** Chinese reasons for the 422 validation answers of the data source pages; values are never shown. */
const known: [string, string][] = [
  ['TLS required unless', '普通 http 只允许用于本机或内网地址（10/8、172.16/12、192.168/16）；公网地址请使用 https。'],
  ['unencrypted or unverified TLS only on private networks', '“不加密”或“不校验证书”只能用于本机或内网地址；解析到的地址含公网地址。'],
  ['private or platform database access prohibited', '不允许连接平台自身或系统数据库。'],
  ['unsafe destination', '目的地址不安全（未指定、组播或链路本地地址）。'],
  ['authentication requires a controlled credential reference', '需要认证的连接必须选择凭据；无认证时不能带凭据。'],
  ['a key name belongs to API key authentication', 'API 密钥名称只用于 API 密钥认证。'],
  ['origin must not contain credentials, path or parameters', '基础地址不能含账号密码、路径或参数。'],
  ['fixed relative path required', '接口路径必须是以 / 开头的固定相对路径，不含 ? # 和反斜杠。'],
  ['Query cannot declare writes', '查询不能声明写入映射或幂等列。'],
  ['Action requires explicit writes', '幂等写入必须声明写入映射和唯一幂等列，且不能有查询条件。'],
  ['explicit unique columns required', '列白名单必须是明确且不重复的列名。'],
  ['duplicate write mapping', '写入映射不能重复。'],
  ['duplicate filter mapping', '查询条件映射不能重复。'],
  ['idempotency column cannot come from payload', '幂等列由平台填充，不能来自输入字段。'],
];

export function validationReasons(body: unknown): string | undefined {
  const detail = body && typeof body === 'object' ? (body as { detail?: unknown }).detail : undefined;
  if (!Array.isArray(detail) || !detail.length) return undefined;
  const reasons = detail.slice(0, 5).map(item => {
    const row = (item && typeof item === 'object' ? item : {}) as { loc?: unknown; msg?: unknown };
    const message = typeof row.msg === 'string' ? row.msg : '';
    const hit = known.find(([needle]) => message.includes(needle));
    if (hit) return hit[1];
    const path = Array.isArray(row.loc) ? row.loc.filter(part => part !== 'body').join('.') : '';
    return '字段 ' + (path || '未知') + ' 的取值不符合要求' + (message ? '（' + message.replace(/^Value error, /, '').slice(0, 80) + '）' : '') + '。';
  });
  return [...new Set(reasons)].join(' ');
}

export const hasValidationText = (path: string) => /^\/(?:data-sources|integration-credentials|datasets)(?:\/|$|\?)/.test(path);

export async function readValidationText(response: Response): Promise<string | undefined> {
  try {
    const type = response.headers.get('Content-Type')?.split(';')[0].trim().toLowerCase();
    if (type !== 'application/json') return undefined;
    const text = (await response.clone().text()).slice(0, 8192);
    return validationReasons(JSON.parse(text));
  } catch { return undefined; }
}

/** 资料库 answers carry a fixed Chinese `message` (CR-DATA-SPACES-20261221); never values from elsewhere. */
export const hasMessageText = (path: string, status: number) => [404, 409, 413, 422].includes(status) && (/^\/(?:data-spaces|data-tables|data-proposals)(?:\/|$|\?)/.test(path) || /^\/datasets\/[^/]+\/archive$/.test(path));

export async function readMessageText(response: Response): Promise<string | undefined> {
  try {
    const type = response.headers.get('Content-Type')?.split(';')[0].trim().toLowerCase();
    if (type !== 'application/json') return undefined;
    const body = JSON.parse((await response.clone().text()).slice(0, 8192)) as { message?: unknown };
    return typeof body.message === 'string' && body.message ? body.message.slice(0, 300) : validationReasons(body);
  } catch { return undefined; }
}
