import { DataError } from './contracts';
import { platformId } from './access';
import { HttpRepository } from './http';

interface Port { request(path: string, method?: string, body?: unknown): Promise<unknown> }
const http = new HttpRepository(import.meta.env.VITE_API_BASE_URL ?? '/api');

export interface SiteAccount { id: string; label: string; site: string; updatedAt: string }
export interface SiteAccountInput { label: string; site: string; username: string; password: string }

const invalid = () => new DataError('validation', '站点账号响应不符合约定');

export function decodeSiteAccount(value: unknown): SiteAccount {
  if (!value || typeof value !== 'object') throw invalid();
  const row = value as Record<string, unknown>;
  if (typeof row.id !== 'string' || typeof row.label !== 'string' || typeof row.site !== 'string') throw invalid();
  return { id: platformId(row.id), label: row.label, site: row.site, updatedAt: typeof row.updated_at === 'string' ? row.updated_at : '' };
}

/** The list carries names and sites only; the account and password are never read back. */
export async function listSiteAccounts(port: Port = http): Promise<SiteAccount[]> {
  const body = await port.request('/me/site-accounts');
  if (!Array.isArray(body)) throw invalid();
  return body.map(decodeSiteAccount);
}
export const createSiteAccount = async (input: SiteAccountInput, port: Port = http) =>
  decodeSiteAccount(await port.request('/me/site-accounts', 'POST', input));

/** Empty username/password mean "keep the saved one": they are left out of the request. */
export function updateBody(input: Partial<SiteAccountInput>): Record<string, string> {
  const body: Record<string, string> = {};
  for (const [key, value] of Object.entries(input)) if (typeof value === 'string' && value.length > 0) body[key] = value;
  return body;
}
export const updateSiteAccount = async (id: string, input: Partial<SiteAccountInput>, port: Port = http) =>
  decodeSiteAccount(await port.request('/me/site-accounts/' + platformId(id), 'PUT', updateBody(input)));
export const deleteSiteAccount = async (id: string, port: Port = http): Promise<void> => {
  await port.request('/me/site-accounts/' + platformId(id), 'DELETE');
};

export const siteAccountErrors: Record<string, string> = {
  site_account_site_invalid: '站点须是具体的域名（如 mail.example.com），不能是 IP 或公共后缀',
  site_account_label_invalid: '名称需为 1–80 个字符',
  site_account_credentials_required: '账号和密码都需要填写',
  site_account_credentials_invalid: '账号和密码需为 1–500 个字符',
  site_account_limit: '站点账号数量已达上限',
  site_account_not_found: '该站点账号不存在',
  site_credential_key_unavailable: '站点账号加密密钥尚未配置，请联系管理员',
};
