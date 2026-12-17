import { describe, expect, it, vi } from 'vitest';
import {
  CLASS_ORDER, DISCLOSURE, FailureDiagnosisClient, StopError, applyFailureRepair, decodeDiagnosis, diagnosisRequestError, environmentOnly,
  groupFailures, hasFailure, loadEntries, mapCases, preparationEntries, saveEntries, RELAXED_TEXT, type DiagnosisReadback, type RepairDeps, type RepairReport,
} from './failure-repair';
import type { EvaluationCategory, EvaluationReadback } from './routing-evaluation';
import { preparationCode } from './routing-preparation';

const u = (n: number) => 'a8100000-0000-4000-8000-' + String(n).padStart(12, '0');
const readback = (categories: EvaluationCategory[], state: 'completed' | 'running' = 'completed'): EvaluationReadback => ({
  run: { id: u(1), configurationId: u(2), channel: 'web', cases: categories.map((_, i) => ({ utterance: 'u' + i, expectedPublicationId: u(10 + i) })), createdAt: '2026-11-11T00:00:00Z' }, state,
  results: categories.map((category, i) => ({ caseIndex: i, verdict: category === 'passed' ? 'passed' : category === 'error' ? 'error' : 'failed', outcome: null, selectedPublicationIds: [], errorCode: null, presentedPublicationIds: [], category })),
  summary: { total: categories.length, passed: categories.filter(c => c === 'passed').length, failed: 0, error: 0, pending: 0, byCapability: [], negatives: { total: 0, passed: 0 } },
});
const entries = (...codes: string[]) => codes.map((code, case_index) => ({ case_index, code }));

describe('preparation codes', () => {
  it('maps preparation outcomes to closed codes per expected capability', () => {
    const cases = [{ utterance: 'a', expectedPublicationId: u(10) }, { utterance: 'b', expectedPublicationId: u(11) }, { utterance: 'c', expectedPublicationId: null }];
    expect(preparationEntries(cases, [{ publicationId: u(10), reason: 'x', code: 'action_not_offered' }])).toEqual(entries('action_not_offered', 'prepared', 'prepared'));
    expect(preparationEntries(cases, [{ publicationId: u(11), reason: 'x' }])[1].code).toBe('environment');
  });
  it('derives step_unreachable, intervention:<code> and environment from preparation errors', () => {
    expect(preparationCode(Object.assign(new Error('x'), { interventionCode: 'assignee_missing' }))).toBe('intervention:assignee_missing');
    expect(preparationCode(new Error('测试流程已结束，没有走到「初试」。'))).toBe('step_unreachable');
    expect(preparationCode(new Error('连接失败，请检查服务后重试'))).toBe('environment');
  });
  it('keeps the codes per run in session storage and falls back to environment after a reload without them', () => {
    const memory = new Map<string, string>();
    const storage = { setItem: (k: string, v: string) => { memory.set(k, v); }, getItem: (k: string) => memory.get(k) ?? null };
    saveEntries(u(1), entries('prepared', 'step_unreachable'), storage);
    expect(loadEntries(u(1), 2, storage)).toEqual(entries('prepared', 'step_unreachable'));
    expect(loadEntries(u(9), 2, storage)).toEqual(entries('environment', 'environment'));
    memory.set('routing-preparation:' + u(8), '[{"case_index":0,"code":"nonsense"}]');
    expect(loadEntries(u(8), 1, storage)).toEqual(entries('environment'));
  });
});

describe('grouping and enablement', () => {
  it('groups by the platform view before a diagnosis and by the diagnosed class after it', () => {
    const run = readback(['passed', 'not_recognized', 'capability_unavailable', 'capability_unavailable', 'error']);
    const before = groupFailures(run, undefined, entries('prepared', 'prepared', 'action_not_offered', 'environment', 'environment'));
    expect(before.flow.map(r => r.caseIndex)).toEqual([2]);
    expect(before.environment.map(r => r.caseIndex)).toEqual([3, 4]);
    expect(before.instruction.map(r => r.caseIndex)).toEqual([1]);
    const diagnosis = { state: 'completed', cases: [{ caseIndex: 1, klass: 'corpus', reason: 'r' }] } as DiagnosisReadback;
    expect(groupFailures(run, diagnosis, entries('prepared', 'prepared', 'action_not_offered', 'environment', 'environment')).corpus.map(r => r.caseIndex)).toEqual([1]);
    expect(CLASS_ORDER).toEqual(['corpus', 'instruction', 'capability', 'flow', 'environment']);
  });
  it('enables the repair for any failure and switches to rerun-only when only environment problems remain', () => {
    expect(hasFailure(readback(['passed', 'passed']))).toBe(false);
    expect(hasFailure(readback(['not_recognized'], 'running'))).toBe(false);
    expect(hasFailure(readback(['passed', 'error']))).toBe(true);
    expect(environmentOnly(readback(['passed', 'error', 'capability_unavailable']), entries('prepared', 'environment', 'environment'))).toBe(true);
    expect(environmentOnly(readback(['error', 'not_recognized']), entries('environment', 'prepared'))).toBe(false);
    expect(environmentOnly(readback(['capability_unavailable']), entries('step_unreachable'))).toBe(false);
  });
  it('states the cost and the automatic steps before the click', () => {
    for (const part of ['业务分析模型诊断', '费用', '新业务版本', '一键发布全部能力', '自动终止', '智能体新版本', '每条用例一次调用']) expect(DISCLOSURE).toContain(part);
  });
});

describe('case mapping', () => {
  const cases = [{ utterance: '甲', expectedPublicationId: u(10) }, { utterance: '乙', expectedPublicationId: u(11) }, { utterance: '丙', expectedPublicationId: null }];
  it('replaces corpus cases, marks rewritten_from and maps every expected id by capability to the new publication', () => {
    const mapping = new Map([[u(10), u(20)], [u(11), u(21)]]);
    const mapped = mapCases(cases, [{ caseIndex: 1, utterance: '乙乙', expectedPublicationId: u(11), reason: 'r' }], mapping);
    expect(mapped).toEqual([{ utterance: '甲', expectedPublicationId: u(20) }, { utterance: '乙乙', expectedPublicationId: u(21), rewrittenFrom: '乙' }, { utterance: '丙', expectedPublicationId: null }]);
  });
  it('keeps ids without a mapping, allows a rewrite to expect no capability and keeps earlier marks', () => {
    const mapped = mapCases([{ utterance: '甲', expectedPublicationId: u(10), rewrittenFrom: '原' }, cases[1]], [{ caseIndex: 1, utterance: '乙乙', expectedPublicationId: null, reason: 'r' }], new Map());
    expect(mapped).toEqual([{ utterance: '甲', expectedPublicationId: u(10), rewrittenFrom: '原' }, { utterance: '乙乙', expectedPublicationId: null, rewrittenFrom: '乙' }]);
  });
  it('keeps each case\'s supplement and source, rewritten or not, and never carries a retest index over', () => {
    const rich = [{ utterance: '甲', expectedPublicationId: u(10), followUp: '「审批」这一步我要批准', source: 'published_example' as const, sourceCaseIndex: 3 }, { utterance: '乙', expectedPublicationId: u(11), followUp: '我要提交' }];
    const mapped = mapCases(rich, [{ caseIndex: 1, utterance: '乙乙', expectedPublicationId: u(11), reason: 'r' }], new Map([[u(10), u(20)], [u(11), u(21)]]));
    expect(mapped).toEqual([
      { utterance: '甲', expectedPublicationId: u(20), followUp: '「审批」这一步我要批准', source: 'published_example' },
      { utterance: '乙乙', expectedPublicationId: u(21), followUp: '我要提交', rewrittenFrom: '乙' },
    ]);
  });
  it('keeps 问数 expectations on untouched and rewritten cases', () => {
    const qa = [{ utterance: '上海一厂多少台', expectedPublicationId: null, expectedDataQaModelId: u(30) }, { utterance: '设备几台', expectedPublicationId: null, expectedDataQaModelId: u(30) }];
    const mapped = mapCases(qa, [{ caseIndex: 1, utterance: '在用设备有多少台', expectedPublicationId: null, reason: 'r', expectedDataQaModelId: u(30) }], new Map([[u(30), u(99)]]));
    expect(mapped).toEqual([{ utterance: '上海一厂多少台', expectedPublicationId: null, expectedDataQaModelId: u(30) }, { utterance: '在用设备有多少台', expectedPublicationId: null, expectedDataQaModelId: u(30), rewrittenFrom: '设备几台' }]);
  });
});

describe('diagnosis client', () => {
  it('requests with closed codes and decodes classes, fixes and platform classes', async () => {
    const diagnosis = { id: u(5), run_id: u(1) };
    const result = { cases: [{ case_index: 1, class: 'corpus', reason: 'r' }, { case_index: 2, class: 'flow', reason: '平台' }], corpus_fixes: [{ case_index: 1, utterance: '新', expected_publication_id: null, reason: 'r' }], instruction: null, capability_fixes: [{ publication_id: u(10), description: 'd' }], flow_request: '请改', error_code: null };
    const transport = { request: vi.fn(async (path: string) => path.endsWith('/diagnoses') ? diagnosis : { diagnosis, state: 'completed', result }) };
    const client = new FailureDiagnosisClient(transport);
    expect(await client.request(u(1), 'k:1', entries('prepared'))).toEqual({ id: u(5) });
    expect(transport.request).toHaveBeenCalledWith('/routing-evaluations/' + u(1) + '/diagnoses', 'POST', { idempotency_key: 'k:1', preparation: entries('prepared') });
    const read = await client.read(u(5), u(1));
    expect(read.cases.map(c => c.klass)).toEqual(['corpus', 'flow']);
    expect(read).toMatchObject({ flowRequest: '请改', capabilityFixes: [{ publicationId: u(10) }], corpusFixes: [{ caseIndex: 1, expectedPublicationId: null }] });
    await expect(client.request(u(1), 'k', entries('bogus'))).rejects.toThrow();
    await expect(client.read(u(5), u(2))).rejects.toThrow();
    expect(() => decodeDiagnosis({ diagnosis, state: 'completed', result: null })).toThrow();
    expect(diagnosisRequestError(Object.assign(new Error('x'), { reasonCode: 'failure_diagnosis_in_progress' }))).toContain('已有一次诊断正在进行');
    // the retest before the diagnosis is a test run: its refusal is named, an unknown one stays generic
    expect(diagnosisRequestError(Object.assign(new Error('x'), { reasonCode: 'routing_evaluation_in_progress' }))).toContain('已有一次自动测试正在进行');
    expect(diagnosisRequestError(new Error('x'))).toBe('失败诊断未能提交，请稍后重试');
  });
});

describe('applying a repair', () => {
  const base = (patch: Partial<DiagnosisReadback>): DiagnosisReadback => ({ id: u(5), runId: u(1), state: 'completed', errorCode: null, cases: [], corpusFixes: [], instruction: null, capabilityFixes: [], flowRequest: null, ...patch });
  type Fakes = { [K in keyof RepairDeps]: RepairDeps[K] extends (...args: never[]) => unknown ? ReturnType<typeof vi.fn> & RepairDeps[K] : RepairDeps[K] };
  const deps = (): Fakes => ({
    wizardLink: '/businesses/b', isConversationOwner: vi.fn(async () => true), sendFlow: vi.fn(async () => ({ kind: 'changed' as const })),
    capabilityExists: vi.fn(async (id: string) => id !== u(99)), saveCapabilityDescriptions: vi.fn(async (fixes: readonly unknown[]) => fixes.length),
    readiness: vi.fn(async () => ({ ready: true, gaps: [] })), freezeBusiness: vi.fn(async () => 'bv2'), publishAll: vi.fn(async () => new Map([[u(10), u(20)]])),
    terminateLeftovers: vi.fn(async () => undefined), updateAgent: vi.fn(async () => ({ draft: { id: 'd' }, version: { id: 'v' }, configuration: { id: 'c' } }) as never),
    relaxedRules: vi.fn(async () => [] as string[]), restoreDraft: vi.fn(async () => undefined),
  }) as unknown as Fakes;
  const input = (diagnosis: DiagnosisReadback) => ({ diagnosis, cases: [{ utterance: '甲', expectedPublicationId: u(10) }], currentCapabilities: new Set([u(10)]) });
  const format = (reason: unknown) => (reason as Error).message;
  const order = (d: Fakes) => ['sendFlow', 'saveCapabilityDescriptions', 'readiness', 'freezeBusiness', 'publishAll', 'terminateLeftovers', 'updateAgent'].filter(key => (d as unknown as Record<string, ReturnType<typeof vi.fn>>)[key].mock.calls.length);

  it('runs flow, capabilities, readiness, freeze, publish, cleanup and agent in order, then maps the cases', async () => {
    const d = deps(), reports: RepairReport[] = [];
    const progress = await applyFailureRepair(d, input(base({ flowRequest: '请改', instruction: '新说明', capabilityFixes: [{ publicationId: u(10), description: '新描述' }] })), {}, r => reports.push(r), format);
    expect(order(d)).toEqual(['sendFlow', 'saveCapabilityDescriptions', 'readiness', 'freezeBusiness', 'publishAll', 'terminateLeftovers', 'updateAgent']);
    expect(d.updateAgent).toHaveBeenCalledWith('新说明', new Map([[u(10), u(20)]]));
    expect(progress.cases).toEqual([{ utterance: '甲', expectedPublicationId: u(20) }]);
    expect(reports.filter(r => r.ok).map(r => r.step)).toEqual(['flow', 'capabilities', 'readiness', 'freeze', 'publish', 'cleanup', 'agent', 'cases']);
  });
  it('a flow change that relaxes a business rule is undone and nothing is frozen, published or switched', async () => {
    const d = deps(), reports: RepairReport[] = [];
    d.relaxedRules.mockResolvedValue(['「发票」由必填改为可选', '「签收单」由必填改为可选']);
    const failed = await applyFailureRepair(d, input(base({ flowRequest: '把附件改为可选', instruction: '新说明' })), {}, r => reports.push(r), format).catch(reason => reason);
    expect(failed).toBeInstanceOf(StopError);
    expect(failed.message).toContain(RELAXED_TEXT + '「发票」由必填改为可选；「签收单」由必填改为可选');
    expect(failed.message).toContain('业务草稿已恢复为修复前的内容');
    expect(d.restoreDraft).toHaveBeenCalledTimes(1);
    expect(order(d)).toEqual(['sendFlow']);
    expect(reports).toEqual([expect.objectContaining({ step: 'flow', ok: false })]);
  });
  it('instruction-only skips the business steps and corpus-only touches nothing but the cases', async () => {
    const only = deps();
    await applyFailureRepair(only, input(base({ instruction: '新说明' })), {}, () => undefined, format);
    expect(order(only)).toEqual(['updateAgent']);
    const corpus = deps();
    const progress = await applyFailureRepair(corpus, input(base({ corpusFixes: [{ caseIndex: 0, utterance: '改', expectedPublicationId: u(10), reason: 'r' }] })), {}, () => undefined, format);
    expect(order(corpus)).toEqual([]);
    expect(progress.cases).toEqual([{ utterance: '改', expectedPublicationId: u(10), rewrittenFrom: '甲' }]);
  });
  it('skips capabilities that no longer exist and reports them', async () => {
    const d = deps(), reports: RepairReport[] = [];
    await applyFailureRepair(d, input(base({ capabilityFixes: [{ publicationId: u(10), description: 'a' }, { publicationId: u(99), description: 'b' }] })), {}, r => reports.push(r), format);
    expect(d.saveCapabilityDescriptions).toHaveBeenCalledWith([{ publicationId: u(10), description: 'a' }]);
    expect(reports.find(r => r.skipped)?.skipped).toEqual([u(99)]);
  });
  it('stops when the tester does not own the analyst conversation, and resumes at that step', async () => {
    const d = deps();
    d.isConversationOwner.mockResolvedValueOnce(false);
    const progress = {};
    const diagnosis = base({ flowRequest: '请改' });
    await expect(applyFailureRepair(d, input(diagnosis), progress, () => undefined, format)).rejects.toMatchObject({ message: '需要由业务分析对话的创建人执行流程修复', link: { href: '/businesses/b' } });
    expect(d.sendFlow).not.toHaveBeenCalled();
    await applyFailureRepair(d, input(diagnosis), progress, () => undefined, format);
    expect(d.sendFlow).toHaveBeenCalledTimes(1);
  });
  it('stops on a clarification, shows the question and links to the wizard', async () => {
    const d = deps();
    d.sendFlow.mockResolvedValueOnce({ kind: 'question', question: '请问谁审批？' });
    await expect(applyFailureRepair(d, input(base({ flowRequest: '请改' })), {}, () => undefined, format)).rejects.toMatchObject({ message: '业务分析追问：请问谁审批？', link: { label: '到向导回答' } });
    expect(d.readiness).not.toHaveBeenCalled();
  });
  it('stops when the business is not ready and lists the gaps; resuming does not repeat the flow or capability steps', async () => {
    const d = deps();
    d.readiness.mockResolvedValueOnce({ ready: false, gaps: ['缺少角色', '缺少动作'] });
    const progress = {};
    const diagnosis = base({ flowRequest: '请改', capabilityFixes: [{ publicationId: u(10), description: 'd' }] });
    await expect(applyFailureRepair(d, input(diagnosis), progress, () => undefined, format)).rejects.toMatchObject({ message: '业务尚未就绪：缺少角色；缺少动作' });
    expect(d.freezeBusiness).not.toHaveBeenCalled();
    await applyFailureRepair(d, input(diagnosis), progress, () => undefined, format);
    expect(d.sendFlow).toHaveBeenCalledTimes(1);
    expect(d.saveCapabilityDescriptions).toHaveBeenCalledTimes(1);
    expect(d.freezeBusiness).toHaveBeenCalledTimes(1);
  });
  it('stops on an ambiguous publish mapping and resumes from publish without freezing again', async () => {
    const d = deps();
    d.publishAll.mockRejectedValueOnce(new StopError('部分操作无法唯一确定对应的人工步骤，请到一键发布页选择后继续', { href: '/testing/businesses/b', label: '去选择' }));
    const progress = {};
    const diagnosis = base({ flowRequest: '请改' });
    await expect(applyFailureRepair(d, input(diagnosis), progress, () => undefined, format)).rejects.toBeInstanceOf(StopError);
    await applyFailureRepair(d, input(diagnosis), progress, () => undefined, format);
    expect(d.freezeBusiness).toHaveBeenCalledTimes(1);
    expect(d.publishAll).toHaveBeenCalledTimes(2);
    expect(d.terminateLeftovers).toHaveBeenCalledTimes(1);
  });
  it('does not touch the published business when the flow answer changed nothing and no instruction exists', async () => {
    const d = deps();
    d.sendFlow.mockResolvedValueOnce({ kind: 'unchanged' });
    const progress = await applyFailureRepair(d, input(base({ flowRequest: '请改' })), {}, () => undefined, format);
    expect(order(d)).toEqual(['sendFlow']);
    expect(progress.cases).toBeDefined();
  });
});
