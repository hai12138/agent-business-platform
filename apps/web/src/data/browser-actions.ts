import { DataError } from './contracts';
import { platformId } from './access';
import { HttpRepository } from './http';

interface Port { request(path: string, method?: string, body?: unknown): Promise<unknown> }
const http = new HttpRepository(import.meta.env.VITE_API_BASE_URL ?? '/api');

export type PendingState = 'pending' | 'confirmed' | 'answered' | 'cancelled' | 'invalidated' | 'executed' | 'failed';
export interface FormField { name: string; type: string; value?: string; state?: string }
export interface PendingBrowserAction {
  id: string; kind: 'act' | 'ask_user'; state: PendingState; reason: string | null; action: string; target: string;
  prompt: string | null; pageUrl: string | null; fields: FormField[]; hasScreenshot: boolean; hasOutcomeScreenshot: boolean; inputLength: number | null; grantId: string | null;
}

const invalid = () => new DataError('validation', '浏览器待确认操作的响应不符合约定');
const states = ['pending', 'confirmed', 'answered', 'cancelled', 'invalidated', 'executed', 'failed'];

export function decodePending(value: unknown): PendingBrowserAction {
  if (!value || typeof value !== 'object') throw invalid();
  const row = value as Record<string, unknown>;
  if (typeof row.id !== 'string' || !states.includes(String(row.state)) || (row.kind !== 'act' && row.kind !== 'ask_user')) throw invalid();
  const fields = Array.isArray(row.form_fields) ? row.form_fields.filter((f): f is Record<string, unknown> => !!f && typeof f === 'object').map(f => ({
    name: String(f.name ?? ''), type: String(f.type ?? ''), ...(typeof f.value === 'string' ? { value: f.value } : {}), ...(typeof f.state === 'string' ? { state: f.state } : {}),
  })) : [];
  return {
    id: platformId(row.id), kind: row.kind, state: row.state as PendingState, reason: typeof row.reason === 'string' ? row.reason : null,
    action: String(row.action ?? ''), target: String(row.target ?? ''), prompt: typeof row.prompt === 'string' ? row.prompt : null,
    pageUrl: typeof row.page_url === 'string' ? row.page_url : null, fields,
    hasScreenshot: row.has_screenshot === true, hasOutcomeScreenshot: row.has_outcome_screenshot === true,
    inputLength: typeof row.input_length === 'number' ? row.input_length : null,
    grantId: typeof row.grant_id === 'string' ? platformId(row.grant_id) : null,
  };
}

const path = (id: string, tail = '') => '/browser-actions/' + platformId(id) + tail;
export const loadPending = async (id: string, port: Port = http) => decodePending(await port.request(path(id)));
export const confirmPending = async (id: string, port: Port = http) => decodePending(await port.request(path(id, '/confirm'), 'POST', {}));
export const cancelPending = async (id: string, port: Port = http) => decodePending(await port.request(path(id, '/cancel'), 'POST', {}));
/** The text goes to the platform only; the agent is told "用户已输入" and never sees it. */
export const answerPending = async (id: string, text: string, port: Port = http) => decodePending(await port.request(path(id, '/answer'), 'POST', { text }));

export async function loadPendingScreenshot(id: string, outcome = false, port: Port = http): Promise<string> {
  const body = await port.request(path(id, '/screenshot') + (outcome ? '?outcome=true' : ''));
  const png = body && typeof body === 'object' ? (body as { png_base64?: unknown }).png_base64 : undefined;
  if (typeof png !== 'string' || !/^[A-Za-z0-9+/=]+$/.test(png)) throw new DataError('validation', '截图不可读取');
  return 'data:image/png;base64,' + png;
}

export const pendingStateLabels: Record<PendingState, string> = {
  pending: '等待你确认', confirmed: '已确认，等待平台执行', answered: '已提交，等待平台填入', cancelled: '已取消',
  invalidated: '已作废', executed: '已执行', failed: '执行失败',
};
export const pendingReasonLabels: Record<string, string> = {
  page_changed: '页面或表单已变化，操作已作废，请让智能体重新生成',
  context_reclaimed: '浏览器已被回收，操作已作废，请让智能体重新打开网页',
  browser_action_failed: '网页操作未能完成',
  upload_file_missing: '找不到要上传的附件',
  input_unreadable: '输入内容无法读取，请重新输入',
};
