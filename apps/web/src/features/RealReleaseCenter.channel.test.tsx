import { renderToStaticMarkup } from 'react-dom/server';
import { createElement } from 'react';
import { describe, expect, it } from 'vitest';
import { decodeChannelConfig, releaseErrorMessage } from '../data/release-center';
import { HttpResponseError } from '../data/contracts';
import { AudienceNames, ChannelEditor, NO_ENABLED_ENTRY, OFFERED_KINDS, channelAudience, currentTestEntry } from './RealReleaseCenter';

const id = 'a9010000-0000-4000-8000-000000000001';
const editor = (channel?: Parameters<typeof ChannelEditor>[0]['channel']) => renderToStaticMarkup(createElement(ChannelEditor, { channel, sources: [], onClose: () => undefined, onSave: () => undefined }));

describe('release channel editor', () => {
  it('offers only web, mobile web and WeChat for a new channel and defaults to the entry audience', () => {
    expect(OFFERED_KINDS).toEqual(['web', 'h5', 'wechat']);
    const html = editor();
    for (const label of ['网页端', '移动网页端', '微信']) expect(html).toContain(label);
    for (const gone of ['企业微信', '飞书', 'API']) expect(html).not.toContain('>' + gone + '<');
    expect(html).toContain('与智能体入口的使用人员一致');
    expect(html).toContain('仅限部分人员');
    expect(html).not.toContain('受众用户 ID');
    expect(html).not.toContain('每行一个用户 ID');
  });
  it('shows the egress note for the WeChat kind only on an existing wechat channel and no credential field', () => {
    const channel = { id, agent_id: id, environment: 'TEST', revision: 1, enabled: false, deployment_id: null, verification_checks: [], configuration: { name: '微信', settings: { kind: 'wechat' as const }, audience_user_ids: [], callback_url: null } } as never;
    const html = editor(channel);
    expect(html).toContain('启用后，智能体回复与提醒会发送到微信（腾讯）服务器。');
    expect(html).not.toContain('应用凭据引用');
  });
  it('narrows with people only: nobody picked is refused, duplicates are refused, none means the entry audience', () => {
    expect(channelAudience(false, [id])).toEqual([]);
    expect(() => channelAudience(true, [])).toThrow('请至少选择一位人员');
    expect(() => channelAudience(true, [id, id])).toThrow('人员不能重复');
    expect(channelAudience(true, [id.toUpperCase()])).toEqual([id]);
  });
  it('displays an empty audience as following the entry and decodes it', () => {
    expect(renderToStaticMarkup(createElement(AudienceNames, { ids: [] }))).toContain('与智能体入口一致');
    expect(decodeChannelConfig({ name: '微信', settings: { kind: 'wechat' }, audience_user_ids: [], callback_url: null }).audience_user_ids).toEqual([]);
    expect(() => decodeChannelConfig({ name: 'x', settings: { kind: 'web' }, audience_user_ids: [id, id], callback_url: null })).toThrow();
    expect(releaseErrorMessage(new HttpResponseError(409, 'conflict', 'x', 'release_audience_widening'))).toBe('所选人员超出智能体入口的使用人员范围');
  });
});

describe('the release tab default wizard', () => {
  const entry = (agent: string, revision: number, state: string, name = 'c') => ({ state, configuration: { id: name + revision }, version: { agent_id: agent, revision } });
  it('uses the agent\'s enabled test entry on the highest revision and ignores other agents and disabled entries', () => {
    const items = [entry('a', 3, 'enabled'), entry('a', 5, 'disabled'), entry('a', 4, 'enabled'), entry('b', 9, 'enabled')];
    expect(currentTestEntry(items, 'a')?.configuration.id).toBe('c4');
    expect(currentTestEntry(items, 'b')?.configuration.id).toBe('c9');
  });
  it('finds nothing when no entry is enabled and names the next step', () => {
    expect(currentTestEntry([entry('a', 3, 'stale'), entry('a', 4, 'disabled')], 'a')).toBeUndefined();
    expect(NO_ENABLED_ENTRY).toBe('这个智能体还没有启用的测试入口，请先在『测试』里配置测试入口');
  });
});
