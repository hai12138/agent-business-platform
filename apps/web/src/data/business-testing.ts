import type { AgentAssemblyClient, AgentDraft, FrozenAgentVersion } from './agent-assembly';
import type { AgentRuntimeTestClient } from './agent-runtime-test';
import type { BusinessVersion } from './business-modeling-contract';
import type { BusinessPublicationItem, BusinessTestPublicationClient } from './business-test-publication';
import { existingAgentsWithBusiness } from './generate-agent';
import type { RuntimeActionName } from './workflow-runtime-contract';

export type BusinessTestStatus = 'unpublished' | 'partial' | 'published' | 'agent_tested';
export const BUSINESS_TEST_STATUS_TEXT: Record<BusinessTestStatus, string> = {
  unpublished: '未发布', partial: '部分发布', published: '已发布', agent_tested: '智能体已测试',
};

/** published / total are capability counts of the newest frozen version. */
export function businessTestStatus(input: { total: number; published: number; agentTested: boolean }): BusinessTestStatus {
  if (input.published <= 0) return 'unpublished';
  if (input.published < input.total) return 'partial';
  return input.agentTested ? 'agent_tested' : 'published';
}

export type AgentTestState = 'not_configured' | 'not_passed' | 'passed' | 'changed';
export const AGENT_TEST_STATE_TEXT: Record<AgentTestState, string> = {
  not_configured: '未配置测试入口', not_passed: '尚未通过对话测试', passed: '对话测试已通过', changed: '配置已变化，需重新测试',
};

export interface AgentTestSummary {
  agentId: string; name: string; latestVersion?: FrozenAgentVersion; configured: boolean; availabilityEnabled: boolean; state: AgentTestState;
}

export async function summarizeAgentTest(agent: AgentDraft, versions: readonly FrozenAgentVersion[], client: Pick<AgentRuntimeTestClient, 'configuration' | 'availability'>): Promise<AgentTestSummary> {
  const latest = [...versions].sort((a, b) => b.revision - a.revision)[0];
  const base = { agentId: agent.id, name: agent.configuration.name, latestVersion: latest };
  if (!latest) return { ...base, configured: false, availabilityEnabled: false, state: 'not_configured' };
  const configuration = await client.configuration(latest).catch(() => null);
  if (!configuration) return { ...base, configured: false, availabilityEnabled: false, state: 'not_configured' };
  const availability = await client.availability(configuration).catch(() => null);
  if (!availability) return { ...base, configured: true, availabilityEnabled: false, state: 'not_passed' };
  return { ...base, configured: true, availabilityEnabled: availability.enabled, state: availability.matches ? 'passed' : 'changed' };
}

export interface CapabilityResultRow {
  capabilityId: string; name: string; kind: 'Query' | 'Action'; published: boolean; enabled: boolean;
  testId: string | null; publishedAt: string | null; operation: string | null;
  /** The publication mapping's exact step and action of a task-action capability. */
  nodeId?: string | null; taskAction?: RuntimeActionName | null;
}
/** One row per capability of the version; the publication list only proves passed tests. */
export function capabilityResults(version: BusinessVersion, items: readonly BusinessPublicationItem[]): CapabilityResultRow[] {
  return version.blueprint.capabilities.map(declaration => {
    const hit = items.find(item => item.candidate.mapping.capability_id === declaration.id);
    return {
      capabilityId: declaration.id, name: declaration.name, kind: declaration.kind === 'Query' ? 'Query' : 'Action', published: !!hit,
      enabled: !!hit?.publication.enabled, testId: hit?.publication.test_id ?? null, publishedAt: hit?.publication.published_at ?? null, operation: hit?.candidate.mapping.operation ?? null,
      nodeId: hit?.candidate.mapping.node_id ?? null, taskAction: hit?.candidate.mapping.task_action ?? null,
    };
  });
}

export interface BusinessTestingRow {
  id: string; name: string; latest?: { id: string; revision: number; frozenAt: string }; total: number; published: number; passed: number;
  agentCount: number; agentTested: boolean; status: BusinessTestStatus;
}
export interface BusinessTestingDeps {
  versions(businessId: string): Promise<BusinessVersion[]>;
  publications: Pick<BusinessTestPublicationClient, 'list'>;
  agents: AgentDraft[];
  agentVersions: Record<string, FrozenAgentVersion[]>;
  agentTests: Record<string, AgentTestSummary>;
}

export const newestVersion = (versions: readonly BusinessVersion[]): BusinessVersion | undefined => [...versions].sort((a, b) => b.revision - a.revision)[0];

export async function loadBusinessTestingRow(business: { id: string; name: string }, deps: BusinessTestingDeps): Promise<BusinessTestingRow> {
  const version = newestVersion(await deps.versions(business.id));
  if (!version) return { id: business.id, name: business.name, total: 0, published: 0, passed: 0, agentCount: 0, agentTested: false, status: 'unpublished' };
  const items = await deps.publications.list(version).catch(() => []);
  const rows = capabilityResults(version, items);
  const ids = new Set(items.filter(item => item.publication.enabled).map(item => item.publication.id));
  const related = existingAgentsWithBusiness(deps.agents, deps.agentVersions, ids, business.id);
  const tested = related.some(agent => deps.agentTests[agent.id]?.state === 'passed');
  const published = rows.filter(row => row.published && row.enabled).length;
  return {
    id: business.id, name: business.name, latest: { id: version.id, revision: version.revision, frozenAt: version.frozen_at },
    total: rows.length, published, passed: rows.filter(row => row.published).length, agentCount: related.length, agentTested: tested,
    status: businessTestStatus({ total: rows.length, published, agentTested: tested }),
  };
}

export async function loadAgentTestFacts(agents: AgentAssemblyClient, tests: Pick<AgentRuntimeTestClient, 'configuration' | 'availability'>) {
  const list = await agents.list().catch(() => [] as AgentDraft[]);
  const agentVersions = Object.fromEntries(await Promise.all(list.map(async agent => [agent.id, await agents.versions(agent.id).catch(() => [] as FrozenAgentVersion[])] as const)));
  const agentTests = Object.fromEntries(await Promise.all(list.map(async agent => [agent.id, await summarizeAgentTest(agent, agentVersions[agent.id], tests)] as const)));
  return { agents: list, agentVersions, agentTests };
}

export function matchesBusinessQuery(row: { name: string; id: string }, query: string): boolean {
  const text = query.trim().toLowerCase();
  return !text || (row.name + ' ' + row.id).toLowerCase().includes(text);
}
