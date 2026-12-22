import { describe, expect, it } from 'vitest';
import { MyAgentsClient, agentPageHref, conversationsOfAgent, decodeMyAgents, entryDestination, taskHandlingMessage, type MyAgent } from './my-agents';

const u = (n: number) => 'a7700000-0000-4000-8000-' + String(n).padStart(12, '0');
const row = (n: number, environment: 'TEST' | 'PROD' = 'TEST') => ({ agent_id: u(n), name: '智能体' + n, description: 'd', environment, channel_id: u(100 + n), deployment_id: u(200 + n), configuration_id: u(300 + n), configuration_revision: 2, agent_version_id: u(400 + n), agent_hash: 'ab'.repeat(32) });
const agents = (...rows: ReturnType<typeof row>[]): MyAgent[] => decodeMyAgents(rows);

describe('accessible published agents', () => {
  it('decodes the endpoint rows and rejects malformed ones', () => {
    expect(agents(row(1))[0]).toMatchObject({ agentId: u(1), name: '智能体1', environment: 'TEST', configurationRevision: 2 });
    expect(() => decodeMyAgents([{ ...row(1), environment: 'DEV' }])).toThrow();
    expect(() => decodeMyAgents('x')).toThrow();
  });
  it('refuses a PROD environment', () => {
    expect(() => decodeMyAgents([{ ...row(1), environment: 'PROD' }])).toThrow();
  });
  it('enters directly for exactly one agent, selects for several and explains for none', () => {
    expect(entryDestination(agents(row(1))).kind).toBe('agent');
    expect(entryDestination(agents(row(1), row(2))).kind).toBe('select');
    expect(entryDestination([]).kind).toBe('empty');
  });
  it('lists only this agent and channel, newest first (the directory is oldest first)', () => {
    const all = [{ id: 'c1', agentId: 'a', channel: 'web' as const }, { id: 'c2', agentId: 'b', channel: 'web' as const }, { id: 'c3', agentId: 'a', channel: 'web' as const }, { id: 'c4', agentId: 'a', channel: 'h5' as const }];
    expect(conversationsOfAgent(all, 'a', 'web').map(item => item.id)).toEqual(['c3', 'c1']);
    expect(conversationsOfAgent(all, 'zzz', 'web')).toEqual([]);
  });
  it('builds the page address and the todo message with visible labels only', () => {
    expect(agentPageHref('a1', 'web', { conversation: 'c1' })).toBe('/portal?agent=a1&conversation=c1');
    expect(agentPageHref('a1', 'h5')).toBe('/h5?agent=a1');
    expect(taskHandlingMessage('初试', '实例 1234abcd')).toBe('请帮我办理待办「初试」（实例 1234abcd）');
  });
});

describe('the agent that handles a work item', () => {
  const instance = u(5), agent = u(6);
  const transport = (reply: unknown) => { const paths: string[] = []; return { paths, request: async (path: string) => { paths.push(path); return reply; } }; };
  it('asks for the web or H5 channel and decodes the agent or null', async () => {
    const found = transport({ agent_id: agent });
    expect(await new MyAgentsClient(found).workAgent(instance, 'web')).toBe(agent);
    expect(found.paths).toEqual(['/release-center/work-agent?instance_id=' + instance + '&channel=web']);
    expect(await new MyAgentsClient(transport({ agent_id: null })).workAgent(instance, 'h5')).toBeNull();
  });
  it('rejects a malformed answer, an unknown channel and a bad id', async () => {
    for (const bad of [null, [], {}, { agent_id: 7 }, { agent_id: 'not-an-id' }]) await expect(new MyAgentsClient(transport(bad)).workAgent(instance, 'web')).rejects.toThrow();
    await expect(new MyAgentsClient(transport({ agent_id: null })).workAgent(instance, 'wechat' as 'web')).rejects.toThrow();
    await expect(new MyAgentsClient(transport({ agent_id: null })).workAgent('x', 'web')).rejects.toThrow();
  });
});
