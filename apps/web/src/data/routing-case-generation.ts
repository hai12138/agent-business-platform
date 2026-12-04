import { modelOutputErrorText } from './model-output-errors';
import { platformId } from './access';
import { DataError } from './contracts';
import type { AgentTestConfiguration } from './agent-runtime-test';
import { MAX_EVALUATION_CASES, type EvaluationCase } from './routing-evaluation';

interface Transport { request(path: string, method?: string, body?: unknown): Promise<unknown> }

export const POSITIVES_RANGE = { min: 1, max: 5, initial: 3 };
export const NEGATIVES_RANGE = { min: 0, max: 10, initial: 4 };
export type GenerationState = 'pending' | 'completed' | 'failed';
export interface GenerationRun { id: string; configurationId: string; positivesPerCapability: number; negativeCount: number }
export interface GeneratedCases { positives: { publicationId: string; dataQa?: boolean; utterance: string; followUp?: string }[]; negatives: string[] }
export interface GenerationReadback { run: GenerationRun; state: GenerationState; cases: GeneratedCases | null; errorCode: string | null }

const invalid = () => new DataError('validation', '用例生成返回的数据无效');
const object = (value: unknown): Record<string, unknown> => {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw invalid();
  return value as Record<string, unknown>;
};
const inRange = (value: number, range: { min: number; max: number }) => Number.isInteger(value) && value >= range.min && value <= range.max;

export const generationTotal = (capabilityCount: number, positives: number, negatives: number) => capabilityCount * positives + negatives;
/** Largest default positives per capability that keeps the whole generation within the case limit. */
export const fittingPositives = (capabilityCount: number, negatives: number) =>
  Math.max(POSITIVES_RANGE.min, Math.min(POSITIVES_RANGE.initial, capabilityCount > 0 ? Math.floor((MAX_EVALUATION_CASES - negatives) / capabilityCount) : POSITIVES_RANGE.initial));

export const generationCountValid = (capabilityCount: number, positives: number, negatives: number) =>
  inRange(positives, POSITIVES_RANGE) && inRange(negatives, NEGATIVES_RANGE) && capabilityCount > 0 && generationTotal(capabilityCount, positives, negatives) <= MAX_EVALUATION_CASES;

function decodeRun(value: unknown): GenerationRun {
  const row = object(value);
  if (!Number.isInteger(row.positives_per_capability) || !Number.isInteger(row.negative_count)) throw invalid();
  return { id: platformId(row.id), configurationId: platformId(row.configuration_id), positivesPerCapability: Number(row.positives_per_capability), negativeCount: Number(row.negative_count) };
}

export function decodeGeneration(value: unknown, allowed: ReadonlySet<string>): GenerationReadback {
  const row = object(value), run = decodeRun(row.generation);
  if (row.state !== 'pending' && row.state !== 'completed' && row.state !== 'failed') throw invalid();
  const state = row.state as GenerationState;
  if (row.result === null) {
    if (state !== 'pending') throw invalid();
    return { run, state, cases: null, errorCode: null };
  }
  const result = object(row.result);
  if (!Array.isArray(result.positives) || !Array.isArray(result.negatives)) throw invalid();
  const errorCode = typeof result.error_code === 'string' ? result.error_code : null;
  if ((state === 'failed') !== (errorCode !== null)) throw invalid();
  if (state === 'failed') return { run, state, cases: null, errorCode };
  const positives = result.positives.map(item => {
    const entry = object(item);
    const dataQa = entry.data_qa_model_id !== undefined && entry.data_qa_model_id !== null;
    const target = platformId(dataQa ? entry.data_qa_model_id : entry.publication_id);
    if (typeof entry.utterance !== 'string' || !entry.utterance.trim() || !allowed.has(target)) throw invalid();
    return { publicationId: target, ...(dataQa ? { dataQa: true } : {}), utterance: entry.utterance, ...(typeof entry.follow_up === 'string' && entry.follow_up.trim() ? { followUp: entry.follow_up } : {}) };
  });
  const negatives = result.negatives.map(item => { if (typeof item !== 'string' || !item.trim()) throw invalid(); return item; });
  if (!positives.length || positives.length + negatives.length > MAX_EVALUATION_CASES) throw invalid();
  return { run, state, cases: { positives, negatives }, errorCode: null };
}

export class RoutingCaseGenerationClient {
  constructor(private readonly transport: Transport) {}
  async request(configuration: AgentTestConfiguration, channel: 'web' | 'h5', positives: number, negatives: number, key: string): Promise<GenerationRun> {
    if (!configuration.channels.includes(channel) || !/^[A-Za-z0-9.:-]{1,160}$/.test(key) ||
      !generationCountValid(configuration.version.capabilities.length + (configuration.version.configuration.data_qa_models ?? []).length, positives, negatives)) throw invalid();
    const run = decodeRun(await this.transport.request('/agent-runtime-configurations/' + platformId(configuration.id) + '/routing-case-generations', 'POST', {
      expected_configuration_revision: configuration.revision, channel, positives_per_capability: positives, negative_count: negatives, idempotency_key: key,
    }));
    if (run.configurationId !== configuration.id || run.positivesPerCapability !== positives || run.negativeCount !== negatives) throw invalid();
    return run;
  }
  async read(id: string, configuration: AgentTestConfiguration): Promise<GenerationReadback> {
    const readback = decodeGeneration(await this.transport.request('/routing-case-generations/' + platformId(id)), new Set([...configuration.version.configuration.publication_ids, ...(configuration.version.configuration.data_qa_models ?? [])]));
    if (readback.run.id !== id || readback.run.configurationId !== configuration.id) throw invalid();
    return readback;
  }
}

export function casesFromGeneration(cases: GeneratedCases): EvaluationCase[] {
  return [
    ...cases.positives.map(item => ({ utterance: item.utterance, expectedPublicationId: item.dataQa ? null : item.publicationId, ...(item.dataQa ? { expectedDataQaModelId: item.publicationId } : {}), ...(item.followUp ? { followUp: item.followUp } : {}) })),
    ...cases.negatives.map(utterance => ({ utterance, expectedPublicationId: null })),
  ];
}

const ERROR_TEXT: Record<string, string> = {
  routing_case_generation_model_unavailable: '请先在系统设置 → 模型配置中设置“业务分析”默认模型，并完成业务分析用途的批准',
  routing_case_generation_model_changed: '业务分析模型或其批准已变化，请重新生成',
  routing_case_generation_output_invalid: '模型生成的用例数量不足或内容无效，请重试',
  routing_case_generation_failed: '模型生成失败，请稍后重试',
  routing_case_generation_in_progress: '已有一次用例生成正在进行，请等它完成',
  routing_evaluation_in_progress: '已有一次自动测试正在进行，请等它完成后再开始',
  routing_case_generation_count_invalid: '生成数量超过 50 条上限，请减少每个能力的正例数或反例数',
  routing_case_generation_source_mismatch: '智能体或能力来源已变化，请刷新后重新生成',
  routing_case_generation_idempotency_conflict: '这次生成请求与之前重复但内容不同，请重新发起',
  agent_runtime_revision_conflict: '测试入口已被修改，请刷新后重新生成',
};
export const generationErrorText = (code: string | null) => code ? (ERROR_TEXT[code] ?? modelOutputErrorText(code) ?? ERROR_TEXT.routing_case_generation_failed) : '';
export const generationRequestError = (reason: unknown) => {
  const message = reason instanceof Error ? reason.message : String(reason);
  const reasonCode = (reason as { reasonCode?: string } | null)?.reasonCode;
  if (reasonCode && reasonCode in ERROR_TEXT) return ERROR_TEXT[reasonCode];
  const code = Object.keys(ERROR_TEXT).find(key => message.includes(key));
  return code ? ERROR_TEXT[code] : '用例生成未能提交，请稍后重试';
};
