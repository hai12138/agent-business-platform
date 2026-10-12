import type { AnalystConversation, AnalystTurn } from './analyst-contract';
import { DataError } from './contracts';
import { credentialTargetAllows, readConnectionTest, readCredentialState, type ConnectionTest, type CredentialState } from './model-credentials';
import { ModelGovernanceClient, type MetadataRecord, type ModelConfiguration } from './model-governance';

interface Transport { request(path: string, method?: string, body?: unknown): Promise<unknown> }
export interface ModelQualification {
  registry_id: string; registry_revision: number; credential: CredentialState;
  test: ConnectionTest | null; runtime_eligible: boolean;
  evidence_kind: 'real_provider' | 'synthetic_transport' | null;
  diagnostic_code?: 'invalid_key' | 'timeout' | 'provider_rejected' | 'unknown' | null;
}
const invalid = () => new DataError('validation', '模型状态与当前配置不一致，请重新读取；尚未发起调用');

/** Qualification is an exact server projection, never inferred from a saved Key or test label. */
export function readModelQualification(value: unknown, row: MetadataRecord<ModelConfiguration>): ModelQualification {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw invalid();
  const v = value as Record<string, unknown>;
  const required = ['registry_id', 'registry_revision', 'credential', 'test', 'runtime_eligible', 'evidence_kind'];
  if (required.some(k => !Object.hasOwn(v, k)) || Object.keys(v).some(k => ![...required, 'diagnostic_code'].includes(k))
    || v.registry_id !== row.id || v.registry_revision !== row.revision || typeof v.runtime_eligible !== 'boolean'
    || ![null, 'real_provider', 'synthetic_transport'].includes(v.evidence_kind as null)
    || Object.hasOwn(v, 'diagnostic_code') && ![null, 'invalid_key', 'timeout', 'provider_rejected', 'unknown'].includes(v.diagnostic_code as null)) throw invalid();
  const credential = readCredentialState(v.credential, row.id, row.revision);
  const test = v.test === null ? null : credential.generation ? readConnectionTest(v.test, row.id, row.revision, credential.generation) : (() => { throw invalid(); })();
  if (v.evidence_kind !== (test?.evidence_kind ?? null) || v.runtime_eligible && (!credentialTargetAllows(row, 'test')
    || credential.status !== 'available' || test?.status !== 'passed' || !test.provider_completion_id)) throw invalid();
  return { ...v, credential, test } as unknown as ModelQualification;
}

export function modelExecutionMessage(q: ModelQualification): string {
  if (q.runtime_eligible) return q.evidence_kind === 'synthetic_transport' ? '此模型仅有模拟验证证据；本次分析仍为模拟验证。' : '当前配置已通过测试，可用于本次业务分析。';
  if (q.credential.status === 'missing') return '此模型尚未保存 API Key，请到模型配置中填写并测试。';
  if (q.credential.status === 'expired') return '此模型的临时 API Key 已到期，请重新保存并测试。';
  if (q.credential.status === 'revoked') return '此模型的 API Key 已撤销，请重新配置并测试。';
  if (q.diagnostic_code === 'unknown' || q.diagnostic_code === 'timeout') return '上次测试结果未知，请先读取和核对结果，不要重复发送。';
  if (q.diagnostic_code === 'invalid_key') return '供应商拒绝了 API Key，请修改并重新测试。';
  return '此模型尚未满足调用条件，请先在模型配置中完成测试；服务器配置缺项需由部署管理员处理。';
}

/** Human send selects one model and one accepted Turn. Reads/reload never dispatch. */
export class ConfiguredAnalystClient {
  private attempted = new Set<string>();
  constructor(private transport: Transport) {}
  async models() {
    return (await new ModelGovernanceClient(this.transport).models()).filter(row => credentialTargetAllows(row, 'test') && row.configuration.type === 'Chat');
  }
  async qualification(row: MetadataRecord<ModelConfiguration>) {
    if (!credentialTargetAllows(row, 'test')) throw invalid();
    return readModelQualification(await this.transport.request('/model-registry/' + row.id + '/connection-tests/qualification'), row);
  }
  async invoke(row: MetadataRecord<ModelConfiguration>, conversation: AnalystConversation, turn: AnalystTurn, current: () => boolean = () => true) {
    if (!current() || conversation.status !== 'active' || turn.status !== 'accepted' || turn.execution_kind !== undefined
      || turn.conversation_id !== conversation.id || turn.owner_id !== conversation.owner_id || turn.business_id !== conversation.business_id) throw invalid();
    const key = conversation.id + ':' + turn.id;
    if (this.attempted.has(key)) throw new DataError('conflict', '本轮调用已经提交或结果未知，请读取已有结果，不会重复调用');
    const q = await this.qualification(row);
    if (!current()) throw invalid();
    if (!q.runtime_eligible) throw new DataError('conflict', modelExecutionMessage(q));
    if(q.credential.owner_id!==conversation.owner_id)throw invalid();
    // Set before POST and retain after every outcome. An unknown response is not no-effect evidence.
    if (this.attempted.has(key)) throw new DataError('conflict', '本轮调用已经提交，请读取已有结果');
    this.attempted.add(key);
    const value = await this.transport.request('/model-registry/' + row.id + '/connection-tests/invoke', 'POST', { conversation_id: conversation.id, turn_id: turn.id });
    if (!value || typeof value !== 'object' || Array.isArray(value)) throw new DataError('network', '调用结果未知，请读取已有分析状态；不会自动重试');
    const receipt = value as Record<string, unknown>;
    if (Object.keys(receipt).sort().join(',') !== 'conversation_id,turn_id' || receipt.conversation_id !== conversation.id || receipt.turn_id !== turn.id) throw new DataError('network', '调用回执不匹配，请读取已有分析状态；不会自动重试');
  }
}
