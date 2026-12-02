import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { answerPending, cancelPending, confirmPending, decodePending, loadPending, loadPendingScreenshot, type PendingBrowserAction } from '../data/browser-actions';
import type { ConversationRuntimeClient, SessionTurnView } from '../data/conversation-runtime';
import { PendingBrowserCard, PendingBrowserView, type PendingViewProps } from './PendingBrowserCard';
import { SessionTurnCards } from './SessionTurnCards';

const id = 'c1000000-0000-4000-8000-000000000001';
const base: PendingBrowserAction = { id, kind: 'act', state: 'pending', reason: null, action: '提交表单', target: 'button "Send"', prompt: null, pageUrl: 'https://mail.example.com/compose', fields: [{ name: 'to', type: 'text', value: 'bob@example.com' }, { name: 'pw', type: 'password', state: 'filled' }, { name: 'up', type: 'file', state: 'empty' }], hasScreenshot: true, hasOutcomeScreenshot: false, inputLength: null, grantId: null };
const noop = () => undefined;
const view = (action: Partial<PendingBrowserAction>, over: Partial<PendingViewProps> = {}) => renderToStaticMarkup(<PendingBrowserView action={{ ...base, ...action }} error="" text="" busy={false} onText={noop} onShow={noop} onConfirm={noop} onCancel={noop} onAnswer={noop} {...over} />);

describe('pending browser action card', () => {
  it('shows what would be submitted, masks passwords and offers confirm and cancel', () => {
    const html = view({});
    expect(html).toContain('待确认的浏览器操作');
    expect(html).toContain('提交表单');
    expect(html).toContain('bob@example.com');
    expect(html).toContain('已填写');
    expect(html).toContain('未填写');
    expect(html).toContain('确认执行');
    expect(html).toContain('取消');
    expect(html).toContain('查看截图');
    expect(html).not.toContain('<img');
  });
  it('shows the screenshots once loaded and no buttons after the decision', () => {
    const html = view({ state: 'executed', hasOutcomeScreenshot: true }, { image: 'data:image/png;base64,AA==', outcome: 'data:image/png;base64,BB==' });
    expect(html).toContain('已执行');
    expect(html).toContain('alt="操作前的网页截图"');
    expect(html).toContain('alt="执行后的网页截图"');
    expect(html).not.toContain('确认执行');
  });
  it.each([
    ['cancelled', null, '已取消'],
    ['invalidated', 'page_changed', '页面或表单已变化'],
    ['invalidated', 'context_reclaimed', '浏览器已被回收'],
    ['failed', 'browser_action_failed', '执行失败'],
    ['confirmed', null, '已确认，等待平台执行'],
  ] as const)('explains %s (%s)', (state, reason, text) => {
    const html = view({ state, reason });
    expect(html).toContain(text);
    expect(html).not.toContain('确认执行');
  });
  it('is a secure input card for ask-user: masked field, answer goes to the platform only', () => {
    const html = view({ kind: 'ask_user', prompt: '请输入短信验证码', fields: [], target: 'input "Code"' }, { text: '' });
    expect(html).toContain('请你输入');
    expect(html).toContain('请输入短信验证码');
    expect(html).toContain('type="password"');
    expect(html).toContain('输入内容不会发给智能体');
    expect(html).toContain('提交');
    const answered = view({ kind: 'ask_user', state: 'executed', prompt: 'x', inputLength: 6, fields: [] });
    expect(answered).toContain('用户已输入（6 个字符，内容不显示）');
    expect(answered).not.toContain('type="password"');
  });
  it('starts as a read in progress and is chosen by the session cards for pending items only', () => {
    expect(renderToStaticMarkup(<PendingBrowserCard pendingId={id} />)).toContain('正在读取待确认操作');
    const item = (result: unknown) => ({ kind: 'tool', toolName: 'browser_act', capabilityName: '浏览器操作', toolKind: 'Action', status: 'ok', result }) as SessionTurnView['items'][number];
    const render = (items: SessionTurnView['items']) => renderToStaticMarkup(<SessionTurnCards view={{ isSession: true, runStatus: 'completed', items }} runtime={{} as ConversationRuntimeClient} busy={false} canCancel={false} onCancel={noop} onConfirmed={noop} />);
    expect(render([item({ pending_id: id, state: 'pending', pending: true })])).toContain('正在读取待确认操作');
    expect(render([item({ step_id: id, action: '生成待确认操作：提交表单', has_screenshot: false })])).toContain('浏览器操作：页面操作');
  });
});

describe('pending browser action data', () => {
  it('decodes strictly', () => {
    expect(() => decodePending(null)).toThrow();
    expect(() => decodePending({ id, state: 'weird', kind: 'act' })).toThrow();
    expect(() => decodePending({ id, state: 'pending', kind: 'run' })).toThrow();
    const decoded = decodePending({ id, state: 'answered', kind: 'ask_user', form_fields: [{ name: 'a', type: 'text', value: 'v' }, 'junk'], input_length: 4, has_screenshot: true });
    expect(decoded.fields).toEqual([{ name: 'a', type: 'text', value: 'v' }]);
    expect(decoded.inputLength).toBe(4);
    expect(decoded.hasScreenshot).toBe(true);
  });
  it('sends decisions to the platform and the typed text only to the answer endpoint', async () => {
    const request = vi.fn().mockResolvedValue({ id, state: 'confirmed', kind: 'act' });
    await loadPending(id, { request });
    await confirmPending(id, { request });
    await cancelPending(id, { request });
    await answerPending(id, '493817', { request });
    expect(request.mock.calls.map(call => call.slice(0, 2))).toEqual([
      ['/browser-actions/' + id], ['/browser-actions/' + id + '/confirm', 'POST'], ['/browser-actions/' + id + '/cancel', 'POST'], ['/browser-actions/' + id + '/answer', 'POST'],
    ]);
    expect(request.mock.calls[3][2]).toEqual({ text: '493817' });
    expect(JSON.stringify(request.mock.calls.slice(0, 3))).not.toContain('493817');
  });
  it('reads screenshots only as data of the right shape', async () => {
    const request = vi.fn().mockResolvedValue({ png_base64: 'iVBORw0KGgo=' });
    expect(await loadPendingScreenshot(id, false, { request })).toBe('data:image/png;base64,iVBORw0KGgo=');
    await loadPendingScreenshot(id, true, { request });
    expect(request).toHaveBeenLastCalledWith('/browser-actions/' + id + '/screenshot?outcome=true');
    await expect(loadPendingScreenshot(id, false, { request: vi.fn().mockResolvedValue({ png_base64: '<x>' }) })).rejects.toThrow('截图不可读取');
  });
});
