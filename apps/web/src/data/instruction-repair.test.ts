import { describe, expect, it, vi } from 'vitest';
import type { AgentConfiguration, AgentDraft, FrozenAgentVersion } from './agent-assembly';
import type { AgentTestConfiguration } from './agent-runtime-test';
import { APPLY_STEPS, InstructionRepairClient, applyRepair, canRepair, compareRuns, decodeRepair, repairErrorText, repairRequestError, type ApplyDeps, type ApplyProgress, type StepResult } from './instruction-repair';
import type { EvaluationCategory, EvaluationReadback } from './routing-evaluation';

const u = (n: number) => 'a8000000-0000-4000-8000-' + String(n).padStart(12, '0');
const readback = (categories: EvaluationCategory[], state: 'completed' | 'running' = 'completed'): EvaluationReadback => ({
  run: { id: u(1), configurationId: u(2), channel: 'web', cases: categories.map((_, index) => ({ utterance: 'u' + index, expectedPublicationId: null })), createdAt: '2026-11-11T00:00:00Z' },
  state,
  results: categories.map((category, index) => ({ caseIndex: index, verdict: category === 'passed' ? 'passed' : 'failed', outcome: null, selectedPublicationIds: [], errorCode: null, presentedPublicationIds: [], category })),
  summary: { total: categories.length, passed: categories.filter(item => item === 'passed').length, failed: 0, error: 0, pending: 0, byCapability: [], negatives: { total: 0, passed: 0 } },
});

describe('repair button rule', () => {
  it.each(['not_recognized', 'clarification', 'wrong_capability', 'negative_matched'] as const)('is enabled for a completed run with a %s failure', category => {
    expect(canRepair(readback(['passed', category]))).toBe(true);
  });
  it('is disabled without a repairable failure, for unfinished runs and without a run', () => {
    expect(canRepair(readback(['passed', 'capability_unavailable', 'error']))).toBe(false);
    expect(canRepair(readback(['passed', 'passed']))).toBe(false);
    expect(canRepair(readback(['not_recognized'], 'running'))).toBe(false);
    expect(canRepair(undefined)).toBe(false);
  });
});

describe('repair client', () => {
  const repair = { id: u(9), run_id: u(1) };
  it('requests with an idempotency key and checks the run, then decodes the readback', async () => {
    const transport = { request: vi.fn(async (path: string) => path.endsWith('/repairs') ? repair : { repair, state: 'completed', result: { instruction: '新说明', rationale: '理由', error_code: null } }) };
    const client = new InstructionRepairClient(transport);
    expect(await client.request(u(1), 'k:1')).toEqual({ id: u(9), runId: u(1) });
    expect(transport.request).toHaveBeenCalledWith('/routing-evaluations/' + u(1) + '/repairs', 'POST', { idempotency_key: 'k:1' });
    expect(await client.read(u(9), u(1))).toMatchObject({ state: 'completed', instruction: '新说明', rationale: '理由' });
    await expect(client.read(u(9), u(3))).rejects.toThrow();
    await expect(client.request(u(1), 'bad key')).rejects.toThrow();
  });
  it('validates states, results and bounds', () => {
    const base = { repair: { id: u(9), run_id: u(1) } };
    expect(decodeRepair({ ...base, state: 'pending', result: null })).toMatchObject({ state: 'pending', instruction: null });
    expect(decodeRepair({ ...base, state: 'failed', result: { error_code: 'instruction_repair_failed' } })).toMatchObject({ errorCode: 'instruction_repair_failed' });
    expect(() => decodeRepair({ ...base, state: 'completed', result: null })).toThrow();
    expect(() => decodeRepair({ ...base, state: 'completed', result: { instruction: 'x'.repeat(4001), rationale: 'r', error_code: null } })).toThrow();
    expect(() => decodeRepair({ ...base, state: 'completed', result: { instruction: '', rationale: 'r', error_code: null } })).toThrow();
    expect(() => decodeRepair({ ...base, state: 'weird', result: null })).toThrow();
  });
  it('maps codes to Chinese text', () => {
    expect(repairErrorText('instruction_repair_model_unavailable')).toContain('业务分析');
    expect(repairErrorText('unknown_code')).toBe(repairErrorText('instruction_repair_failed'));
    expect(repairRequestError(new Error('x instruction_repair_nothing_repairable y'))).toContain('没有可通过修改说明');
    expect(repairRequestError(new Error('boom'))).toBe('说明修复未能提交，请稍后重试');
  });
});

describe('applying a repair', () => {
  const config: AgentConfiguration = { name: '招聘助手', description: 'd', instruction: '旧说明', model_policy: { resource_id: u(5), version: '1' }, publication_ids: [u(6)], extra_knowledge: [], channel_intent: ['web', 'h5'], router: { mode: 'authorized_intent', ambiguous: 'clarify', no_match: 'clarify' } } as unknown as AgentConfiguration;
  const version = { id: u(10), agent_id: u(11), revision: 3, configuration: config } as unknown as FrozenAgentVersion;
  const tested = { id: u(12), policy: { access: { kind: 'users', user_ids: [u(7)] }, test_audience_user_ids: [u(7)], channels: ['web'] } } as unknown as AgentTestConfiguration;
  const draft = (revision: number, configuration = config) => ({ id: u(11), revision, configuration } as unknown as AgentDraft);
  function deps(): ApplyDeps & { calls: string[] } {
    const calls: string[] = [];
    return {
      calls,
      getDraft: vi.fn(async () => { calls.push('get'); return draft(7, { ...config, instruction: '别人改过的草稿' }); }),
      saveDraft: vi.fn(async (_id, expected, next) => { calls.push('save:' + expected); return draft(expected + 1, next); }),
      freeze: vi.fn(async (id, expected) => { calls.push('freeze:' + expected); return { ...version, id: u(20), revision: expected } as FrozenAgentVersion; }),
      configure: vi.fn(async next => { calls.push('configure:' + next.id); return { ...tested, id: u(21) } as AgentTestConfiguration; }),
    };
  }
  const format = (reason: unknown) => (reason as Error).message;

  it('replaces only the instruction on the tested version, freezes it and copies the entry policy', async () => {
    const d = deps(), results: StepResult[] = [];
    const progress = await applyRepair(d, { version, configuration: tested }, '新说明', {}, result => results.push(result), format);
    expect(d.calls).toEqual(['get', 'save:7', 'freeze:8', 'configure:' + u(20)]);
    const saved = (d.saveDraft as ReturnType<typeof vi.fn>).mock.calls[0][2] as AgentConfiguration;
    expect(saved).toEqual({ ...config, instruction: '新说明' });
    expect((d.configure as ReturnType<typeof vi.fn>).mock.calls[0][1]).toBe(tested.policy);
    expect(results.map(item => [item.step, item.ok])).toEqual([['draft', true], ['freeze', true], ['configure', true]]);
    expect(progress.configuration?.id).toBe(u(21));
    expect(APPLY_STEPS.map(item => item.step)).toEqual(['draft', 'freeze', 'configure']);
  });

  it('reports the failing step, keeps finished work and resumes without repeating it', async () => {
    const d = deps();
    (d.freeze as ReturnType<typeof vi.fn>).mockRejectedValueOnce(new Error('冻结被拒绝'));
    const progress: ApplyProgress = {}, results: StepResult[] = [];
    await expect(applyRepair(d, { version, configuration: tested }, '新说明', progress, result => results.push(result), format)).rejects.toThrow('冻结被拒绝');
    expect(results.at(-1)).toEqual({ step: 'freeze', ok: false, message: '冻结被拒绝' });
    expect(progress.draft?.revision).toBe(8);
    expect(progress.version).toBeUndefined();
    d.calls.length = 0;
    const again = await applyRepair(d, { version, configuration: tested }, '新说明', progress, () => undefined, format);
    expect(d.calls).toEqual(['freeze:8', 'configure:' + u(20)]);
    expect(again.configuration?.id).toBe(u(21));
    d.calls.length = 0;
    await applyRepair(d, { version, configuration: tested }, '新说明', progress, () => undefined, format);
    expect(d.calls).toEqual([]);
  });

  it('stops at the configure step when copying the entry fails and can resume from it', async () => {
    const d = deps();
    (d.configure as ReturnType<typeof vi.fn>).mockRejectedValueOnce(new Error('入口配置失败'));
    const progress: ApplyProgress = {};
    await expect(applyRepair(d, { version, configuration: tested }, '新说明', progress, () => undefined, format)).rejects.toThrow('入口配置失败');
    expect(progress.version?.id).toBe(u(20));
    d.calls.length = 0;
    await applyRepair(d, { version, configuration: tested }, '新说明', progress, () => undefined, format);
    expect(d.calls).toEqual(['configure:' + u(20)]);
  });
});

describe('comparison', () => {
  it('shows pass rate and category counts before and after', () => {
    const result = compareRuns(readback(['passed', 'not_recognized', 'not_recognized', 'clarification']), readback(['passed', 'passed', 'passed', 'not_recognized']));
    expect(result.before.rate).toBe(25);
    expect(result.after.rate).toBe(75);
    expect(result.before.byCategory).toMatchObject({ not_recognized: 2, clarification: 1 });
    expect(result.after.byCategory).toMatchObject({ passed: 3, not_recognized: 1 });
  });
});
