import { modelOutputErrorText } from './model-output-errors';
import { platformId } from './access';
import { DataError } from './contracts';
import type { AgentTestConfiguration } from './agent-runtime-test';
import { MAX_EVALUATION_CASES, type EvaluationCase } from './routing-evaluation';

interface Transport { request(path: string, method?: string, body?: unknown): Promise<unknown> }

/** One model call writes at most this many cases (and at most 5 positives per capability, 10 negatives). */
export const MAX_CASES_PER_CALL = 50;
export const CALL_POSITIVES_MAX = 5, CALL_NEGATIVES_MAX = 10;
/** Many calls make one large set; each is its own request, claim and charge. */
export const MAX_GENERATION_CALLS = 200;
export const POSITIVES_RANGE = { min: 1, max: MAX_EVALUATION_CASES, initial: 3 };
export const NEGATIVES_RANGE = { min: 0, max: MAX_EVALUATION_CASES, initial: 4 };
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
  inRange(positives, POSITIVES_RANGE) && inRange(negatives, NEGATIVES_RANGE) && capabilityCount > 0 && generationTotal(capabilityCount, positives, negatives) <= MAX_EVALUATION_CASES
  && planGenerationCalls(capabilityCount, positives, negatives).length <= MAX_GENERATION_CALLS;

export interface GenerationCall { positives: number; negatives: number }
/**
 * The requests that together reach the wanted counts, each within one model call's limits
 * (positives per capability 1–5, negatives 0–10, at most 50 cases). Later calls may write a few
 * more than asked; `mergeGeneratedCalls` keeps exactly the wanted counts.
 */
export function planGenerationCalls(capabilityCount: number, positives: number, negatives: number): GenerationCall[] {
  if (capabilityCount < 1 || capabilityCount > MAX_CASES_PER_CALL) return [];
  const calls: GenerationCall[] = [];
  let remainingPositives = positives, remainingNegatives = negatives;
  while ((remainingPositives > 0 || remainingNegatives > 0) && calls.length <= MAX_GENERATION_CALLS) {
    const callPositives = Math.max(1, Math.min(CALL_POSITIVES_MAX, remainingPositives, Math.floor(MAX_CASES_PER_CALL / capabilityCount)));
    const callNegatives = Math.min(CALL_NEGATIVES_MAX, remainingNegatives, MAX_CASES_PER_CALL - capabilityCount * callPositives);
    calls.push({ positives: callPositives, negatives: callNegatives });
    remainingPositives -= callPositives; remainingNegatives -= callNegatives;
  }
  return calls;
}

/** All calls' cases as one set: duplicates by text dropped, then exactly the wanted positives per target and negatives. */
export function mergeGeneratedCalls(calls: readonly GeneratedCases[], positivesPerTarget: number, negativeCount: number): GeneratedCases {
  const seen = new Set<string>();
  const perTarget = new Map<string, number>();
  const positives: GeneratedCases['positives'] = [], negatives: string[] = [];
  for (const call of calls) {
    for (const item of call.positives) {
      const text = item.utterance.trim();
      if (seen.has(text) || (perTarget.get(item.publicationId) ?? 0) >= positivesPerTarget) continue;
      seen.add(text); perTarget.set(item.publicationId, (perTarget.get(item.publicationId) ?? 0) + 1); positives.push(item);
    }
    for (const text of call.negatives) {
      const key = text.trim();
      if (seen.has(key) || negatives.length >= negativeCount) continue;
      seen.add(key); negatives.push(text);
    }
  }
  return { positives, negatives };
}

export interface GenerationOutcome { cases: GeneratedCases; calls: number; done: number; failure?: { call: number; text: string } }
export interface GenerationDeps {
  request(positives: number, negatives: number, key: string): Promise<{ id: string }>;
  read(id: string): Promise<GenerationReadback>;
  wait(): Promise<void>;
  progress(done: number, total: number): void;
  cancelled(): boolean;
}
/**
 * Sequential calls; a failed call stops the generation (no retry) and the cases of the calls
 * before it are kept. Each call is its own request, claim and charge.
 */
export async function generateInCalls(deps: GenerationDeps, capabilityCount: number, positives: number, negatives: number, keyPrefix: string): Promise<GenerationOutcome> {
  const plan = planGenerationCalls(capabilityCount, positives, negatives);
  const collected: GeneratedCases[] = [];
  const merged = () => mergeGeneratedCalls(collected, positives, negatives);
  for (const [index, call] of plan.entries()) {
    if (deps.cancelled()) return { cases: merged(), calls: plan.length, done: collected.length };
    deps.progress(collected.length, plan.length);
    let failure: string | undefined;
    try {
      const run = await deps.request(call.positives, call.negatives, keyPrefix + ':' + (index + 1));
      for (;;) {
        const readback = await deps.read(run.id);
        if (deps.cancelled()) return { cases: merged(), calls: plan.length, done: collected.length };
        if (readback.state === 'completed' && readback.cases) { collected.push(readback.cases); break; }
        if (readback.state === 'failed') { failure = generationErrorText(readback.errorCode); break; }
        await deps.wait();
      }
    } catch (reason) { failure = generationRequestError(reason); }
    if (failure) return { cases: merged(), calls: plan.length, done: collected.length, failure: { call: index + 1, text: failure } };
  }
  deps.progress(collected.length, plan.length);
  return { cases: merged(), calls: plan.length, done: collected.length };
}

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
  if (!positives.length || positives.length + negatives.length > MAX_CASES_PER_CALL) throw invalid();
  return { run, state, cases: { positives, negatives }, errorCode: null };
}

export class RoutingCaseGenerationClient {
  constructor(private readonly transport: Transport) {}
  async request(configuration: AgentTestConfiguration, channel: 'web' | 'h5', positives: number, negatives: number, key: string): Promise<GenerationRun> {
    const targets = configuration.version.capabilities.length + (configuration.version.configuration.data_qa_models ?? []).length;
    if (!configuration.channels.includes(channel) || !/^[A-Za-z0-9.:-]{1,160}$/.test(key) || targets < 1 ||
      !inRange(positives, { min: 1, max: CALL_POSITIVES_MAX }) || !inRange(negatives, { min: 0, max: CALL_NEGATIVES_MAX }) ||
      generationTotal(targets, positives, negatives) > MAX_CASES_PER_CALL) throw invalid();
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
  routing_case_generation_count_invalid: '生成数量超过 1000 条上限，请减少每个能力的正例数或反例数',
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
