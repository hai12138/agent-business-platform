import { describe, expect, it, vi } from 'vitest';
import type { FrozenAgentVersion } from './agent-assembly';
import type { EvaluationReadback, RepairRollbackResult } from './routing-evaluation';
import { regression, undoRepair } from './repair-undo';

const version = (id: string, businessVersion: string) => ({ id, capabilities: [{ business_id: 'b1', business_version_id: businessVersion }] }) as unknown as FrozenAgentVersion;
const rollback = { agentVersionId: 'v3', cases: [] } as unknown as RepairRollbackResult;
const readback = (verdicts: string[]) => ({ results: verdicts.map((verdict, caseIndex) => ({ caseIndex, verdict })) }) as unknown as EvaluationReadback;

describe('undoing a repair', () => {
  it('rolls the agent back and restores the draft of a business whose version the repair changed', async () => {
    const deps = { versions: vi.fn(async () => [version('v1', 'bv1'), version('v2', 'bv2')]), rollback: vi.fn(async () => rollback), restoreDraft: vi.fn(async () => true) };
    const outcome = await undoRepair(deps, { id: 'run', agentVersionId: 'v2' }, 'agent', 'v1');
    expect(deps.rollback).toHaveBeenCalledWith('run', 'v1', 'repair-rollback:run');
    expect(deps.restoreDraft).toHaveBeenCalledWith('b1', 'bv1');
    expect(outcome).toEqual({ rollback, restoredBusinesses: 1 });
  });
  it('leaves the business alone when the repair kept its version, and refuses unknown versions', async () => {
    const deps = { versions: vi.fn(async () => [version('v1', 'bv1'), version('v2', 'bv1')]), rollback: vi.fn(async () => rollback), restoreDraft: vi.fn(async () => true) };
    expect((await undoRepair(deps, { id: 'run', agentVersionId: 'v2' }, 'agent', 'v1')).restoredBusinesses).toBe(0);
    expect(deps.restoreDraft).not.toHaveBeenCalled();
    await expect(undoRepair(deps, { id: 'run', agentVersionId: 'v9' }, 'agent', 'v1')).rejects.toThrow('没有找到修复前后的智能体版本');
  });
});

describe('the acceptance gate', () => {
  it('reports fewer passing cases on the same cases as a regression, counting follow-up passes', () => {
    expect(regression(readback(['passed', 'passed_after_follow_up', 'failed']), readback(['passed', 'failed', 'failed']))).toEqual({ before: 2, after: 1, lost: [1] });
    expect(regression(readback(['passed', 'failed']), readback(['failed', 'passed']))).toBeUndefined();
    expect(regression(readback(['failed', 'failed']), readback(['passed', 'failed']))).toBeUndefined();
  });
});
