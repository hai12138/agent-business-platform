import { platformId } from './access';
import { DataError } from './contracts';

export type MyAgentChannel = 'web' | 'h5';
export type MyAgentEnvironment = 'TEST' | 'PROD';
export interface MyAgent {
  agentId: string; name: string; description: string; environment: MyAgentEnvironment; channelId: string; deploymentId: string;
  configurationId: string; configurationRevision: number; agentVersionId: string; agentHash: string;
}
interface Transport { request(path: string, method?: string, body?: unknown): Promise<unknown> }

const invalid = () => new DataError('validation', '可访问智能体列表无效');
const text = (value: unknown, max: number) => { if (typeof value !== 'string' || value.length > max) throw invalid(); return value; };

export function decodeMyAgents(value: unknown): MyAgent[] {
  if (!Array.isArray(value) || value.length > 500) throw invalid();
  return value.map(item => {
    if (!item || typeof item !== 'object') throw invalid();
    const row = item as Record<string, unknown>;
    if ((row.environment !== 'TEST' && row.environment !== 'PROD') || !Number.isSafeInteger(row.configuration_revision)) throw invalid();
    return {
      agentId: platformId(row.agent_id), name: text(row.name, 160), description: text(row.description ?? '', 4000), environment: row.environment,
      channelId: platformId(row.channel_id), deploymentId: platformId(row.deployment_id), configurationId: platformId(row.configuration_id),
      configurationRevision: Number(row.configuration_revision), agentVersionId: platformId(row.agent_version_id), agentHash: text(row.agent_hash, 64),
    };
  });
}

export class MyAgentsClient {
  constructor(private readonly transport: Transport) {}
  async list(channel: MyAgentChannel): Promise<MyAgent[]> {
    if (channel !== 'web' && channel !== 'h5') throw invalid();
    return decodeMyAgents(await this.transport.request('/release-center/my-agents?channel=' + channel));
  }
}

export const ENVIRONMENT_TEXT: Record<MyAgentEnvironment, string> = { PROD: '生产', TEST: '测试' };
export const ENVIRONMENT_GROUP_TEXT: Record<MyAgentEnvironment, string> = { PROD: '生产环境', TEST: '测试环境' };

/** Production first, then test; empty groups are omitted. */
export function groupByEnvironment(agents: readonly MyAgent[]): { environment: MyAgentEnvironment; agents: MyAgent[] }[] {
  return (['PROD', 'TEST'] as const).map(environment => ({ environment, agents: agents.filter(item => item.environment === environment) })).filter(group => group.agents.length > 0);
}

/** The agent page URL; the same form serves the web and H5 compositions. */
export const agentPageHref = (agentId: string, channel: MyAgentChannel, extra: Record<string, string> = {}) =>
  (channel === 'h5' ? '/h5' : '/portal') + '?' + new URLSearchParams({ agent: agentId, ...extra }).toString();

export type EntryDestination = { kind: 'agent'; agent: MyAgent } | { kind: 'select' } | { kind: 'empty' };
/** Exactly one accessible agent enters directly; several open the selection; none explains. */
export function entryDestination(agents: readonly MyAgent[]): EntryDestination {
  return agents.length === 1 ? { kind: 'agent', agent: agents[0] } : agents.length ? { kind: 'select' } : { kind: 'empty' };
}

export const toRuntimeEntry = (agent: MyAgent) => ({
  configurationId: agent.configurationId, configurationRevision: agent.configurationRevision, agentId: agent.agentId, name: agent.name,
  description: agent.description, versionId: agent.agentVersionId, hash: agent.agentHash, capabilities: [] as { publicationId: string; name: string; kind: 'Query' | 'Action' }[],
});

export const taskHandlingMessage = (taskName: string, label: string) => '请帮我办理待办「' + taskName + '」（' + label + '）';

/** A conversation of this user belongs to the page agent only; other agents' conversations are not opened. */
export function conversationsOfAgent<T extends { agentId: string; channel: MyAgentChannel }>(all: readonly T[], agentId: string, channel: MyAgentChannel): T[] {
  return all.filter(item => item.agentId === agentId && item.channel === channel).reverse();
}
