import { describe, expect, it } from 'vitest';
import type { Candidate, Channel, Deployment } from './release-center';
import { agentReleaseRows } from './release-agents';

const dep = (id: string, agent: string, state: Deployment['state'], at: string) => ({ id, candidate_id: 'cand-' + agent, agent_id: agent, agent_version_id: 'v-' + agent + '-12345678', environment: 'TEST', state, created_at: at }) as unknown as Deployment;
const ch = (agent: string, kind: 'web' | 'h5', enabled: boolean, bound: string | null) => ({ id: 'c-' + agent + kind, agent_id: agent, environment: 'TEST', enabled, deployment_id: bound, configuration: { name: kind, settings: { kind } } }) as unknown as Channel;
const cand = (agent: string, name: string, revision: number) => ({ id: 'cand-' + agent, source: { version: { agent_id: agent, revision, configuration: { name } } } }) as unknown as Candidate;

describe('release overview rows by agent', () => {
  it('lists only agents with a deployment or channel and shows name, version, state and channels', () => {
    const rows = agentReleaseRows('https://localhost:1', [dep('d1', 'a1', 'paused', '2026-11-01'), dep('d2', 'a1', 'active', '2026-11-02'), dep('d3', 'a2', 'disabled', '2026-11-03')], [ch('a1', 'web', true, 'd2'), ch('a3', 'h5', false, null)], [cand('a1', '测试业务', 7), cand('a2', '旧智能体', 1)], []);
    expect(rows.map(row => row.agentId).sort()).toEqual(['a1', 'a2', 'a3']);
    const first = rows.find(row => row.agentId === 'a1')!;
    expect(first).toMatchObject({ name: '测试业务', versionText: 'r7' });
    expect(first.deployment?.id).toBe('d2');
    expect(first.channels).toHaveLength(1);
    expect(rows.find(row => row.agentId === 'a3')?.deployment).toBeUndefined();
  });
  it('gives an access address only for enabled, bound channels, built from the origin', () => {
    const rows = agentReleaseRows('https://192.168.1.5:19443', [dep('d1', 'a1', 'active', '2026-11-01')], [ch('a1', 'web', true, 'd1'), ch('a1', 'h5', true, null)], [cand('a1', 'A', 1)], []);
    expect(rows[0].addresses).toEqual([{ kind: 'web', url: 'https://192.168.1.5:19443/portal?agent=a1' }]);
  });
  it('shows nothing for an empty release state', () => {
    expect(agentReleaseRows('https://x', [], [], [], [])).toEqual([]);
  });
});
