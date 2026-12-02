import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { confirmPlan, decodePlan, declinePlan, endPlan, loadPlan, type BrowserPlan } from '../data/browser-plans';
import { ContinueQueue, pendingContinue, planContinue, takeoverContinue } from '../data/browser-continue';
import type { PendingBrowserAction } from '../data/browser-actions';
import type { ConversationRuntimeClient, SessionTurnView } from '../data/conversation-runtime';
import { BrowserPlanCard, BrowserPlanView, type PlanViewProps } from './BrowserPlanCard';
import { PendingBrowserView } from './PendingBrowserCard';
import { SessionTurnCards } from './SessionTurnCards';

const id = 'd1000000-0000-4000-8000-000000000001';
const plan: BrowserPlan = { id, state: 'proposed', goal: '给张三发一封邮件', sites: ['mail.163.com'], actions: ['click', 'upload', 'press_enter', 'submit', 'select'], recipients: ['zhang@example.com'], details: [{ label: '标题', value: '周报' }, { label: '正文', value: '第一行\n第二行 boss@corp.com' }], attachmentCount: 1, endReason: null };
const noop = () => undefined;
const view = (over: Partial<BrowserPlan> = {}, props: Partial<PlanViewProps> = {}) => renderToStaticMarkup(<BrowserPlanView plan={{ ...plan, ...over }} error="" busy={false} onConfirm={noop} onDecline={noop} onEnd={noop} {...props} />);

describe('task plan card', () => {
  it('shows the whole plan, the Chinese action labels and the confirm and decline buttons', () => {
    const html = view();
    for (const text of ['任务计划', '等待你确认', '给张三发一封邮件', 'mail.163.com', '点击、上传文件、按回车、提交表单、选择下拉项', 'zhang@example.com', '标题', '周报', '第一行\n第二行 boss@corp.com', '附件', '1 个', '确认授权', '不同意']) expect(html).toContain(text);
    expect(html).toContain('white-space:pre-wrap');
    expect(html).not.toContain('结束授权');
  });
  it('offers only ending an active authorization', () => {
    const html = view({ state: 'active' });
    expect(html).toContain('已授权（计划内操作将直接执行）');
    expect(html).toContain('结束授权');
    expect(html).not.toContain('确认授权');
    expect(html).not.toContain('不同意');
  });
  it.each([
    ['declined', null, '未同意'],
    ['superseded', null, '已被新计划替代'],
    ['ended', null, '已结束授权'],
    ['ended', 'context_reclaimed', '浏览器已被回收，授权已结束'],
  ] as const)('explains %s (%s) without buttons', (state, endReason, text) => {
    const html = view({ state, endReason });
    expect(html).toContain(text);
    expect(html).not.toContain('<button');
  });
  it('hides empty recipients and attachments', () => {
    const html = view({ recipients: [], attachmentCount: 0, details: [] });
    expect(html).not.toContain('收件人');
    expect(html).not.toContain('附件');
  });
  it('starts as a read in progress and is chosen by the session cards for plan items', () => {
    expect(renderToStaticMarkup(<BrowserPlanCard planId={id} />)).toContain('正在读取任务计划');
    const item = (result: unknown) => ({ kind: 'tool', toolName: 'browser_plan', capabilityName: '浏览器操作', toolKind: 'Action', status: 'ok', result }) as SessionTurnView['items'][number];
    const render = (items: SessionTurnView['items']) => renderToStaticMarkup(<SessionTurnCards view={{ isSession: true, runStatus: 'completed', items }} runtime={{} as ConversationRuntimeClient} busy={false} canCancel={false} onCancel={noop} onConfirmed={noop} />);
    expect(render([item({ plan_id: id, state: 'proposed', plan: true })])).toContain('正在读取任务计划');
    expect(render([item({ step_id: id, action: '提交任务计划：x', has_screenshot: false })])).toContain('浏览器操作：任务计划');
  });
  it('decodes the plan and talks to the plan endpoints only', async () => {
    expect(() => decodePlan(null)).toThrow();
    expect(() => decodePlan({ id, state: 'weird', goal: 'x' })).toThrow();
    const decoded = decodePlan({ id, state: 'active', goal: 'g', sites: ['a.com', 5], actions: ['click'], recipients: [], details: [{ label: 'a', value: 'v' }, 'junk'], attachment_ids: ['x', 'y'], end_reason: 'user' });
    expect(decoded).toMatchObject({ sites: ['a.com'], details: [{ label: 'a', value: 'v' }], attachmentCount: 2, endReason: 'user' });
    const request = vi.fn().mockResolvedValue({ id, state: 'active', goal: 'g' });
    await loadPlan(id, { request });
    await confirmPlan(id, { request });
    await declinePlan(id, { request });
    await endPlan(id, { request });
    expect(request.mock.calls.map(call => call.slice(0, 2))).toEqual([
      ['/browser-plans/' + id], ['/browser-plans/' + id + '/confirm', 'POST'], ['/browser-plans/' + id + '/decline', 'POST'], ['/browser-plans/' + id + '/end', 'POST'],
    ]);
  });
});

describe('auto-continue messages', () => {
  const action = (over: Partial<PendingBrowserAction>) => ({ id, kind: 'act', state: 'executed', ...over }) as PendingBrowserAction;
  it('has fixed keys and texts for the plan and the takeover', () => {
    expect(planContinue(id)).toEqual({ key: 'browser-plan-' + id, text: '（已确认任务计划，请按计划继续）' });
    expect(takeoverContinue(id)).toEqual({ key: 'browser-takeover-' + id, text: '（我已完成接管并交还，请继续）' });
  });
  it('continues a confirmed action only when the user acted in this card and it reached a terminal state', () => {
    expect(pendingContinue(action({ state: 'executed' }), false)).toBeUndefined();
    expect(pendingContinue(action({ state: 'failed' }), false)).toBeUndefined();
    expect(pendingContinue(action({ state: 'executed' }), true)).toEqual({ key: 'browser-action-' + id, text: '（已确认的操作已执行，请继续）' });
    for (const state of ['failed', 'invalidated'] as const) expect(pendingContinue(action({ state }), true)).toEqual({ key: 'browser-action-' + id, text: '（已确认的操作未能执行，请重新读取页面后继续）' });
    for (const state of ['pending', 'confirmed', 'answered', 'cancelled'] as const) expect(pendingContinue(action({ state }), true)).toBeUndefined();
  });
  it('continues an answered ask-user card only when the input was typed', () => {
    expect(pendingContinue(action({ kind: 'ask_user', state: 'executed' }), true)).toEqual({ key: 'browser-input-' + id, text: '（已输入，请继续）' });
    expect(pendingContinue(action({ kind: 'ask_user', state: 'executed' }), false)).toBeUndefined();
    expect(pendingContinue(action({ kind: 'ask_user', state: 'failed' }), true)).toBeUndefined();
  });
  it('queues messages in order, keeps a key once and is empty after taking everything', () => {
    const queue = new ContinueQueue();
    expect(queue.take()).toBeUndefined();
    queue.offer('browser-plan-1', 'a');
    queue.offer('browser-action-2', 'b');
    queue.offer('browser-plan-1', 'a again');
    expect(queue.size).toBe(2);
    expect(queue.take()).toEqual({ key: 'browser-plan-1', text: 'a' });
    expect(queue.take()).toEqual({ key: 'browser-action-2', text: 'b' });
    expect(queue.take()).toBeUndefined();
    queue.offer('browser-plan-1', 'late');
    expect(queue.take()).toBeUndefined();
  });
});

describe('pending card under a task grant', () => {
  const base: PendingBrowserAction = { id, kind: 'act', state: 'executed', reason: null, action: '点击', target: 'button "发送"', prompt: null, pageUrl: null, fields: [], hasScreenshot: true, hasOutcomeScreenshot: true, inputLength: null, grantId: 'g1' };
  const render = (over: Partial<PendingBrowserAction>) => renderToStaticMarkup(<PendingBrowserView action={{ ...base, ...over }} error="" text="" busy={false} onText={noop} onShow={noop} onConfirm={noop} onCancel={noop} onAnswer={noop} />);
  it('says it ran under the authorization and offers no buttons', () => {
    const html = render({});
    expect(html).toContain('已按任务授权直接执行');
    expect(html).not.toContain('已执行<');
    expect(html).not.toContain('确认执行');
    expect(html).not.toContain('待确认的浏览器操作');
  });
  it('keeps the normal wording without a grant', () => {
    const html = render({ grantId: null });
    expect(html).toContain('已执行');
    expect(html).not.toContain('已按任务授权');
  });
});
