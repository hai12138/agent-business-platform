import { platformId } from './access';
import { DataError } from './contracts';
import { decodeRuntimeProjection, type RuntimeProjection } from './workflow-runtime';
import type { ActionPreparation, PreparedActionOffer, RuntimeActionReceipt } from './conversation-runtime';
import type { RuntimeValue } from './workflow-runtime-contract';

export interface RetainedMessage { id: string; turnId: string; text: string; createdAt?: string }
export type RetainedOperation =
  | { kind: 'action'; offer: PreparedActionOffer; confirmationId?: string; confirmationKey?: string; receipt?: RuntimeActionReceipt }
  | { kind: 'query'; id: string; executionId: string; result?: RuntimeProjection };
export interface RecoveryTransport { request(path: string, method?: string, body?: unknown): Promise<unknown> }
const invalid = () => new DataError('validation', '会话历史来源或关联无效');
const object = (value: unknown): Record<string, unknown> => {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw invalid();
  return value as Record<string, unknown>;
};
const positive = (value: unknown) => {
  if (!Number.isSafeInteger(value) || Number(value) < 1) throw invalid();
  return Number(value);
};
const hash = (value: unknown) => {
  if (typeof value !== 'string' || !/^[a-f0-9]{64}$/.test(value)) throw invalid();
  return value;
};
const key = (value: unknown) => {
  if (typeof value !== 'string' || !/^[A-Za-z0-9.:-]{1,160}$/.test(value)) throw invalid();
  return value;
};

export async function readRetainedMessages(transport: RecoveryTransport, conversationId: string, ownerId: string) {
  const messages: RetainedMessage[] = [], ids = new Set<string>();
  for (let offset = 0; offset < 1000; offset += 100) {
    const rows = await transport.request('/conversations/' + platformId(conversationId) + '/messages?limit=100&offset=' + offset);
    if (!Array.isArray(rows) || rows.length > 100) throw invalid();
    for (const value of rows) {
      const row = object(value), id = platformId(row.id);
      if (row.conversation_id !== conversationId || row.owner_id !== ownerId || row.role !== 'user' || typeof row.text !== 'string' || !row.text.trim() || Array.from(row.text).length > 16000 || ids.has(id)) throw invalid();
      ids.add(id); messages.push({ id, turnId: platformId(row.turn_id), text: row.text, createdAt: typeof row.created_at === 'string' ? row.created_at : undefined });
    }
    if (rows.length < 100) return messages;
  }
  throw new DataError('conflict', '会话历史超过本次读取上限，未将部分记录当作完整恢复');
}

function readOffer(value: unknown, conversationId: string, turnId: string, ownerId: string): PreparedActionOffer {
  const row = object(value), request = object(row.request), target = object(request.target);
  const revision = positive(row.conversation_revision);
  if (row.conversation_id !== conversationId || row.turn_id !== turnId || row.owner_id !== ownerId || request.expected_conversation_revision !== revision || !['start', 'task_action'].includes(String(target.kind))) throw invalid();
  const fields: Record<string, RuntimeValue> = {};
  const entries = Object.entries(object(request.fields));
  if (entries.length > 200) throw invalid();
  for (const [id, item] of entries) {
    if (item !== null && typeof item !== 'string' && typeof item !== 'boolean' && !(typeof item === 'number' && Number.isFinite(item))) throw invalid();
    fields[platformId(id)] = item as RuntimeValue;
  }
  const shared = { publication_id: platformId(request.publication_id), fields, expected_conversation_revision: revision, idempotency_key: key(request.idempotency_key) };
  let prepared: ActionPreparation;
  if (target.kind === 'start') prepared = { ...shared, target: { kind: 'start', deployment_id: platformId(target.deployment_id) } };
  else {
    if (typeof request.comment !== 'string' || Array.from(request.comment).length > 500) throw invalid();
    prepared = { ...shared, target: { kind: 'task_action', task_id: platformId(target.task_id) }, expected_task_revision: positive(request.expected_task_revision), comment: request.comment, target_user_id: request.target_user_id === null ? null : platformId(request.target_user_id) };
  }
  return { id: platformId(row.id), integrityHash: hash(row.integrity_hash), conversationId, turnId, conversationRevision: revision, request: prepared, taskId: prepared.target.kind === 'task_action' ? prepared.target.task_id : undefined };
}

export async function readRetainedOperations(transport: RecoveryTransport, conversationId: string, turnId: string, ownerId: string) {
  const items: RetainedOperation[] = [], ids = new Set<string>();
  let offset = 0;
  for (let page = 0; page < 10; page++) {
    const row = object(await transport.request('/conversations/' + platformId(conversationId) + '/turns/' + platformId(turnId) + '/operations?limit=100&offset=' + offset));
    if (row.conversation_id !== conversationId || row.turn_id !== turnId || !Array.isArray(row.items) || row.items.length > 100) throw invalid();
    for (const value of row.items) {
      const item = object(value);
      let recovered: RetainedOperation;
      if (item.kind === 'action') {
        const offer = readOffer(item.offer, conversationId, turnId, ownerId);
        recovered = { kind: 'action', offer };
        if (item.confirmation !== null) {
          const confirmation = object(item.confirmation), request = object(confirmation.request);
          if (confirmation.offer_id !== offer.id || confirmation.offer_hash !== offer.integrityHash || confirmation.conversation_id !== conversationId || confirmation.turn_id !== turnId || confirmation.owner_id !== ownerId || request.offer_hash !== offer.integrityHash || request.expected_conversation_revision !== offer.conversationRevision || request.confirmed !== true) throw invalid();
          recovered.confirmationId = platformId(confirmation.id); recovered.confirmationKey = key(request.idempotency_key);
          if (item.receipt !== null) {
            const receipt = object(item.receipt), result = object(receipt.result);
            if (receipt.invocation_ref !== recovered.confirmationId || receipt.execution_id !== confirmation.execution_id || receipt.mode !== 'action' || result.kind !== 'action' || !['pending', 'dispatching', 'succeeded', 'failed', 'outcome_unknown'].includes(String(result.state))) throw invalid();
            recovered.receipt = { invocationId: recovered.confirmationId, state: result.state as RuntimeActionReceipt['state'] };
          }
        } else if (item.receipt !== null) throw invalid();
      } else if (item.kind === 'query') {
        const invocation = object(item.invocation);
        if (invocation.conversation_id !== conversationId || invocation.turn_id !== turnId || invocation.owner_id !== ownerId || invocation.mode !== 'query') throw invalid();
        recovered = { kind: 'query', id: platformId(invocation.id), executionId: platformId(invocation.execution_id) };
        if (item.receipt !== null) {
          const receipt = object(item.receipt), result = object(receipt.result);
          if (receipt.invocation_ref !== recovered.id || receipt.execution_id !== recovered.executionId || receipt.mode !== 'query' || result.kind !== 'query') throw invalid();
          recovered.result = decodeRuntimeProjection(result.data);
          if (recovered.result.kind === 'start') throw invalid();
        }
      } else throw invalid();
      const identifier = recovered.kind === 'action' ? recovered.offer.id : recovered.id;
      if (ids.has(identifier)) throw invalid();
      ids.add(identifier); items.push(recovered);
    }
    if (row.next_offset === null) return items;
    if (!Number.isSafeInteger(row.next_offset) || Number(row.next_offset) !== offset + 100) throw invalid();
    offset = Number(row.next_offset);
  }
  throw new DataError('conflict', '保留操作超过本次读取上限，未自动重新提交任何操作');
}
