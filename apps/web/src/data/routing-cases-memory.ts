import type { FrozenAgentVersion } from './agent-assembly';
import type { AgentTestConfiguration } from './agent-runtime-test';
import type { EvaluationCase, EvaluationListItem, EvaluationRun } from './routing-evaluation';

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
  /** The repair a run was rerun for: its base run and agent version (absent for an ordinary run). */
  repairSource?(runId: string): Promise<{ baseRunId: string; baseAgentVersionId: string } | undefined>;
  readRun?(runId: string): Promise<EvaluationRun | undefined>;
}
export interface RememberedCases { cases: EvaluationCase[]; createdAt: string; dropped: number; fromRevision: number; fromRepairBase?: true }
const SEARCHED_VERSIONS = 5;

/** The cases of the latest ordinary run (not a retest) of this agent, on this version or the nearest earlier ones,
 * carried to this version. The case table opens with them instead of the default seed cases. */
/** What a repair changes and its rollback restores: the instruction, the publications and the 问数 models. */
const configurationSignature = (version: FrozenAgentVersion) =>
  (version.configuration.instruction ?? '') + '\u0000' + [...version.capabilities.map(item => item.publication_id), ...(version.configuration.data_qa_models ?? []).map(id => 'qa:' + id)].sort().join('|');

/** After an undone repair the latest run is the repaired one's rerun with rewritten cases: the cases of the test the
 * repair was made from are the original ones. Any failure here means "no such base" (today's behaviour applies). */
async function repairBaseCases(deps: CaseMemoryDeps, latest: EvaluationRun, version: FrozenAgentVersion, current: FrozenAgentVersion, all: readonly FrozenAgentVersion[]): Promise<RememberedCases | undefined> {
  if (!deps.repairSource || !deps.readRun) return undefined;
  try {
    const source = await deps.repairSource(latest.id);
    if (!source) return undefined;
    const base = all.find(item => item.id === source.baseAgentVersionId);
    if (!base || configurationSignature(base) !== configurationSignature(current) || configurationSignature(version) === configurationSignature(current)) return undefined;
    const run = await deps.readRun(source.baseRunId);
    if (!run) return undefined;
    const carried = remapCases(run.cases, base, current);
    return carried.cases.length ? { ...carried, createdAt: run.createdAt, fromRevision: base.revision, fromRepairBase: true } : undefined;
  } catch { return undefined; }
}

export async function latestCases(deps: CaseMemoryDeps, current: FrozenAgentVersion): Promise<RememberedCases | undefined> {
  const all = (await deps.versions(current.agent_id)).filter(item => item.revision <= current.revision).sort((a, b) => b.revision - a.revision);
  const versions = all.slice(0, SEARCHED_VERSIONS);
  for (const version of versions) {
    const configuration = await deps.configuration(version).catch(() => null);
    if (!configuration) continue;
    const ordinary = (await deps.runs(configuration).catch(() => [])).filter(item => item.run.purpose !== 'retest').sort((a, b) => b.run.createdAt.localeCompare(a.run.createdAt));
    const latest = ordinary[0];
    if (!latest) continue;
    const original = await repairBaseCases(deps, latest.run, version, current, all);
    if (original) return original;
    const carried = remapCases(latest.run.cases, version, current);
    if (!carried.cases.length) continue;
    return { ...carried, createdAt: latest.run.createdAt, fromRevision: version.revision };
  }
  return undefined;
}

export interface HistoricalSource {
  runId: string; createdAt: string; revision: number; total: number; withFollowUp: number; passed: number;
  run: EvaluationRun; version: FrozenAgentVersion;
}
/** Ordinary runs (no retests) of this agent on its latest versions up to the current one, newest first. */
export async function historicalCaseSources(deps: Pick<CaseMemoryDeps, 'versions' | 'configuration' | 'runs'>, current: FrozenAgentVersion): Promise<HistoricalSource[]> {
  const versions = (await deps.versions(current.agent_id)).filter(item => item.revision <= current.revision).sort((a, b) => b.revision - a.revision).slice(0, SEARCHED_VERSIONS);
  const found: HistoricalSource[] = [];
  for (const version of versions) {
    const configuration = await deps.configuration(version).catch(() => null);
    if (!configuration) continue;
    for (const item of (await deps.runs(configuration).catch(() => [])).filter(entry => entry.run.purpose !== 'retest')) {
      found.push({ runId: item.run.id, createdAt: item.run.createdAt, revision: version.revision, total: item.run.cases.length, withFollowUp: item.run.cases.filter(entry => entry.followUp).length, passed: item.summary?.passed ?? 0, run: item.run, version });
    }
  }
  return found.sort((a, b) => b.createdAt.localeCompare(a.createdAt));
}
export const historicalLabel = (source: HistoricalSource, time: string) =>
  time + ' · 修订 ' + source.revision + ' · ' + source.total + ' 条（' + source.withFollowUp + ' 条带补充）· 通过 ' + source.passed;
