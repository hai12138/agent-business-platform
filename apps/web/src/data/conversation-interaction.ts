import { DataError } from './contracts';
import { platformId } from './access';
import { decodeRuntimeProjection, type RuntimeProjection } from './workflow-runtime';

export interface ConversationInteractionChoice {
  publicationId: string; name: string; kind: 'Query' | 'Action'; description: string;
  projections: RuntimeProjection[];
}
export interface ConversationInteractionView {
  response: {
    id: string; conversationId: string; turnId: string; text: string;
    outcome: 'single_match' | 'ambiguous' | 'no_match' | 'clarification_required';
    clarification: string | null; evidenceKind: 'test_adapter' | 'real_provider';
  };
  choices: ConversationInteractionChoice[];
}
const invalid = () => new DataError('validation', '会话响应或当前投影无效');
function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw invalid();
  return value as Record<string, unknown>;
}
function text(value: unknown, maximum: number): string {
  if (typeof value !== 'string' || value.length > maximum) throw invalid();
  return value;
}
function list(value: unknown): unknown[] {
  if (!Array.isArray(value) || value.length > 100) throw invalid();
  return value;
}
function capabilityIdentity(value: unknown): string {
  const capability = object(value), reference = object(capability.reference);
  if (capability.kind !== 'Query' && capability.kind !== 'Action') throw invalid();
  const ids = ['publication_id', 'candidate_id', 'business_id', 'business_version_id', 'capability_id'].map(key => platformId(reference[key]));
  const hashes = ['digest', 'business_hash'].map(key => {
    if (typeof reference[key] !== 'string' || !/^[a-f0-9]{64}$/.test(reference[key])) throw invalid();
    return reference[key];
  });
  return JSON.stringify([capability.kind, ...ids, ...hashes, text(reference.capability_version, 200)]);
}
export function decodeConversationInteraction(value: unknown, conversationId: string, turnId: string): ConversationInteractionView {
  const row = object(value), response = object(row.response), decision = object(response.decision);
  if (response.conversation_id !== conversationId || response.turn_id !== turnId || response.turn_revision !== 3 ||
    response.role !== 'assistant' || response.text_trust !== 'untrusted' || response.business_effect !== 'none' ||
    !['test_adapter', 'real_provider'].includes(String(response.evidence_kind)) ||
    !['single_match', 'ambiguous', 'no_match', 'clarification_required'].includes(String(decision.outcome)) ||
    typeof decision.requires_confirmation !== 'boolean' || typeof response.integrity_hash !== 'string' || !/^[a-f0-9]{64}$/.test(response.integrity_hash)) throw invalid();
  const admitted = new Set(list(decision.choices).map(capabilityIdentity));
  const choices = list(row.choices).map((value): ConversationInteractionChoice => {
    const choice = object(value), capability = object(choice.capability), reference = object(capability.reference);
    const publicationId = platformId(reference.publication_id);
    if (!admitted.has(capabilityIdentity(capability)) || capability.kind !== 'Query' && capability.kind !== 'Action') throw invalid();
    return { publicationId, name: text(capability.name, 160), kind: capability.kind,
      description: text(capability.description, 8000), projections: list(choice.projections).map(decodeRuntimeProjection) };
  });
  if (new Set(choices.map(choice => choice.publicationId)).size !== choices.length) throw invalid();
  return { response: { id: platformId(response.id), conversationId, turnId, text: text(response.text, 16000),
    outcome: decision.outcome as ConversationInteractionView['response']['outcome'],
    clarification: decision.clarification === null ? null : text(decision.clarification, 1000),
    evidenceKind: response.evidence_kind as 'test_adapter' | 'real_provider' }, choices };
}
