import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import type { ConversationRuntimeClient, SessionTurnView } from '../data/conversation-runtime';
import { browserErrorLabels, decodeBrowserStep, loadBrowserScreenshot } from '../data/browser-steps';
import { SessionTurnCards } from './SessionTurnCards';

const id = 'b1000000-0000-4000-8000-000000000001';
const view = (items: SessionTurnView['items']): SessionTurnView => ({ isSession: true, runStatus: 'completed', items });
const render = (items: SessionTurnView['items']) => renderToStaticMarkup(<SessionTurnCards view={view(items)} runtime={{} as ConversationRuntimeClient} busy={false} canCancel={false} onCancel={() => undefined} onConfirmed={() => undefined} />);
const tool = (over: Record<string, unknown>) => ({ kind: 'tool', toolName: 'browser_open', capabilityName: '浏览器操作', toolKind: 'Query', status: 'ok', result: undefined, ...over }) as SessionTurnView['items'][number];

describe('browser step cards', () => {
  it('shows the step and keeps the screenshot behind a button (lazy)', () => {
    const html = render([tool({ result: { step_id: id, url: 'https://example.com/', title: '示例', action: '打开网址', has_screenshot: true } })]);
    expect(html).toContain('浏览器操作：打开网页');
    expect(html).toContain('打开网址');
    expect(html).toContain('https://example.com/');
    expect(html).toContain('查看截图');
    expect(html).not.toContain('<img');
  });
  it('omits the button when there is no screenshot and shows typed-text steps without content', () => {
    const html = render([tool({ toolName: 'browser_type', result: { step_id: id, url: 'https://example.com/', title: 'T', action: '输入文字到元素 3（8 个字符，内容不记录）', has_screenshot: false } })]);
    expect(html).toContain('内容不记录');
    expect(html).not.toContain('查看截图');
  });
  it('explains failures in plain words', () => {
    expect(render([tool({ status: 'error', errorCode: 'url_blocked:address_blocked' })])).toContain('浏览器操作未完成');
    expect(render([tool({ status: 'error', errorCode: 'browser_url_blocked' })])).toContain('不允许访问');
    expect(render([tool({ status: 'error', errorCode: 'browser_session_restarted' })])).toContain('重新打开网页');
  });
  it('orders browser steps among the other items as delivered', () => {
    const html = render([{ kind: 'text', text: '先看看' } as SessionTurnView['items'][number], tool({ result: { step_id: id, action: '读取页面', has_screenshot: false } })]);
    expect(html.indexOf('先看看')).toBeLessThan(html.indexOf('浏览器操作：打开网页'));
  });
  it('decodes steps strictly and loads screenshots only as data of the right shape', async () => {
    expect(decodeBrowserStep(null)).toBeNull();
    expect(decodeBrowserStep({ step_id: id })).toBeNull();
    expect(decodeBrowserStep({ step_id: id, action: 'a', has_screenshot: 'yes' })?.hasScreenshot).toBe(false);
    const request = vi.fn().mockResolvedValue({ png_base64: 'iVBORw0KGgo=' });
    expect(await loadBrowserScreenshot(id, { request })).toBe('data:image/png;base64,iVBORw0KGgo=');
    expect(request).toHaveBeenCalledWith('/browser-steps/' + id + '/screenshot');
    await expect(loadBrowserScreenshot(id, { request: vi.fn().mockResolvedValue({ png_base64: '<script>' }) })).rejects.toThrow('截图不可读取');
    expect(browserErrorLabels.browser_url_blocked).toContain('内网');
  });
});
