import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { createElement } from 'react';
import { WechatClawbotClient, decodeBinding, decodeLogin } from './wechat-clawbot';
import { FLOW_TEXT, LoginFlow, type FlowSnapshot } from './wechat-login-flow';
import { decodeAgentConfiguration } from './agent-assembly';
import { decodeChannelConfig } from './release-center';
import { testChannels } from './agent-runtime-test';
import { BindPageBody } from '../features/WechatBindPage';
import { BindingStatus } from '../features/WechatBindingPage';
import { CHANNEL_NEEDED, CHANNEL_UNDECLARED, WechatEnrollmentCard, isLocalHost, message } from '../features/WechatEnrollmentCard';
import { HttpResponseError } from './contracts';

const id = 'a9010000-0000-4000-8000-000000000001';
const binding = { state: 'active', bot: 'bot123…', current_agent_id: id, last_inbound_at: '2026-12-08T01:00:00Z', push_ready: true, paused_until: null };

describe('wechat channel values', () => {
  it('accepts wechat in agent channel intents and release channels', () => {
    const configuration = { publication_ids: [], extra_knowledge: [], channel_intent: ['web', 'wechat'], router: { mode: 'authorized_intent', ambiguous: 'clarify', no_match: 'clarify' }, name: 'a', description: 'd', instruction: '', model_policy: null };
    expect(decodeAgentConfiguration({ ...configuration, channel_intent: ['wechat', 'web', 'h5'] }).channel_intent).toEqual(['wechat', 'web', 'h5']);
    expect(() => decodeAgentConfiguration({ ...configuration, channel_intent: ['sms'] })).toThrow();
    const config = decodeChannelConfig({ name: '微信', settings: { kind: 'wechat' }, audience_user_ids: [id], callback_url: null });
    expect(config.settings).toEqual({ kind: 'wechat' });
    expect(testChannels(['wechat', 'h5', 'web'])).toEqual(['h5', 'web']);
  });
});

describe('wechat data', () => {
  it('decodes the binding, the login views and refuses unknown shapes', () => {
    expect(decodeBinding({ state: 'none' }).state).toBe('none');
    expect(decodeBinding(binding)).toMatchObject({ state: 'active', bot: 'bot123…', pushReady: true, currentAgentId: id });
    expect(() => decodeBinding({ state: 'weird' })).toThrow();
    expect(decodeLogin({ state: 'wait', refreshed: true, qr_content: 'https://liteapp.weixin.qq.com/q/x' })).toMatchObject({ refreshed: true, qrContent: 'https://liteapp.weixin.qq.com/q/x' });
    expect(decodeLogin({ state: 'confirmed', binding }).binding?.state).toBe('active');
    expect(() => decodeLogin({ state: 'confirmed' })).toThrow();
    expect(() => decodeLogin({ state: 'nope' })).toThrow();
  });
  it('sends the enrollment code, the verify code and the admin calls on the right routes', async () => {
    const request = vi.fn(async (path: string) => path.includes('/login') && !path.includes('verify') ? { attempt_id: id, qr_content: 'q', expires_at: 'e' } : path.includes('enrollment?') ? { valid: true, agent_id: id, agent_name: '报修助手' } : path.endsWith('/revoke') ? { id, created_by: id, created_at: 'a', expires_at: 'b', revoked_at: 'c', uses: 1 } : path === '/wechat-clawbot/enrollment-links' ? { id, code: 'CODE', path: '/wechat-bind?code=CODE', expires_at: 'x' } : {});
    const client = new WechatClawbotClient({ request });
    await client.start('CODE12345');
    expect(request).toHaveBeenLastCalledWith('/wechat-clawbot/login', 'POST', { enrollment_code: 'CODE12345' });
    await client.start();
    expect(request).toHaveBeenLastCalledWith('/wechat-clawbot/login', 'POST', {});
    await client.verifyCode(id, '123456');
    await expect(client.verifyCode(id, '12')).rejects.toThrow();
    expect(await client.enrollment('A B')).toEqual({ valid: true, agentId: id, agentName: '报修助手' });
    expect(request).toHaveBeenLastCalledWith('/wechat-clawbot/enrollment?code=A%20B');
    expect((await client.createLink(id, 30)).path).toBe('/wechat-bind?code=CODE');
    await expect(client.createLink(id, 91)).rejects.toThrow();
    expect((await client.revoke(id)).revokedAt).toBe('c');
  });
  it('treats an invalid enrollment answer as not valid', async () => {
    expect(await new WechatClawbotClient({ request: async () => ({ valid: false, reason: 'clawbot_enrollment_invalid' }) }).enrollment('x')).toEqual({ valid: false });
  });
});

describe('login flow state machine', () => {
  beforeEach(() => { vi.useFakeTimers(); });
  afterEach(() => { vi.useRealTimers(); });
  const run = (views: object[], options = {}) => {
    const seen: FlowSnapshot[] = [];
    let inFlight = 0, peak = 0;
    const poll = vi.fn(async () => { inFlight++; peak = Math.max(peak, inFlight); await Promise.resolve(); inFlight--; return decodeLogin(views.shift() ?? { state: 'wait' }); });
    const client = { start: vi.fn(async () => ({ attemptId: id, qrContent: 'qr-1', expiresAt: 'e' })), poll, verifyCode: vi.fn(async () => undefined) };
    const flow = new LoginFlow(client, snap => seen.push(snap), { intervalMs: 1000, ...options });
    return { flow, client, seen, poll, peak: () => peak };
  };
  const step = async (ms = 1000) => { await vi.advanceTimersByTimeAsync(ms); };

  it('walks wait, scanned, verify code and confirmed with one poll in flight at a time', async () => {
    const { flow, seen, poll, peak, client } = run([{ state: 'wait' }, { state: 'scanned' }, { state: 'need_verify_code' }, { state: 'need_verify_code' }, { state: 'confirmed', binding }]);
    await flow.start();
    await step(0);
    expect(flow.snapshot()).toMatchObject({ status: 'wait', qrContent: 'qr-1' });
    await step(); expect(flow.snapshot().status).toBe('scanned');
    await step(); expect(flow.snapshot().status).toBe('need_verify_code');
    await flow.submitCode('1234');
    expect(client.verifyCode).toHaveBeenCalledWith(id, '1234');
    await step(); await step(); await step();
    expect(flow.snapshot().status).toBe('confirmed');
    expect(flow.snapshot().binding?.bot).toBe('bot123…');
    const calls = poll.mock.calls.length;
    await step(5000);
    expect(poll.mock.calls.length).toBe(calls);  // terminal: polling stopped
    expect(peak()).toBe(1);
    expect(seen.map(s => s.status)).toContain('scanned');
    expect(FLOW_TEXT.confirmed).toBe('绑定成功');
  });
  it('takes a refreshed QR while waiting and stops at expired, already bound and failed', async () => {
    const refreshed = run([{ state: 'wait', refreshed: true, qr_content: 'qr-2' }, { state: 'expired' }]);
    await refreshed.flow.start(); await step(0);
    expect(refreshed.flow.snapshot()).toMatchObject({ status: 'wait', qrContent: 'qr-2', refreshes: 1 });
    await step(); expect(refreshed.flow.snapshot().status).toBe('expired');
    for (const state of ['binded_redirect', 'failed'] as const) {
      const one = run([{ state }]);
      await one.flow.start(); await step(0);
      expect(one.flow.snapshot().status).toBe(state);
      const calls = one.poll.mock.calls.length;
      await step(5000); expect(one.poll.mock.calls.length).toBe(calls);
    }
  });
  it('reports an error from start or poll and can be stopped', async () => {
    const failing = new LoginFlow({ start: async () => { throw new Error('服务暂不可用'); }, poll: async () => decodeLogin({ state: 'wait' }), verifyCode: async () => undefined }, () => undefined);
    await failing.start();
    expect(failing.snapshot()).toMatchObject({ status: 'error', error: '服务暂不可用' });
    const { flow, poll } = run([]);
    await flow.start(); flow.stop(); await step(5000);
    expect(poll).not.toHaveBeenCalled();
  });
});

describe('wechat views', () => {
  it('shows the binding status and the push hint', () => {
    const active = decodeBinding(binding), waiting = decodeBinding({ ...binding, push_ready: false, paused_until: '2026-12-08T03:00:00Z' });
    expect(renderToStaticMarkup(createElement(BindingStatus, { binding: active }))).toContain('提醒推送就绪');
    const text = renderToStaticMarkup(createElement(BindingStatus, { binding: waiting }));
    expect(text).toContain('请先给 Bot 发一条消息');
    expect(text).toContain('bot123');
    expect(renderToStaticMarkup(createElement(BindingStatus, { binding: decodeBinding({ state: 'none' }) }))).toContain('未绑定');
  });
  it('renders the bind page states', () => {
    const view = (state: 'loading' | 'invalid' | 'ready' | 'done') => renderToStaticMarkup(createElement(BindPageBody, { state, agentName: '报修助手' }, createElement('i', null, 'FLOW')));
    expect(view('invalid')).toContain('开通码无效或已过期，请联系管理员');
    expect(view('ready')).toContain('「报修助手」');
    expect(view('ready')).toContain('FLOW');
    expect(view('done')).toContain('绑定成功。请在微信里给 Bot 发一条消息，即可开始使用「报修助手」。');
    expect(view('invalid')).not.toContain('FLOW');
  });
  it('warns on a local origin and not on a public one', () => {
    expect(isLocalHost('localhost:5173') && isLocalHost('127.0.0.1')).toBe(true);
    expect(isLocalHost('platform.example.com')).toBe(false);
    const client = { links: async () => [], createLink: async () => ({ id, code: 'c', path: '/wechat-bind?code=c', expiresAt: 'x' }), revoke: async () => { throw new Error('x'); } };
    expect(renderToStaticMarkup(createElement(WechatEnrollmentCard, { agentId: id, client: client as never, host: 'localhost:5173' }))).toContain('需要平台部署在公网，手机才能打开');
    const html = renderToStaticMarkup(createElement(WechatEnrollmentCard, { agentId: id, client: client as never, host: 'platform.example.com' }));
    expect(html).not.toContain('需要平台部署在公网');
    expect(html).toContain('生成开通码');
  });
});

describe('enrollment card errors', () => {
  it('explains a missing wechat channel instead of showing the status code', () => {
    expect(message(new HttpResponseError(409, 'conflict', '服务请求失败（409）'))).toBe(CHANNEL_NEEDED);
    expect(CHANNEL_NEEDED).toBe('需要先完成上面发布向导里的“微信渠道”一步（校验、绑定并启用）');
    expect(message(new HttpResponseError(409, 'conflict', '服务请求失败（409）'), false)).toBe(CHANNEL_UNDECLARED);
    expect(CHANNEL_UNDECLARED).toBe('当前版本没有声明微信渠道：请在『装配』页勾选“微信”，冻结新版本并配置测试入口后，再完成发布向导');
    expect(message(new Error('其他错误'))).toBe('其他错误');
    expect(message('x')).toBe('操作失败，请稍后再试');
  });
});

describe('enrollment card by declared channel', () => {
  const client = { links: async () => [], createLink: async () => ({ id, code: 'c', path: '/p', expiresAt: 'x' }), revoke: async () => undefined };
  const render = (declared?: boolean) => renderToStaticMarkup(createElement(WechatEnrollmentCard, { agentId: id, client: client as never, host: 'platform.example.com', ...(declared === undefined ? {} : { declared }) }));
  it('says the version has no wechat channel and disables the button when undeclared', () => {
    const html = render(false);
    expect(html).toContain(CHANNEL_UNDECLARED);
    expect(html).toMatch(/<button[^>]*disabled[^>]*>[^<]*生成开通码/);
    expect(html).not.toContain(CHANNEL_NEEDED);
  });
  it('keeps the button enabled and silent when declared, and by default', () => {
    for (const html of [render(true), render()]) {
      expect(html).not.toContain(CHANNEL_UNDECLARED);
      expect(html).not.toMatch(/<button[^>]*disabled[^>]*>[^<]*生成开通码/);
    }
  });
});

describe('rebound notice', () => {
  it('decodes the notice of a binding that was moved to another account and omits it otherwise', () => {
    expect(decodeBinding({ state: 'none', notice: { kind: 'rebound', at: '2026-12-22T03:00:00+00:00' } }).notice).toEqual({ kind: 'rebound', at: '2026-12-22T03:00:00+00:00' });
    expect(decodeBinding({ state: 'none' }).notice).toBeUndefined();
    expect(decodeBinding({ state: 'none', notice: null }).notice).toBeUndefined();
    expect(decodeBinding({ state: 'none', notice: { kind: 'other', at: '2026-12-22T03:00:00Z' } }).notice).toBeUndefined();
    expect(decodeBinding({ state: 'none', notice: { kind: 'rebound', at: 'not a time' } }).notice).toBeUndefined();
    expect(decodeBinding({ ...binding, notice: { kind: 'rebound', at: '2026-12-22T03:00:00Z' } }).notice).toBeUndefined();
  });
  it('shows the notice text without naming the other account, and not for an active binding', () => {
    const moved = decodeBinding({ state: 'none', notice: { kind: 'rebound', at: '2026-12-22T03:00:00Z' } });
    const html = renderToStaticMarkup(createElement(BindingStatus, { binding: moved }));
    expect(html).toContain('你的微信已改绑到其他平台账号（');
    expect(html).toContain('），如需在本账号继续使用，请重新绑定。');
    expect(html).toContain('未绑定');
    expect(renderToStaticMarkup(createElement(BindingStatus, { binding: decodeBinding({ state: 'none' }) }))).not.toContain('改绑');
    expect(renderToStaticMarkup(createElement(BindingStatus, { binding: decodeBinding(binding) }))).not.toContain('改绑');
  });
});
