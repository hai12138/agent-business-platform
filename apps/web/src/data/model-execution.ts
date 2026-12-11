import type { AnalystConversation, AnalystTurn } from './analyst-contract';
import { decodeAnalystTurn } from './analyst-api';
import { DataError } from './contracts';
import { credentialTargetAllows, readConnectionTest, readCredentialState, type ConnectionTest, type CredentialState } from './model-credentials';
import { ModelGovernanceClient, type MetadataRecord, type ModelConfiguration } from './model-governance';

interface Transport { request(path: string, method?: string, body?: unknown): Promise<unknown> }
export interface ModelQualification {
  registry_id: string; registry_revision: number; credential: CredentialState;
  test: ConnectionTest | null; runtime_eligible: boolean;
  evidence_kind: 'real_provider' | 'synthetic_transport' | null;
  runtime_blocker?: ModelRuntimeBlocker | null;
  analyst_execution_profile?: 'business-analyst-max/1' | null;
  analyst_reasoning?: boolean | null;
  diagnostic_code?: 'invalid_key' | 'timeout' | 'provider_rejected' | 'unknown' | null;
}
const runtimeBlockers = ['not_tested', 'connection_unverified', 'credential_unavailable', 'business_disabled', 'runtime_unconfigured', 'configuration_changed', 'permission_denied', 'egress_denied', 'budget_exhausted'] as const;
export type ModelRuntimeBlocker = typeof runtimeBlockers[number];
const invalid = () => new DataError('validation', '模型状态与当前配置不一致，请重新读取；尚未发起调用');

/** Qualification is an exact server projection, never inferred from a saved Key or test label. */
export function readModelQualification(value: unknown, row: MetadataRecord<ModelConfiguration>): ModelQualification {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw invalid();
  const v = value as Record<string, unknown>;
  const required = ['registry_id', 'registry_revision', 'credential', 'test', 'runtime_eligible', 'evidence_kind'];
  if (required.some(k => !Object.hasOwn(v, k)) || Object.keys(v).some(k => ![...required, 'diagnostic_code', 'runtime_blocker', 'analyst_execution_profile', 'analyst_reasoning'].includes(k))
    || v.registry_id !== row.id || v.registry_revision !== row.revision || typeof v.runtime_eligible !== 'boolean'
    || ![null, 'real_provider', 'synthetic_transport'].includes(v.evidence_kind as null)
    || Object.hasOwn(v, 'diagnostic_code') && ![null, 'invalid_key', 'timeout', 'provider_rejected', 'unknown'].includes(v.diagnostic_code as null)) throw invalid();
  if (Object.hasOwn(v, 'analyst_execution_profile') && v.analyst_execution_profile !== null && v.analyst_execution_profile !== 'business-analyst-max/1') throw invalid();
  if (Object.hasOwn(v, 'analyst_reasoning') && v.analyst_reasoning !== null && typeof v.analyst_reasoning !== 'boolean') throw invalid();
  if (Object.hasOwn(v, 'runtime_blocker') && (v.runtime_eligible
    ? v.runtime_blocker !== null
    : !runtimeBlockers.some(code => code === v.runtime_blocker))) throw invalid();
  const credential = readCredentialState(v.credential, row.id, row.revision);
  const test = v.test === null ? null : credential.generation ? readConnectionTest(v.test, row.id, row.revision, credential.generation) : (() => { throw invalid(); })();
  if (v.evidence_kind !== (test?.evidence_kind ?? null) || v.runtime_eligible && (!credentialTargetAllows(row, 'test')
    || credential.status !== 'available' || test?.status !== 'passed' || !test.provider_completion_id)) throw invalid();
  return { ...v, credential, test } as unknown as ModelQualification;
}

const runtimeBlockerMessages: Record<ModelRuntimeBlocker, string> = {
  not_tested: '尚未完成连接测试；请到模型配置中明确测试连接。',
  connection_unverified: '当前连接尚未得到确认；请先读取并核对测试结果，不要重复发送。',
  credential_unavailable: '当前 API 密钥不可用；请到模型配置中核对凭据状态。',
  business_disabled: '业务调用尚未开放；请联系管理员开放本次业务分析。',
  runtime_unconfigured: '业务调用的运行配置尚未就绪；请联系部署管理员检查调用配置。',
  configuration_changed: '当前配置与连接测试证据不一致；请核对模型、凭据和连接设置后重新测试。',
  permission_denied: '当前账号无权使用此模型进行业务分析；请联系管理员核对权限。',
  egress_denied: '当前数据外发规则不允许此业务调用；请联系管理员核对外发设置。',
  budget_exhausted: '当前业务调用预算或次数已用尽；请联系管理员核对调用额度。',
};

export function modelExecutionMessage(q: ModelQualification): string {
  if (q.runtime_eligible) return q.evidence_kind === 'synthetic_transport' ? '此模型仅有模拟验证证据；本次分析仍为模拟验证。' : '当前配置已通过测试，可用于本次业务分析。';
  if (q.runtime_blocker) return runtimeBlockerMessages[q.runtime_blocker];
  if (q.test?.status === 'passed') return '连接测试已通过；业务调用条件尚未就绪，请查看具体原因';
  if (q.credential.status === 'missing') return '此模型尚未保存 API 密钥，请到模型配置中填写并测试。';
  if (q.credential.status === 'expired') return '此模型的临时 API 密钥已到期，请重新保存并测试。';
  if (q.credential.status === 'revoked') return '此模型的 API 密钥已撤销，请重新配置并测试。';
  if (q.diagnostic_code === 'unknown' || q.diagnostic_code === 'timeout') return '上次测试结果未知，请先读取和核对结果，不要重复发送。';
  if (q.diagnostic_code === 'invalid_key') return '供应商拒绝了 API 密钥，请修改并重新测试。';
  if (q.diagnostic_code === 'provider_rejected') return '供应商拒绝了本次请求；请核对模型、账户状态和调用限制，不会自动重试。';
  return '此模型尚未满足调用条件，请先在模型配置中完成测试；服务器配置缺项需由部署管理员处理。';
}

/** Human send selects one model and one accepted Turn. Reads/reload never dispatch. */
export class ConfiguredAnalystClient {
  private attempted = new Set<string>();
  private inFlight = new Set<string>();
  constructor(private transport: Transport) {}
  async models() {
    return (await new ModelGovernanceClient(this.transport).models()).filter(row => credentialTargetAllows(row, 'test') && row.configuration.type === 'Chat');
  }
  async qualification(row: MetadataRecord<ModelConfiguration>) {
    if (!credentialTargetAllows(row, 'test')) throw invalid();
    return readModelQualification(await this.transport.request('/model-registry/' + row.id + '/connection-tests/qualification'), row);
  }
  async invoke(row: MetadataRecord<ModelConfiguration>, conversation: AnalystConversation, turn: AnalystTurn, current: () => boolean = () => true, onDispatch: () => void = () => undefined) {
    const key = conversation.id + ':' + turn.id;
    if (this.attempted.has(key) || this.inFlight.has(key)) throw new DataError('conflict', '本轮调用已经提交或结果未知，请读取已有结果，不会重复调用');
    this.inFlight.add(key);
    try { await this.dispatch(row,conversation,turn,current,onDispatch); }
    finally { this.inFlight.delete(key); }
  }
  /** Explicit Human continuation only. A fresh unstarted turn is required; never called by polling. */
  async continueAccepted(row: MetadataRecord<ModelConfiguration>, conversation: AnalystConversation, turn: AnalystTurn, current: () => boolean = () => true, onDispatch: () => void = () => undefined) {
    const key = conversation.id + ':' + turn.id;
    if (this.inFlight.has(key)) throw new DataError('conflict', '正在核对或提交本轮分析，请等待当前操作完成');
    if (!current() || conversation.status !== 'active' || turn.conversation_id !== conversation.id) throw invalid();
    this.inFlight.add(key);
    try {
      const fresh = decodeAnalystTurn(await this.transport.request('/analyst-conversations/'+conversation.id+'/turns/'+turn.id),conversation);
      if (!current() || fresh.id !== turn.id || fresh.status !== 'accepted' || fresh.execution_kind !== undefined || fresh.job !== null) throw new DataError('conflict', '本轮状态已变化，请读取已有分析结果；不会重复调用');
      // Only this deliberate, freshly verified action may re-admit an earlier unstarted attempt.
      // The server rechecks the state under its dispatch lock and durable claim boundary.
      await this.dispatch(row,conversation,fresh,current,onDispatch);
    } finally { this.inFlight.delete(key); }
  }
  private async dispatch(row: MetadataRecord<ModelConfiguration>, conversation: AnalystConversation, turn: AnalystTurn, current: () => boolean, onDispatch: () => void = () => undefined) {
    if (!current() || conversation.status !== 'active' || turn.status !== 'accepted' || turn.execution_kind !== undefined
      || turn.conversation_id !== conversation.id || turn.owner_id !== conversation.owner_id || turn.business_id !== conversation.business_id) throw invalid();
    const key = conversation.id + ':' + turn.id;
    const q = await this.qualification(row);
    if (!current()) throw invalid();
    if (!q.runtime_eligible) throw new DataError('conflict', modelExecutionMessage(q));
    // Retain after every outcome. Reads and regular invoke cannot reset an uncertain attempt.
    this.attempted.add(key);
    onDispatch();
    const value = await this.transport.request('/model-registry/' + row.id + '/connection-tests/invoke', 'POST', { conversation_id: conversation.id, turn_id: turn.id });
    if (!value || typeof value !== 'object' || Array.isArray(value)) throw new DataError('network', '调用结果未知，请读取已有分析状态；不会自动重试');
    const receipt = value as Record<string, unknown>;
    if (Object.keys(receipt).sort().join(',') !== 'conversation_id,turn_id' || receipt.conversation_id !== conversation.id || receipt.turn_id !== turn.id) throw new DataError('network', '调用回执不匹配，请读取已有分析状态；不会自动重试');
  }
}
