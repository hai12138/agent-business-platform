import { modelOutputErrorText } from './model-output-errors';
import { platformId } from './access';
import type { AgentConfiguration, AgentDraft, FrozenAgentVersion } from './agent-assembly';
import type { AgentTestConfiguration } from './agent-runtime-test';
import { DataError } from './contracts';
import type { EvaluationCategory, EvaluationReadback } from './routing-evaluation';

interface Transport { request(path: string, method?: string, body?: unknown): Promise<unknown> }

export const REPAIRABLE: readonly EvaluationCategory[] = ['not_recognized', 'clarification', 'wrong_capability', 'negative_matched'];
export const INSTRUCTION_MAX = 4000;
export type RepairState = 'pending' | 'completed' | 'failed';
export interface RepairRun { id: string; runId: string }
export interface RepairReadback { run: RepairRun; state: RepairState; instruction: string | null; rationale: string | null; errorCode: string | null }

const invalid = () => new DataError('validation', '说明修复返回的数据无效');
const object = (value: unknown): Record<string, unknown> => {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw invalid();
  return value as Record<string, unknown>;
};

/** One-click repair needs a completed run with at least one failure the instruction can fix. */
export const canRepair = (readback: EvaluationReadback | undefined): boolean =>
  !!readback && readback.state === 'completed' && readback.results.some(item => REPAIRABLE.includes(item.category));

function decodeRun(value: unknown): RepairRun {
  const row = object(value);
  return { id: platformId(row.id), runId: platformId(row.run_id) };
}

export function decodeRepair(value: unknown): RepairReadback {
  const row = object(value), run = decodeRun(row.repair);
  if (row.state !== 'pending' && row.state !== 'completed' && row.state !== 'failed') throw invalid();
  const state = row.state as RepairState;
  if (row.result === null) {
    if (state !== 'pending') throw invalid();
    return { run, state, instruction: null, rationale: null, errorCode: null };
  }
  const result = object(row.result);
  const errorCode = typeof result.error_code === 'string' ? result.error_code : null;
  if ((state === 'failed') !== (errorCode !== null)) throw invalid();
  if (state === 'failed') return { run, state, instruction: null, rationale: null, errorCode };
  if (typeof result.instruction !== 'string' || !result.instruction.trim() || result.instruction.length > INSTRUCTION_MAX
    || typeof result.rationale !== 'string' || !result.rationale.trim()) throw invalid();
  return { run, state, instruction: result.instruction, rationale: result.rationale, errorCode: null };
}

export class InstructionRepairClient {
  constructor(private readonly transport: Transport) {}
  async request(runId: string, key: string): Promise<RepairRun> {
    if (!/^[A-Za-z0-9.:-]{1,160}$/.test(key)) throw invalid();
    const run = decodeRun(await this.transport.request('/routing-evaluations/' + platformId(runId) + '/repairs', 'POST', { idempotency_key: key }));
    if (run.runId !== runId) throw invalid();
    return run;
  }
  async read(id: string, runId: string): Promise<RepairReadback> {
    const readback = decodeRepair(await this.transport.request('/instruction-repairs/' + platformId(id)));
    if (readback.run.id !== id || readback.run.runId !== runId) throw invalid();
    return readback;
  }
}

const ERROR_TEXT: Record<string, string> = {
  instruction_repair_model_unavailable: '请先在系统设置 → 模型配置中设置“业务分析”默认模型，并完成业务分析用途的批准',
  instruction_repair_model_changed: '业务分析模型或其批准已变化，请重新发起修复',
  instruction_repair_output_invalid: '模型给出的说明不符合要求，请重试',
  instruction_repair_failed: '模型修复失败，请稍后重试',
  instruction_repair_in_progress: '已有一次说明修复正在进行，请等它完成',
  instruction_repair_source_mismatch: '智能体或能力来源已变化，请刷新后重新发起',
  instruction_repair_run_incomplete: '这次自动测试尚未完成，不能修复',
  instruction_repair_nothing_repairable: '这次自动测试没有可通过修改说明解决的失败',
  instruction_repair_idempotency_conflict: '这次修复请求与之前重复但内容不同，请重新发起',
};
export const repairErrorText = (code: string | null) => code ? (ERROR_TEXT[code] ?? modelOutputErrorText(code) ?? ERROR_TEXT.instruction_repair_failed) : '';
export const repairRequestError = (reason: unknown) => {
  const message = reason instanceof Error ? reason.message : String(reason);
  const reasonCode = (reason as { reasonCode?: string } | null)?.reasonCode;
  if (reasonCode && reasonCode in ERROR_TEXT) return ERROR_TEXT[reasonCode];
  const code = Object.keys(ERROR_TEXT).find(key => message.includes(key));
  return code ? ERROR_TEXT[code] : '说明修复未能提交，请稍后重试';
};

export type ApplyStep = 'draft' | 'freeze' | 'configure';
export const APPLY_STEPS: readonly { step: ApplyStep; label: string }[] = [
  { step: 'draft', label: '更新智能体草稿的说明' }, { step: 'freeze', label: '冻结新版本' }, { step: 'configure', label: '复制上一版本的测试入口配置' },
];
export interface ApplyProgress { draft?: AgentDraft; version?: FrozenAgentVersion; configuration?: AgentTestConfiguration }
export interface ApplyDeps {
  getDraft(agentId: string): Promise<AgentDraft>;
  saveDraft(agentId: string, expected: number, configuration: AgentConfiguration): Promise<AgentDraft>;
  freeze(agentId: string, expected: number): Promise<FrozenAgentVersion>;
  configure(version: FrozenAgentVersion, policy: AgentTestConfiguration['policy']): Promise<AgentTestConfiguration>;
}
export type StepResult = { step: ApplyStep; ok: true } | { step: ApplyStep; ok: false; message: string };

/** Only the instruction changes; every other field is copied from the tested version. Finished steps stay in `progress` (mutated in place) and are never repeated. */
export async function applyRepair(
  deps: ApplyDeps, source: { version: FrozenAgentVersion; configuration: AgentTestConfiguration }, instruction: string,
  progress: ApplyProgress, report: (result: StepResult) => void, format: (reason: unknown) => string,
): Promise<ApplyProgress> {
  const state = progress;
  const run = async <T>(step: ApplyStep, action: () => Promise<T>): Promise<T> => {
    try { const value = await action(); report({ step, ok: true }); return value; }
    catch (reason) { report({ step, ok: false, message: format(reason) }); throw reason; }
  };
  if (!state.draft) {
    const next: AgentConfiguration = { ...source.version.configuration, instruction };
    state.draft = await run('draft', async () => {
      const current = await deps.getDraft(source.version.agent_id);
      return deps.saveDraft(source.version.agent_id, current.revision, next);
    });
  } else report({ step: 'draft', ok: true });
  if (!state.version) {
    const draft = state.draft;
    state.version = await run('freeze', () => deps.freeze(draft.id, draft.revision));
  } else report({ step: 'freeze', ok: true });
  if (!state.configuration) {
    const version = state.version;
    state.configuration = await run('configure', () => deps.configure(version, source.configuration.policy));
  } else report({ step: 'configure', ok: true });
  return state;
}

export interface Comparison {
  before: { rate: number; byCategory: Record<string, number> }; after: { rate: number; byCategory: Record<string, number> };
}
const tally = (readback: EvaluationReadback) => {
  const byCategory: Record<string, number> = {};
  for (const item of readback.results) byCategory[item.category] = (byCategory[item.category] ?? 0) + 1;
  const done = readback.summary.total - readback.summary.pending;
  return { rate: done ? Math.round(readback.summary.passed * 100 / done) : 0, byCategory };
};
export const compareRuns = (before: EvaluationReadback, after: EvaluationReadback): Comparison => ({ before: tally(before), after: tally(after) });
