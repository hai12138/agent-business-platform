import type { EvaluationCase, EvaluationReadback, EvaluationResult } from './routing-evaluation';

/** Retests per failed case before a failure is called stable. */
export const RETESTS_PER_CASE = 2;
export const RETEST_COST = (failed: number) => failed * RETESTS_PER_CASE;
export const UNSTABLE_NOTE = '结果不稳定，未修复';
export const ALL_UNSTABLE_TEXT = '失败用例复测后都能通过，属于结果不稳定，未做修复';

export const failedResult = (result: EvaluationResult) => result.category !== 'passed';
export const failedIndexes = (readback: Pick<EvaluationReadback, 'results'>): number[] =>
  readback.results.filter(failedResult).map(item => item.caseIndex).sort((a, b) => a - b);

/** Each failed case repeated twice; `sourceCaseIndex` maps the results back to the source run. */
export function buildRetestCases(cases: readonly EvaluationCase[], failed: readonly number[]): EvaluationCase[] {
  const result: EvaluationCase[] = [];
  for (const index of failed) {
    const source = cases[index];
    if (!source) continue;
    for (let round = 0; round < RETESTS_PER_CASE; round++) result.push({ ...source, sourceCaseIndex: index });
  }
  return result;
}

export interface RetestClassification { stable: number[]; unstable: number[] }
/** Stable = failed in the source run and in every retest of it; unstable = passed at least once. */
export function classifyRetests(source: Pick<EvaluationReadback, 'results'>, retest: Pick<EvaluationReadback, 'run' | 'results'>): RetestClassification {
  const failed = failedIndexes(source);
  const outcomes = new Map<number, boolean[]>();
  for (const result of retest.results) {
    const origin = retest.run.cases[result.caseIndex]?.sourceCaseIndex;
    if (origin === undefined) continue;
    outcomes.set(origin, [...(outcomes.get(origin) ?? []), failedResult(result)]);
  }
  const stable = failed.filter(index => { const seen = outcomes.get(index) ?? []; return seen.length >= RETESTS_PER_CASE && seen.every(Boolean); });
  return { stable, unstable: failed.filter(index => !stable.includes(index)) };
}

export interface RepairEffect {
  targets: { caseIndex: number; utterance: string; after: 'passed' | 'failed' | 'unknown' }[];
  fixed: number; total: number;
  otherChanged: number; note: string;
}
/** 修复效果: the diagnosed stable failures before and after, and the other cases' changes as noise. */
export function repairEffect(before: Pick<EvaluationReadback, 'results'>, after: Pick<EvaluationReadback, 'run' | 'results'>, targets: readonly number[], changedAgent: boolean): RepairEffect {
  const passed = (readback: Pick<EvaluationReadback, 'results'>, index: number) => { const found = readback.results.find(item => item.caseIndex === index); return found === undefined ? undefined : !failedResult(found); };
  const rows = targets.map(caseIndex => {
    const now = passed(after, caseIndex);
    return { caseIndex, utterance: after.run.cases[caseIndex]?.rewrittenFrom ?? after.run.cases[caseIndex]?.utterance ?? '', after: now === undefined ? 'unknown' as const : now ? 'passed' as const : 'failed' as const };
  });
  const others = before.results.map(item => item.caseIndex).filter(index => !targets.includes(index));
  const otherChanged = others.filter(index => { const was = passed(before, index), now = passed(after, index); return was !== undefined && now !== undefined && was !== now; }).length;
  return {
    targets: rows, fixed: rows.filter(row => row.after === 'passed').length, total: rows.length, otherChanged,
    note: changedAgent ? '其余用例的变化可能受修改影响' : '其余用例的变化属于结果波动，与本次修复无关',
  };
}
