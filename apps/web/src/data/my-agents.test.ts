import { describe, expect, it } from 'vitest';
import { agentPageHref, conversationsOfAgent, decodeMyAgents, entryDestination, groupByEnvironment, taskHandlingMessage, type MyAgent } from './my-agents';

const u = (n: number) => 'a7700000-0000-4000-8000-' + String(n).padStart(12, '0');
const row = (n: number, environment: 'TEST' | 'PROD' = 'TEST') => ({ agent_id: u(n), name: '智能体' + n, description: 'd', environment, channel_id: u(100 + n), deployment_id: u(200 + n), configuration_id: u(300 + n), configuration_revision: 2, agent_version_id: u(400 + n), agent_hash: 'ab'.repeat(32) });
const agents = (...rows: ReturnType<typeof row>[]): MyAgent[] => decodeMyAgents(rows);

describe('accessible published agents', () => {
  it('decodes the endpoint rows and rejects malformed ones', () => {
    expect(agents(row(1))[0]).toMatchObject({ agentId: u(1), name: '智能体1', environment: 'TEST', configurationRevision: 2 });
    expect(() => decodeMyAgents([{ ...row(1), environment: 'DEV' }])).toThrow();
    expect(() => decodeMyAgents('x')).toThrow();
  });
  it('groups by environment with empty groups hidden, production first', () => {
    expect(groupByEnvironment(agents(row(1), row(2, 'PROD'))).map(group => group.environment)).toEqual(['PROD', 'TEST']);
    expect(groupByEnvironment(agents(row(1))).map(group => group.environment)).toEqual(['TEST']);
    expect(groupByEnvironment([])).toEqual([]);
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
