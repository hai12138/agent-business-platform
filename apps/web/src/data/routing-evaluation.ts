import { platformId } from './access';
import { DataError, HttpResponseError } from './contracts';
import type { AssembledCapability } from './agent-assembly';
import type { CapabilityResultRow } from './business-testing';
import type { AgentTestConfiguration } from './agent-runtime-test';
import { ACTION_TEXT } from './repair-safety';
import type { RuntimeActionName } from './workflow-runtime-contract';

export interface PollOptions { timeoutMs?: number; onSlow?: () => void }
interface Transport { request(path: string, method?: string, body?: unknown, responseType?: 'json', signal?: AbortSignal, options?: PollOptions): Promise<unknown> }

/** A test set may hold up to 1000 cases (CR-ROUTING-EVAL-LIMIT-20261216). */
export const MAX_EVALUATION_CASES = 1000;
export type EvaluationVerdict = 'passed' | 'passed_after_follow_up' | 'failed' | 'error';
export type EffectiveVerdict = EvaluationVerdict | 'manual_passed';
export type EvaluationOutcome = 'single_match' | 'ambiguous' | 'no_match' | 'clarification_required';
export type EvaluationState = 'pending' | 'running' | 'completed';
export type EvaluationCategory = 'passed' | 'capability_unavailable' | 'not_recognized' | 'clarification' | 'wrong_capability' | 'data_qa_mismatch' | 'negative_matched' | 'error';
export interface RepairLineage { diagnosisId: string; baseRunId: string; baseAgentVersionId: string }
export interface EvaluationCase { utterance: string; expectedPublicationId: string | null; expectedDataQaModelId?: string; source?: 'published_example'; rewrittenFrom?: string; followUp?: string; sourceCaseIndex?: number }
export interface EvaluationOverride { id: string; caseIndex: number; reason: string; createdAt: string; actorId: string }
export interface EvaluationResult {
  caseIndex: number; verdict: EvaluationVerdict; outcome: EvaluationOutcome | null; selectedPublicationIds: string[]; selectedDataQaModelIds?: string[]; errorCode: string | null;
  presentedPublicationIds: string[]; category: EvaluationCategory;
  verdictEffective?: EffectiveVerdict; override?: EvaluationOverride | null;
  followUpOutcome?: EvaluationOutcome | null; followUpSelectedPublicationIds?: string[];
  /** Query capabilities called before the judged action ("先查再办"). */
  preparatoryPublicationIds?: string[];
}
export interface EvaluationSummary {
  total: number; passed: number; failed: number; error: number; pending: number; passedAfterFollowUp?: number; manualPassed?: number;
  byCapability: { publicationId: string; total: number; passed: number; dataQa?: boolean }[]; negatives: { total: number; passed: number };
}
export interface FollowUpRound { caseIndex: number; round: number; kind: 'candidate_choice' | 'supplement' | 'field_values' | 'action_choice'; text: string }
export interface RepairRollbackChange { kind: 'capability_added' | 'capability_removed' | 'business_version_changed'; publicationId: string | null; businessVersionId: string | null }
export interface RepairRollbackResult {
  agentVersionId: string; agentRevision: number; configurationId: string; configurationRevision: number; reused: boolean;
  cases: EvaluationCase[]; restoredCaseIndexes: number[]; leftUnreverted: RepairRollbackChange[];
}
export interface EvaluationRun { id: string; configurationId: string; agentVersionId?: string; channel: 'web' | 'h5'; cases: EvaluationCase[]; createdAt: string; purpose?: 'retest'; retestOf?: string }
/** A retest repeats failures before diagnosis; it never counts for the gate, history or the latest run. */
export const countsForRelease = (run: Pick<EvaluationRun, 'purpose'>) => run.purpose !== 'retest';
export interface EvaluationReadback { run: EvaluationRun; results: EvaluationResult[]; summary: EvaluationSummary; state: EvaluationState; followUps?: FollowUpRound[]; gate?: RoutingGateView }
export interface RoutingGateView { passed: boolean; ratePercent: number; uncoveredPublicationIds: string[]; hasNegative: boolean; manualPassed: number }
export interface EvaluationListItem { run: EvaluationRun; summary: EvaluationSummary; state: EvaluationState; gate?: RoutingGateView }

const invalid = () => new DataError('validation', '路由测试返回的数据无效');
const object = (value: unknown): Record<string, unknown> => {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw invalid();
  return value as Record<string, unknown>;
};
const count = (value: unknown) => { if (!Number.isSafeInteger(value) || Number(value) < 0) throw invalid(); return Number(value); };
const states: EvaluationState[] = ['pending', 'running', 'completed'];
const verdicts: EvaluationVerdict[] = ['passed', 'passed_after_follow_up', 'failed', 'error'];
const effective: EffectiveVerdict[] = [...verdicts, 'manual_passed'];
const categories: EvaluationCategory[] = ['passed', 'capability_unavailable', 'not_recognized', 'clarification', 'wrong_capability', 'data_qa_mismatch', 'negative_matched', 'error'];
const outcomes: EvaluationOutcome[] = ['single_match', 'ambiguous', 'no_match', 'clarification_required'];

export function decodeRun(value: unknown): EvaluationRun {
  const row = object(value);
  if (!Array.isArray(row.cases) || !row.cases.length || row.cases.length > MAX_EVALUATION_CASES || (row.channel !== 'web' && row.channel !== 'h5') || typeof row.created_at !== 'string') throw invalid();
  return {
    id: platformId(row.id), configurationId: platformId(row.configuration_id), channel: row.channel, createdAt: row.created_at,
    ...(typeof row.agent_version_id === 'string' ? { agentVersionId: platformId(row.agent_version_id) } : {}),
    ...(row.purpose === 'retest' && typeof row.retest_of === 'string' ? { purpose: 'retest' as const, retestOf: platformId(row.retest_of) } : {}),
    cases: row.cases.map(item => {
      const entry = object(item);
      if (typeof entry.utterance !== 'string' || !entry.utterance.trim()) throw invalid();
      return {
        utterance: entry.utterance, expectedPublicationId: entry.expected_publication_id === null ? null : platformId(entry.expected_publication_id),
        ...(typeof entry.expected_data_qa_model_id === 'string' ? { expectedDataQaModelId: platformId(entry.expected_data_qa_model_id) } : {}),
        ...(entry.source === 'published_example' ? { source: 'published_example' as const } : {}),
        ...(typeof entry.rewritten_from === 'string' ? { rewrittenFrom: entry.rewritten_from } : {}),
        ...(typeof entry.follow_up === 'string' ? { followUp: entry.follow_up } : {}),
        ...(typeof entry.source_case_index === 'number' && Number.isInteger(entry.source_case_index) ? { sourceCaseIndex: entry.source_case_index } : {}),
      };
    }),
  };
}

export function decodeSummary(value: unknown, run: EvaluationRun): EvaluationSummary {
  const row = object(value), negatives = object(row.negatives);
  if (!Array.isArray(row.by_capability)) throw invalid();
  const summary: EvaluationSummary = {
    total: count(row.total), passed: count(row.passed), failed: count(row.failed), error: count(row.error), pending: count(row.pending),
    passedAfterFollowUp: row.passed_after_follow_up === undefined ? 0 : count(row.passed_after_follow_up),
    manualPassed: row.manual_passed === undefined ? 0 : count(row.manual_passed),
    byCapability: row.by_capability.map(item => { const entry = object(item); return { publicationId: platformId(entry.publication_id), total: count(entry.total), passed: count(entry.passed), ...(entry.data_qa === true ? { dataQa: true } : {}) }; }),
    negatives: { total: count(negatives.total), passed: count(negatives.passed) },
  };
  if (summary.total !== run.cases.length || summary.passed + summary.failed + summary.error + summary.pending !== summary.total) throw invalid();
  return summary;
}

function decodeOverride(value: unknown): EvaluationOverride | null {
  if (value === null || value === undefined) return null;
  const row = object(value);
  if (row.action !== 'pass' || typeof row.reason !== 'string' || typeof row.created_at !== 'string') throw invalid();
  return { id: platformId(row.id), caseIndex: count(row.case_index), reason: row.reason, createdAt: row.created_at, actorId: platformId(row.actor_id) };
}

function decodeResult(value: unknown, run: EvaluationRun): EvaluationResult {
  const row = object(value);
  const index = count(row.case_index);
  if (index >= run.cases.length || !verdicts.includes(row.verdict as EvaluationVerdict) || !Array.isArray(row.selected_publication_ids)) throw invalid();
  if (row.outcome !== null && !outcomes.includes(row.outcome as EvaluationOutcome)) throw invalid();
  if ((row.verdict === 'error') !== (typeof row.error_code === 'string')) throw invalid();
  if (!categories.includes(row.category as EvaluationCategory) || !Array.isArray(row.presented_publication_ids)) throw invalid();
  const verdictEffective = (row.verdict_effective === undefined ? row.verdict : row.verdict_effective) as EffectiveVerdict;
  if (!effective.includes(verdictEffective)) throw invalid();
  if (row.follow_up_outcome !== undefined && !outcomes.includes(row.follow_up_outcome as EvaluationOutcome)) throw invalid();
  return {
    caseIndex: index, verdict: row.verdict as EvaluationVerdict, outcome: row.outcome as EvaluationOutcome | null,
    selectedPublicationIds: row.selected_publication_ids.map(platformId),
    ...(Array.isArray(row.selected_data_qa_model_ids) ? { selectedDataQaModelIds: row.selected_data_qa_model_ids.map(platformId) } : {}), errorCode: typeof row.error_code === 'string' ? row.error_code : null,
    presentedPublicationIds: row.presented_publication_ids.map(platformId), category: row.category as EvaluationCategory,
    verdictEffective, override: decodeOverride(row.override),
    followUpOutcome: (row.follow_up_outcome as EvaluationOutcome | undefined) ?? null,
    followUpSelectedPublicationIds: Array.isArray(row.follow_up_selected_publication_ids) ? row.follow_up_selected_publication_ids.map(platformId) : [],
    ...(Array.isArray(row.preparatory_publication_ids) && row.preparatory_publication_ids.length ? { preparatoryPublicationIds: row.preparatory_publication_ids.map(platformId) } : {}),
  };
}

function decodeState(value: unknown): EvaluationState {
  if (!states.includes(value as EvaluationState)) throw invalid();
  return value as EvaluationState;
}

function decodeGate(value: unknown): RoutingGateView | undefined {
  if (value === undefined || value === null) return undefined;
  const row = object(value);
  if (typeof row.passed !== 'boolean' || typeof row.has_negative !== 'boolean' || !Array.isArray(row.uncovered_publication_ids)) throw invalid();
  return { passed: row.passed, ratePercent: count(row.rate_percent), uncoveredPublicationIds: row.uncovered_publication_ids.map(platformId), hasNegative: row.has_negative, manualPassed: count(row.manual_passed ?? 0) };
}

export class RoutingEvaluationClient {
  constructor(private readonly transport: Transport) {}
  async request(configuration: AgentTestConfiguration, channel: 'web' | 'h5', cases: readonly EvaluationCase[], key: string, fieldValues: Readonly<Record<string, string>> = {}, retestOf?: string, repair?: RepairLineage): Promise<EvaluationRun> {
    const allowed = new Set(configuration.version.configuration.publication_ids);
    const texts = cases.map(item => item.utterance.trim());
    if (!configuration.channels.includes(channel) || !cases.length || cases.length > MAX_EVALUATION_CASES || !/^[A-Za-z0-9.:-]{1,160}$/.test(key) ||
      texts.some(text => !text || text.length > 2000) || cases.some(item => (item.followUp?.trim().length ?? 0) > 2000) || (retestOf === undefined && new Set(texts).size !== texts.length) ||
      (retestOf !== undefined && cases.some(item => item.sourceCaseIndex === undefined)) ||
      cases.some(item => item.expectedPublicationId !== null && !allowed.has(item.expectedPublicationId)) ||
      cases.some(item => item.expectedDataQaModelId !== undefined && (item.expectedPublicationId !== null || !(configuration.version.configuration.data_qa_models ?? []).includes(item.expectedDataQaModelId))) ||
      (retestOf === undefined && cases.every(item => item.expectedPublicationId === null && item.expectedDataQaModelId === undefined))) throw invalid();
    const run = decodeRun(await this.transport.request('/agent-runtime-configurations/' + platformId(configuration.id) + '/routing-evaluations', 'POST', {
      expected_configuration_revision: configuration.revision, channel, idempotency_key: key,
      ...(retestOf ? { purpose: 'retest', retest_of: platformId(retestOf) } : {}),
      ...(repair ? { repair: { diagnosis_id: platformId(repair.diagnosisId), base_run_id: platformId(repair.baseRunId), base_agent_version_id: platformId(repair.baseAgentVersionId) } } : {}),
      ...(Object.keys(fieldValues).length ? { field_values: fieldValues } : {}),
      cases: cases.map((item, index) => ({ utterance: texts[index], expected_publication_id: item.expectedPublicationId, ...(item.expectedDataQaModelId ? { expected_data_qa_model_id: item.expectedDataQaModelId } : {}), ...(item.source ? { source: item.source } : {}), ...(item.rewrittenFrom ? { rewritten_from: item.rewrittenFrom } : {}), ...(item.followUp?.trim() ? { follow_up: item.followUp.trim() } : {}), ...(retestOf && item.sourceCaseIndex !== undefined ? { source_case_index: item.sourceCaseIndex } : {}) })),
    }));
    if (run.configurationId !== configuration.id || run.cases.length !== cases.length) throw invalid();
    return run;
  }
  async read(id: string, options?: PollOptions): Promise<EvaluationReadback> {
    const row = object(options ? await this.transport.request('/routing-evaluations/' + platformId(id), 'GET', undefined, 'json', undefined, options) : await this.transport.request('/routing-evaluations/' + platformId(id)));
    const run = decodeRun(row.run);
    if (run.id !== id || !Array.isArray(row.results)) throw invalid();
    const results = row.results.map(item => decodeResult(item, run));
    if (new Set(results.map(item => item.caseIndex)).size !== results.length) throw invalid();
    const summary = decodeSummary(row.summary, run);
    if (summary.pending !== run.cases.length - results.length) throw invalid();
    const followUps = (Array.isArray(row.follow_ups) ? row.follow_ups : []).map(item => {
      const entry = object(item);
      if (!['candidate_choice', 'supplement', 'field_values', 'action_choice'].includes(String(entry.kind)) || typeof entry.text !== 'string') throw invalid();
      return { caseIndex: count(entry.case_index), round: count(entry.round), kind: entry.kind as FollowUpRound['kind'], text: entry.text };
    });
    return { run, results, summary, state: decodeState(row.state), followUps, gate: decodeGate(row.gate) };
  }
  /** The repair a run checks (recorded, or inferred for a run before lineage was recorded); undefined when none. */
  async repairSource(runId: string): Promise<{ diagnosisId: string; baseRunId: string; baseAgentVersionId: string; inferred: boolean } | undefined> {
    try {
      const row = object(await this.transport.request('/routing-evaluations/' + platformId(runId) + '/repair-source'));
      return { diagnosisId: platformId(row.diagnosis_id), baseRunId: platformId(row.base_run_id), baseAgentVersionId: platformId(row.base_agent_version_id), inferred: row.inferred === true };
    } catch (reason) {
      if (reason instanceof HttpResponseError && reason.status === 404) return undefined;
      throw reason;
    }
  }
  async rollbackRepair(runId: string, baseAgentVersionId: string, key: string): Promise<RepairRollbackResult> {
    if (!/^[A-Za-z0-9.:-]{1,160}$/.test(key)) throw invalid();
    const row = object(await this.transport.request('/routing-evaluations/' + platformId(runId) + '/repair-rollback', 'POST', { base_agent_version_id: platformId(baseAgentVersionId), idempotency_key: key }));
    if (!Array.isArray(row.cases) || !Array.isArray(row.restored_case_indexes) || !Array.isArray(row.left_unreverted)) throw invalid();
    const cases = row.cases.map(item => {
      const entry = object(item);
      if (typeof entry.utterance !== 'string') throw invalid();
      return { utterance: entry.utterance, expectedPublicationId: entry.expected_publication_id === null ? null : platformId(entry.expected_publication_id), ...(typeof entry.expected_data_qa_model_id === 'string' ? { expectedDataQaModelId: platformId(entry.expected_data_qa_model_id) } : {}), ...(entry.source === 'published_example' ? { source: 'published_example' as const } : {}), ...(typeof entry.follow_up === 'string' ? { followUp: entry.follow_up } : {}) } as EvaluationCase;
    });
    return {
      agentVersionId: platformId(row.agent_version_id), agentRevision: count(row.agent_revision), configurationId: platformId(row.configuration_id), configurationRevision: count(row.configuration_revision), reused: row.reused === true,
      cases, restoredCaseIndexes: row.restored_case_indexes.map(count),
      leftUnreverted: row.left_unreverted.map(item => { const entry = object(item); return { kind: entry.kind as RepairRollbackChange['kind'], publicationId: typeof entry.publication_id === 'string' ? entry.publication_id : null, businessVersionId: typeof entry.business_version_id === 'string' ? entry.business_version_id : null }; }),
    };
  }
  async conversation(id: string, caseIndex: number, options?: PollOptions): Promise<CaseConversationItem[]> {
    const path = '/routing-evaluations/' + platformId(id) + '/cases/' + count(caseIndex) + '/conversation';
    const row = object(options ? await this.transport.request(path, 'GET', undefined, 'json', undefined, options) : await this.transport.request(path));
    if (!Array.isArray(row.items)) throw invalid();
    return row.items.map(item => {
      const entry = object(item);
      if (!['initial', 'follow_up', 'chat'].includes(String(entry.kind)) || !['pending', 'completed', 'failed', 'cancelled'].includes(String(entry.state)) || typeof entry.user_text !== 'string') throw invalid();
      if (entry.outcome !== null && entry.outcome !== undefined && !outcomes.includes(entry.outcome as EvaluationOutcome)) throw invalid();
      return {
        turnId: platformId(entry.turn_id), kind: entry.kind as CaseConversationItem['kind'], userText: entry.user_text, state: entry.state as CaseConversationItem['state'],
        responseText: typeof entry.response_text === 'string' ? entry.response_text : null, outcome: (entry.outcome as EvaluationOutcome | null | undefined) ?? null,
        selectedNames: Array.isArray(entry.selected_names) ? entry.selected_names.filter((name): name is string => typeof name === 'string') : [],
        clarification: typeof entry.clarification === 'string' ? entry.clarification : null,
      };
    });
  }
  async postMessage(id: string, caseIndex: number, text: string, key: string): Promise<string> {
    const trimmed = text.trim();
    if (!trimmed || trimmed.length > 2000 || !/^[A-Za-z0-9.:-]{1,160}$/.test(key)) throw invalid();
    const row = object(await this.transport.request('/routing-evaluations/' + platformId(id) + '/cases/' + count(caseIndex) + '/messages', 'POST', { text: trimmed, idempotency_key: key }));
    return platformId(row.turn_id);
  }
  async override(id: string, caseIndex: number, action: 'pass' | 'revoke', reason: string, key: string): Promise<void> {
    const trimmed = reason.trim();
    if (!trimmed || trimmed.length > 500 || !/^[A-Za-z0-9.:-]{1,160}$/.test(key)) throw invalid();
    object(await this.transport.request('/routing-evaluations/' + platformId(id) + '/cases/' + count(caseIndex) + '/override', 'POST', { action, reason: trimmed, idempotency_key: key }));
  }
  /** The server's release gate for the configuration's version: its own latest completed test, else the one an
   * earlier version that differs only by channels carries over; undefined when neither exists. */
  async releaseGate(configuration: AgentTestConfiguration): Promise<{ runId: string; versionId: string; revision: number; carried: boolean; gate: RoutingGateView } | undefined> {
    const value = await this.transport.request('/agent-runtime-configurations/' + platformId(configuration.id) + '/routing-gate');
    if (value === null || value === undefined) return undefined;
    const row = object(value), gate = decodeGate(row.gate);
    if (!gate || typeof row.carried !== 'boolean') throw invalid();
    return { runId: platformId(row.run_id), versionId: platformId(row.version_id), revision: count(row.revision), carried: row.carried, gate };
  }
  async list(configuration: AgentTestConfiguration, limit = 10, options?: PollOptions): Promise<EvaluationListItem[]> {
    const path = '/agent-runtime-configurations/' + platformId(configuration.id) + '/routing-evaluations?limit=' + limit + '&offset=0';
    const rows = options ? await this.transport.request(path, 'GET', undefined, 'json', undefined, options) : await this.transport.request(path);
    if (!Array.isArray(rows)) throw invalid();
    return rows.map(item => {
      const row = object(item), run = decodeRun(row.run);
      if (run.configurationId !== configuration.id) throw invalid();
      return { run, summary: decodeSummary(row.summary, run), state: decodeState(row.state), gate: decodeGate(row.gate) };
    });
  }
}

export interface CaseConversationItem {
  turnId: string; kind: 'initial' | 'follow_up' | 'chat'; userText: string; state: 'pending' | 'completed' | 'failed' | 'cancelled';
  responseText: string | null; outcome: EvaluationOutcome | null; selectedNames: string[]; clarification: string | null;
}

export type TaskActionKind = RuntimeActionName;
export interface SeedCapability { publicationId: string; name: string; kind: 'Query' | 'Action'; operation: string | null; stepName?: string | null; taskAction?: TaskActionKind | null; nodeId?: string | null }

const ACTION_WORDS: Record<string, TaskActionKind> = Object.fromEntries(Object.entries(ACTION_TEXT).map(([action, word]) => [word, action as TaskActionKind]));
/** Platform-generated names: 办理「步骤」·动作, or 办理「步骤」for the submit action. */
export function parseTaskCapabilityName(name: string): { stepName: string; action: TaskActionKind } | null {
  const match = /^办理「(.+?)」(?:·(.+))?$/.exec(name);
  if (!match) return null;
  if (match[2] === undefined) return { stepName: match[1], action: 'submit' };
  const action = ACTION_WORDS[match[2]];
  return action ? { stepName: match[1], action } : null;
}

export const TASK_TEMPLATES: Record<TaskActionKind, (step: string) => string> = {
  claim: step => '我来处理' + step + '这一步',
  approve: step => step + '通过',
  reject: step => step + '不通过，退回',
  complete: step => step + '已完成',
  submit: step => '提交' + step,
  release: step => '我不处理' + step + '这一步了，释放待办',
  return: step => step + '退回上一步',
  transfer: step => '把' + step + '转交给别人',
  delegate: step => '把' + step + '委派给别人',
  add_participant: step => step + '需要加签',
  withdraw: step => '撤回' + step,
  cancel: step => '取消' + step,
};

export const CATEGORY_TEXT: Record<Exclude<EvaluationCategory, 'passed'>, { reason: string; suggestion: string }> = {
  capability_unavailable: { reason: '当时没有向模型提供这个能力', suggestion: '当时没有可执行该动作的待办或缺少权限，请使用待办准备后重跑' },
  not_recognized: { reason: '模型没有选中任何能力', suggestion: '模型没有把这句话对应到预期能力，可补充智能体说明或调整能力描述' },
  clarification: { reason: '模型追问了补充信息', suggestion: '模型认为信息不足而追问，可在说明中写明默认处理当前待办' },
  data_qa_mismatch: { reason: '没有选中预期的问数能力', suggestion: '模型没有用预期的问数模型回答这句话，可检查问数模型的名称、指标与同义词，或调整智能体说明' },
  wrong_capability: { reason: '选中了其他能力或同时选中多个', suggestion: '被识别成了其他能力，需要让相近能力的描述更有区分度' },
  negative_matched: { reason: '不相关的话被识别成了业务能力', suggestion: '不相关的话被识别成了业务能力，需要在说明中限定适用范围' },
  error: { reason: '识别过程出错', suggestion: '稍后重试；持续出错请检查模型配置' },
};

/** The exact step and action come from the publication mapping; the generated name only backs them up. */
export function seedCapabilities(version: { capabilities: readonly AssembledCapability[] }, rows: readonly CapabilityResultRow[], nodeName: (nodeId: string) => string | null = () => null): SeedCapability[] {
  return version.capabilities.flatMap(capability => {
    const row = rows.find(item => item.capabilityId === capability.capability_id);
    if (!row) return [];
    const task = row.operation === 'task_action' ? parseTaskCapabilityName(row.name) : null;
    const nodeId = row.operation === 'task_action' ? row.nodeId ?? null : null;
    return [{ publicationId: capability.publication_id, name: row.name, kind: row.kind, operation: row.operation, stepName: task?.stepName ?? (nodeId ? nodeName(nodeId) : null), taskAction: (row.operation === 'task_action' ? row.taskAction ?? task?.action : null) ?? null, nodeId }];
  });
}

const ACTION_VERB: Record<TaskActionKind, string> = ACTION_TEXT as Record<TaskActionKind, string>;
export function followUpFor(businessName: string, capability: SeedCapability): string | undefined {
  if (capability.kind === 'Query') return '查一下我提交的' + businessName + '现在到哪一步了';
  if (capability.operation === 'start') return '我要新建一个' + businessName + '申请';
  if (capability.taskAction && capability.stepName) return '「' + capability.stepName + '」这一步我要' + ACTION_VERB[capability.taskAction] + '，处理我当前的这条待办';
  return undefined;
}

export const NEGATIVE_UTTERANCES = ['今天天气怎么样', '帮我写一首诗'];

export function seedCases(businessName: string, capabilities: readonly SeedCapability[]): EvaluationCase[] {
  const cases: EvaluationCase[] = [];
  const add = (utterance: string, expectedPublicationId: string | null, followUp?: string) => {
    if (!cases.some(item => item.utterance === utterance)) cases.push({ utterance, expectedPublicationId, ...(followUp ? { followUp } : {}) });
  };
  for (const capability of capabilities) {
    const followUp = followUpFor(businessName, capability);
    if (capability.kind === 'Query') add('查一下' + businessName + '的进度', capability.publicationId, followUp);
    else if (capability.operation === 'start') { add('我要发起' + businessName, capability.publicationId, followUp); add('帮我新建一个' + businessName, capability.publicationId, followUp); }
    else if (capability.taskAction && capability.stepName) add(TASK_TEMPLATES[capability.taskAction](capability.stepName), capability.publicationId, followUp);
    else add(capability.name, capability.publicationId);
  }
  NEGATIVE_UTTERANCES.forEach(text => add(text, null));
  return cases.slice(0, MAX_EVALUATION_CASES);
}

export const effectiveVerdict = (result: EvaluationResult): EffectiveVerdict => result.verdictEffective ?? result.verdict;
export const passRate = (summary: EvaluationSummary) => summary.total - summary.pending ? Math.round(summary.passed * 100 / (summary.total - summary.pending)) : 0;

const ERROR_TEXT: Record<string, string> = {
  routing_evaluation_duplicate_utterance: '用例话术不能重复',
  routing_evaluation_positive_case_required: '至少需要一条应匹配某个能力的用例',
  routing_evaluation_expected_capability_invalid: '预期能力不属于这个智能体版本',
  routing_evaluation_source_mismatch: '智能体或能力来源已变化，请刷新后重新运行',
  routing_evaluation_idempotency_conflict: '这次测试请求与之前重复但内容不同，请重新发起',
  routing_evaluation_not_found: '没有找到这次测试',
  agent_runtime_revision_conflict: '测试入口已被修改，请刷新后重新运行',
  routing_evaluation_in_progress: '已有一次自动测试正在进行，请等它完成后再开始',
  routing_evaluation_run_incomplete: '这次自动测试还在进行，已完成的用例可以查看，等全部完成后才能继续对话或人工判定',
  routing_evaluation_chat_pending: '上一条消息还在处理，请稍候再发送',
  routing_evaluation_case_has_no_conversation: '这条用例没有对话记录',
  routing_failed: '识别过程出错',
  agent_intent_provider_unavailable: '模型暂时不可用',
};
export const evaluationErrorText = (code: string | null) => code ? (ERROR_TEXT[code] ?? '识别过程出错') : '';
export const evaluationRequestError = (reason: unknown) => {
  const message = reason instanceof Error ? reason.message : String(reason);
  const reasonCode = (reason as { reasonCode?: string } | null)?.reasonCode;
  if (reasonCode && reasonCode in ERROR_TEXT) return ERROR_TEXT[reasonCode];
  if (reason instanceof Error && reason.name === 'DataError' && /平台服务|请求超时|连接失败/.test(message)) return message;
  const code = Object.keys(ERROR_TEXT).find(key => message.includes(key));
  return code ? ERROR_TEXT[code] : '自动测试未能提交，请稍后重试';
};

export const caseConversationError = (reason: unknown, fallback: string) => {
  const reasonCode = (reason as { reasonCode?: string } | null)?.reasonCode;
  if (reasonCode && reasonCode in ERROR_TEXT) return ERROR_TEXT[reasonCode];
  const message = reason instanceof Error ? reason.message : '';
  if (/（409）/.test(message)) return '这条用例的对话暂时无法读取或发送，请稍后刷新重试';
  return message || fallback;
};

// -- 问数 targets ------------------------------------------------------------------------------------------
export const DATA_QA_PREFIX = 'dataqa:';
/** The select value of a case's expected target: a capability publication id, `dataqa:<model id>` or empty (none). */
export const targetValue = (item: Pick<EvaluationCase, 'expectedPublicationId' | 'expectedDataQaModelId'>): string =>
  item.expectedDataQaModelId ? DATA_QA_PREFIX + item.expectedDataQaModelId : (item.expectedPublicationId ?? '');
export const targetPatch = (value: string): Pick<EvaluationCase, 'expectedPublicationId' | 'expectedDataQaModelId'> => {
  if (value.startsWith(DATA_QA_PREFIX)) return { expectedPublicationId: null, expectedDataQaModelId: value.slice(DATA_QA_PREFIX.length) };
  return { expectedPublicationId: value || null, expectedDataQaModelId: undefined };
};
export const dataQaLabel = (name: string): string => '问数：' + name;
export const hasPositive = (cases: readonly EvaluationCase[]): boolean => cases.some(item => item.expectedPublicationId !== null || item.expectedDataQaModelId !== undefined);
export const sourceLabel = (item: Pick<EvaluationCase, 'source'>): string => (item.source === 'published_example' ? '来自已发布示例' : '');
export interface AutoCase { modelId: string; modelName: string; question: string }
export function decodeAutoCases(value: unknown): AutoCase[] {
  if (!Array.isArray(value)) throw invalid();
  return value.map(item => {
    const row = object(item);
    if (typeof row.question !== 'string' || !row.question.trim() || typeof row.model_name !== 'string') throw invalid();
    return { modelId: platformId(row.model_id), modelName: row.model_name, question: row.question };
  });
}
/** Adds the automatic positives of the 问数 models: skips questions already present, keeps within the case cap. */
export function mergeAutoCases(cases: readonly EvaluationCase[], auto: readonly AutoCase[]): { cases: EvaluationCase[]; added: number; skipped: number } {
  const seen = new Set(cases.map(item => item.utterance.trim()));
  const out = [...cases];
  let added = 0, skipped = 0;
  for (const item of auto) {
    const text = item.question.trim();
    if (seen.has(text) || out.length >= MAX_EVALUATION_CASES) { skipped += 1; continue; }
    seen.add(text); added += 1;
    out.push({ utterance: text, expectedPublicationId: null, expectedDataQaModelId: item.modelId, source: 'published_example' });
  }
  return { cases: out, added, skipped };
}
export const loadAutoCases = async (configurationId: string, transport: { request(path: string): Promise<unknown> }): Promise<AutoCase[]> =>
  decodeAutoCases(await transport.request('/agent-runtime-configurations/' + platformId(configurationId) + '/routing-auto-cases'));

export function selectedTargetText(result: Pick<EvaluationResult, 'selectedPublicationIds' | 'selectedDataQaModelIds'>, names: ReadonlyMap<string, string>, dataQaNames: ReadonlyMap<string, string>): string {
  return [...result.selectedPublicationIds.map(id => names.get(id) ?? '未知能力'), ...(result.selectedDataQaModelIds ?? []).map(id => dataQaLabel(dataQaNames.get(id) ?? '未知问数模型'))].join('、');
}
