import type { FrozenAgentVersion } from './agent-assembly';
import { effectiveVerdict, type EvaluationReadback, type RepairRollbackResult } from './routing-evaluation';

export interface RepairSourceView { diagnosisId: string; baseRunId: string; baseAgentVersionId: string; inferred: boolean }
export interface UndoDeps {
  versions(agentId: string): Promise<FrozenAgentVersion[]>;
  rollback(runId: string, baseAgentVersionId: string, key: string): Promise<RepairRollbackResult>;
  /** The business draft back to that frozen version's blueprint; false when it already was. */
  restoreDraft(businessId: string, businessVersionId: string): Promise<boolean>;
}
export interface UndoOutcome { rollback: RepairRollbackResult; restoredBusinesses: number }

const businessVersions = (version: FrozenAgentVersion) => new Map(version.capabilities.map(item => [item.business_id, item.business_version_id]));

/** A one-click repair undone completely: the agent back to its version before the repair, and the draft of every
 * business whose version the repair changed back to the blueprint that version was tested on. */
export async function undoRepair(deps: UndoDeps, run: { id: string; agentVersionId: string }, agentId: string, baseAgentVersionId: string): Promise<UndoOutcome> {
  const versions = await deps.versions(agentId);
  const base = versions.find(item => item.id === baseAgentVersionId), repaired = versions.find(item => item.id === run.agentVersionId);
  if (!base || !repaired) throw new Error('没有找到修复前后的智能体版本');
  const rollback = await deps.rollback(run.id, baseAgentVersionId, 'repair-rollback:' + run.id);
  const before = businessVersions(base), after = businessVersions(repaired);
  let restoredBusinesses = 0;
  for (const [businessId, versionId] of before) {
    if (after.get(businessId) !== versionId && await deps.restoreDraft(businessId, versionId)) restoredBusinesses += 1;
  }
  return { rollback, restoredBusinesses };
}

const passing = (readback: EvaluationReadback) => new Set(readback.results.filter(item => ['passed', 'passed_after_follow_up', 'manual_passed'].includes(effectiveVerdict(item))).map(item => item.caseIndex));

/** The repair made things worse: fewer cases pass after it than before it, on the same cases. */
export function regression(before: EvaluationReadback, after: EvaluationReadback): { before: number; after: number; lost: number[] } | undefined {
  const was = passing(before), now = passing(after);
  const lost = [...was].filter(index => !now.has(index)).sort((a, b) => a - b);
  return now.size < was.size ? { before: was.size, after: now.size, lost } : undefined;
}
