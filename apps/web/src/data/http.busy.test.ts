import { expect, it, vi } from 'vitest';
import { HttpRepository, BUSY_TEXT } from './http';
import { DataError, HttpResponseError } from './contracts';
import { evaluationRequestError } from './routing-evaluation';
import { generationRequestError } from './routing-case-generation';
import { repairRequestError } from './instruction-repair';

it.each([502, 504])('shows a busy-service text for the proxy answer %s, distinct from a fetch failure', async status => {
  const fetcher = vi.fn<typeof fetch>().mockResolvedValue(Response.json({ code: 'local_api_unavailable' }, { status }));
  const error: unknown = await new HttpRepository('/api', fetcher).request('/businesses').catch(reason => reason);
  expect(error).toBeInstanceOf(DataError);
  expect((error as DataError).message).toBe(BUSY_TEXT);
  expect(BUSY_TEXT).toBe('平台服务暂时无法连接（可能正忙），请稍后重试');
});

it('keeps the fetch-failure text for a rejected fetch and names a timeout separately', async () => {
  const reject = vi.fn<typeof fetch>().mockRejectedValue(new TypeError('fetch failed'));
  const failed: unknown = await new HttpRepository('/api', reject).request('/businesses').catch(reason => reason);
  expect((failed as DataError).message).toBe('连接失败，请检查服务后重试');
  const timeout = vi.fn<typeof fetch>().mockRejectedValue(new DOMException('timed out', 'TimeoutError'));
  const slow: unknown = await new HttpRepository('/api', timeout).request('/businesses').catch(reason => reason);
  expect((slow as DataError).message).toBe('请求超时，平台服务可能正忙，请稍后重试');
});

it.each([
  ['/agent-runtime-configurations/x/routing-evaluations', 'routing_evaluation_in_progress', evaluationRequestError, '已有一次自动测试正在进行'],
  ['/agent-runtime-configurations/x/routing-case-generations', 'routing_case_generation_in_progress', generationRequestError, '已有一次用例生成正在进行'],
  ['/routing-evaluations/x/repairs', 'instruction_repair_in_progress', repairRequestError, '已有一次说明修复正在进行'],
])('maps the 409 %s code to Chinese', async (path, code, format, text) => {
  const fetcher = vi.fn<typeof fetch>().mockResolvedValue(Response.json({ code, detail: 'x' }, { status: 409 }));
  const error: unknown = await new HttpRepository('/api', fetcher).request(path, 'POST', {}).catch(reason => reason);
  expect(error).toBeInstanceOf(HttpResponseError);
  expect((error as HttpResponseError).reasonCode).toBe(code);
  expect(format(error)).toContain(text);
});
