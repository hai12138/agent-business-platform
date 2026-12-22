import { DataError } from './contracts';
import { platformId } from './access';
import { HttpRepository } from './http';

interface Port { request(path: string, method?: string, body?: unknown): Promise<unknown> }
const http = new HttpRepository(import.meta.env.VITE_API_BASE_URL ?? '/api');
const invalid = () => new DataError('validation', '微信绑定响应不符合约定');
const object = (value: unknown): Record<string, unknown> => { if (!value || typeof value !== 'object' || Array.isArray(value)) throw invalid(); return value as Record<string, unknown>; };
const text = (value: unknown) => { if (typeof value !== 'string' || !value) throw invalid(); return value; };
const maybe = (value: unknown) => value === null || value === undefined ? null : text(value);

export const ENROLLMENT_INVALID = 'clawbot_enrollment_invalid';
export interface WechatBinding {
  state: 'none' | 'active'; bot: string | null; currentAgentId: string | null; lastInboundAt: string | null; pushReady: boolean; pausedUntil: string | null;
  /** The WeChat was bound to another platform account; shown on the page of the account that lost it. */
  notice?: { kind: 'rebound'; at: string };
}
export type LoginStateName = 'wait' | 'scanned' | 'need_verify_code' | 'expired' | 'binded_redirect' | 'confirmed' | 'failed';
export interface LoginView { state: LoginStateName; code?: string; qrContent?: string; refreshed?: boolean; binding?: WechatBinding }
export interface LoginStart { attemptId: string; qrContent: string; expiresAt: string }
export interface SelectableAgent { id: string; name: string }
export interface Enrollment { valid: boolean; agentId?: string; agentName?: string }
export interface EnrollmentLink { id: string; createdBy: string; createdAt: string; expiresAt: string; revokedAt: string | null; uses: number }
export interface CreatedLink { id: string; code: string; path: string; expiresAt: string }

export function decodeBinding(value: unknown): WechatBinding {
  const row = object(value);
  if (row.state === 'none') {
    const empty: WechatBinding = { state: 'none', bot: null, currentAgentId: null, lastInboundAt: null, pushReady: false, pausedUntil: null };
    const notice = row.notice === undefined || row.notice === null ? undefined : object(row.notice);
    if (notice && notice.kind === 'rebound' && typeof notice.at === 'string' && !Number.isNaN(Date.parse(notice.at))) empty.notice = { kind: 'rebound', at: notice.at };
    return empty;
  }
  if (row.state !== 'active') throw invalid();
  return {
    state: 'active', bot: text(row.bot), currentAgentId: row.current_agent_id === null ? null : platformId(row.current_agent_id),
    lastInboundAt: maybe(row.last_inbound_at), pushReady: row.push_ready === true, pausedUntil: maybe(row.paused_until),
  };
}

const STATES: readonly string[] = ['wait', 'scanned', 'need_verify_code', 'expired', 'binded_redirect', 'confirmed', 'failed'];
export function decodeLogin(value: unknown): LoginView {
  const row = object(value);
  if (typeof row.state !== 'string' || !STATES.includes(row.state)) throw invalid();
  const view: LoginView = { state: row.state as LoginStateName };
  if (typeof row.code === 'string') view.code = row.code;
  if (typeof row.qr_content === 'string' && row.qr_content) view.qrContent = row.qr_content;
  if (row.refreshed === true) view.refreshed = true;
  if (row.state === 'confirmed') view.binding = decodeBinding(row.binding);
  return view;
}

export const decodeLink = (value: unknown): EnrollmentLink => {
  const row = object(value);
  return { id: platformId(row.id), createdBy: platformId(row.created_by), createdAt: text(row.created_at), expiresAt: text(row.expires_at), revokedAt: maybe(row.revoked_at), uses: typeof row.uses === 'number' && Number.isSafeInteger(row.uses) && row.uses >= 0 ? row.uses : (() => { throw invalid(); })() };
};

export class WechatClawbotClient {
  constructor(private readonly port: Port = http) {}
  async binding(): Promise<WechatBinding> { return decodeBinding(await this.port.request('/wechat-clawbot/binding')); }
  async agents(): Promise<SelectableAgent[]> {
    const body = await this.port.request('/wechat-clawbot/binding/agents');
    if (!Array.isArray(body)) throw invalid();
    return body.map(item => { const row = object(item); return { id: platformId(row.id), name: text(row.name) }; });
  }
  async start(enrollmentCode?: string): Promise<LoginStart> {
    const row = object(await this.port.request('/wechat-clawbot/login', 'POST', enrollmentCode ? { enrollment_code: enrollmentCode } : {}));
    return { attemptId: platformId(row.attempt_id), qrContent: text(row.qr_content), expiresAt: text(row.expires_at) };
  }
  async poll(attemptId: string): Promise<LoginView> { return decodeLogin(await this.port.request('/wechat-clawbot/login/' + platformId(attemptId))); }
  async verifyCode(attemptId: string, code: string): Promise<void> {
    if (!/^[0-9]{4,8}$/.test(code)) throw new DataError('validation', '验证码应为 4 到 8 位数字');
    await this.port.request('/wechat-clawbot/login/' + platformId(attemptId) + '/verify-code', 'POST', { code });
  }
  async setAgent(agentId: string | null): Promise<WechatBinding> { return decodeBinding(await this.port.request('/wechat-clawbot/binding/current-agent', 'PUT', { agent_id: agentId === null ? null : platformId(agentId) })); }
  async unbind(): Promise<void> { await this.port.request('/wechat-clawbot/binding', 'DELETE'); }
  async enrollment(code: string): Promise<Enrollment> {
    const row = object(await this.port.request('/wechat-clawbot/enrollment?code=' + encodeURIComponent(code)));
    if (row.valid !== true) return { valid: false };
    return { valid: true, agentId: platformId(row.agent_id), agentName: text(row.agent_name) };
  }
  async createLink(agentId: string, days: number): Promise<CreatedLink> {
    if (!Number.isInteger(days) || days < 1 || days > 90) throw new DataError('validation', '有效期为 1 到 90 天');
    const row = object(await this.port.request('/wechat-clawbot/enrollment-links', 'POST', { agent_id: platformId(agentId), expires_in_days: days }));
    return { id: platformId(row.id), code: text(row.code), path: text(row.path), expiresAt: text(row.expires_at) };
  }
  async links(agentId: string): Promise<EnrollmentLink[]> {
    const body = await this.port.request('/wechat-clawbot/enrollment-links?agent_id=' + platformId(agentId));
    if (!Array.isArray(body)) throw invalid();
    return body.map(decodeLink);
  }
  async revoke(linkId: string): Promise<EnrollmentLink> { return decodeLink(await this.port.request('/wechat-clawbot/enrollment-links/' + platformId(linkId) + '/revoke', 'POST', {})); }
}

export const wechatClient = new WechatClawbotClient();
export const wechatErrors: Record<string, string> = {
  clawbot_enrollment_invalid: '开通码无效或已过期，请联系管理员',
  clawbot_channel_not_enabled: '请先为这个智能体启用并绑定微信渠道',
  clawbot_agent_not_available: '你不能使用这个智能体',
  clawbot_rate_limited: '操作过于频繁，请稍后再试',
  access_denied: '没有权限执行此操作',
};
