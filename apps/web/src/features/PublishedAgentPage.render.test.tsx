import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import type { MyAgent } from '../data/my-agents';
import { SelectionView, conversationTitle, shortTime } from './PublishedAgentPage';

const agent = (n: number, environment: 'TEST' | 'PROD'): MyAgent => ({ agentId: 'a' + n, name: '智能体' + n, description: '说明' + n, environment, channelId: 'c', deploymentId: 'd', configurationId: 'f', configurationRevision: 1, agentVersionId: 'v', agentHash: 'h' });
const render = (agents: MyAgent[], mobile = false) => renderToStaticMarkup(<SelectionView agents={agents} channel={mobile ? 'h5' : 'web'} mobile={mobile} userName="张三" />);

describe('agent selection page', () => {
  it('groups production before test and hides empty groups', () => {
    const out = render([agent(1, 'TEST'), agent(2, 'PROD')]);
    expect(out.indexOf('生产环境')).toBeGreaterThan(-1);
    expect(out.indexOf('生产环境')).toBeLessThan(out.indexOf('测试环境'));
    expect(out).toContain('href="/portal?agent=a2"');
    const onlyTest = render([agent(1, 'TEST')]);
    expect(onlyTest).toContain('测试环境');
    expect(onlyTest).not.toContain('生产环境');
  });
  it('explains an empty list and keeps the sign-out in the frame', () => {
    const out = render([]);
    expect(out).toContain('暂无可访问的已发布智能体');
    expect(out).toContain('注销');
    expect(render([agent(1, 'TEST')], true)).toContain('href="/h5?agent=a1"');
  });
  it('formats sidebar time lines and hides titles that repeat the agent name', () => {
    expect(shortTime('2026-11-17T14:26:00')).toBe('11-17 14:26');
    expect(shortTime(undefined)).toBe('');
    expect(conversationTitle('测试业务', '测试业务')).toBe('对话');
    expect(conversationTitle('办理：复试', '测试业务')).toBe('办理：复试');
  });
});

describe('turn attachments', () => {
  it('shows the file names under the user message and nothing when there are none', async () => {
    const { FileChips } = await import('./PublishedAgentPage');
    expect(renderToStaticMarkup(<FileChips names={['说明.txt', 'b.csv']} />)).toContain('说明.txt');
    expect(renderToStaticMarkup(<FileChips names={[]} />)).toBe('');
  });
  it('drops only the sent chips from the composer', async () => {
    const { sentChips, withoutChips } = await import('./PublishedComposer');
    const file = new File(['x'], 'x.txt');
    const chips = [
      { id: '1', name: 'done.txt', state: 'done' as const, file }, { id: '2', name: 'up.txt', state: 'uploading' as const, file },
      { id: '3', name: 'bad.txt', state: 'failed' as const, file },
    ];
    const sent = sentChips(chips);
    expect(sent.map(chip => chip.id)).toEqual(['1']);
    expect(withoutChips(chips, sent).map(chip => chip.id)).toEqual(['2', '3']);
  });
});
