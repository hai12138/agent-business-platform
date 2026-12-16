import { describe, expect, it } from 'vitest';
import panel from './RoutingEvaluationPanel.tsx?raw';

describe('case regeneration', () => {
  it('reads 重新生成用例 whenever the table holds cases and asks before replacing them', () => {
    expect(panel).toContain("cases.length ? '重新生成用例' : '由模型生成用例'");
    expect(panel).toContain('将用新生成的用例替换当前用例表（当前的修改会丢失），并调用{callsText}业务分析模型。');
    expect(panel).toContain("generationPlan.length > 1 ? ' ' + generationPlan.length + ' 次' : '一次'");
    expect(panel).toMatch(/onClick=\{\(\) => setRegenerateAsk\(true\)\}/);
    expect(panel).toMatch(/确认替换并生成/);
  });
  it('resets the cost confirmation after every generation outcome, so each one is confirmed again', () => {
    const resets = panel.match(/setGenerationConfirmed\(false\)/g) ?? [];
    expect(resets.length).toBeGreaterThanOrEqual(1);
    // one `finally` covers success, a stopped call and a rejected request alike
    expect(panel).toMatch(/finally \{ if \(mounted.current\) \{ setGenerating\(false\); setGenerationConfirmed\(false\); setGenerationCalls\(undefined\); \} \}/);
  });
  it('defaults to a valid generation size and explains an oversized one instead of silently disabling', () => {
    expect(panel).toContain('fittingPositives(capabilities.length, NEGATIVES_RANGE.initial)');
    expect(panel).toContain('超过 {MAX_EVALUATION_CASES} 条上限');
  });
  it('describes the real test run, not intent classification', () => {
    expect(panel).toContain('查询会真实执行，办理操作只记录、不生成待确认操作');
    expect(panel).not.toContain('做意图识别（产生费用）');
  });
  it('always clears the cleanup phase so no later button stays disabled', () => {
    expect(panel).toMatch(/finally \{\s*if \(mounted\.current\) \{ setPhase\(''\); setProgress\(undefined\); \}/);
  });
});
