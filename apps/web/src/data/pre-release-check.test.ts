import { describe, expect, it } from 'vitest';
import type { AgentTestReadback } from './agent-runtime-test';
import { automaticTestRow, checklist, evidenceInput, evidenceRow } from './pre-release-check';
import type { EvaluationListItem, RoutingGateView } from './routing-evaluation';

const P1 = 'p1', P2 = 'p2';
const gate = (over: Partial<RoutingGateView> = {}): RoutingGateView => ({ passed: true, ratePercent: 95, uncoveredPublicationIds: [], hasNegative: true, manualPassed: 0, ...over });
const run = (over: { state?: string; gate?: RoutingGateView | undefined } = {}) => ({ state: over.state ?? 'completed', gate: 'gate' in over ? over.gate : gate() }) as unknown as Pick<EvaluationListItem, 'state' | 'gate'>;
const test = (over: Partial<AgentTestReadback>) => ({ state: 'passed', matches: true, resultId: 'r', ...over }) as unknown as AgentTestReadback;

describe('pre-release checklist', () => {
  it('shows row 1 from the server gate only, with the three Chinese failure reasons', () => {
    expect(automaticTestRow(null)).toEqual({ state: 'none', text: '未运行' });
    expect(automaticTestRow(run({ state: 'running' })).state).toBe('running');
    expect(automaticTestRow(run())).toEqual({ state: 'ok', text: '已通过（通过率 95%）' });
    expect(automaticTestRow(run({ gate: gate({ passed: false, ratePercent: 80 }) })).text).toBe('未通过：通过率 80%（需 ≥ 90%）');
    expect(automaticTestRow(run({ gate: gate({ passed: false, uncoveredPublicationIds: [P1, P2] }) }), id => ({ p1: '发起', p2: '查询' })[id] ?? id).text).toBe('未通过：有能力缺少正例：发起、查询');
    expect(automaticTestRow(run({ gate: gate({ passed: false, hasNegative: false }) })).text).toBe('未通过：缺少反例');
    expect(automaticTestRow(run({ gate: undefined })).state).toBe('bad');
  });
  it('says a carried test is an earlier revision\'s, and keeps the server\'s failure reasons', () => {
    const carried = (over: Partial<RoutingGateView> = {}) => ({ state: 'completed' as const, gate: gate(over), carriedFromRevision: 7 });
    expect(automaticTestRow(carried())).toEqual({ state: 'ok', text: '已通过（沿用修订 7 的自动测试，两版只差渠道）' });
    expect(automaticTestRow(carried({ passed: false, ratePercent: 80 })).text).toBe('未通过：通过率 80%（需 ≥ 90%）');
    expect(checklist({ run: carried(), test: test({}), queryName: 'q', availabilityEnabled: true, availabilityMatches: true }).canRelease).toBe(true);
  });
  it('shows the evidence states and the agent reason of a failed one', () => {
    expect(evidenceRow(null, true).text).toBe('尚无发布测试证据');
    expect(evidenceRow(null, false).text).toBe('该智能体没有查询能力，无法生成发布证据');
    expect(evidenceRow(test({}), true).state).toBe('ok');
    expect(evidenceRow(test({ matches: false }), true).state).toBe('bad');
    expect(evidenceRow(test({ state: 'routing' }), true).state).toBe('running');
    expect(evidenceRow(test({ state: 'routing_completed', resultId: undefined, session: { runStatus: 'completed', reply: '请问哪一条？' } }), true).text).toContain('请问哪一条？');
  });
  it('generates the evidence input from the first query capability name', () => {
    expect(evidenceInput('测试业务进度')).toBe('请查询「测试业务进度」的最新进度');
  });
  it('enables each action only when its predecessors allow it', () => {
    const base = { run: run(), test: null, availabilityEnabled: false, availabilityMatches: false, queryName: '进度' };
    expect(checklist(base)).toMatchObject({ canGenerate: true, canEnable: false, canRelease: false, missing: ['发布测试证据', '启用测试入口'] });
    expect(checklist({ ...base, test: test({}) })).toMatchObject({ canGenerate: false, canEnable: true, canRelease: false });
    const all = checklist({ ...base, test: test({}), availabilityEnabled: true, availabilityMatches: true });
    expect(all).toMatchObject({ canEnable: false, canRelease: true, missing: [] });
    expect(all.rows[3]).toEqual({ state: 'ok', text: '可以发布' });
    expect(checklist({ ...base, queryName: undefined })).toMatchObject({ canGenerate: false });
    expect(checklist({ ...base, run: null }).rows[3].text).toContain('自动测试通过');
  });
});
