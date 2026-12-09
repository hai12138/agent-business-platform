import { describe, expect, it } from 'vitest';
import { ALL_UNSTABLE_TEXT, RETEST_COST, buildRetestCases, classifyRetests, failedIndexes, repairEffect } from './retest';
import type { EvaluationCase, EvaluationReadback, EvaluationResult } from './routing-evaluation';

const result = (caseIndex: number, ok: boolean) => ({ caseIndex, category: ok ? 'passed' : 'not_recognized' }) as unknown as EvaluationResult;
const cases = (n: number): EvaluationCase[] => Array.from({ length: n }, (_, i) => ({ utterance: '用例' + i, expectedPublicationId: 'p' }));
const readback = (run: EvaluationCase[], flags: boolean[]) => ({ run: { cases: run }, results: flags.map((ok, i) => result(i, ok)) }) as unknown as EvaluationReadback;

describe('retests', () => {
  const source = readback(cases(6), [true, false, true, false, false, true]);
  it('repeats each failed case twice and keeps the source index', () => {
    expect(failedIndexes(source)).toEqual([1, 3, 4]);
    const built = buildRetestCases(source.run.cases, [1, 3, 4]);
    expect(built.map(item => item.sourceCaseIndex)).toEqual([1, 1, 3, 3, 4, 4]);
    expect(RETEST_COST(3)).toBe(6);
  });
  it('calls a failure stable only when every retest also failed', () => {
    const retest = readback(buildRetestCases(source.run.cases, [1, 3, 4]), [false, false, false, true, false, false]);
    expect(classifyRetests(source, retest)).toEqual({ stable: [1, 4], unstable: [3] });
    const allPass = readback(buildRetestCases(source.run.cases, [1, 3, 4]), [true, true, true, true, true, true]);
    expect(classifyRetests(source, allPass)).toEqual({ stable: [], unstable: [1, 3, 4] });
    expect(ALL_UNSTABLE_TEXT).toBe('失败用例复测后都能通过，属于结果不稳定，未做修复');
    expect(classifyRetests(source, readback(buildRetestCases(source.run.cases, [1]), [false, false])).unstable).toEqual([3, 4]);  // never retested: not stable
  });
  it('compares the targets and labels the other changes', () => {
    const before = source;
    const afterCases = cases(6).map((item, i) => i === 1 ? { ...item, utterance: '改写后', rewrittenFrom: '用例1' } : item);
    const after = readback(afterCases, [true, true, false, false, true, true]);
    const effect = repairEffect(before, after, [1, 4], false);
    expect(effect.targets).toEqual([{ caseIndex: 1, utterance: '用例1', after: 'passed' }, { caseIndex: 4, utterance: '用例4', after: 'passed' }]);
    expect([effect.fixed, effect.total, effect.otherChanged]).toEqual([2, 2, 1]);
    expect(effect.note).toBe('其余用例的变化属于结果波动，与本次修复无关');
    expect(repairEffect(before, after, [1, 4], true).note).toBe('其余用例的变化可能受修改影响');
  });
});

import { countsForRelease, decodeRun } from './routing-evaluation';
import { FailureDiagnosisClient } from './failure-repair';

describe('retest plumbing', () => {
  const id = 'a9010000-0000-4000-8000-000000000001';
  const row = { id, configuration_id: id, channel: 'web', created_at: 'x', purpose: 'retest', retest_of: id, cases: [{ utterance: 'q', expected_publication_id: null, source_case_index: 3 }] };
  it('keeps retest runs out of the release facts', () => {
    const run = decodeRun(row);
    expect([run.purpose, run.retestOf, run.cases[0].sourceCaseIndex]).toEqual(['retest', id, 3]);
    expect(countsForRelease(run)).toBe(false);
    expect(countsForRelease(decodeRun({ ...row, purpose: undefined, retest_of: undefined }))).toBe(true);
  });
  it('sends only the stable failures to the diagnosis', async () => {
    const calls: unknown[] = [];
    const client = new FailureDiagnosisClient({ request: async (_p: string, _m?: string, body?: unknown) => { calls.push(body); return { id, run_id: id }; } } as never);
    await client.request(id, 'k', [], [2, 5]);
    await client.request(id, 'k2', []);
    expect(calls).toEqual([{ idempotency_key: 'k', preparation: [], case_indexes: [2, 5] }, { idempotency_key: 'k2', preparation: [] }]);
  });
});
