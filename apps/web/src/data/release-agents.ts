import type { Candidate, Channel, Deployment, TestVersion } from './release-center';
import { agentAddress } from './agent-deep-link';

export interface AgentReleaseRow {
  agentId: string; name: string; deployment?: Deployment; versionText: string; channels: Channel[];
  addresses: { kind: 'web' | 'h5'; url: string }[];
}
const stateRank: Record<Deployment['state'], number> = { active: 0, paused: 1, disabled: 2 };

/** One row per agent that has any deployment or channel; the current deployment prefers active over paused over disabled, then newest. */
export function agentReleaseRows(origin: string, deployments: readonly Deployment[], channels: readonly Channel[], candidates: readonly Candidate[], tests: readonly TestVersion[]): AgentReleaseRow[] {
  const ids = [...new Set([...deployments.map(item => item.agent_id), ...channels.map(item => item.agent_id)])];
  const nameOf = (agentId: string) => candidates.find(item => item.source.version.agent_id === agentId)?.source.version.configuration.name
    ?? tests.find(item => item.version.agent_id === agentId)?.version.configuration.name ?? agentId.slice(0, 8);
  return ids.map(agentId => {
    const own = deployments.filter(item => item.agent_id === agentId && item.environment === 'TEST');
    const deployment = [...own].sort((a, b) => stateRank[a.state] - stateRank[b.state] || b.created_at.localeCompare(a.created_at))[0];
    const version = deployment && candidates.find(item => item.id === deployment.candidate_id)?.source.version;
    const mine = channels.filter(item => item.agent_id === agentId && item.environment === 'TEST');
    const usable = mine.filter(item => item.enabled && !!item.deployment_id);
    return {
      agentId, name: nameOf(agentId), deployment, versionText: version ? 'r' + version.revision : deployment ? deployment.agent_version_id.slice(0, 8) : '—', channels: mine,
      addresses: (['web', 'h5'] as const).filter(kind => usable.some(item => item.configuration.settings.kind === kind)).map(kind => ({ kind, url: agentAddress(origin, agentId, kind) })),
    };
  }).sort((a, b) => a.name.localeCompare(b.name));
}
export const deploymentStateText: Record<Deployment['state'], string> = { active: '运行中', paused: '已暂停', disabled: '已停用' };
