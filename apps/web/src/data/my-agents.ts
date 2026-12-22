import { platformId } from './access';
import { DataError } from './contracts';

export type MyAgentChannel = 'web' | 'h5';
export type MyAgentEnvironment = 'TEST';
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
    if (row.environment !== 'TEST' || !Number.isSafeInteger(row.configuration_revision)) throw invalid();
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
  /** The first agent this person can open that covers the work item's business, or null. */
  async workAgent(instanceId: string, channel: MyAgentChannel): Promise<string | null> {
    if (channel !== 'web' && channel !== 'h5') throw invalid();
    const row = await this.transport.request('/release-center/work-agent?instance_id=' + platformId(instanceId) + '&channel=' + channel);
    if (!row || typeof row !== 'object' || Array.isArray(row) || !('agent_id' in row)) throw workAgentError();
    const agent = (row as { agent_id: unknown }).agent_id;
    return agent === null ? null : platformId(agent as string);
  }
}

const workAgentError = () => new DataError('validation', '处理这条工单的智能体回执无效');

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
