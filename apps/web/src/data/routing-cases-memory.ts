import type { FrozenAgentVersion } from './agent-assembly';
import type { AgentTestConfiguration } from './agent-runtime-test';
import type { EvaluationCase, EvaluationListItem } from './routing-evaluation';

/** A capability keeps its id across the versions of its business; its publication does not. */
const key = (item: { business_id: string; capability_id: string }) => item.business_id + ':' + item.capability_id;

/** Cases of one agent version carried to another: each expected publication follows its capability; a case whose
 * capability (or 问数 model) the target no longer has is dropped and counted. Supplements and sources are kept. */
export function remapCases(cases: readonly EvaluationCase[], from: FrozenAgentVersion, to: FrozenAgentVersion): { cases: EvaluationCase[]; dropped: number } {
  const capabilityOf = new Map(from.capabilities.map(item => [item.publication_id, key(item)]));
  const publicationOf = new Map(to.capabilities.map(item => [key(item), item.publication_id]));
  const models = new Set(to.configuration.data_qa_models ?? []);
  const kept: EvaluationCase[] = [];
  let dropped = 0;
  for (const item of cases) {
    const rest: EvaluationCase = { ...item };
    delete rest.sourceCaseIndex;
    if (item.expectedDataQaModelId) {
      if (models.has(item.expectedDataQaModelId)) kept.push(rest); else dropped += 1;
      continue;
    }
    if (item.expectedPublicationId === null) { kept.push(rest); continue; }
    const capability = capabilityOf.get(item.expectedPublicationId);
    const target = capability ? publicationOf.get(capability) : (to.capabilities.some(entry => entry.publication_id === item.expectedPublicationId) ? item.expectedPublicationId : undefined);
    if (target) kept.push({ ...rest, expectedPublicationId: target }); else dropped += 1;
  }
  return { cases: kept, dropped };
}

export interface CaseMemoryDeps {
  versions(agentId: string): Promise<FrozenAgentVersion[]>;
  configuration(version: FrozenAgentVersion): Promise<AgentTestConfiguration | null>;
  runs(configuration: AgentTestConfiguration): Promise<EvaluationListItem[]>;
}
export interface RememberedCases { cases: EvaluationCase[]; createdAt: string; dropped: number; fromRevision: number }
const SEARCHED_VERSIONS = 5;

/** The cases of the latest ordinary run (not a retest) of this agent, on this version or the nearest earlier ones,
 * carried to this version. The case table opens with them instead of the default seed cases. */
export async function latestCases(deps: CaseMemoryDeps, current: FrozenAgentVersion): Promise<RememberedCases | undefined> {
  const versions = (await deps.versions(current.agent_id)).filter(item => item.revision <= current.revision).sort((a, b) => b.revision - a.revision).slice(0, SEARCHED_VERSIONS);
  for (const version of versions) {
    const configuration = await deps.configuration(version).catch(() => null);
    if (!configuration) continue;
    const ordinary = (await deps.runs(configuration).catch(() => [])).filter(item => item.run.purpose !== 'retest').sort((a, b) => b.run.createdAt.localeCompare(a.run.createdAt));
    const latest = ordinary[0];
    if (!latest) continue;
    const carried = remapCases(latest.run.cases, version, current);
    if (!carried.cases.length) continue;
    return { ...carried, createdAt: latest.run.createdAt, fromRevision: version.revision };
  }
  return undefined;
}
