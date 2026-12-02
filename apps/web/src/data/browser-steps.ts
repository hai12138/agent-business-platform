import { DataError } from './contracts';
import { platformId } from './access';
import { HttpRepository } from './http';

interface Port { request(path: string, method?: string, body?: unknown): Promise<unknown> }
const http = new HttpRepository(import.meta.env.VITE_API_BASE_URL ?? '/api');

export interface BrowserStep { stepId: string; url: string | null; title: string | null; action: string; hasScreenshot: boolean }

export const browserErrorLabels: Record<string, string> = {
  browser_url_blocked: '该网址不允许访问（内网、本机或私有地址）',
  browser_not_a_web_link: '该元素不是普通网页链接',
  browser_element_not_found: '页面上找不到该元素，请先重新读取页面',
  browser_not_a_text_field: '该元素不是输入框',
  browser_session_restarted: '浏览器环境已重启，需要重新打开网页',
  browser_no_page_open: '还没有打开网页',
  browser_login_site_mismatch: '当前网页不属于该站点账号，不能登录',
  browser_not_a_password_field: '指定的不是密码输入框',
  browser_site_account_not_found: '找不到该站点账号',
  browser_accounts_unavailable: '站点账号功能尚未配置',
  browser_confirmation_unavailable: '浏览器确认功能尚未配置',
  browser_plan_recipient_mismatch: '输入的收件人或邮箱地址不在已确认的任务计划内，已拒绝输入',
  browser_plan_unavailable: '任务计划功能尚未配置',
  browser_page_changed: '页面已变化，请重新读取页面',
  browser_action_failed: '网页操作未能完成',
  session_tool_input_invalid: '浏览器操作的参数不正确',
};

export function decodeBrowserStep(value: unknown): BrowserStep | null {
  if (!value || typeof value !== 'object') return null;
  const row = value as Record<string, unknown>;
  if (typeof row.step_id !== 'string' || typeof row.action !== 'string') return null;
  return {
    stepId: platformId(row.step_id), action: row.action,
    url: typeof row.url === 'string' ? row.url : null, title: typeof row.title === 'string' ? row.title : null,
    hasScreenshot: row.has_screenshot === true,
  };
}

/** The screenshot is read only when the user asks for it; it is the owner's own evidence. */
export async function loadBrowserScreenshot(stepId: string, port: Port = http): Promise<string> {
  const body = await port.request('/browser-steps/' + platformId(stepId) + '/screenshot');
  const png = body && typeof body === 'object' ? (body as { png_base64?: unknown }).png_base64 : undefined;
  if (typeof png !== 'string' || !/^[A-Za-z0-9+/=]+$/.test(png)) throw new DataError('validation', '截图不可读取');
  return 'data:image/png;base64,' + png;
}
