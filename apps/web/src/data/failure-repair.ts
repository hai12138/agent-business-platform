import { modelOutputErrorText } from './model-output-errors';
import { platformId } from './access';
import type { AgentDraft, FrozenAgentVersion } from './agent-assembly';
import type { AgentTestConfiguration } from './agent-runtime-test';
import { DataError } from './contracts';
import { effectiveVerdict, evaluationRequestError, type EvaluationCase, type EvaluationCategory, type EvaluationReadback, type EvaluationResult } from './routing-evaluation';

const isPassing = (result: EvaluationResult) => effectiveVerdict(result) !== 'failed' && effectiveVerdict(result) !== 'error';
import { REPAIRABLE } from './instruction-repair';
import type { UnresolvedCapability } from './routing-preparation';

interface Transport { request(path: string, method?: string, body?: unknown): Promise<unknown> }

export type FailureClass = 'corpus' | 'instruction' | 'capability' | 'flow' | 'environment';
export const CLASS_ORDER: readonly FailureClass[] = ['corpus', 'instruction', 'capability', 'flow', 'environment'];
export const CLASS_TEXT: Record<FailureClass, string> = { corpus: '测试语料', instruction: '智能体说明', capability: '能力定义', flow: '流程逻辑', environment: '环境问题' };
export const PREPARATION_CODE = /^(prepared|action_not_offered|step_unreachable|environment|intervention:[A-Za-z0-9_.-]{1,64})$/;
export interface PreparationEntry { case_index: number; code: string }
export interface DiagnosedCase { caseIndex: number; klass: FailureClass; reason: string }
export interface CorpusFix { caseIndex: number; utterance: string; expectedPublicationId: string | null; reason: string; expectedDataQaModelId?: string }
export interface CapabilityFix { publicationId: string; description: string }
export interface DiagnosisReadback {
  id: string; runId: string; state: 'pending' | 'completed' | 'failed'; errorCode: string | null; cases: DiagnosedCase[];
  corpusFixes: CorpusFix[]; instruction: string | null; capabilityFixes: CapabilityFix[]; flowRequest: string | null;
}

const invalid = () => new DataError('validation', '失败诊断返回的数据无效');
const object = (value: unknown): Record<string, unknown> => {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw invalid();
  return value as Record<string, unknown>;
};
const classes: FailureClass[] = [...CLASS_ORDER];

export function decodeDiagnosis(value: unknown): DiagnosisReadback {
  const row = object(value), diagnosis = object(row.diagnosis);
  if (row.state !== 'pending' && row.state !== 'completed' && row.state !== 'failed') throw invalid();
  const base = { id: platformId(diagnosis.id), runId: platformId(diagnosis.run_id), state: row.state as DiagnosisReadback['state'], errorCode: null as string | null, cases: [] as DiagnosedCase[], corpusFixes: [] as CorpusFix[], instruction: null as string | null, capabilityFixes: [] as CapabilityFix[], flowRequest: null as string | null };
  if (row.result === null) { if (row.state !== 'pending') throw invalid(); return base; }
  const result = object(row.result);
  const errorCode = typeof result.error_code === 'string' ? result.error_code : null;
  if ((row.state === 'failed') !== (errorCode !== null)) throw invalid();
  if (errorCode) return { ...base, errorCode };
  const list = (key: string) => { if (!Array.isArray(result[key])) throw invalid(); return result[key] as unknown[]; };
  return {
    ...base, errorCode,
    cases: list('cases').map(item => { const c = object(item); if (!Number.isInteger(c.case_index) || !classes.includes(c.class as FailureClass)) throw invalid(); return { caseIndex: Number(c.case_index), klass: c.class as FailureClass, reason: typeof c.reason === 'string' ? c.reason : '' }; }),
    corpusFixes: list('corpus_fixes').map(item => { const c = object(item); if (!Number.isInteger(c.case_index) || typeof c.utterance !== 'string' || !c.utterance.trim()) throw invalid(); return { caseIndex: Number(c.case_index), utterance: c.utterance, expectedPublicationId: c.expected_publication_id === null ? null : platformId(c.expected_publication_id), reason: typeof c.reason === 'string' ? c.reason : '', ...(c.expected_data_qa_model_id === undefined || c.expected_data_qa_model_id === null ? {} : { expectedDataQaModelId: platformId(c.expected_data_qa_model_id) }) }; }),
    instruction: typeof result.instruction === 'string' ? result.instruction : null,
    capabilityFixes: list('capability_fixes').map(item => { const c = object(item); if (typeof c.description !== 'string' || !c.description.trim()) throw invalid(); return { publicationId: platformId(c.publication_id), description: c.description }; }),
    flowRequest: typeof result.flow_request === 'string' ? result.flow_request : null,
  };
}

export class FailureDiagnosisClient {
  constructor(private readonly transport: Transport) {}
  async request(runId: string, key: string, preparation: readonly PreparationEntry[], caseIndexes?: readonly number[]): Promise<{ id: string }> {
    if (!/^[A-Za-z0-9.:-]{1,160}$/.test(key) || preparation.some(item => !PREPARATION_CODE.test(item.code))) throw invalid();
    const row = object(await this.transport.request('/routing-evaluations/' + platformId(runId) + '/diagnoses', 'POST', { idempotency_key: key, preparation, ...(caseIndexes ? { case_indexes: caseIndexes } : {}) }));
    if (platformId(row.run_id) !== runId) throw invalid();
    return { id: platformId(row.id) };
  }
  async read(id: string, runId: string): Promise<DiagnosisReadback> {
    const result = decodeDiagnosis(await this.transport.request('/failure-diagnoses/' + platformId(id)));
    if (result.id !== id || result.runId !== runId) throw invalid();
    return result;
  }
}

const ERROR_TEXT: Record<string, string> = {
  failure_diagnosis_model_unavailable: '请先在系统设置 → 模型配置中设置“业务分析”默认模型，并完成业务分析用途的批准',
  failure_diagnosis_model_changed: '业务分析模型或其批准已变化，请重新发起',
  failure_diagnosis_output_invalid: '模型给出的诊断不符合要求，请重试',
  failure_diagnosis_failed: '模型诊断失败，请稍后重试',
  failure_diagnosis_source_mismatch: '智能体或能力来源已变化，请刷新后重新发起',
  failure_diagnosis_run_incomplete: '这次自动测试尚未完成，不能诊断',
  failure_diagnosis_nothing_to_diagnose: '这次自动测试没有失败用例',
  failure_diagnosis_in_progress: '已有一次诊断正在进行，请等它完成',
  failure_diagnosis_idempotency_conflict: '这次诊断请求与之前重复但内容不同，请重新发起',
  failure_diagnosis_preparation_invalid: '待办准备记录无效，请重新运行自动测试',
};
export const diagnosisErrorText = (code: string | null) => code ? (ERROR_TEXT[code] ?? modelOutputErrorText(code) ?? ERROR_TEXT.failure_diagnosis_failed) : '';
export const diagnosisRequestError = (reason: unknown) => {
  const reasonCode = (reason as { reasonCode?: string } | null)?.reasonCode;
  if (reasonCode && reasonCode in ERROR_TEXT) return ERROR_TEXT[reasonCode];
  const message = reason instanceof Error ? reason.message : String(reason);
  const code = Object.keys(ERROR_TEXT).find(key => message.includes(key));
  if (code) return ERROR_TEXT[code];
  // The retest before the diagnosis is an ordinary test run: name its refusal instead of a generic one.
  const evaluation = evaluationRequestError(reason);
  return evaluation === '自动测试未能提交，请稍后重试' ? '失败诊断未能提交，请稍后重试' : evaluation;
};

/** Closed code per case: the preparation outcome of the expected capability, `prepared` otherwise. */
export function preparationEntries(cases: readonly EvaluationCase[], unavailable: readonly UnresolvedCapability[]): PreparationEntry[] {
  const codes = new Map(unavailable.map(item => [item.publicationId, item.code ?? 'environment']));
  return cases.map((item, index) => ({ case_index: index, code: item.expectedPublicationId ? (codes.get(item.expectedPublicationId) ?? 'prepared') : 'prepared' }));
}
const storageKey = (runId: string) => 'routing-preparation:' + runId;
const session = (): Storage | undefined => typeof sessionStorage === 'undefined' ? undefined : sessionStorage;
export function saveEntries(runId: string, entries: readonly PreparationEntry[], storage: Pick<Storage, 'setItem'> | undefined = session()) { try { storage?.setItem(storageKey(runId), JSON.stringify(entries)); } catch { /* sessionStorage may be unavailable */ } }
export function loadEntries(runId: string, cases: number, storage: Pick<Storage, 'getItem'> | undefined = session()): PreparationEntry[] {
  try {
    const parsed: unknown = JSON.parse(storage?.getItem(storageKey(runId)) ?? 'null');
    if (Array.isArray(parsed) && parsed.every(item => Number.isInteger(item?.case_index) && item.case_index < cases && PREPARATION_CODE.test(String(item?.code)))) return parsed as PreparationEntry[];
  } catch { /* fall through */ }
  return Array.from({ length: cases }, (_, index) => ({ case_index: index, code: 'environment' }));
}

const isFlow = (code: string) => code === 'action_not_offered' || code === 'step_unreachable' || code.startsWith('intervention:');
/** Class shown before a diagnosis exists: the category as the platform can tell it. */
export function provisionalClass(result: EvaluationResult, code: string): FailureClass | 'passed' {
  if (result.category === 'passed') return 'passed';
  if (result.category === 'error') return 'environment';
  if (result.category === 'capability_unavailable') return isFlow(code) ? 'flow' : 'environment';
  return 'instruction';
}
export function groupFailures(readback: EvaluationReadback, diagnosis: DiagnosisReadback | undefined, entries: readonly PreparationEntry[]): Record<FailureClass, EvaluationResult[]> {
  const grouped: Record<FailureClass, EvaluationResult[]> = { corpus: [], instruction: [], capability: [], flow: [], environment: [] };
  const diagnosed = new Map((diagnosis?.state === 'completed' ? diagnosis.cases : []).map(item => [item.caseIndex, item.klass]));
  const codes = new Map(entries.map(item => [item.case_index, item.code]));
  for (const result of readback.results) {
    if (isPassing(result)) continue;
    const klass = diagnosed.get(result.caseIndex) ?? provisionalClass(result, codes.get(result.caseIndex) ?? 'environment');
    if (klass !== 'passed') grouped[klass].push(result);
  }
  return grouped;
}
export const hasFailure = (readback: EvaluationReadback | undefined) => !!readback && readback.state === 'completed' && readback.results.some(item => !isPassing(item));
/** Only environment problems: rerun after preparing again, no model call. */
export function environmentOnly(readback: EvaluationReadback, entries: readonly PreparationEntry[]): boolean {
  const groups = groupFailures(readback, undefined, entries);
  return hasFailure(readback) && CLASS_ORDER.filter(key => key !== 'environment').every(key => groups[key].length === 0);
}
export const needsModel = (readback: EvaluationReadback, entries: readonly PreparationEntry[]) => !environmentOnly(readback, entries);
export const REPAIRABLE_CATEGORIES: readonly EvaluationCategory[] = REPAIRABLE;

export const DISCLOSURE = '将调用业务分析模型诊断失败原因（产生费用）。如涉及流程或能力，将自动修改业务、生成新业务版本、一键发布全部能力（产生测试数据，结束后自动终止）、生成智能体新版本，并用修复后的用例重跑（每条用例一次调用）。';

/** Cases for the rerun: every case keeps all it carries (its supplement and source too); a corpus fix replaces
 * the utterance and target (the old utterance kept); expected ids follow the capability mapping. */
export function mapCases(cases: readonly EvaluationCase[], fixes: readonly CorpusFix[], mapping: ReadonlyMap<string, string>): EvaluationCase[] {
  const fixed = new Map(fixes.map(item => [item.caseIndex, item]));
  const map = (id: string | null) => id === null ? null : (mapping.get(id) ?? id);
  return cases.map((item, index) => {
    const fix = fixed.get(index);
    const kept: EvaluationCase = { ...item };
    delete kept.sourceCaseIndex;
    // 问数 expectations are model ids, never remapped publication ids
    if (fix) {
      const rewritten: EvaluationCase = { ...kept, utterance: fix.utterance, expectedPublicationId: map(fix.expectedPublicationId), rewrittenFrom: item.utterance };
      if (fix.expectedDataQaModelId) rewritten.expectedDataQaModelId = fix.expectedDataQaModelId; else delete rewritten.expectedDataQaModelId;
      return rewritten;
    }
    return { ...kept, expectedPublicationId: map(item.expectedPublicationId) };
  });
}

export type RepairStep = 'flow' | 'capabilities' | 'readiness' | 'freeze' | 'publish' | 'cleanup' | 'agent' | 'cases';
export const REPAIR_STEPS: readonly { step: RepairStep; label: string }[] = [
  { step: 'flow', label: '流程修改（业务分析）' }, { step: 'capabilities', label: '能力描述修改' }, { step: 'readiness', label: '就绪检查' },
  { step: 'freeze', label: '冻结新业务版本' }, { step: 'publish', label: '一键发布全部能力' }, { step: 'cleanup', label: '终止发布遗留的测试流程' },
  { step: 'agent', label: '更新智能体并冻结、复制测试入口' }, { step: 'cases', label: '准备修复后的用例' },
];
export const RELAXED_TEXT = '流程修改会放宽业务规则，自动修复不允许这样改：';
export class StopError extends Error { constructor(message: string, readonly link?: { href: string; label: string }) { super(message); this.name = 'StopError'; } }
export interface RepairProgress {
  flowDone?: boolean; capabilitiesDone?: boolean; changed?: boolean; readinessDone?: boolean; businessVersionId?: string;
  published?: boolean; cleaned?: boolean; mapping?: Map<string, string>; draft?: AgentDraft; version?: FrozenAgentVersion; configuration?: AgentTestConfiguration; cases?: EvaluationCase[];
}
export interface FlowOutcome { kind: 'changed' | 'unchanged' | 'question'; question?: string }
export interface RepairDeps {
  isConversationOwner(): Promise<boolean>;
  sendFlow(request: string): Promise<FlowOutcome>;
  capabilityExists(publicationId: string): Promise<boolean>;
  saveCapabilityDescriptions(fixes: readonly CapabilityFix[]): Promise<number>;
  readiness(): Promise<{ ready: boolean; gaps: string[] }>;
  freezeBusiness(): Promise<string>;
  publishAll(businessVersionId: string): Promise<Map<string, string>>;
  terminateLeftovers(): Promise<void>;
  updateAgent(instruction: string | null, mapping: ReadonlyMap<string, string>): Promise<{ draft: AgentDraft; version: FrozenAgentVersion; configuration: AgentTestConfiguration }>;
  /** Business rules the analyst's flow change relaxed, compared with the version under test. */
  relaxedRules(): Promise<string[]>;
  /** The business draft back to the blueprint of the version under test. */
  restoreDraft(): Promise<void>;
  wizardLink: string;
}
export interface RepairInput { diagnosis: DiagnosisReadback; cases: readonly EvaluationCase[]; currentCapabilities: ReadonlySet<string> }
export type RepairReport = { step: RepairStep; ok: boolean; message?: string; skipped?: string[] };

/** Client orchestration of 5g steps 1-4; finished steps stay in `progress` and are never repeated. */
export async function applyFailureRepair(deps: RepairDeps, input: RepairInput, progress: RepairProgress, report: (item: RepairReport) => void, format: (reason: unknown) => string): Promise<RepairProgress> {
  const { diagnosis } = input;
  const run = async <T>(step: RepairStep, action: () => Promise<T>): Promise<T> => {
    try { const value = await action(); report({ step, ok: true }); return value; }
    catch (reason) { report({ step, ok: false, message: reason instanceof StopError ? reason.message : format(reason) }); throw reason; }
  };
  if (diagnosis.flowRequest && !progress.flowDone) {
    await run('flow', async () => {
      if (!(await deps.isConversationOwner())) throw new StopError('需要由业务分析对话的创建人执行流程修复', { href: deps.wizardLink, label: '打开业务分析对话' });
      const outcome = await deps.sendFlow(diagnosis.flowRequest as string);
      if (outcome.kind === 'question') throw new StopError('业务分析追问：' + (outcome.question ?? '需要补充信息'), { href: deps.wizardLink, label: '到向导回答' });
      if (outcome.kind === 'changed') {
        // An automatic repair never relaxes a business rule: undo the change and stop before any version is frozen.
        const relaxed = await deps.relaxedRules();
        if (relaxed.length) {
          await deps.restoreDraft();
          throw new StopError(RELAXED_TEXT + relaxed.join('；') + '。业务草稿已恢复为修复前的内容，没有生成新版本。', { href: deps.wizardLink, label: '到业务向导查看' });
        }
        progress.changed = true;
      }
      progress.flowDone = true;
    });
  } else if (diagnosis.flowRequest) report({ step: 'flow', ok: true });
  if (diagnosis.capabilityFixes.length && !progress.capabilitiesDone) {
    await run('capabilities', async () => {
      const present: CapabilityFix[] = [], skipped: string[] = [];
      for (const fix of diagnosis.capabilityFixes) {
        if (await deps.capabilityExists(fix.publicationId)) present.push(fix); else skipped.push(fix.publicationId);
      }
      if (present.length && (await deps.saveCapabilityDescriptions(present)) > 0) progress.changed = true;
      progress.capabilitiesDone = true;
      if (skipped.length) report({ step: 'capabilities', ok: true, skipped });
    });
  }
  if (progress.changed) {
    if (!progress.readinessDone) await run('readiness', async () => {
      const state = await deps.readiness();
      if (!state.ready) throw new StopError('业务尚未就绪：' + state.gaps.join('；'), { href: deps.wizardLink, label: '到向导补齐' });
      progress.readinessDone = true;
    });
    if (!progress.businessVersionId) progress.businessVersionId = await run('freeze', () => deps.freezeBusiness());
    if (!progress.published) { const id = progress.businessVersionId; progress.mapping = await run('publish', () => deps.publishAll(id)); progress.published = true; }
    if (!progress.cleaned) { await run('cleanup', () => deps.terminateLeftovers()); progress.cleaned = true; }
  }
  const instruction = diagnosis.instruction;
  if (progress.changed || instruction) {
    if (!progress.configuration) {
      const mapping = progress.mapping ?? new Map<string, string>();
      const updated = await run('agent', () => deps.updateAgent(instruction, mapping));
      progress.draft = updated.draft; progress.version = updated.version; progress.configuration = updated.configuration;
    }
  }
  if (!progress.cases) progress.cases = await run('cases', async () => mapCases(input.cases, diagnosis.corpusFixes, progress.mapping ?? new Map()));
  return progress;
}
